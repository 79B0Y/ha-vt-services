"""Tests for configuration models."""

import pytest
import tempfile
from pathlib import Path

from app.models import (
    MQTTConfig, CameraConfig, SimulatorConfig,
    EntityConfig, AppConfig
)


class TestMQTTConfig:
    """Test MQTT configuration."""

    def test_default_config(self):
        """Test default MQTT configuration."""
        config = MQTTConfig()
        assert config.host == "localhost"
        assert config.port == 1883
        assert config.username is None
        assert config.password is None
        assert config.tls_enabled is False
        assert config.discovery_prefix == "homeassistant"
        assert config.retain is True
        assert config.qos == 1

    def test_qos_validation(self):
        """Test QoS validation."""
        # Valid QoS values
        for qos in [0, 1, 2]:
            config = MQTTConfig(qos=qos)
            assert config.qos == qos

        # Invalid QoS value
        with pytest.raises(ValueError):
            MQTTConfig(qos=3)


class TestCameraConfig:
    """Test camera configuration."""

    def test_default_config(self):
        """Test default camera configuration."""
        config = CameraConfig()
        assert config.enabled is True
        assert config.interval_seconds == 30
        assert config.display_id == 1

    def test_interval_validation(self):
        """Test interval validation."""
        # Valid interval
        config = CameraConfig(interval_seconds=60)
        assert config.interval_seconds == 60

        # Invalid interval
        with pytest.raises(ValueError):
            CameraConfig(interval_seconds=0)


class TestSimulatorConfig:
    """Test simulator configuration."""

    def test_default_config(self):
        """Test default simulator configuration."""
        config = SimulatorConfig()
        assert config.type == "random_walk"
        assert config.min_value == 0.0
        assert config.max_value == 100.0
        assert config.step_size == 1.0
        assert config.frequency == 0.1
        assert config.noise_std == 1.0
        assert config.update_interval == 30

    def test_different_types(self):
        """Test different simulator types."""
        types = ["constant", "random_walk", "sine", "gaussian"]
        for sim_type in types:
            config = SimulatorConfig(type=sim_type)
            assert config.type == sim_type


class TestEntityConfig:
    """Test entity configuration."""

    def test_sensor_config(self):
        """Test sensor entity configuration."""
        config = EntityConfig(
            id="test_sensor",
            name="Test Sensor",
            domain="sensor",
            device_class="temperature"
        )
        assert config.id == "test_sensor"
        assert config.name == "Test Sensor"
        assert config.domain == "sensor"
        assert config.device_class == "temperature"
        assert config.enabled is True

    def test_light_config(self):
        """Test light entity configuration."""
        config = EntityConfig(
            id="test_light",
            name="Test Light",
            domain="light"
        )
        assert config.domain == "light"
        assert config.device_class is None


class TestAppConfig:
    """Test application configuration."""

    def test_default_config(self):
        """Test default app configuration."""
        config = AppConfig()
        assert isinstance(config.mqtt, MQTTConfig)
        assert isinstance(config.camera, CameraConfig)
        assert config.simulation_enabled is True
        assert config.log_level == "INFO"
        assert len(config.entities) == 0

    def test_config_file_operations(self):
        """Test saving and loading configuration files."""
        # Create temporary file
        with tempfile.NamedTemporaryFile(mode='w', suffix='.yaml', delete=False) as f:
            temp_path = Path(f.name)

        try:
            # Create and save config
            config = AppConfig()
            config.mqtt.host = "test-broker"
            config.mqtt.port = 1234
            config.save_to_file(temp_path)

            # Load config
            loaded_config = AppConfig.load_from_file(temp_path)
            assert loaded_config.mqtt.host == "test-broker"
            assert loaded_config.mqtt.port == 1234

        finally:
            # Clean up
            if temp_path.exists():
                temp_path.unlink()

    def test_from_env(self):
        """Test creating config from environment variables."""
        import os

        # Set environment variables
        env_vars = {
            'MQTT_HOST': 'env-broker',
            'MQTT_PORT': '9999',
            'WEB_HOST': '127.0.0.1',
            'LOG_LEVEL': 'DEBUG'
        }

        for key, value in env_vars.items():
            os.environ[key] = value

        try:
            config = AppConfig.from_env()
            assert config.mqtt.host == 'env-broker'
            assert config.mqtt.port == 9999
            assert config.web.host == '127.0.0.1'
            assert config.log_level == 'DEBUG'

        finally:
            # Clean up environment
            for key in env_vars:
                os.environ.pop(key, None)