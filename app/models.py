"""Configuration models for HA Virtual Devices."""

from typing import Dict, List, Optional, Any, Literal
from pydantic import BaseModel, Field, field_validator
from pathlib import Path
import yaml
import os


class MQTTConfig(BaseModel):
    """MQTT connection configuration."""
    host: str = Field(default="localhost", description="MQTT broker host")
    port: int = Field(default=1883, description="MQTT broker port")
    username: Optional[str] = Field(default=None, description="MQTT username")
    password: Optional[str] = Field(default=None, description="MQTT password")
    tls_enabled: bool = Field(default=False, description="Enable TLS/SSL")
    ca_file: Optional[str] = Field(default=None, description="CA certificate file path")
    discovery_prefix: str = Field(default="homeassistant", description="MQTT discovery prefix")
    retain: bool = Field(default=True, description="Retain messages")
    qos: int = Field(default=1, description="QoS level")

    @field_validator('qos')
    @classmethod
    def validate_qos(cls, v):
        if v not in [0, 1, 2]:
            raise ValueError('QoS must be 0, 1, or 2')
        return v


class CameraConfig(BaseModel):
    """Camera configuration."""
    enabled: bool = Field(default=True, description="Enable camera functionality")
    interval_seconds: int = Field(default=30, description="Screenshot interval in seconds")
    display_id: int = Field(default=1, description="macOS display ID (1 for main)")
    source_type: Literal["screenshot", "webcam"] = Field(default="screenshot", description="Camera source type")
    webcam_index: int = Field(default=0, description="Webcam device index (0 for default)")

    @field_validator('interval_seconds')
    @classmethod
    def validate_interval(cls, v):
        if v < 1:
            raise ValueError('Interval must be at least 1 second')
        return v


class WebConfig(BaseModel):
    """Web interface configuration."""
    host: str = Field(default="0.0.0.0", description="Web server host")
    port: int = Field(default=8000, description="Web server port")
    auth_enabled: bool = Field(default=False, description="Enable basic authentication")
    auth_username: Optional[str] = Field(default=None, description="Basic auth username")
    auth_password: Optional[str] = Field(default=None, description="Basic auth password")


class HomeAssistantConfig(BaseModel):
    """Home Assistant API configuration."""
    url: str = Field(default="http://localhost:8123", description="Home Assistant URL")
    token: Optional[str] = Field(default=None, description="Long-lived access token")
    enabled: bool = Field(default=False, description="Enable HA API integration")


class SimulatorConfig(BaseModel):
    """Value simulator configuration."""
    type: Literal["constant", "random_walk", "sine", "gaussian"] = Field(default="random_walk")
    min_value: float = Field(default=0.0, description="Minimum value")
    max_value: float = Field(default=100.0, description="Maximum value")
    step_size: float = Field(default=1.0, description="Step size for random walk")
    frequency: float = Field(default=0.1, description="Frequency for sine wave (Hz)")
    noise_std: float = Field(default=1.0, description="Standard deviation for gaussian noise")
    update_interval: int = Field(default=30, description="Update interval in seconds")


class AutoChangeConfig(BaseModel):
    """Auto state change configuration for actuator devices."""
    enabled: bool = Field(default=True, description="Enable auto state changes")
    interval: int = Field(default=60, description="Check interval in seconds")
    probability: int = Field(default=70, description="Probability of state change (0-100)")


class SensorDefaults(BaseModel):
    """Default settings for sensor entities."""
    temperature: SimulatorConfig = Field(default_factory=lambda: SimulatorConfig(
        type="gaussian", min_value=18.0, max_value=30.0, noise_std=0.5, update_interval=60
    ))
    humidity: SimulatorConfig = Field(default_factory=lambda: SimulatorConfig(
        type="gaussian", min_value=30.0, max_value=80.0, noise_std=2.0, update_interval=60
    ))
    co2: SimulatorConfig = Field(default_factory=lambda: SimulatorConfig(
        type="random_walk", min_value=400.0, max_value=1200.0, step_size=10.0, update_interval=120
    ))
    pm25: SimulatorConfig = Field(default_factory=lambda: SimulatorConfig(
        type="random_walk", min_value=0.0, max_value=50.0, step_size=2.0, update_interval=180
    ))
    voc: SimulatorConfig = Field(default_factory=lambda: SimulatorConfig(
        type="random_walk", min_value=0.0, max_value=500.0, step_size=5.0, update_interval=300
    ))
    power: SimulatorConfig = Field(default_factory=lambda: SimulatorConfig(
        type="sine", min_value=50.0, max_value=200.0, frequency=0.01, update_interval=30
    ))


class LightDefaults(BaseModel):
    """Default settings for light entities."""
    brightness_range: list[int] = Field(default=[1, 255], description="Brightness range")
    transition_time: int = Field(default=1, description="Transition time in seconds")


class CoverDefaults(BaseModel):
    """Default settings for cover entities."""
    position_step: int = Field(default=5, description="Position step size")
    transition_time: int = Field(default=10, description="Transition time in seconds")


