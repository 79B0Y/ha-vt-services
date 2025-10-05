# HA Virtual Devices - Makefile

.PHONY: help install dev run build test lint format clean docker-build docker-run

# Default target
help:
	@echo "HA Virtual Devices - Available Commands:"
	@echo ""
	@echo "Development:"
	@echo "  install     Install dependencies"
	@echo "  dev         Run in development mode with reload"
	@echo "  run         Run the application"
	@echo ""
	@echo "Code Quality:"
	@echo "  test        Run unit tests"
	@echo "  lint        Run linting (flake8, mypy)"
	@echo "  format      Format code (black, isort)"
	@echo ""
	@echo "Docker:"
	@echo "  docker-build    Build Docker image"
	@echo "  docker-run      Run with Docker Compose"
	@echo ""
	@echo "Utilities:"
	@echo "  clean       Clean temporary files"

# Development setup
install:
	pip install -r requirements.txt

# Run in development mode
dev:
	@echo "Starting HA Virtual Devices in development mode..."
	@echo "Web interface will be available at http://localhost:8000"
	uvicorn app.main:app --reload --host 0.0.0.0 --port 8000

# Run the application
run:
	@echo "Starting HA Virtual Devices..."
	@echo "Web interface will be available at http://localhost:8000"
	python -m app.main

# Testing
test:
	pytest tests/ -v

# Code quality
lint:
	flake8 app/ tests/ --max-line-length=100 --ignore=E203,W503
	mypy app/ --ignore-missing-imports

format:
	black app/ tests/ --line-length=100
	isort app/ tests/ --profile black

# Docker
docker-build:
	docker build -t ha-virtual-devices .

docker-run:
	@echo "Starting HA Virtual Devices with Docker Compose..."
	@echo "Make sure to set MQTT_HOST and other environment variables"
	@echo "Web interface will be available at http://localhost:8000"
	docker-compose up -d

docker-stop:
	docker-compose down

docker-logs:
	docker-compose logs -f ha-virtual

# Cleanup
clean:
	find . -type f -name "*.pyc" -delete
	find . -type d -name "__pycache__" -delete
	find . -type d -name "*.egg-info" -exec rm -rf {} +
	find . -type f -name ".coverage" -delete
	find . -type d -name ".pytest_cache" -exec rm -rf {} +

# Development helpers
check-mqtt:
	@echo "Testing MQTT connection..."
	@python -c "from app.mqtt import get_mqtt_manager; import asyncio; asyncio.run(get_mqtt_manager().connect())"

generate-config:
	@echo "Generating default configuration..."
	@python -c "from app.models import get_config; config = get_config(); print('Config generated at:', config._config_path if hasattr(config, '_config_path') else '~/.ha-virtual/config.yaml')"

# Production deployment helpers
prod-install:
	pip install -r requirements.txt --no-dev

# System requirements check
check-macos:
	@echo "Checking macOS screenshot capabilities..."
	@screencapture -h > /dev/null 2>&1 && echo "✓ screencapture available" || echo "✗ screencapture not available"

check-permissions:
	@echo "Testing screen recording permissions..."
	@python -c "from app.camera.macos import MacOSScreenCapture; from app.models import CameraConfig; import asyncio; print('Permissions:', asyncio.run(MacOSScreenCapture(CameraConfig()).test_permissions()))"

# Show configuration
show-config:
	@python -c "from app.models import get_config; import yaml; print(yaml.dump(get_config().dict(), default_flow_style=False))"