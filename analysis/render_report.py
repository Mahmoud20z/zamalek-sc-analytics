"""Draws the report pages from the PBIP definition and the pipeline tables.

Power BI Desktop cannot run headless, so the previews in ``docs/images`` are
drawn here instead: the geometry, the text, the measure each visual plots, the
sort order and the Top N filters all come from ``report/`` (see
:mod:`analysis.report_model`), and the numbers come from the same tables the
report imports. Visual types this renderer does not implement are drawn as a
labelled placeholder rather than faked.

    python -m analysis.render_report --page Overview
    python -m analysis.render_report --all
"""

from __future__ import annotations

import argparse
import textwrap
from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402
from matplotlib.patches import FancyBboxPatch, Wedge  # noqa: E402

import pipeline as pipeline_pkg  # noqa: E402
from pipeline import config  # noqa: E402

from . import measures, report_model  # noqa: E402
from .report_model import FieldRef, Page, Visual  # noqa: E402

DOCS_IMAGES = config.REPO_ROOT / "docs" / "images"
DPI = 100

FALLBACK_PALETTE = ["#B3242B", "#1F2937", "#C9A227", "#2F6F6B", "#8C8C8C", "#D98C8C", "#4B5563", "#A7BDBB"]
INK = "#1F2937"
MUTED = "#6B7280"
FAINT = "#9CA3AF"
CARD_BORDER = "#E4E4E1"
FONT = "DejaVu Sans"


# --------------------------------------------------------------------------- #
# Formatting
# --------------------------------------------------------------------------- #


def format_value(value, format_string: str = "") -> str:
    if value is None:
        return "-"
    if isinstance(value, str):
        return value
    fmt = format_string or ""
    if fmt in {"0.0%", "0%", "#,##0.0%"}:
        return f"{value * 100:.1f}%"
    if fmt == "0.00%":
        return f"{value * 100:.2f}%"
    if fmt in {"+0.0%;-0.0%;0.0%"}:
        return f"{value * 100:+.1f}%"
    if fmt in {"+0;-0;0", "#,##0"}:
        return f"{value:,.0f}" if fmt == "#,##0" else f"{value:+.0f}"
    if fmt == "0.00":
        return f"{value:.2f}"
    if fmt in {"+0.00;-0.00;0.00"}:
        return f"{value:+.2f}"
    if fmt in {"0", "0.0"}:
        return f"{value:.1f}" if fmt == "0.0" else f"{value:.0f}"
    # No format string: integers stay integers, everything else gets two decimals.
    if float(value).is_integer():
        return f"{value:,.0f}"
    return f"{value:.2f}"


# --------------------------------------------------------------------------- #
# Drawing helpers
# --------------------------------------------------------------------------- #


def _card(ax, visual: Visual) -> None:
    patch = FancyBboxPatch(
        (visual.x, visual.y),
        visual.width,
        visual.height,
        boxstyle="round,pad=0,rounding_size=6",
        linewidth=1,
        edgecolor=CARD_BORDER,
        facecolor="#FFFFFF",
        zorder=visual.z,
        mutation_aspect=1,
    )
    ax.add_patch(patch)


def _sub_axes(fig, page: Page, visual: Visual, pad=(10, 26, 10, 10)):
    """Axes for a visual's plot area, inset from its card (left, top, right, bottom)."""
    left_pad, top_pad, right_pad, bottom_pad = pad
    x = visual.x + left_pad
    y = visual.y + top_pad
    width = max(visual.width - left_pad - right_pad, 10)
    height = max(visual.height - top_pad - bottom_pad, 10)
    rect = [
        x / page.width,
        1 - (y + height) / page.height,
        width / page.width,
        height / page.height,
    ]
    axes = fig.add_axes(rect, zorder=visual.z + 100)
    axes.set_facecolor("none")
    for spine in axes.spines.values():
        spine.set_visible(False)
    return axes


def _visual_title(ax, visual: Visual, ctx, palette) -> None:
    title = visual.title
    if not title:
        measure = next((ref for ref in visual.role("Data", "Y") if ref.kind == "measure"), None)
        title = measure.prop if measure else ""
    if not title:
        return
    ax.text(
        visual.x + 10,
        visual.y + 15,
        title,
        fontsize=8.5,
        fontweight="bold",
        color=INK,
        family=FONT,
        va="center",
        zorder=visual.z + 200,
    )


