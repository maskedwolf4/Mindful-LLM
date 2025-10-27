# Load variables from .env, if present
ifneq (,$(wildcard .env))
	include .env
	export $(shell sed 's/=.*//' .env)
endif

# Basic variables
APP_PORT ?= 8000
DOCKER_IMAGE ?= ai-chat-app

# Dev: Run FastAPI locally
dev:
	uv run uvicorn main:app --host 127.0.0.1 --port $(APP_PORT) --reload

# Sync dependencies (install/update, using uv)
sync:
	uv sync

# Add a dependency  (example: make add PKG=supermemory)
add:
	uv add $(PKG)

# Remove a dependency (example: make rm PKG=supermemory)
rm:
	uv remove $(PKG)

# Build Docker image
docker-build:
	docker build -t $(DOCKER_IMAGE) .

# Run Docker container
docker-run:
	docker run --env-file .env -p $(APP_PORT):8000 --name $(DOCKER_IMAGE)-ct --rm $(DOCKER_IMAGE)

# Stop Docker container
docker-stop:
	docker stop $(DOCKER_IMAGE)-ct

# Clean Docker artifacts
docker-clean:
	docker rm -f $(DOCKER_IMAGE)-ct || true
	docker rmi -f $(DOCKER_IMAGE) || true

# Run tests (add test suite if present)
test:
	uv run pytest

# Format with Ruff (if present)
format:
	uv run ruff format .

# Lint with Ruff
lint:
	uv run ruff check .
