.PHONY: instalar correr probar revisar fijar

PYTHON ?= python3.12
PY := .venv/bin/python

instalar:  ## Crea .venv con las versiones fijas
	@test -d .venv || (command -v uv >/dev/null && uv venv -q --seed --python 3.12 .venv) || $(PYTHON) -m venv .venv
	$(PY) -m pip install -q -r requirements.lock -r requirements-dev.txt

correr:  ## Abre la app (modo demo si no hay secrets.toml)
	SAIMEC_DEMO=1 $(PY) -m streamlit run app.py

probar:  ## Corre las pruebas con cobertura
	$(PY) -m pytest tests -q --cov --cov-report=term --cov-fail-under=70

revisar:  ## Busca errores de código y dependencias con fallos conocidos
	$(PY) -m ruff check --select E4,E7,E9,F --ignore E741 .
	$(PY) -m pip_audit -r requirements.lock --no-deps --disable-pip --ignore-vuln CVE-2026-137940

fijar:  ## Actualiza requirements.lock a partir de requirements.txt (necesita uv)
	uv pip compile -q --upgrade requirements.txt --python-version 3.12 --no-header -o requirements.lock