# --------------------------------------------------------------------------- #
# Visual renderers
# --------------------------------------------------------------------------- #


def draw_textbox(ax, fig, page: Page, visual: Visual, ctx, palette, measure_meta) -> None:
    style = visual.text_style()
    size_pt = float(str(style.get("fontSize", "10pt")).replace("pt", "") or 10)
    weight = "bold" if str(style.get("fontWeight", "normal")) in {"600", "700", "bold"} else "normal"
    colour = style.get("color", INK)
    fontsize = size_pt * 0.95
    # Power BI wraps a text box at its own width; approximate the same break points.
    chars_per_line = max(int(visual.width / (fontsize * 1.38 * 0.52)), 20)
    wrapped = textwrap.fill(visual.text, width=chars_per_line)
    ax.text(
        visual.x,
        visual.y + visual.height / 2,
        wrapped,
        fontsize=fontsize,
        fontweight=weight,
        color=colour,
        family=FONT,
        va="center",
        ha="left",
        linespacing=1.25,
        zorder=visual.z + 200,
    )


def draw_slicer(ax, fig, page: Page, visual: Visual, ctx, palette, measure_meta) -> None:
    _card(ax, visual)
    ref = visual.role("Values")[0]
    label = visual.title or ref.prop.replace("_", " ").title()
    ax.add_patch(
        FancyBboxPatch(
            (visual.x, visual.y),
            visual.width,
            visual.height,
            boxstyle="round,pad=0,rounding_size=6",
            linewidth=1,
            edgecolor=CARD_BORDER,
            facecolor="#FFFFFF",
            zorder=visual.z,
        )
    )
    ax.text(
        visual.x + 12,
        visual.y + 18,
        label,
        fontsize=8.5,
        fontweight="bold",
        color=INK,
        family=FONT,
        va="center",
        zorder=visual.z + 200,
    )
    ax.add_patch(
        FancyBboxPatch(
            (visual.x + 12, visual.y + 32),
            visual.width - 24,
            28,
            boxstyle="round,pad=0,rounding_size=4",
            linewidth=1,
            edgecolor="#D1D5DB",
            facecolor="#FFFFFF",
            zorder=visual.z + 200,
        )
    )
    ax.text(
        visual.x + 22,
        visual.y + 46,
        "All",
        fontsize=9,
        color=MUTED,
        family=FONT,
        va="center",
        zorder=visual.z + 210,
    )
    ax.text(
        visual.x + visual.width - 22,
        visual.y + 46,
        "v",
        fontsize=7,
        color=MUTED,
        family=FONT,
        va="center",
        ha="right",
        zorder=visual.z + 210,
    )


def draw_card(ax, fig, page: Page, visual: Visual, ctx, palette, measure_meta) -> None:
    _card(ax, visual)
    _visual_title(ax, visual, ctx, palette)

    measure = visual.role("Data", "Values")[0]
    value = measures.evaluate(measure.prop, ctx)
    fmt = measure_meta.get(measure.prop, {}).get("formatString", "")
    text = format_value(value, fmt)

    ax.text(
        visual.x + 10,
        visual.y + visual.height * 0.52,
        text,
        fontsize=17,
        fontweight="bold",
        color=INK,
        family=FONT,
        va="center",
        zorder=visual.z + 200,
    )

    trend = visual.role("TrendVisualCategory")
    if trend:
        ref = trend[0]
        series = []
        for member in measures.category_values(ctx, ref):
            try:
                series.append(measures.evaluate(measure.prop, measures.filter_by(ctx, ref, member)))
            except (KeyError, IndexError):
                series.append(None)
        points = [float(v) for v in series if isinstance(v, (int, float)) and v is not None]
        if len(points) >= 2:
            spark = _sub_axes(fig, page, visual, pad=(14, visual.height - 24, 14, 10))
            spark.plot(range(len(points)), points, color=palette[0], linewidth=1.4)
            spark.fill_between(range(len(points)), points, min(points), color=palette[0], alpha=0.10)
            spark.set_xticks([])
            spark.set_yticks([])
            for spine in spark.spines.values():
                spine.set_visible(False)
            spark.margins(x=0.02, y=0.25)


