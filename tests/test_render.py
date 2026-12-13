"""Smoke test for the page renderer: it must draw the Overview page headless."""

from __future__ import annotations

import matplotlib

matplotlib.use("Agg")

import pytest

import pipeline as pipeline_pkg
from analysis import report_model
from analysis.render_report import build_slice, render_page


def test_overview_page_renders(tmp_path):
    result = pipeline_pkg.run(write=False)
    page = report_model.load_page("Overview")
    out = render_page(page, build_slice(result.tables), tmp_path / "overview.png", report_model.load_measure_meta())

    assert out.exists()
    assert out.stat().st_size > 20_000  # a blank canvas would be far smaller
    with open(out, "rb") as handle:
        assert handle.read(8) == b"\x89PNG\r\n\x1a\n"


def test_page_definition_is_readable():
    page = report_model.load_page("Overview")
    assert page.width == 1280 and page.height == 720
    types = {visual.visual_type for visual in page.visuals}
    assert {"cardVisual", "barChart", "donutChart", "tableEx", "slicer", "textbox"} <= types


def test_measure_formats_are_loaded():
    meta = report_model.load_measure_meta()
    assert meta["Win %"]["formatString"] == "0.0%"
    assert meta["Matches"]["formatString"] == "#,##0"


@pytest.mark.parametrize("page_name", ["Overview", "PlayerPerformance", "Defence", "Attack"])
def test_supported_pages_have_no_unsupported_visuals(page_name):
    from analysis.render_report import RENDERERS

    page = report_model.load_page(page_name)
    unsupported = {visual.visual_type for visual in page.visuals} - set(RENDERERS)
    assert unsupported == set()
