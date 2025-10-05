"""Switch domain handler."""

import logging
import random
import asyncio
from typing import Dict, Any

from .base import DomainHandler
from ..mqtt import DiscoveryConfigGenerator

logger = logging.getLogger(__name__)


class SwitchHandler(DomainHandler):
    """Handler for switch entities."""

    def __init__(self, entity_config):
        super().__init__(entity_config)
        self.state = "OFF"
        self.command_topic = f"virtual/switch/{self.config.id}/set"
        
        # Auto change task
        self._auto_change_task = None

    async def publish_discovery(self) -> bool:
        """Publish switch discovery configuration."""
        config = self.get_discovery_config()
        return await self.mqtt.publish_discovery("switch", self.config.id, config)

    def get_discovery_config(self) -> Dict[str, Any]:
        """Get discovery configuration for this switch."""
        return DiscoveryConfigGenerator.switch(
            object_id=self.config.id,
            name=self.config.name
        )

    async def publish_state(self) -> bool:
        """Publish switch state."""
        state_topic = f"virtual/switch/{self.config.id}/state"
        success = await self.mqtt.publish(state_topic, self.state)

        if success:
            logger.debug(f"Published switch {self.config.id} state: {self.state}")

        return success

    async def handle_command(self, topic: str, payload: str):
        """Handle switch command."""
        try:
            command = payload.strip().upper()

            if command in ["ON", "OFF"]:
                self.state = command
                await self.publish_state()
                logger.info(f"Switch {self.config.id} turned {self.state}")
            else:
                logger.warning(f"Invalid switch command for {self.config.id}: {payload}")

        except Exception as e:
            logger.error(f"Error handling switch command for {self.config.id}: {e}")

    def subscribe_to_commands(self):
        """Subscribe to switch command topic."""
        self.mqtt.subscribe(self.command_topic, self.handle_command)

    def unsubscribe_from_commands(self):
        """Unsubscribe from switch command topic."""
        self.mqtt.unsubscribe(self.command_topic)
    
    async def _auto_change_loop(self):
        """Background task for automatic state changes."""
        if not self.config.auto_change or not self.config.auto_change.enabled:
            return
            
        interval = self.config.auto_change.interval
        probability = self.config.auto_change.probability
        
        logger.info(f"Auto change enabled for switch {self.config.id}: interval={interval}s, probability={probability}%")
        
        while self.config.enabled:
            try:
                await asyncio.sleep(interval)
                
                # Check if should change state based on probability
                if random.randint(0, 100) <= probability:
                    await self._random_state_change()
                    
            except asyncio.CancelledError:
                logger.info(f"Auto change stopped for switch {self.config.id}")
                break
            except Exception as e:
                logger.error(f"Error in auto change loop for switch {self.config.id}: {e}")
                await asyncio.sleep(interval)
    
    async def _random_state_change(self):
        """Randomly change switch state."""
        try:
            # Random state (ON/OFF)
            self.state = random.choice(["ON", "OFF"])
            
            # Publish the new state
            await self.publish_state()
            logger.info(f"Auto changed switch {self.config.id}: state={self.state}")
            
        except Exception as e:
            logger.error(f"Error in random state change for switch {self.config.id}: {e}")
    
    def start_auto_change(self):
        """Start the auto change background task."""
        if self.config.auto_change and self.config.auto_change.enabled:
            if self._auto_change_task is None or self._auto_change_task.done():
                self._auto_change_task = asyncio.create_task(self._auto_change_loop())
                logger.info(f"Started auto change task for switch {self.config.id}")
    
    def stop_auto_change(self):
        """Stop the auto change background task."""
        if self._auto_change_task and not self._auto_change_task.done():
            self._auto_change_task.cancel()
            logger.info(f"Stopped auto change task for switch {self.config.id}")