def _categorical(visual: Visual, ctx, measure_meta) -> tuple[list[str], list[float]]:
    category = visual.role("Category", "Rows")[0]
    measure = visual.role("Y", "Values")[0]
    labels, values = [], []
    for member in measures.category_values(ctx, category):
        try:
            result = measures.evaluate(measure.prop, measures.filter_by(ctx, category, member))
        except (KeyError, IndexError):
            continue
        if result is None:
            continue
        labels.append(measures.member_label(ctx, category, member))
        values.append(float(result))

    if visual.sort_by is not None and visual.sort_by.prop == measure.prop:
        order = sorted(range(len(values)), key=lambda i: values[i], reverse=visual.sort_descending)
        labels = [labels[i] for i in order]
        values = [values[i] for i in order]
    if visual.top_n is not None:
        labels, values = labels[: visual.top_n], values[: visual.top_n]
    return labels, values


def draw_bar(ax, fig, page: Page, visual: Visual, ctx, palette, measure_meta) -> None:
    _card(ax, visual)
    _visual_title(ax, visual, ctx, palette)
    labels, values = _categorical(visual, ctx, measure_meta)
    if not labels:
        return
    measure = visual.role("Y", "Values")[0]
    fmt = measure_meta.get(measure.prop, {}).get("formatString", "")

    plot = _sub_axes(fig, page, visual, pad=(122, 28, 40, 10))
    positions = range(len(labels))
    plot.barh(list(positions), values, color=palette[0], height=0.62, zorder=3)
    plot.set_yticks(list(positions))
    plot.set_yticklabels(labels, fontsize=6.1, color=MUTED, family=FONT)
    for label in plot.get_yticklabels():
        label.set_horizontalalignment("right")
    plot.invert_yaxis()
    plot.set_xticks([])
    plot.tick_params(axis="y", length=0)
    for spine in plot.spines.values():
        spine.set_visible(False)
    plot.set_xlim(0, max(values) * 1.18 if max(values) else 1)
    for position, value in zip(positions, values):
        plot.text(
            value + max(values) * 0.02,
            position,
            format_value(value, fmt),
            fontsize=6.2,
            color=INK,
            va="center",
            family=FONT,
        )


def draw_column(ax, fig, page: Page, visual: Visual, ctx, palette, measure_meta) -> None:
    _card(ax, visual)
    _visual_title(ax, visual, ctx, palette)
    category = visual.role("Category")[0]
    measure = visual.role("Y", "Values")[0]
    fmt = measure_meta.get(measure.prop, {}).get("formatString", "")
    members = measures.category_values(ctx, category)
    labels = [measures.member_label(ctx, category, m) for m in members]
    if not labels:
        return

    series = visual.role("Series")
    plot = _sub_axes(fig, page, visual, pad=(34, 28, 10, 30))
    positions = list(range(len(members)))
    drawn: list[float] = []

    if series:
        series_ref = series[0]
        series_members = measures.category_values(ctx, series_ref)
        bottoms = [0.0] * len(members)
        for index, series_member in enumerate(series_members):
            values = []
            for member in members:
                scoped = measures.filter_by(ctx, category, member)
                scoped = measures.filter_by(scoped, series_ref, series_member)
                result = measures.evaluate(measure.prop, scoped)
                values.append(float(result) if result is not None else 0.0)
            plot.bar(
                positions,
                values,
                bottom=bottoms,
                color=palette[index % len(palette)],
                width=0.62,
                label=str(series_member),
                zorder=3,
            )
            bottoms = [b + v for b, v in zip(bottoms, values)]
            drawn.extend(bottoms)
        plot.legend(
            fontsize=6.0,
            frameon=False,
            loc="upper right",
            ncol=max(len(series_members), 1),
            handlelength=0.8,
            borderpad=0.1,
        )
    else:
        values = []
        for member in members:
            result = measures.evaluate(measure.prop, measures.filter_by(ctx, category, member))
            values.append(float(result) if result is not None else float("nan"))
        plot.bar(positions, values, color=palette[0], width=0.62, zorder=3)
        drawn.extend([v for v in values if v == v])
        for position, value in zip(positions, values):
            if value != value:
                continue
            plot.text(
                position,
                value,
                format_value(value, fmt),
                fontsize=6.0,
                color=INK,
                ha="center",
                va="bottom" if value >= 0 else "top",
                family=FONT,
            )

    plot.set_xticks(positions)
    plot.set_xticklabels(labels, fontsize=6.0, color=MUTED, family=FONT)
    plot.set_yticks([])
    plot.tick_params(axis="x", length=0)
    for spine in plot.spines.values():
        spine.set_visible(False)

    high = max([0.0] + drawn)
    low = min([0.0] + drawn)
    span = max(high - low, 0.1)
    plot.set_ylim(low - span * 0.12, high + span * 0.18)
    plot.axhline(0, color="#D1D5DB", linewidth=0.6, zorder=1)


