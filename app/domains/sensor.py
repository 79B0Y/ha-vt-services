"""Sensor domain handler."""

from typing import Dict, Any
import logging

from .base import DomainHandler
from ..mqtt import DiscoveryConfigGenerator

logger = logging.getLogger(__name__)


class SensorHandler(DomainHandler):
    """Handler for sensor entities."""

    # Device class mappings to units and state classes
    DEVICE_CLASS_CONFIG = {
        "temperature": {"unit": "°C", "state_class": "measurement"},
        "humidity": {"unit": "%", "state_class": "measurement"},
        "pressure": {"unit": "hPa", "state_class": "measurement"},
        "co2": {"unit": "ppm", "state_class": "measurement"},
        "pm25": {"unit": "µg/m³", "state_class": "measurement"},
        "voc": {"unit": "ppb", "state_class": "measurement"},
        "power": {"unit": "W", "state_class": "measurement"},
        "energy": {"unit": "kWh", "state_class": "total_increasing"},
        "voltage": {"unit": "V", "state_class": "measurement"},
        "current": {"unit": "A", "state_class": "measurement"},
        "battery": {"unit": "%", "state_class": "measurement"},
        "illuminance": {"unit": "lx", "state_class": "measurement"},
        "distance": {"unit": "m", "state_class": "measurement"},
        "weight": {"unit": "kg", "state_class": "measurement"},
    }

    def __init__(self, entity_config):
        super().__init__(entity_config)
        self.device_class = entity_config.device_class or "temperature"
        self.unit = self.DEVICE_CLASS_CONFIG.get(self.device_class, {}).get("unit", "")
        self.state_class = self.DEVICE_CLASS_CONFIG.get(self.device_class, {}).get("state_class", "measurement")

        # Initialize current value
        if self.simulator:
            self.current_value = self.simulator.next_value()
        else:
            self.current_value = 20.0  # Default value

    async def publish_discovery(self) -> bool:
        """Publish sensor discovery configuration."""
        config = self.get_discovery_config()
        return await self.mqtt.publish_discovery("sensor", self.config.id, config)

    def get_discovery_config(self) -> Dict[str, Any]:
        """Get discovery configuration for this sensor."""
        return DiscoveryConfigGenerator.sensor(
            object_id=self.config.id,
            name=self.config.name,
            device_class=self.device_class,
            unit=self.unit,
            state_class=self.state_class
        )

    async def publish_state(self) -> bool:
        """Publish sensor state."""
        if self.simulator:
            self.current_value = self.simulator.next_value()

        # Publish state value
        state_topic = f"virtual/sensor/{self.config.id}/state"
        success = await self.mqtt.publish(state_topic, str(round(self.current_value, 2)))

        if success:
            # Publish attributes
            attrs = self.get_state_attributes()
            attrs.update({
                "value": self.current_value,
                "unit_of_measurement": self.unit,
                "device_class": self.device_class,
                "state_class": self.state_class,
            })

            attr_topic = f"virtual/sensor/{self.config.id}/attr"
            await self.mqtt.publish_json(attr_topic, attrs)

            logger.debug(f"Published sensor {self.config.id} state: {self.current_value}")

        return success

    async def handle_command(self, topic: str, payload: str):
        """Sensors don't handle commands."""
        pass

    def get_current_value(self) -> float:
        """Get the current sensor value."""
        return self.current_value