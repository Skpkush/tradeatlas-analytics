.PHONY: install lint test feasibility dbt-build dbt-test clean

PYTHON := .venv/Scripts/python
DBT := .venv/Scripts/dbt

install:
	$(PYTHON) -m pip install --upgrade pip
	$(PYTHON) -m pip install -e ".[dev]"

lint:
	$(PYTHON) -m ruff check ingestion tests

test:
	$(PYTHON) -m pytest -v

feasibility:
	$(PYTHON) -m ingestion.orchestration.feasibility_check

dbt-build:
	$(DBT) build --project-dir dbt --profiles-dir dbt

dbt-test:
	$(DBT) test --project-dir dbt --profiles-dir dbt

clean:
	rm -rf dbt/target dbt/logs .pytest_cache .ruff_cache