def draw_donut(ax, fig, page: Page, visual: Visual, ctx, palette, measure_meta) -> None:
    _card(ax, visual)
    _visual_title(ax, visual, ctx, palette)
    labels, values = _categorical(visual, ctx, measure_meta)
    if not values or sum(values) == 0:
        return

    plot = _sub_axes(fig, page, visual, pad=(6, 24, visual.width * 0.45, 10))
    plot.set_aspect("equal")
    plot.axis("off")
    plot.set_xlim(-1.05, 1.05)
    plot.set_ylim(-1.05, 1.05)
    plot.set_autoscale_on(False)
    total = sum(values)
    start = 90.0
    for index, value in enumerate(values):
        angle = 360.0 * value / total
        plot.add_patch(
            Wedge(
                (0, 0),
                1.0,
                start - angle,
                start,
                width=0.42,
                facecolor=palette[index % len(palette)],
                edgecolor="#FFFFFF",
                linewidth=1.2,
            )
        )
        start -= angle

    legend_ax = fig.add_axes(
        [
            (visual.x + visual.width * 0.52) / page.width,
            1 - (visual.y + visual.height * 0.85) / page.height,
            (visual.width * 0.44) / page.width,
            (visual.height * 0.65) / page.height,
        ],
        zorder=visual.z + 120,
    )
    legend_ax.axis("off")
    for index, (label, value) in enumerate(zip(labels, values)):
        y = 0.92 - index * 0.24
        legend_ax.add_patch(
            plt.Rectangle((0.0, y), 0.05, 0.10, color=palette[index % len(palette)], transform=legend_ax.transAxes)
        )
        legend_ax.text(
            0.09,
            y + 0.05,
            f"{label}  {int(value)}",
            fontsize=6.8,
            color=MUTED,
            va="center",
            family=FONT,
            transform=legend_ax.transAxes,
        )


