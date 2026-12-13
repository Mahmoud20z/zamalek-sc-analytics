"""The Zamalek SC analytics pipeline.

Reads the archived source extracts in ``data/raw`` and writes the star schema in
``data/processed`` that the Power BI report imports.

    python -m pipeline
"""

from .pipeline import PipelineResult, run, write_tables

__all__ = ["PipelineResult", "run", "write_tables"]
