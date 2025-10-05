# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

HA Virtual Devices is a comprehensive Python service for creating virtual IoT devices in Home Assistant via MQTT Discovery. The service provides realistic device simulation with a web-based management interface.

### Technology Stack
- **Backend**: FastAPI with Uvicorn
- **MQTT**: paho-mqtt for Home Assistant discovery and communication
- **Frontend**: Jinja2 templates with vanilla JavaScript
- **Configuration**: Pydantic models with YAML persistence
- **Simulation**: Multiple value generation strategies
- **Container**: Docker with optional compose setup

### Supported Device Types
- **Sensors**: Temperature, humidity, CO₂, PM2.5, VOC, power, and more with realistic simulation
- **Binary Sensors**: Motion, door/window contacts, occupancy, and other binary state devices
- **Lights**: Full-color RGB, color temperature, brightness, effects with command handling
- **Switches**: Simple on/off devices with state feedback
- **Covers**: Window coverings with position control and open/close/stop commands
- **Climate**: HVAC systems with mode, temperature, and fan control
- **Camera**: Real-time macOS desktop screenshots published via MQTT

## Development Commands

### Local Development
```bash
# Setup environment
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# Run in development mode (with reload)
make dev
# Or: uvicorn app.main:app --reload --host 0.0.0.0 --port 8000

# Run production mode
make run
# Or: python -m app.main
```

### Testing and Quality
```bash
make test       # Run pytest suite
make lint       # Run flake8 and mypy
make format     # Run black and isort
```

### Docker Development
```bash
make docker-build    # Build container image
make docker-run      # Start with docker-compose
make docker-logs     # View container logs
```

### Utilities
```bash
make check-mqtt           # Test MQTT connectivity
make check-permissions    # Test macOS screen recording
make check-macos         # Check macOS screenshot capabilities
make show-config         # Display current configuration
make generate-config     # Generate default configuration
make clean              # Clean temporary files
```

## Architecture

### Core Components

1. **Configuration System** (`app/models.py`)
   - Pydantic models for type-safe configuration
   - Environment variable override support
   - Persistent YAML storage in `~/.ha-virtual/config.yaml`
   - Auto-change configuration for dynamic device behavior
   - Home Assistant API integration settings

2. **MQTT Integration** (`app/mqtt.py`)
   - Home Assistant discovery protocol implementation
   - Async MQTT client with reconnection logic
   - Topic management for commands and state publishing
   - Discovery config generators for all supported device types
   - Proper color mode configuration for HA 2021.4+ compatibility

3. **Entity Registry** (`app/registry.py`)
   - Central entity lifecycle management
   - Hot-reload configuration changes
   - Async task scheduling for state updates

4. **Domain Handlers** (`app/domains/`)
   - Modular device type implementations (sensor, binary_sensor, light, switch, cover, climate, camera)
   - Command processing for interactive devices
   - State publishing with proper HA formatting
   - Auto-change functionality for actuator devices (lights, switches, covers, climate)
   - Realistic color mode support for lights (RGB, HSV, color temperature, effects)

5. **Value Simulators** (`app/simulators/`)
   - Strategy pattern for realistic data generation
   - Types: constant, random_walk, sine_wave, gaussian_noise
   - Configurable ranges, intervals, and parameters

6. **Camera System** (`app/camera/`)
   - macOS screen capture via `screencapture` command
   - Async image publishing to MQTT
   - Multi-display support

7. **Web Interface** (`app/web/`)
   - FastAPI REST API for entity management
   - Real-time status monitoring
   - Configuration management UI
   - Home Assistant API integration endpoints
   - Entity state synchronization with HA

### Key Design Patterns

- **Dependency Injection**: Global singletons with factory functions
- **Strategy Pattern**: Pluggable value simulators
- **Observer Pattern**: MQTT command subscriptions
- **Factory Pattern**: Domain-specific entity handlers

### Configuration Flow
1. Load from `~/.ha-virtual/config.yaml` (created if missing)
2. Override with environment variables
3. Validate with Pydantic models
4. Hot-reload via web interface API

### Entity Lifecycle
1. Create via web UI or API with configuration
2. Generate discovery config and publish to MQTT
3. Subscribe to command topics (if applicable)
4. Start async update task for state publishing
5. Start auto-change task for actuator devices (optional)
6. Remove via API, cleanup MQTT topics and tasks

