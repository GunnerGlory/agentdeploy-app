VENV := .agents-env
PY := $(VENV)/bin/python
PIP := $(VENV)/bin/pip

.PHONY: install run test demo docker-up docker-down k8s-apply k8s-delete clean env

install: ## Create the virtualenv and install dependencies
	python3 -m venv $(VENV)
	$(PIP) install -r requirements.txt pytest

run: ## Run the control plane locally (process runtime)
	AGENTDEPLOY_RUNTIME=process $(PY) -m agentdeploy

test: ## Run the test suite
	$(PY) -m pytest -q

demo: ## Register and deploy the example echo agent, then call it
	$(PY) scripts/demo.py

docker-up: ## Start everything with Docker Compose
	docker compose up --build -d

docker-down: ## Stop the Docker Compose stack
	docker compose down

k8s-apply: ## Apply the Kubernetes manifests
	kubectl apply -f k8s/

k8s-delete: ## Remove the Kubernetes resources
	kubectl delete -f k8s/

clean: ## Remove local state and caches
	rm -rf data .pytest_cache **/__pycache__
	
env: ## Create the virtual environment
	@if [ ! -d $(VENV) ]; then \
		python3 -m venv $(VENV); \
		echo "Created $(VENV)"; \
	else \
		echo "$(VENV) already exists"; \
	fi
	@echo "Activate it in your shell with: . $(VENV)/bin/activate"