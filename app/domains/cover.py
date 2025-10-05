"""Cover domain handler."""

import logging
import random
import asyncio
from typing import Dict, Any

from .base import DomainHandler
from ..mqtt import DiscoveryConfigGenerator

logger = logging.getLogger(__name__)


class CoverHandler(DomainHandler):
    """Handler for cover entities."""

    def __init__(self, entity_config):
        super().__init__(entity_config)
        self.state = "closed"  # open, closed, opening, closing
        self.position = 0  # 0-100
        self.command_topic = f"virtual/cover/{self.config.id}/set"
        self.position_command_topic = f"virtual/cover/{self.config.id}/pos_set"
        
        # Auto change task
        self._auto_change_task = None

    async def publish_discovery(self) -> bool:
        """Publish cover discovery configuration."""
        config = self.get_discovery_config()
        return await self.mqtt.publish_discovery("cover", self.config.id, config)

    def get_discovery_config(self) -> Dict[str, Any]:
        """Get discovery configuration for this cover."""
        return DiscoveryConfigGenerator.cover(
            object_id=self.config.id,
            name=self.config.name
        )

    async def publish_state(self) -> bool:
        """Publish cover state."""
        # Publish main state
        state_topic = f"virtual/cover/{self.config.id}/state"
        success = await self.mqtt.publish(state_topic, self.state)

        if success:
            # Publish position
            position_topic = f"virtual/cover/{self.config.id}/pos"
            await self.mqtt.publish(position_topic, str(self.position))
            logger.debug(f"Published cover {self.config.id} state: {self.state}, position: {self.position}")

        return success

    async def handle_command(self, topic: str, payload: str):
        """Handle cover command."""
        try:
            command = payload.strip().upper()

            if topic == self.command_topic:
                if command == "OPEN":
                    self.state = "opening"
                    self.position = 100
                    self.state = "open"
                elif command == "CLOSE":
                    self.state = "closing"
                    self.position = 0
                    self.state = "closed"
                elif command == "STOP":
                    # Stop at current position
                    if self.state in ["opening", "closing"]:
                        self.state = "open" if self.position > 50 else "closed"
                else:
                    logger.warning(f"Invalid cover command for {self.config.id}: {payload}")
                    return

            elif topic == self.position_command_topic:
                try:
                    new_position = int(payload)
                    if 0 <= new_position <= 100:
                        self.position = new_position
                        self.state = "open" if new_position > 0 else "closed"
                    else:
                        logger.warning(f"Invalid position for cover {self.config.id}: {payload}")
                        return
                except ValueError:
                    logger.warning(f"Invalid position value for cover {self.config.id}: {payload}")
                    return

            await self.publish_state()
            logger.info(f"Cover {self.config.id} command: {command}")

        except Exception as e:
            logger.error(f"Error handling cover command for {self.config.id}: {e}")

    def subscribe_to_commands(self):
        """Subscribe to cover command topics."""
        self.mqtt.subscribe(self.command_topic, self.handle_command)
        self.mqtt.subscribe(self.position_command_topic, self.handle_command)

    def unsubscribe_from_commands(self):
        """Unsubscribe from cover command topics."""
        self.mqtt.unsubscribe(self.command_topic)
        self.mqtt.unsubscribe(self.position_command_topic)
    
    async def _auto_change_loop(self):
        """Background task for automatic state changes."""
        if not self.config.auto_change or not self.config.auto_change.enabled:
            return
            
        interval = self.config.auto_change.interval
        probability = self.config.auto_change.probability
        
        logger.info(f"Auto change enabled for cover {self.config.id}: interval={interval}s, probability={probability}%")
        
        while self.config.enabled:
            try:
                await asyncio.sleep(interval)
                
                # Check if should change state based on probability
                if random.randint(0, 100) <= probability:
                    await self._random_state_change()
                    
            except asyncio.CancelledError:
                logger.info(f"Auto change stopped for cover {self.config.id}")
                break
            except Exception as e:
                logger.error(f"Error in auto change loop for cover {self.config.id}: {e}")
                await asyncio.sleep(interval)
    
    async def _random_state_change(self):
        """Randomly change cover position and state."""
        try:
            # Random position (0-100)
            self.position = random.randint(0, 100)
            
            # Set state based on position
            if self.position == 0:
                self.state = "closed"
            elif self.position == 100:
                self.state = "open"
            else:
                self.state = random.choice(["open", "closed"])
            
            # Publish the new state
            await self.publish_state()
            logger.info(f"Auto changed cover {self.config.id}: state={self.state}, position={self.position}")
            
        except Exception as e:
            logger.error(f"Error in random state change for cover {self.config.id}: {e}")
    
    def start_auto_change(self):
        """Start the auto change background task."""
        if self.config.auto_change and self.config.auto_change.enabled:
            if self._auto_change_task is None or self._auto_change_task.done():
                self._auto_change_task = asyncio.create_task(self._auto_change_loop())
                logger.info(f"Started auto change task for cover {self.config.id}")
    
    def stop_auto_change(self):
        """Stop the auto change background task."""
        if self._auto_change_task and not self._auto_change_task.done():
            self._auto_change_task.cancel()
            logger.info(f"Stopped auto change task for cover {self.config.id}")