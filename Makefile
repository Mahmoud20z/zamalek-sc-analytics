# Everything runs from the repository root.
PYTHON ?= python

.PHONY: help install pipeline analysis report test verify clean all

help:
	@echo "make install   install runtime dependencies"
	@echo "make pipeline  clean the raw data and build the star schema"
	@echo "make analysis  compute metrics and write reports/findings.md"
	@echo "make report    render the report pages to docs/images"
	@echo "make test      run the test suite (needs requirements-dev.txt)"
	@echo "make all       pipeline + analysis + report"
	@echo "make clean     remove generated output"

install:
	$(PYTHON) -m pip install -r requirements.txt

pipeline:
	$(PYTHON) -m pipeline

analysis:
	$(PYTHON) -m analysis

report:
	$(PYTHON) -m analysis.render_report --all

test:
	$(PYTHON) -m pytest -q

all: pipeline analysis report

clean:
	rm -rf data/processed reports .pytest_cache
	find . -name '__pycache__' -type d -prune -exec rm -rf {} +
