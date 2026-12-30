PYTHON := $(shell [ -x ./.venv/bin/python3 ] && echo ./.venv/bin/python3 || echo python3)

.PHONY: build test check-deps run web demo

build:
	go build -o router .

test:
	go test -race ./...
	$(PYTHON) -m unittest discover -v

check-deps:
	@command -v go >/dev/null || { echo "Falta Go"; exit 1; }
	@command -v $(PYTHON) >/dev/null || { echo "Falta python3"; exit 1; }
	@$(PYTHON) -c "import PIL" 2>/dev/null || { echo "Falta Pillow (pip install -r requirements.txt)"; exit 1; }
	@$(PYTHON) -c "import tkinter" 2>/dev/null || echo "Aviso: falta tkinter (necesario para panel.py)"
	@echo "Dependencias básicas OK ($(PYTHON))"

run: build
	$(PYTHON) -I panel.py

demo: build
	./router -config agentes.example.json -demo "tarea de ejemplo"

web: build
	./router -web