class ClimateDefaults(BaseModel):
    """Default settings for climate entities."""
    min_temp: float = Field(default=16.0, description="Minimum temperature")
    max_temp: float = Field(default=30.0, description="Maximum temperature")
    temp_step: float = Field(default=0.5, description="Temperature step")
    current_temp: SimulatorConfig = Field(default_factory=lambda: SimulatorConfig(
        type="gaussian", min_value=18.0, max_value=26.0, noise_std=0.3, update_interval=60
    ))


class DefaultsConfig(BaseModel):
    """Default configuration for all entity types."""
    sensor: SensorDefaults = Field(default_factory=SensorDefaults)
    light: LightDefaults = Field(default_factory=LightDefaults)
    cover: CoverDefaults = Field(default_factory=CoverDefaults)
    climate: ClimateDefaults = Field(default_factory=ClimateDefaults)


class EntityConfig(BaseModel):
    """Individual entity configuration."""
    id: str = Field(description="Unique entity ID")
    name: str = Field(description="Human-readable name")
    domain: Literal["sensor", "binary_sensor", "light", "switch", "cover", "climate", "camera"] = Field(description="HA domain")
    camera_source: Optional[Literal["screenshot", "webcam"]] = Field(default=None, description="Camera source type")
    device_class: Optional[str] = Field(default=None, description="Device class")
    enabled: bool = Field(default=True, description="Entity enabled state")
    simulator: Optional[SimulatorConfig] = Field(default=None, description="Custom simulator config")
    auto_change: Optional[AutoChangeConfig] = Field(default=None, description="Auto state change config for actuators")
    attributes: Dict[str, Any] = Field(default_factory=dict, description="Additional attributes")


class AppConfig(BaseModel):
    """Main application configuration."""
    mqtt: MQTTConfig = Field(default_factory=MQTTConfig)
    camera: CameraConfig = Field(default_factory=CameraConfig)
    web: WebConfig = Field(default_factory=WebConfig)
    homeassistant: HomeAssistantConfig = Field(default_factory=HomeAssistantConfig)
    defaults: DefaultsConfig = Field(default_factory=DefaultsConfig)
    entities: List[EntityConfig] = Field(default_factory=list)
    simulation_enabled: bool = Field(default=True, description="Global simulation toggle")
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = Field(default="INFO")

    @classmethod
    def load_from_file(cls, config_path: Path) -> "AppConfig":
        """Load configuration from YAML file."""
        if not config_path.exists():
            # Create default config
            config = cls()
            config.save_to_file(config_path)
            return config

        with open(config_path, 'r') as f:
            data = yaml.safe_load(f)

        return cls(**data)

    def save_to_file(self, config_path: Path):
        """Save configuration to YAML file."""
        config_path.parent.mkdir(parents=True, exist_ok=True)
        with open(config_path, 'w') as f:
            # Use mode='python' and exclude_none=False to ensure all fields are saved
            yaml.dump(self.model_dump(mode='python', exclude_none=False), f, default_flow_style=False, indent=2)

    def get_config_path(self) -> Path:
        """Get the configuration file path."""
        return Path.home() / '.ha-virtual' / 'config.yaml'

    @classmethod
    def from_env(cls) -> "AppConfig":
        """Create configuration from environment variables."""
        config = cls()

        # MQTT settings from environment
        if os.getenv('MQTT_HOST'):
            config.mqtt.host = os.getenv('MQTT_HOST')
        if os.getenv('MQTT_PORT'):
            config.mqtt.port = int(os.getenv('MQTT_PORT'))
        if os.getenv('MQTT_USERNAME'):
            config.mqtt.username = os.getenv('MQTT_USERNAME')
        if os.getenv('MQTT_PASSWORD'):
            config.mqtt.password = os.getenv('MQTT_PASSWORD')
        if os.getenv('MQTT_TLS_ENABLED'):
            config.mqtt.tls_enabled = os.getenv('MQTT_TLS_ENABLED').lower() == 'true'
        if os.getenv('MQTT_DISCOVERY_PREFIX'):
            config.mqtt.discovery_prefix = os.getenv('MQTT_DISCOVERY_PREFIX')

        # Web settings from environment
        if os.getenv('WEB_HOST'):
            config.web.host = os.getenv('WEB_HOST')
        if os.getenv('WEB_PORT'):
            config.web.port = int(os.getenv('WEB_PORT'))
        if os.getenv('WEB_AUTH_USERNAME'):
            config.web.auth_enabled = True
            config.web.auth_username = os.getenv('WEB_AUTH_USERNAME')
        if os.getenv('WEB_AUTH_PASSWORD'):
            config.web.auth_password = os.getenv('WEB_AUTH_PASSWORD')

        # Other settings
        if os.getenv('LOG_LEVEL'):
            config.log_level = os.getenv('LOG_LEVEL').upper()

        return config


# Global configuration instance
config: Optional[AppConfig] = None

def get_config() -> AppConfig:
    """Get the global configuration instance."""
    global config
    if config is None:
        config_path = Path.home() / '.ha-virtual' / 'config.yaml'
        config = AppConfig.load_from_file(config_path)

        # Override with environment variables
        env_config = AppConfig.from_env()
        config.mqtt = env_config.mqtt
        config.web = env_config.web
        config.log_level = env_config.log_level

    return config

def reload_config():
    """Reload configuration from file."""
    global config
    config = None
    return get_config()