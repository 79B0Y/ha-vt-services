"""Camera domain handler."""

import logging
from typing import Dict, Any

from .base import DomainHandler
from ..mqtt import DiscoveryConfigGenerator

logger = logging.getLogger(__name__)


class CameraHandler(DomainHandler):
    """Handler for camera entities."""

    def __init__(self, entity_config):
        super().__init__(entity_config)
        self.image_topic = f"virtual/camera/{self.config.id}/image"

    async def publish_discovery(self) -> bool:
        """Publish camera discovery configuration."""
        config = self.get_discovery_config()
        return await self.mqtt.publish_discovery("camera", self.config.id, config)

    def get_discovery_config(self) -> Dict[str, Any]:
        """Get discovery configuration for this camera."""
        return DiscoveryConfigGenerator.camera(
            object_id=self.config.id,
            name=self.config.name
        )

    async def publish_state(self) -> bool:
        """Cameras don't publish traditional state."""
        return True

    async def publish_image(self, image_data: bytes) -> bool:
        """Publish camera image data."""
        if not self.mqtt.connected:
            logger.warning(f"Cannot publish image for camera {self.config.id}: MQTT not connected")
            return False

        try:
            # Publish binary image data
            info = self.mqtt.client.publish(self.image_topic, image_data, qos=self.mqtt.config.qos, retain=False)
            if info.rc != 0:
                logger.error(f"Failed to publish image for camera {self.config.id}: {info.rc}")
                return False

            logger.debug(f"Published image for camera {self.config.id} ({len(image_data)} bytes)")
            return True

        except Exception as e:
            logger.error(f"Error publishing image for camera {self.config.id}: {e}")
            return False

    async def handle_command(self, topic: str, payload: str):
        """Cameras don't handle commands."""
        pass