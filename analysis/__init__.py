"""Analysis: headline metrics and findings built from the pipeline tables."""

from .metrics import Summary, build_findings, compute_summary, format_summary

__all__ = ["Summary", "build_findings", "compute_summary", "format_summary"]
