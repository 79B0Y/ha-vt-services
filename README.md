# HA Virtual Devices

A comprehensive Python service for creating virtual devices in Home Assistant via MQTT Discovery. This service simulates realistic IoT devices with dynamic value generation and includes a web-based management interface.

## Features

### Supported Device Types
- **Sensors**: Temperature, humidity, CO₂, PM2.5, VOC, power, and more with realistic simulation
- **Lights**: On/Off, brightness control with command handling
- **Switches**: Simple on/off devices with state feedback
- **Covers**: Window coverings with position control and open/close/stop commands
- **Climate**: HVAC systems with mode, temperature, and fan control
- **Camera**: Real-time macOS desktop screenshots published via MQTT

### Value Simulation
- **Random Walk**: Gradual changes within bounds
- **Sine Wave**: Periodic oscillations with configurable frequency
- **Gaussian Noise**: Random variations around a center point
- **Constant**: Fixed values for testing

### Web Management Interface
- Real-time entity overview and status monitoring
- Dynamic entity creation and removal
- Configuration management with live updates
- Simulation control (start/stop)
- System health monitoring

### Technical Features
- **MQTT Discovery**: Automatic device discovery in Home Assistant
- **Hot Configuration**: Changes take effect without restart
- **Persistent Config**: Settings saved to `~/.ha-virtual/config.yaml`
- **Docker Support**: Containerized deployment option
- **macOS Screenshots**: Automated desktop capture for camera entities

## Prerequisites

- **Python 3.11+**
- **MQTT Broker**: You must have access to an existing MQTT broker (e.g., Mosquitto, HiveMQ, AWS IoT Core)
- **Home Assistant**: With MQTT integration enabled and discovery configured
- **macOS** (for camera functionality): Screen recording permissions required

> **Note**: This service does not include or install an MQTT broker. You must provide connection details to an existing broker.

## Installation & Usage

### Option 1: Local Development

1. **Clone and setup**:
   ```bash
   git clone <repository-url>
   cd ha-vt-services
   python -m venv .venv
   source .venv/bin/activate  # On Windows: .venv\\Scripts\\activate
   pip install -r requirements.txt
   ```

2. **Configure MQTT connection**:
   ```bash
   # Set environment variables
   export MQTT_HOST="your-mqtt-broker.local"
   export MQTT_PORT="1883"
   export MQTT_USERNAME="your-username"
   export MQTT_PASSWORD="your-password"

   # Or edit ~/.ha-virtual/config.yaml after first run
   ```

3. **Run the service**:
   ```bash
   make run
   # Or: python -m app.main
   ```

4. **Access web interface**: Open http://localhost:8000

### Option 2: Docker

1. **Build the image**:
   ```bash
   docker build -t ha-virtual-devices .
   ```

2. **Run with environment variables**:
   ```bash
   docker run -d \
     --name ha-virtual \
     -p 8000:8000 \
     -e MQTT_HOST=your-mqtt-broker.local \
     -e MQTT_PORT=1883 \
     -e MQTT_USERNAME=your-username \
     -e MQTT_PASSWORD=your-password \
     ha-virtual-devices
   ```

3. **Or use Docker Compose**:
   ```bash
   # Edit docker-compose.yml environment variables
   docker-compose up -d
   ```

### Option 3: Docker Compose (Recommended)

1. **Configure environment**:
   ```bash
   # Create .env file
   cat > .env << EOF
   MQTT_HOST=your-mqtt-broker.local
   MQTT_PORT=1883
   MQTT_USERNAME=your-username
   MQTT_PASSWORD=your-password
   WEB_PORT=8000
   LOG_LEVEL=INFO
   EOF
   ```

2. **Start the service**:
   ```bash
   make docker-run
   # Or: docker-compose up -d
   ```

## Configuration

### Environment Variables

| Variable | Default | Description |
|----------|---------|-------------|
| `MQTT_HOST` | localhost | MQTT broker hostname |
| `MQTT_PORT` | 1883 | MQTT broker port |
| `MQTT_USERNAME` | - | MQTT username (optional) |
| `MQTT_PASSWORD` | - | MQTT password (optional) |
| `MQTT_TLS_ENABLED` | false | Enable TLS/SSL |
| `MQTT_DISCOVERY_PREFIX` | homeassistant | HA discovery prefix |
| `WEB_HOST` | 0.0.0.0 | Web interface host |
| `WEB_PORT` | 8000 | Web interface port |
| `LOG_LEVEL` | INFO | Logging level |

### Configuration File

Configuration is automatically saved to `~/.ha-virtual/config.yaml`:

```yaml
mqtt:
  host: "localhost"
  port: 1883
  username: null
  password: null
  tls_enabled: false
  discovery_prefix: "homeassistant"
  retain: true
  qos: 1

camera:
  enabled: true
  interval_seconds: 30
  display_id: 1

web:
  host: "0.0.0.0"
  port: 8000
  auth_enabled: false

simulation_enabled: true
log_level: "INFO"

entities: []  # Populated via web interface
```

## macOS Screenshot Setup

For camera functionality on macOS:

1. **Grant screen recording permissions**:
   - System Preferences → Security & Privacy → Privacy → Screen Recording
   - Add Terminal (if running locally) or Docker (if using containers)

2. **Test permissions**:
   ```bash
   screencapture -x /tmp/test.jpg && echo "✓ Permissions OK" || echo "✗ Permissions needed"
   ```

3. **Multiple displays**: Use `display_id` in camera configuration to select specific monitors

## Usage Examples

### Creating Entities via Web Interface

