"""Light domain handler."""

import json
import logging
import random
import asyncio
from typing import Dict, Any

from .base import DomainHandler
from ..mqtt import DiscoveryConfigGenerator

logger = logging.getLogger(__name__)


class LightHandler(DomainHandler):
    """Handler for light entities."""

    def __init__(self, entity_config):
        super().__init__(entity_config)
        self.state = "OFF"
        self.brightness = 255

        # Color temperature (in mireds: 153-500)
        self.color_temp = 250  # Default to ~4000K (warm white)

        # Color modes
        self.hs_color = [0, 0]  # Hue (0-360), Saturation (0-100)
        self.rgb_color = [255, 255, 255]  # RGB (0-255 each)
        self.xy_color = [0.3127, 0.3290]  # CIE XY color space (default white)

        # Current color mode
        self.color_mode = "color_temp"  # "hs", "rgb", "xy", "color_temp"

        # Effect
        self.effect = "none"

        # Transition time (in seconds)
        self.transition = 0

        # Subscribe to commands
        self.command_topic = f"virtual/light/{self.config.id}/set"
        
        # Auto change task
        self._auto_change_task = None

    async def publish_discovery(self) -> bool:
        """Publish light discovery configuration."""
        config = self.get_discovery_config()
        return await self.mqtt.publish_discovery("light", self.config.id, config)

    def get_discovery_config(self) -> Dict[str, Any]:
        """Get discovery configuration for this light."""
        return DiscoveryConfigGenerator.light(
            object_id=self.config.id,
            name=self.config.name,
            support_brightness=True,
            support_color_temp=True,
            support_color=True
        )

    async def publish_state(self) -> bool:
        """Publish light state."""
        state_data = {
            "state": self.state,
        }

        if self.state == "ON":
            state_data["brightness"] = self.brightness
            state_data["color_mode"] = self.color_mode

            # Include appropriate color data based on current mode
            if self.color_mode == "color_temp":
                state_data["color_temp"] = self.color_temp
            elif self.color_mode == "hs":
                state_data["color"] = {
                    "h": self.hs_color[0],
                    "s": self.hs_color[1]
                }
            elif self.color_mode == "rgb":
                state_data["color"] = {
                    "r": self.rgb_color[0],
                    "g": self.rgb_color[1],
                    "b": self.rgb_color[2]
                }
            elif self.color_mode == "xy":
                state_data["color"] = {
                    "x": self.xy_color[0],
                    "y": self.xy_color[1]
                }

            # Always include effect
            if self.effect != "none":
                state_data["effect"] = self.effect

            # Include transition if specified
            if self.transition > 0:
                state_data["transition"] = self.transition

        state_topic = f"virtual/light/{self.config.id}/state"
        success = await self.mqtt.publish_json(state_topic, state_data)

        if success:
            logger.debug(f"Published light {self.config.id} state: {state_data}")

        return success

    async def handle_command(self, topic: str, payload: str):
        """Handle light command."""
        try:
            command = json.loads(payload)

            # Handle state change
            if "state" in command:
                self.state = command["state"]

            # Handle brightness
            if "brightness" in command and self.state == "ON":
                self.brightness = max(1, min(255, int(command["brightness"])))

            # Handle color temperature
            if "color_temp" in command and self.state == "ON":
                self.color_temp = max(153, min(500, int(command["color_temp"])))
                self.color_mode = "color_temp"

            # Handle color commands
            if "color" in command and self.state == "ON":
                color = command["color"]

                # Hue/Saturation color mode
                if "h" in color and "s" in color:
                    self.hs_color = [
                        max(0, min(360, float(color["h"]))),
                        max(0, min(100, float(color["s"])))
                    ]
                    self.color_mode = "hs"

                # RGB color mode
                elif "r" in color and "g" in color and "b" in color:
                    self.rgb_color = [
                        max(0, min(255, int(color["r"]))),
                        max(0, min(255, int(color["g"]))),
                        max(0, min(255, int(color["b"])))
                    ]
                    self.color_mode = "rgb"

                # XY color mode
                elif "x" in color and "y" in color:
                    self.xy_color = [
                        max(0, min(1, float(color["x"]))),
                        max(0, min(1, float(color["y"])))
                    ]
                    self.color_mode = "xy"

            # Handle effect
            if "effect" in command and self.state == "ON":
                effect = command["effect"]
                valid_effects = ["none", "rainbow", "colorloop", "strobe", "flash"]
                if effect in valid_effects:
                    self.effect = effect

            # Handle transition
            if "transition" in command:
                self.transition = max(0, int(command["transition"]))

            # Publish updated state
            await self.publish_state()

            logger.info(f"Light {self.config.id} command: {command}")

        except json.JSONDecodeError:
            logger.error(f"Invalid JSON command for light {self.config.id}: {payload}")
        except Exception as e:
            logger.error(f"Error handling light command for {self.config.id}: {e}")

    def subscribe_to_commands(self):
        """Subscribe to light command topic."""
        self.mqtt.subscribe(self.command_topic, self.handle_command)

    def unsubscribe_from_commands(self):
        """Unsubscribe from light command topic."""
        self.mqtt.unsubscribe(self.command_topic)
    
    async def _auto_change_loop(self):
        """Background task for automatic state changes."""
        if not self.config.auto_change or not self.config.auto_change.enabled:
            return
            
        interval = self.config.auto_change.interval
        probability = self.config.auto_change.probability
        
        logger.info(f"Auto change enabled for light {self.config.id}: interval={interval}s, probability={probability}%")
        
        while self.config.enabled:
            try:
                await asyncio.sleep(interval)
                
                # Check if should change state based on probability
                if random.randint(0, 100) <= probability:
                    await self._random_state_change()
                    
            except asyncio.CancelledError:
                logger.info(f"Auto change stopped for light {self.config.id}")
                break
            except Exception as e:
                logger.error(f"Error in auto change loop for light {self.config.id}: {e}")
                await asyncio.sleep(interval)
    
    async def _random_state_change(self):
        """Randomly change light state, brightness, color, etc."""
        try:
            # Random state (ON/OFF)
            self.state = random.choice(["ON", "OFF"])
            
            if self.state == "ON":
                # Random brightness (50-255, avoid too dim)
                self.brightness = random.randint(50, 255)
                
                # Randomly choose color mode
                mode_choice = random.choice(["color_temp", "hs", "hs", "color_temp"])  # Favor hs and color_temp
                self.color_mode = mode_choice
                
                if self.color_mode == "color_temp":
                    # Random color temperature (warm to cool white)
                    self.color_temp = random.randint(153, 500)
                    
                elif self.color_mode == "hs":
                    # Random hue (full spectrum) and saturation (30-100, avoid too pale)
                    self.hs_color = [
                        random.randint(0, 360),
                        random.randint(30, 100)
                    ]
            
            # Publish the new state
            await self.publish_state()
            logger.info(f"Auto changed light {self.config.id}: state={self.state}, brightness={self.brightness}, mode={self.color_mode}")
            
        except Exception as e:
            logger.error(f"Error in random state change for light {self.config.id}: {e}")
    
    def start_auto_change(self):
        """Start the auto change background task."""
        if self.config.auto_change and self.config.auto_change.enabled:
            if self._auto_change_task is None or self._auto_change_task.done():
                self._auto_change_task = asyncio.create_task(self._auto_change_loop())
                logger.info(f"Started auto change task for light {self.config.id}")
    
    def stop_auto_change(self):
        """Stop the auto change background task."""
        if self._auto_change_task and not self._auto_change_task.done():
            self._auto_change_task.cancel()
            logger.info(f"Stopped auto change task for light {self.config.id}")