## Testing Strategy

### Unit Tests (`tests/`)
- **Models**: Configuration validation and serialization
- **Simulators**: Value generation algorithms and bounds checking
- **Fixtures**: Mock MQTT clients and entity registries

### Integration Testing
- MQTT broker connectivity (requires external broker)
- Home Assistant discovery validation
- Web API endpoint testing

### Manual Testing
```bash
# Test MQTT connection
make check-mqtt

# Test camera permissions
make check-permissions

# Health check
curl http://localhost:8000/api/healthz
```

## External Dependencies

### Required Services
- **MQTT Broker**: External broker required (Mosquitto, HiveMQ, etc.)
- **Home Assistant**: With MQTT integration and discovery enabled

### Platform Requirements
- **macOS**: For camera functionality (screen recording permissions)
- **Python 3.11+**: Modern async/await and type hints
- **Docker**: Optional containerized deployment

## Critical Implementation Notes

### Entity ID Naming Convention
**IMPORTANT**: Entity IDs must use underscores (`_`) instead of hyphens (`-`) for Home Assistant MQTT Discovery to work properly.

- ✅ Correct: `light_test_001` → Creates `light.light_test_001` in HA
- ❌ Incorrect: `light-test-001` → Will NOT appear in HA

This is a limitation of Home Assistant's MQTT discovery implementation.

### Auto-Change Feature
Actuator devices (lights, switches, covers, climate) support automatic state changes:
```python
auto_change = {
    "enabled": True,
    "interval": 30,      # seconds between potential changes
    "probability": 20    # percentage chance of change per interval
}
```

### Home Assistant API Integration
Direct API access to Home Assistant for state verification:
```python
config.homeassistant = {
    "url": "http://localhost:8123",
    "token": "your_long_lived_access_token",
    "enabled": True
}
```

## Common Development Tasks

### Adding New Device Types
1. Create handler in `app/domains/new_domain.py`
2. Inherit from `DomainHandler` base class
3. Implement discovery config generation
4. Add command handling if interactive
5. Add discovery config generator in `mqtt.py`
6. Register in `EntityRegistry.domain_handlers`
7. Add auto-change support if applicable

### Adding New Simulators
1. Create in `app/simulators/new_simulator.py`
2. Inherit from `ValueSimulator` base class
3. Implement `next_value()` method
4. Add to imports in `app/simulators/__init__.py`

### Extending Configuration
1. Add fields to appropriate Pydantic models in `app/models.py`
2. Update environment variable parsing in `AppConfig.from_env()`
3. Add web form fields in templates
4. Update API endpoints in `app/main.py`

### Debugging MQTT Issues
1. Check connection: `make check-mqtt`
2. Monitor topics: Use MQTT client like `mosquitto_sub -h broker -t "#"`
3. Validate discovery: Check HA MQTT integration logs
4. Inspect messages: Enable DEBUG logging

## Security Considerations

- **MQTT Credentials**: Stored in config file, avoid committing
- **Web Authentication**: Optional Basic Auth for production
- **Screen Recording**: macOS permissions required for camera
- **Network Access**: Web interface binds to 0.0.0.0 by default

## Performance Notes

- **Async Design**: Non-blocking MQTT and web operations
- **Update Intervals**: Configurable per entity (default 30s)
- **Memory Usage**: Minimal state storage, entities cleaned up on removal
- **CPU Usage**: Simulation calculations are lightweight

## Deployment Patterns

### Development
- Local Python with external MQTT broker
- Configuration via environment variables
- Hot-reload enabled for rapid iteration

### Production
- Docker container with volume-mounted config
- Environment-based MQTT credentials
- Health check endpoints for monitoring
- Log aggregation at INFO level

### Home Lab
- Docker Compose with external broker reference
- Persistent configuration volume
- Integration with existing Home Assistant instance

# important-instruction-reminders
Do what has been asked; nothing more, nothing less.
NEVER create files unless they're absolutely necessary for achieving your goal.
ALWAYS prefer editing an existing file to creating a new one.
NEVER proactively create documentation files (*.md) or README files. Only create documentation files if explicitly requested by the User.


      IMPORTANT: this context may or may not be relevant to your tasks. You should not respond to this context unless it is highly relevant to your task.