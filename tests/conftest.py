"""Pytest configuration and fixtures."""

import pytest
import asyncio
import tempfile
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

from app.models import AppConfig, EntityConfig, SimulatorConfig


@pytest.fixture
def event_loop():
    """Create an instance of the default event loop for the test session."""
    loop = asyncio.get_event_loop_policy().new_event_loop()
    yield loop
    loop.close()


@pytest.fixture
def temp_config_file():
    """Create a temporary config file."""
    with tempfile.NamedTemporaryFile(mode='w', suffix='.yaml', delete=False) as f:
        temp_path = Path(f.name)

    yield temp_path

    # Clean up
    if temp_path.exists():
        temp_path.unlink()


@pytest.fixture
def app_config():
    """Create a test app configuration."""
    return AppConfig(
        mqtt={
            "host": "test-broker",
            "port": 1883,
            "username": "test_user",
            "password": "test_pass"
        },
        camera={
            "enabled": True,
            "interval_seconds": 30
        },
        simulation_enabled=True
    )


@pytest.fixture
def sensor_entity_config():
    """Create a test sensor entity configuration."""
    return EntityConfig(
        id="test_temp_sensor",
        name="Test Temperature Sensor",
        domain="sensor",
        device_class="temperature",
        simulator=SimulatorConfig(
            type="gaussian",
            min_value=18.0,
            max_value=30.0,
            noise_std=1.0,
            update_interval=60
        )
    )


@pytest.fixture
def light_entity_config():
    """Create a test light entity configuration."""
    return EntityConfig(
        id="test_light",
        name="Test Light",
        domain="light",
        enabled=True
    )


@pytest.fixture
def mock_mqtt_client():
    """Create a mock MQTT client."""
    mock_client = MagicMock()
    mock_client.connect.return_value = 0  # MQTT_ERR_SUCCESS
    mock_client.publish.return_value.rc = 0
    mock_client.subscribe.return_value = (0, 1)
    mock_client.loop_start.return_value = None
    mock_client.loop_stop.return_value = None
    mock_client.disconnect.return_value = None
    return mock_client


@pytest.fixture
def mock_mqtt_manager(mock_mqtt_client):
    """Create a mock MQTT manager."""
    from app.mqtt import MQTTManager
    from app.models import MQTTConfig

    manager = MQTTManager(MQTTConfig())
    manager.client = mock_mqtt_client
    manager.connected = True

    # Mock async methods
    manager.connect = AsyncMock(return_value=True)
    manager.disconnect = AsyncMock()
    manager.publish = AsyncMock(return_value=True)
    manager.publish_json = AsyncMock(return_value=True)
    manager.publish_discovery = AsyncMock(return_value=True)
    manager.remove_discovery = AsyncMock(return_value=True)

    return manager


@pytest.fixture
def mock_camera_manager():
    """Create a mock camera manager."""
    from app.camera import CameraManager

    manager = CameraManager()
    manager.test_permissions = AsyncMock(return_value=True)
    manager.get_available_displays = MagicMock(return_value=[1, 2])
    manager.add_camera = MagicMock()
    manager.remove_camera = MagicMock()
    manager.shutdown = AsyncMock()

    return manager


@pytest.fixture
def mock_entity_registry():
    """Create a mock entity registry."""
    from app.registry import EntityRegistry

    registry = EntityRegistry()
    registry.entities = {}
    registry.simulation_enabled = True

    # Mock async methods
    registry.initialize = AsyncMock()
    registry.add_entity = AsyncMock(return_value=True)
    registry.remove_entity = AsyncMock(return_value=True)
    registry.update_entity = AsyncMock(return_value=True)
    registry.republish_all_discovery = AsyncMock(return_value=0)
    registry.set_simulation_enabled = AsyncMock()
    registry.publish_all_states = AsyncMock(return_value=0)
    registry.save_to_config = AsyncMock()
    registry.shutdown = AsyncMock()

    return registry


@pytest.fixture
def sample_entity_states():
    """Sample entity states for testing."""
    return {
        "test_temp_sensor": {
            "id": "test_temp_sensor",
            "name": "Test Temperature Sensor",
            "domain": "sensor",
            "device_class": "temperature",
            "enabled": True,
            "value": 23.5,
            "last_updated": "2023-12-01T12:00:00"
        },
        "test_light": {
            "id": "test_light",
            "name": "Test Light",
            "domain": "light",
            "device_class": None,
            "enabled": True,
            "state": "ON",
            "brightness": 255,
            "last_updated": "2023-12-01T12:00:00"
        }
    }