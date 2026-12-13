"""Reads the Power BI report definition (the PBIP in ``report/``).

The report is the source of truth for layout: page size, every visual's
position, which measure or column each visual plots, the sort order, the Top N
filters and the text of the text boxes. :mod:`analysis.render_report` draws
those pages from this metadata, which is why the previews line up with the real
report instead of being hand-drawn approximations.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path

from pipeline import config

REPORT_DIR = config.REPO_ROOT / "report" / "Zamalek.Report"
MODEL_DIR = config.REPO_ROOT / "report" / "Zamalek.SemanticModel"
PAGES_DIR = REPORT_DIR / "definition" / "pages"


@dataclass(frozen=True)
class FieldRef:
    entity: str
    prop: str
    kind: str  # "measure" or "column"

    @property
    def key(self) -> str:
        return f"{self.entity}.{self.prop}"


@dataclass
class Visual:
    name: str
    visual_type: str
    x: float
    y: float
    width: float
    height: float
    z: int
    roles: dict[str, list[FieldRef]] = field(default_factory=dict)
    sort_by: FieldRef | None = None
    sort_descending: bool = True
    top_n: int | None = None
    title: str | None = None
    paragraphs: list[list[dict]] = field(default_factory=list)
    raw: dict = field(default_factory=dict)

    def role(self, *names: str) -> list[FieldRef]:
        for name in names:
            if name in self.roles:
                return self.roles[name]
        return []

    @property
    def text(self) -> str:
        """Plain text of a text box (paragraphs joined with newlines)."""
        lines = []
        for paragraph in self.paragraphs:
            lines.append("".join(run.get("value", "") for run in paragraph))
        return "\n".join(lines)

    def text_style(self) -> dict:
        for paragraph in self.paragraphs:
            for run in paragraph:
                style = run.get("textStyle")
                if style:
                    return style
        return {}


@dataclass
class Page:
    name: str
    display_name: str
    width: float
    height: float
    background: str
    visuals: list[Visual]

    def sorted_visuals(self) -> list[Visual]:
        return sorted(self.visuals, key=lambda v: (v.z, v.name))


# --------------------------------------------------------------------------- #
# Parsing
# --------------------------------------------------------------------------- #


def _literal(value: str):
    """Unwrap a Power BI literal such as ``"'#F3F4F6'"`` or ``"false"``."""
    text = str(value).strip()
    if text.lower() in {"true", "false"}:
        return text.lower() == "true"
    if len(text) >= 2 and text[0] == "'" and text[-1] == "'":
        return text[1:-1]
    try:
        return int(text)
    except ValueError:
        return text


def _field_ref(field_json: dict) -> FieldRef | None:
    for kind in ("Measure", "Column"):
        if kind in field_json:
            payload = field_json[kind]
            entity = payload.get("Expression", {}).get("SourceRef", {}).get("Entity", "")
            return FieldRef(entity=entity, prop=payload.get("Property", ""), kind=kind.lower())
    return None


def _find_top_n(node) -> int | None:
    if isinstance(node, dict):
        if node.get("type") == "VisualTopN":
            for where in node.get("filter", {}).get("Where", []):
                condition = where.get("Condition", {}).get("VisualTopN", {})
                if "ItemCount" in condition:
                    return int(condition["ItemCount"])
        for value in node.values():
            found = _find_top_n(value)
            if found is not None:
                return found
    elif isinstance(node, list):
        for item in node:
            found = _find_top_n(item)
            if found is not None:
                return found
    return None


def _title(visual_json: dict) -> str | None:
    container = visual_json.get("visualContainerObjects", {}) or {}
    titles = container.get("title") or []
    for entry in titles:
        props = entry.get("properties", {})
        if "text" in props:
            expr = props["text"].get("expr", {})
            if "Literal" in expr:
                return str(_literal(expr["Literal"]["Value"]))
    return None


def _paragraphs(visual_json: dict) -> list[list[dict]]:
    general = visual_json.get("objects", {}).get("general") or []
    for entry in general:
        paragraphs = entry.get("properties", {}).get("paragraphs")
        if paragraphs:
            return [paragraph.get("textRuns", []) for paragraph in paragraphs]
    return []


def load_visual(path: Path) -> Visual:
    data = json.loads(path.read_text(encoding="utf-8"))
    visual_json = data.get("visual", {})
    position = data.get("position", {})

    roles: dict[str, list[FieldRef]] = {}
    query_state = visual_json.get("query", {}).get("queryState", {})
    for role, spec in query_state.items():
        refs = []
        for projection in spec.get("projections", []):
            ref = _field_ref(projection.get("field", {}))
            if ref is not None:
                refs.append(ref)
        if refs:
            roles[role] = refs

    sort_by = None
    sort_descending = True
    sort_definition = visual_json.get("query", {}).get("sortDefinition", {})
    for entry in sort_definition.get("sort", []):
        ref = _field_ref(entry.get("field", {}))
        if ref is not None:
            sort_by = ref
            sort_descending = entry.get("direction", "Descending") == "Descending"
            break

    return Visual(
        name=data.get("name", path.parent.name),
        visual_type=visual_json.get("visualType", "unknown"),
        x=float(position.get("x", 0)),
        y=float(position.get("y", 0)),
        width=float(position.get("width", 100)),
        height=float(position.get("height", 100)),
        z=int(position.get("z", 0)),
        roles=roles,
        sort_by=sort_by,
        sort_descending=sort_descending,
        top_n=_find_top_n(data),
        title=_title(visual_json),
        paragraphs=_paragraphs(visual_json),
        raw=data,
    )


def page_order() -> list[str]:
    path = PAGES_DIR / "pages.json"
    if not path.exists():
        return []
    data = json.loads(path.read_text(encoding="utf-8"))
    return list(data.get("pageOrder", []))


def load_page(page_name: str) -> Page:
    page_dir = PAGES_DIR / page_name
    page_json = json.loads((page_dir / "page.json").read_text(encoding="utf-8"))

    background = "#FFFFFF"
    objects = page_json.get("objects", {}) or {}
    for entry in objects.get("background", []) or []:
        colour = (
            entry.get("properties", {})
            .get("color", {})
            .get("solid", {})
            .get("color", {})
        )
        if "expr" in colour and "Literal" in colour["expr"]:
            background = str(_literal(colour["expr"]["Literal"]["Value"]))
            break

    visuals = [load_visual(path) for path in sorted((page_dir / "visuals").glob("*/visual.json"))]
    return Page(
        name=page_json.get("name", page_name),
        display_name=page_json.get("displayName", page_name),
        width=float(page_json.get("width", 1280)),
        height=float(page_json.get("height", 720)),
        background=background,
        visuals=visuals,
    )


MEASURE_RE = re.compile(r"^\s*measure\s+(?:'([^']+)'|([^=\s]+))\s*=", re.MULTILINE)


def load_measure_meta() -> dict[str, dict]:
    """Measure name -> {formatString, displayFolder}, read from the model TMDL."""
    path = MODEL_DIR / "definition" / "tables" / "_Measures.tmdl"
    if not path.exists():
        return {}
    text = path.read_text(encoding="utf-8")
    meta: dict[str, dict] = {}
    matches = list(MEASURE_RE.finditer(text))
    for index, match in enumerate(matches):
        name = match.group(1) or match.group(2)
        block = text[match.end() : matches[index + 1].start() if index + 1 < len(matches) else len(text)]
        info = {"formatString": "", "displayFolder": ""}
        for line in block.splitlines():
            stripped = line.strip()
            if stripped.startswith("formatString:"):
                info["formatString"] = stripped.split(":", 1)[1].strip()
            elif stripped.startswith("displayFolder:"):
                info["displayFolder"] = stripped.split(":", 1)[1].strip()
        meta[name] = info
    return meta


def theme() -> dict:
    path = (
        REPORT_DIR
        / "StaticResources"
        / "RegisteredResources"
        / "ZamalekPortfolio.json"
    )
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))
