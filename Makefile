.PHONY: setup models seed run test eval audit-demo erasure-demo openapi clean

PYTHON ?= .venv/Scripts/python.exe
NPM ?= npm.cmd

setup:
	python -m venv .venv
	$(PYTHON) -m pip install -r backend/requirements.txt
	cd frontend && $(NPM) install

models:
	$(PYTHON) -m backend.app.scripts.download_models

seed:
	$(PYTHON) -m backend.app.scripts.seed_db

run:
	@echo "Start backend: $(PYTHON) -m uvicorn backend.app.main:app --reload --port 8000"
	@echo "Start frontend: cd frontend && $(NPM) run dev"

test:
	$(PYTHON) -m pytest backend/tests -v

eval:
	$(PYTHON) eval/scripts/run_eval.py

audit-demo:
	$(PYTHON) -m backend.app.scripts.demo_audit

erasure-demo:
	$(PYTHON) -m pytest backend/tests/security/test_erasure.py -v

openapi:
	$(PYTHON) -m backend.app.scripts.export_openapi

clean:
	rm -rf backend/storage *.db *.db-wal *.db-shm
