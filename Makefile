PY=python
PIP=pip

.PHONY: install lint test format

install:
	$(PIP) install -r requirements.txt
	$(PIP) install -e .

lint:
	ruff check .
	black --check .
	mypy bot

format:
	black .
	ruff check --fix .
	isort .

test:
	pytest -q