1. Open http://localhost:8000
2. Navigate to "Entities" tab
3. Click "Add Entity"
4. Configure:
   - **Type**: sensor, light, switch, cover, climate, camera
   - **Device Class**: For sensors (temperature, humidity, etc.)
   - **Simulation**: Value generation pattern
   - **Range**: Min/max values and update frequency

### Creating Entities via API

```bash
# Add a temperature sensor
curl -X POST http://localhost:8000/api/entities \
  -H "Content-Type: application/json" \
  -d '{
    "id": "living_room_temp",
    "name": "Living Room Temperature",
    "domain": "sensor",
    "device_class": "temperature",
    "simulator": {
      "type": "gaussian",
      "min_value": 18.0,
      "max_value": 26.0,
      "noise_std": 0.5,
      "update_interval": 60
    }
  }'

# Add a smart light
curl -X POST http://localhost:8000/api/entities \
  -H "Content-Type: application/json" \
  -d '{
    "id": "bedroom_light",
    "name": "Bedroom Light",
    "domain": "light",
    "enabled": true
  }'
```

### Home Assistant Integration

Once entities are created, they automatically appear in Home Assistant:

1. **Check MQTT Integration**: Configuration → Integrations → MQTT
2. **Verify Discovery**: The entities should appear in "Devices & Services"
3. **Entity Names**: Follow the pattern `[domain].[entity_id]` (e.g., `sensor.living_room_temp`)

## API Reference

### Entity Management
- `GET /api/entities` - List all entities
- `POST /api/entities` - Create new entity
- `DELETE /api/entities/{id}` - Remove entity
- `POST /api/entities/{id}/refresh` - Manually update entity state

### Configuration
- `GET /api/config` - Get current configuration
- `POST /api/config` - Update configuration

### System Actions
- `POST /api/actions/toggle-simulation` - Start/stop simulation
- `POST /api/actions/republish-discovery` - Republish all discovery configs
- `POST /api/actions/publish-states` - Publish all current states

### Health & Status
- `GET /api/healthz` - Health check
- `GET /api/status` - System status
- `GET /api/camera/test-permissions` - Test macOS permissions

## Development

### Available Commands

```bash
make help              # Show all commands
make install           # Install dependencies
make dev               # Run with auto-reload
make test              # Run unit tests
make lint              # Check code quality
make format            # Format code
make docker-build      # Build Docker image
```

### Project Structure

```
ha-vt-services/
├── app/
│   ├── domains/           # Device type handlers
│   ├── simulators/        # Value generation strategies
│   ├── camera/           # macOS screenshot functionality
│   ├── web/              # FastAPI routes and templates
│   ├── models.py         # Pydantic configuration models
│   ├── mqtt.py           # MQTT client and discovery
│   ├── registry.py       # Entity management
│   └── main.py           # FastAPI application
├── tests/                # Unit tests
├── requirements.txt      # Python dependencies
├── Dockerfile           # Container definition
├── docker-compose.yml   # Service orchestration
└── Makefile            # Development commands
```

## Troubleshooting

### Common Issues

**MQTT Connection Failed**
- Verify broker hostname and port
- Check username/password if authentication is required
- Ensure firewall allows MQTT traffic (port 1883/8883)

**Entities Not Appearing in HA**
- Check HA MQTT integration is enabled
- Verify `discovery_prefix` matches HA configuration (default: `homeassistant`)
- Look for discovery messages in MQTT broker logs

**Camera Not Working**
- Grant screen recording permissions (macOS System Preferences)
- Test with: `screencapture -x /tmp/test.jpg`
- Check display_id if using multiple monitors

**Web Interface Issues**
- Ensure port 8000 is not in use by another service
- Check firewall settings for web access
- Review logs: `docker-compose logs ha-virtual`

### Log Analysis

```bash
# Local logs
python -m app.main --log-level DEBUG

# Docker logs
docker-compose logs -f ha-virtual

# Filter for specific component
docker-compose logs ha-virtual | grep "MQTT"
```

### Configuration Reset

```bash
# Remove configuration file
rm ~/.ha-virtual/config.yaml

# Restart service to regenerate defaults
make run
```

## MQTT Topic Structure

The service uses the following MQTT topic patterns:

### Discovery Topics
- `homeassistant/{domain}/{object_id}/config` - Discovery configuration

### State Topics
- `virtual/sensor/{id}/state` - Sensor values
- `virtual/sensor/{id}/attr` - Sensor attributes
- `virtual/light/{id}/state` - Light state
- `virtual/switch/{id}/state` - Switch state
- `virtual/cover/{id}/state` - Cover state
- `virtual/cover/{id}/pos` - Cover position
- `virtual/climate/{id}/mode_state` - Climate mode
- `virtual/climate/{id}/target_temp` - Target temperature
- `virtual/climate/{id}/current_temp` - Current temperature
- `virtual/camera/{id}/image` - Camera image data

### Command Topics
- `virtual/light/{id}/set` - Light commands
- `virtual/switch/{id}/set` - Switch commands
- `virtual/cover/{id}/set` - Cover commands
- `virtual/cover/{id}/pos_set` - Cover position commands
- `virtual/climate/{id}/mode_set` - Climate mode commands
- `virtual/climate/{id}/target_temp_set` - Temperature commands

### System Topics
- `virtual/availability` - Service availability (online/offline)

## License

MIT License - see LICENSE file for details.

## Contributing

1. Fork the repository
2. Create a feature branch
3. Make changes with tests
4. Run `make lint` and `make test`
5. Submit a pull request

---

**Note**: This service is designed for testing and development purposes. For production Home Assistant deployments, consider using real IoT devices or official integrations.