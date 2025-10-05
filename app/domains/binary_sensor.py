"""Binary sensor domain handler."""

import logging
from typing import Dict, Any
import random

from .base import DomainHandler
from ..mqtt import DiscoveryConfigGenerator

logger = logging.getLogger(__name__)


class BinarySensorHandler(DomainHandler):
    """Handler for binary sensor entities."""

    def __init__(self, entity_config):
        super().__init__(entity_config)
        self.state = "OFF"  # Binary sensor states: ON or OFF

    async def publish_discovery(self) -> bool:
        """Publish binary sensor discovery configuration."""
        config = self.get_discovery_config()
        return await self.mqtt.publish_discovery("binary_sensor", self.config.id, config)

    def get_discovery_config(self) -> Dict[str, Any]:
        """Get discovery configuration for this binary sensor."""
        config = {
            "name": self.config.name,
            "object_id": self.config.id,
            "unique_id": self.config.id,
            "state_topic": f"virtual/binary_sensor/{self.config.id}/state",
            "json_attributes_topic": f"virtual/binary_sensor/{self.config.id}/attr",
        }

        # Add device class if specified
        if self.config.device_class:
            config["device_class"] = self.config.device_class

        # Add payload for on/off
        config["payload_on"] = "ON"
        config["payload_off"] = "OFF"

        return config

    async def publish_state(self) -> bool:
        """Publish binary sensor state."""
        # Update state if simulator is configured
        if self.simulator:
            # Get simulated value and convert to binary
            value = self.simulator.next_value()
            # Use threshold (50% of range) to determine ON/OFF
            threshold = (self.simulator.config.min_value + self.simulator.config.max_value) / 2
            self.state = "ON" if value > threshold else "OFF"
        else:
            # Random state if no simulator
            self.state = random.choice(["ON", "OFF"])

        # Publish state
        state_topic = f"virtual/binary_sensor/{self.config.id}/state"
        success = await self.mqtt.publish(state_topic, self.state)

        # Publish attributes
        if success:
            attr_topic = f"virtual/binary_sensor/{self.config.id}/attr"
            attributes = self.get_state_attributes()
            await self.mqtt.publish_json(attr_topic, attributes)
            logger.debug(f"Published binary sensor {self.config.id} state: {self.state}")

        return success

    async def handle_command(self, topic: str, payload: str):
        """Handle binary sensor command (typically read-only, but included for consistency)."""
        logger.debug(f"Binary sensor {self.config.id} received command (read-only): {payload}")