def draw_matrix(ax, fig, page: Page, visual: Visual, ctx, palette, measure_meta) -> None:
    """A pivot table: one row per Rows member, one column per Columns member."""
    _card(ax, visual)
    row_ref = visual.role("Rows")
    column_ref = visual.role("Columns")
    value_refs = visual.role("Values")
    if not row_ref or not column_ref or not value_refs:
        draw_placeholder(ax, fig, page, visual, ctx, palette, measure_meta)
        return
    row_ref, column_ref = row_ref[0], column_ref[0]
    measure = value_refs[0]

    row_members = measures.category_values(ctx, row_ref)
    column_members = measures.category_values(ctx, column_ref)
    fmt = measure_meta.get(measure.prop, {}).get("formatString", "")

    plot = _sub_axes(fig, page, visual, pad=(4, 22, 4, 6))
    plot.axis("off")
    plot.set_xlim(0, 1)
    plot.set_ylim(0, 1)

    label_width = 0.30
    width = (1.0 - label_width) / (len(column_members) + 1)
    plot.add_patch(plt.Rectangle((0, 0.90), 1, 0.10, facecolor="#F2F1EE", edgecolor="none", zorder=1))
    plot.text(0.005, 0.95, row_ref.prop, fontsize=5.8, fontweight="bold", color=INK, family=FONT, va="center")
    for index, member in enumerate(column_members):
        plot.text(
            label_width + (index + 1) * width - 0.004,
            0.95,
            str(member),
            fontsize=5.8,
            fontweight="bold",
            color=INK,
            family=FONT,
            va="center",
            ha="right",
        )
    plot.text(1.0, 0.95, "Total", fontsize=5.8, fontweight="bold", color=INK, family=FONT, va="center", ha="right")

    rows = min(len(row_members), max(int((visual.height - 30) // 15), 1))
    row_height = 0.88 / rows
    for row_index, member in enumerate(row_members[:rows]):
        y = 0.86 - row_index * row_height
        plot.plot([0, 1], [y - row_height * 0.5, y - row_height * 0.5], color="#EDEDEA", linewidth=0.6)
        plot.text(
            0.005,
            y,
            measures.member_label(ctx, row_ref, member),
            fontsize=5.8,
            color=MUTED,
            family=FONT,
            va="top",
        )
        row_total = 0.0
        for index, column_member in enumerate(column_members):
            scoped = measures.filter_by(ctx, row_ref, member)
            scoped = measures.filter_by(scoped, column_ref, column_member)
            result = measures.evaluate(measure.prop, scoped)
            value = float(result) if result is not None else 0.0
            row_total += value
            plot.text(
                label_width + (index + 1) * width - 0.004,
                y,
                format_value(value, fmt),
                fontsize=5.8,
                color=MUTED,
                family=FONT,
                va="top",
                ha="right",
            )
        plot.text(1.0, y, format_value(row_total, fmt), fontsize=5.8, color=INK, fontweight="bold", family=FONT, va="top", ha="right")


def draw_line(ax, fig, page: Page, visual: Visual, ctx, palette, measure_meta) -> None:
    _card(ax, visual)
    _visual_title(ax, visual, ctx, palette)
    category = visual.role("Category")[0]
    series = [ref for ref in visual.role("Y") if ref.kind == "measure"]
    if not series:
        return
    labels = [str(m) for m in measures.category_values(ctx, category)]
    plot = _sub_axes(fig, page, visual, pad=(30, 28, 10, 26))
    for index, ref in enumerate(series):
        values = []
        for member in measures.category_values(ctx, category):
            result = measures.evaluate(ref.prop, measures.filter_by(ctx, category, member))
            values.append(float(result) if result is not None else float("nan"))
        plot.plot(
            labels,
            values,
            color=palette[index % len(palette)],
            linewidth=1.6,
            marker="o",
            markersize=2.5,
            label=ref.prop,
        )
    if len(series) > 1:
        plot.legend(fontsize=6.0, frameon=False, loc="upper right", handlelength=1.4, borderpad=0.1)
    plot.set_xticks(range(len(labels)))
    plot.set_xticklabels(labels, fontsize=6.0, color=MUTED, family=FONT)
    plot.set_yticks([])
    plot.tick_params(length=0)
    for spine in plot.spines.values():
        spine.set_visible(False)


def _table_rows(visual: Visual, ctx, measure_meta):
    """Build the rows a table visual shows, honouring its grain, sort and Top N."""
    fields = visual.role("Values", "Rows")
    if not fields:
        return [], []

    grain = "season_competition"
    if any(ref.entity == "dim_player" for ref in fields):
        grain = "player"
    elif all(ref.entity != "dim_competition" for ref in fields):
        grain = "season"

    if grain == "player":
        members = list(ctx.dim_player.sort_values("player_name")["player_id"].unique())
        slices = [
            measures.filter_by(ctx, FieldRef("dim_player", "player_id", "column"), m) for m in members
        ]
    elif grain == "season":
        seasons = list(ctx.dim_season.sort_values("start_date")["season_id"].unique())
        members = seasons
        slices = [
            measures.filter_by(ctx, FieldRef("dim_season", "season_id", "column"), m) for m in seasons
        ]
    else:
        pairs = list(
            ctx.team_season.sort_values(["season_id", "competition_id"])[
                ["season_id", "competition_id"]
            ].itertuples(index=False, name=None)
        )
        members = pairs
        slices = []
        for season, competition_id in pairs:
            season_ctx = measures.filter_by(
                ctx, FieldRef("dim_season", "season_id", "column"), season
            )
            name = ctx.dim_competition.loc[
                ctx.dim_competition["competition_id"] == competition_id, "competition_name"
            ].iloc[0]
            slices.append(
                measures.filter_by(
                    season_ctx, FieldRef("dim_competition", "competition_name", "column"), name
                )
            )

    headers = [ref.prop for ref in fields]
    rows = []
    for member, member_ctx in zip(members, slices):
        row: dict = {}
        if grain == "season_competition":
            season, competition_id = member
            row["season_id"] = season
            row["competition_name"] = ctx.dim_competition.loc[
                ctx.dim_competition["competition_id"] == competition_id, "competition_name"
            ].iloc[0]
            record = ctx.team_season[
                (ctx.team_season["season_id"] == season)
                & (ctx.team_season["competition_id"] == competition_id)
            ].iloc[0]
            for column in ctx.team_season.columns:
                row[column] = record[column]
        elif grain == "player":
            player = ctx.dim_player[ctx.dim_player["player_id"] == member].iloc[0]
            row["player_name"] = player["player_name"]
            row["position"] = player["position"]
            row["nationality"] = player["nationality"]
        else:
            row["season_id"] = member

        for ref in fields:
            if ref.kind == "measure":
                row[ref.prop] = measures.evaluate(ref.prop, member_ctx)
            elif ref.prop not in row:
                row[ref.prop] = ""
        rows.append(row)

    if visual.sort_by is not None and visual.sort_by.kind == "measure":
        rows.sort(
            key=lambda r: (r.get(visual.sort_by.prop) is None, r.get(visual.sort_by.prop) or 0),
            reverse=visual.sort_descending,
        )
    if visual.top_n is not None:
        rows = rows[: visual.top_n]
    return headers, rows


def draw_table(ax, fig, page: Page, visual: Visual, ctx, palette, measure_meta) -> None:
    _card(ax, visual)
    headers, rows = _table_rows(visual, ctx, measure_meta)
    if not headers:
        return

    max_rows = max(int((visual.height - 34) // 17), 1)
    shown = rows[:max_rows]

    plot = _sub_axes(fig, page, visual, pad=(4, 22, 4, 12))
    plot.axis("off")
    plot.set_xlim(0, 1)
    plot.set_ylim(0, 1)
    column_width = 1.0 / len(headers)

    numeric = set()
    for header in headers:
        if any(isinstance(row.get(header), (int, float)) for row in shown):
            numeric.add(header)

    plot.add_patch(plt.Rectangle((0, 0.94), 1, 0.06, facecolor="#F2F1EE", edgecolor="none", zorder=1))
    for index, header in enumerate(headers):
        right = header in numeric
        plot.text(
            index * column_width + (column_width - 0.005 if right else 0.005),
            0.965,
            header,
            fontsize=6.4,
            fontweight="bold",
            color=INK,
            family=FONT,
            va="center",
            ha="right" if right else "left",
            zorder=2,
        )

    row_height = 0.92 / max(len(shown), 1)
    for row_index, row in enumerate(shown):
        y = 0.90 - row_index * row_height
        plot.plot([0, 1], [y - row_height * 0.5, y - row_height * 0.5], color="#EDEDEA", linewidth=0.6)
        for index, header in enumerate(headers):
            value = row.get(header, "")
            if value is None:
                text = ""
            elif isinstance(value, float):
                text = format_value(value, measure_meta.get(header, {}).get("formatString", ""))
            elif isinstance(value, int):
                text = f"{value:,}"
            else:
                text = str(value)
            right = header in numeric
            plot.text(
                index * column_width + (column_width - 0.005 if right else 0.005),
                y,
                text,
                fontsize=6.2,
                color=MUTED,
                family=FONT,
                va="top",
                ha="right" if right else "left",
            )
    if len(rows) > len(shown):
        ax.text(
            visual.x + visual.width - 8,
            visual.y + visual.height - 7,
            f"{len(shown)} of {len(rows)} rows shown",
            fontsize=5.6,
            color=FAINT,
            family=FONT,
            ha="right",
            va="center",
            zorder=visual.z + 300,
        )


def draw_scatter(ax, fig, page: Page, visual: Visual, ctx, palette, measure_meta) -> None:
    _card(ax, visual)
    _visual_title(ax, visual, ctx, palette)
    category = visual.role("Category")[0]
    x_ref = visual.role("X")
    y_ref = visual.role("Y")
    if not x_ref or not y_ref:
        draw_placeholder(ax, fig, page, visual, ctx, palette, measure_meta)
        return
    x_ref, y_ref = x_ref[0], y_ref[0]

    xs, ys = [], []
    for member in measures.category_values(ctx, category):
        scoped = measures.filter_by(ctx, category, member)
        x_value = measures.evaluate(x_ref.prop, scoped)
        y_value = measures.evaluate(y_ref.prop, scoped)
        if x_value is None or y_value is None:
            continue
        xs.append(float(x_value))
        ys.append(float(y_value))
    if not xs:
        return

    plot = _sub_axes(fig, page, visual, pad=(44, 30, 14, 34))
    plot.scatter(xs, ys, s=10, color=palette[0], alpha=0.65, edgecolors="none", zorder=3)
    plot.set_xlabel(x_ref.prop, fontsize=6.0, color=MUTED, family=FONT, labelpad=2)
    plot.set_ylabel(y_ref.prop, fontsize=6.0, color=MUTED, family=FONT, labelpad=2)
    plot.tick_params(labelsize=5.6, colors=MUTED, length=2)
    for spine in plot.spines.values():
        spine.set_color("#E4E4E1")
    plot.grid(color="#EDEDEA", linewidth=0.5, zorder=1)


def draw_placeholder(ax, fig, page: Page, visual: Visual, ctx, palette, measure_meta) -> None:
    ax.add_patch(
        FancyBboxPatch(
            (visual.x, visual.y),
            visual.width,
            visual.height,
            boxstyle="round,pad=0,rounding_size=6",
            linewidth=1,
            edgecolor=CARD_BORDER,
            facecolor="#F3F4F6",
            zorder=visual.z,
        )
    )
    ax.text(
        visual.x + visual.width / 2,
        visual.y + visual.height / 2,
        f"{visual.visual_type}\n(not rendered)",
        fontsize=7,
        color=FAINT,
        family=FONT,
        ha="center",
        va="center",
        zorder=visual.z + 200,
    )


RENDERERS = {
    "textbox": draw_textbox,
    "slicer": draw_slicer,
    "cardVisual": draw_card,
    "barChart": draw_bar,
    "clusteredBarChart": draw_bar,
    "columnChart": draw_column,
    "clusteredColumnChart": draw_column,
    "donutChart": draw_donut,
    "lineChart": draw_line,
    "tableEx": draw_table,
    "pivotTable": draw_matrix,
    "scatterChart": draw_scatter,
}


# --------------------------------------------------------------------------- #
# Page rendering
# --------------------------------------------------------------------------- #


def render_page(page: Page, ctx: measures.Slice, out_path: Path, measure_meta: dict) -> Path:
    palette = report_model.theme().get("dataColors", FALLBACK_PALETTE)
    figure = plt.figure(figsize=(page.width / DPI, page.height / DPI), dpi=DPI)
    figure.patch.set_facecolor(page.background)
    ax = figure.add_axes([0, 0, 1, 1])
    ax.set_xlim(0, page.width)
    ax.set_ylim(page.height, 0)
    ax.axis("off")

    unsupported = []
    for visual in page.sorted_visuals():
        renderer = RENDERERS.get(visual.visual_type)
        if renderer is None:
            unsupported.append(visual.visual_type)
            draw_placeholder(ax, figure, page, visual, ctx, palette, measure_meta)
            continue
        renderer(ax, figure, page, visual, ctx, palette, measure_meta)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    figure.savefig(out_path, dpi=DPI, facecolor=page.background)
    plt.close(figure)
    if unsupported:
        print(f"  note: {len(unsupported)} visual(s) not rendered: {sorted(set(unsupported))}")
    return out_path


def build_slice(tables: dict[str, pd.DataFrame]) -> measures.Slice:
    matches = tables["fact_matches"]
    players = tables["fact_player_season"]
    team_season = tables["fact_team_season"]
    return measures.Slice(
        matches=matches,
        players=players,
        team_season=team_season,
        full_matches=matches,
        full_players=players,
        dim_season=tables["dim_season"],
        dim_competition=tables["dim_competition"],
        dim_player=tables["dim_player"],
    )


SUPPORTED_PAGES = ["Overview", "SeasonTrend", "PlayerPerformance", "AdvancedStats", "Defence", "Attack"]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m analysis.render_report",
        description="Render report pages to PNG from the PBIP definition and the pipeline tables.",
    )
    parser.add_argument("--page", action="append", help="page to render (repeatable)")
    parser.add_argument("--all", action="store_true", help="render every supported page")
    parser.add_argument("--out-dir", type=Path, default=DOCS_IMAGES)
    args = parser.parse_args(argv)

    pages = SUPPORTED_PAGES if args.all else (args.page or ["Overview"])
    result = pipeline_pkg.run(write=False)
    ctx = build_slice(result.tables)
    measure_meta = report_model.load_measure_meta()

    for page_name in pages:
        page = report_model.load_page(page_name)
        out_path = args.out_dir / f"dashboard_{page_name.lower()}.png"
        print(f"rendering {page.display_name} -> {out_path}")
        render_page(page, ctx, out_path, measure_meta)
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
