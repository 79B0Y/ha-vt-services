"""Climate domain handler."""

import logging
import random
import asyncio
from typing import Dict, Any

from .base import DomainHandler
from ..mqtt import DiscoveryConfigGenerator
from ..models import get_config

logger = logging.getLogger(__name__)


class ClimateHandler(DomainHandler):
    """Handler for climate entities."""

    def __init__(self, entity_config):
        super().__init__(entity_config)

        # Get climate defaults from config
        climate_defaults = get_config().defaults.climate

        self.hvac_mode = "off"  # off, cool, heat, auto, dry, fan_only
        self.target_temperature = 22.0
        self.current_temperature = 21.0
        self.fan_mode = "auto"  # low, medium, high, auto
        self.min_temp = climate_defaults.min_temp
        self.max_temp = climate_defaults.max_temp

        # Command topics
        self.mode_command_topic = f"virtual/climate/{self.config.id}/mode_set"
        self.temp_command_topic = f"virtual/climate/{self.config.id}/target_temp_set"
        self.fan_command_topic = f"virtual/climate/{self.config.id}/fan_set"

        # Create simulator for current temperature if none provided
        if not self.simulator:
            sim_config = climate_defaults.current_temp
            self.simulator = self._create_simulator(sim_config)
        
        # Auto change task
        self._auto_change_task = None

    async def publish_discovery(self) -> bool:
        """Publish climate discovery configuration."""
        config = self.get_discovery_config()
        return await self.mqtt.publish_discovery("climate", self.config.id, config)

    def get_discovery_config(self) -> Dict[str, Any]:
        """Get discovery configuration for this climate entity."""
        return DiscoveryConfigGenerator.climate(
            object_id=self.config.id,
            name=self.config.name,
            min_temp=self.min_temp,
            max_temp=self.max_temp
        )

    async def publish_state(self) -> bool:
        """Publish climate state."""
        try:
            # Update current temperature using simulator
            if self.simulator:
                self.current_temperature = self.simulator.next_value()

            # Publish mode state
            mode_topic = f"virtual/climate/{self.config.id}/mode_state"
            await self.mqtt.publish(mode_topic, self.hvac_mode)

            # Publish target temperature
            target_temp_topic = f"virtual/climate/{self.config.id}/target_temp"
            await self.mqtt.publish(target_temp_topic, str(self.target_temperature))

            # Publish current temperature
            current_temp_topic = f"virtual/climate/{self.config.id}/current_temp"
            await self.mqtt.publish(current_temp_topic, str(round(self.current_temperature, 1)))

            # Publish fan mode
            fan_topic = f"virtual/climate/{self.config.id}/fan_state"
            await self.mqtt.publish(fan_topic, self.fan_mode)

            logger.debug(f"Published climate {self.config.id} state: mode={self.hvac_mode}, "
                        f"target={self.target_temperature}, current={self.current_temperature}")

            return True

        except Exception as e:
            logger.error(f"Error publishing climate state for {self.config.id}: {e}")
            return False

    async def handle_command(self, topic: str, payload: str):
        """Handle climate command."""
        try:
            command = payload.strip()

            if topic == self.mode_command_topic:
                valid_modes = ["off", "cool", "heat", "auto", "dry", "fan_only"]
                if command in valid_modes:
                    self.hvac_mode = command
                    logger.info(f"Climate {self.config.id} mode set to: {self.hvac_mode}")
                else:
                    logger.warning(f"Invalid HVAC mode for {self.config.id}: {command}")
                    return

            elif topic == self.temp_command_topic:
                try:
                    temp = float(command)
                    if self.min_temp <= temp <= self.max_temp:
                        self.target_temperature = temp
                        logger.info(f"Climate {self.config.id} target temperature set to: {temp}")
                    else:
                        logger.warning(f"Temperature out of range for {self.config.id}: {temp}")
                        return
                except ValueError:
                    logger.warning(f"Invalid temperature value for {self.config.id}: {command}")
                    return

            elif topic == self.fan_command_topic:
                valid_fan_modes = ["low", "medium", "high", "auto"]
                if command in valid_fan_modes:
                    self.fan_mode = command
                    logger.info(f"Climate {self.config.id} fan mode set to: {self.fan_mode}")
                else:
                    logger.warning(f"Invalid fan mode for {self.config.id}: {command}")
                    return

            # Publish updated state
            await self.publish_state()

        except Exception as e:
            logger.error(f"Error handling climate command for {self.config.id}: {e}")

    def subscribe_to_commands(self):
        """Subscribe to climate command topics."""
        self.mqtt.subscribe(self.mode_command_topic, self.handle_command)
        self.mqtt.subscribe(self.temp_command_topic, self.handle_command)
        self.mqtt.subscribe(self.fan_command_topic, self.handle_command)

    def unsubscribe_from_commands(self):
        """Unsubscribe from climate command topics."""
        self.mqtt.unsubscribe(self.mode_command_topic)
        self.mqtt.unsubscribe(self.temp_command_topic)
        self.mqtt.unsubscribe(self.fan_command_topic)
    
    async def _auto_change_loop(self):
        """Background task for automatic state changes."""
        if not self.config.auto_change or not self.config.auto_change.enabled:
            return
            
        interval = self.config.auto_change.interval
        probability = self.config.auto_change.probability
        
        logger.info(f"Auto change enabled for climate {self.config.id}: interval={interval}s, probability={probability}%")
        
        while self.config.enabled:
            try:
                await asyncio.sleep(interval)
                
                # Check if should change state based on probability
                if random.randint(0, 100) <= probability:
                    await self._random_state_change()
                    
            except asyncio.CancelledError:
                logger.info(f"Auto change stopped for climate {self.config.id}")
                break
            except Exception as e:
                logger.error(f"Error in auto change loop for climate {self.config.id}: {e}")
                await asyncio.sleep(interval)
    
    async def _random_state_change(self):
        """Randomly change climate settings."""
        try:
            # Random HVAC mode
            valid_modes = ["off", "cool", "heat", "auto", "dry", "fan_only"]
            self.hvac_mode = random.choice(valid_modes)
            
            # Random target temperature (within range)
            if self.hvac_mode != "off":
                self.target_temperature = round(random.uniform(self.min_temp, self.max_temp), 1)
            
            # Random fan mode
            valid_fan_modes = ["low", "medium", "high", "auto"]
            self.fan_mode = random.choice(valid_fan_modes)
            
            # Publish the new state
            await self.publish_state()
            logger.info(f"Auto changed climate {self.config.id}: mode={self.hvac_mode}, "
                       f"target_temp={self.target_temperature}, fan={self.fan_mode}")
            
        except Exception as e:
            logger.error(f"Error in random state change for climate {self.config.id}: {e}")
    
    def start_auto_change(self):
        """Start the auto change background task."""
        if self.config.auto_change and self.config.auto_change.enabled:
            if self._auto_change_task is None or self._auto_change_task.done():
                self._auto_change_task = asyncio.create_task(self._auto_change_loop())
                logger.info(f"Started auto change task for climate {self.config.id}")
    
    def stop_auto_change(self):
        """Stop the auto change background task."""
        if self._auto_change_task and not self._auto_change_task.done():
            self._auto_change_task.cancel()
            logger.info(f"Stopped auto change task for climate {self.config.id}")