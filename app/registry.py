"""Entity registry and state management."""

import asyncio
import logging
from typing import Dict, List, Optional, Type, Any
from datetime import datetime

from .models import EntityConfig, SimulatorConfig, get_config, AppConfig
from .domains.base import DomainHandler
from .domains.sensor import SensorHandler
from .domains.binary_sensor import BinarySensorHandler
from .domains.light import LightHandler
from .domains.switch import SwitchHandler
from .domains.cover import CoverHandler
from .domains.climate import ClimateHandler
from .domains.camera import CameraHandler
from .camera import get_camera_manager
from .mqtt import get_mqtt_manager

logger = logging.getLogger(__name__)


class EntityRegistry:
    """Manages all virtual entities and their state."""

    def __init__(self):
        self.entities: Dict[str, DomainHandler] = {}
        self.update_tasks: Dict[str, asyncio.Task] = {}
        self.simulation_enabled = True
        self.mqtt = get_mqtt_manager()
        self.camera_manager = get_camera_manager()

        # Domain handler mapping
        self.domain_handlers: Dict[str, Type[DomainHandler]] = {
            "sensor": SensorHandler,
            "binary_sensor": BinarySensorHandler,
            "light": LightHandler,
            "switch": SwitchHandler,
            "cover": CoverHandler,
            "climate": ClimateHandler,
            "camera": CameraHandler,
        }

    async def initialize(self):
        """Initialize the registry with entities from config."""
        config = get_config()
        self.simulation_enabled = config.simulation_enabled

        # Load entities from configuration
        for entity_config in config.entities:
            await self.add_entity(entity_config)

        logger.info(f"Initialized entity registry with {len(self.entities)} entities")

    async def add_entity(self, entity_config: EntityConfig) -> bool:
        """Add a new entity to the registry."""
        try:
            # Check if entity already exists
            if entity_config.id in self.entities:
                logger.warning(f"Entity {entity_config.id} already exists")
                return False

            # Get the appropriate handler class
            handler_class = self.domain_handlers.get(entity_config.domain)
            if not handler_class:
                logger.error(f"Unknown domain: {entity_config.domain}")
                return False

            # Apply default simulator config if none provided
            if not entity_config.simulator:
                entity_config.simulator = self._get_default_simulator_config(entity_config)

            # Create handler instance
            handler = handler_class(entity_config)

            # Publish discovery configuration
            if not await handler.publish_discovery():
                logger.error(f"Failed to publish discovery for {entity_config.id}")
                return False

            # Subscribe to commands if applicable
            handler.subscribe_to_commands()

            # Add to registry
            self.entities[entity_config.id] = handler

            # Start update task for entities that need it
            if entity_config.domain != "camera":
                await self._start_update_task(entity_config.id)
            else:
                # Add camera to camera manager
                config = get_config()
                self.camera_manager.add_camera(handler, config.camera)
            
            # Start auto change task for actuator devices (light, switch, cover, climate)
            if entity_config.domain in ["light", "switch", "cover", "climate"]:
                if hasattr(handler, 'start_auto_change'):
                    handler.start_auto_change()

            logger.info(f"Added entity: {entity_config.id} ({entity_config.domain})")
            return True

        except Exception as e:
            logger.error(f"Error adding entity {entity_config.id}: {e}")
            return False

    async def remove_entity(self, entity_id: str) -> bool:
        """Remove an entity from the registry."""
        try:
            if entity_id not in self.entities:
                logger.warning(f"Entity {entity_id} not found")
                return False

            handler = self.entities[entity_id]

            # Stop update task
            await self._stop_update_task(entity_id)

            # Unsubscribe from commands
            handler.unsubscribe_from_commands()

            # Remove discovery configuration
            await handler.remove_discovery()

            # Remove from camera manager if it's a camera
            if handler.config.domain == "camera":
                self.camera_manager.remove_camera(entity_id)

            # Remove from registry
            del self.entities[entity_id]

            logger.info(f"Removed entity: {entity_id}")
            return True

        except Exception as e:
            logger.error(f"Error removing entity {entity_id}: {e}")
            return False

    async def update_entity(self, entity_id: str, updates: Dict) -> bool:
        """Update an entity's configuration."""
        try:
            if entity_id not in self.entities:
                logger.warning(f"Entity {entity_id} not found")
                return False

            handler = self.entities[entity_id]

            # Update configuration
            for key, value in updates.items():
                if hasattr(handler.config, key):
                    setattr(handler.config, key, value)

            # Restart update task with new config
            if handler.config.domain != "camera":
                await self._stop_update_task(entity_id)
                await self._start_update_task(entity_id)

            logger.info(f"Updated entity: {entity_id}")
            return True

        except Exception as e:
            logger.error(f"Error updating entity {entity_id}: {e}")
            return False

    def _get_default_simulator_config(self, entity_config: EntityConfig) -> SimulatorConfig:
        """Get default simulator configuration for an entity."""
        config = get_config()
        defaults = config.defaults

        if entity_config.domain == "sensor":
            device_class = entity_config.device_class or "temperature"
            if hasattr(defaults.sensor, device_class):
                return getattr(defaults.sensor, device_class)
            else:
                return defaults.sensor.temperature

        elif entity_config.domain == "climate":
            return defaults.climate.current_temp

        # For other domains that don't typically use simulators
        return SimulatorConfig()

    async def _start_update_task(self, entity_id: str):
        """Start an update task for an entity."""
        if entity_id in self.update_tasks:
            self.update_tasks[entity_id].cancel()

        handler = self.entities[entity_id]
        if not handler.config.enabled:
            return

        # Get update interval
        interval = 30  # Default
        if handler.config.simulator:
            interval = handler.config.simulator.update_interval

        async def update_loop():
            while entity_id in self.entities and self.simulation_enabled:
                try:
                    handler = self.entities[entity_id]
                    if handler.config.enabled:
                        await handler.publish_state()
                    await asyncio.sleep(interval)
                except asyncio.CancelledError:
                    break
                except Exception as e:
                    logger.error(f"Error in update loop for {entity_id}: {e}")
                    await asyncio.sleep(interval)

        task = asyncio.create_task(update_loop())
        self.update_tasks[entity_id] = task

    async def _stop_update_task(self, entity_id: str):
        """Stop the update task for an entity."""
        if entity_id in self.update_tasks:
            task = self.update_tasks[entity_id]
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass
            del self.update_tasks[entity_id]

    async def republish_all_discovery(self) -> int:
        """Republish discovery configuration for all entities."""
        success_count = 0
        for entity_id, handler in self.entities.items():
            try:
                if await handler.publish_discovery():
                    success_count += 1
                    logger.debug(f"Republished discovery for {entity_id}")
                else:
                    logger.warning(f"Failed to republish discovery for {entity_id}")
            except Exception as e:
                logger.error(f"Error republishing discovery for {entity_id}: {e}")

        logger.info(f"Republished discovery for {success_count}/{len(self.entities)} entities")
        return success_count

    async def set_simulation_enabled(self, enabled: bool):
        """Enable or disable simulation for all entities."""
        self.simulation_enabled = enabled

        if enabled:
            # Start update tasks for all entities
            for entity_id in self.entities:
                if self.entities[entity_id].config.domain != "camera":
                    await self._start_update_task(entity_id)
        else:
            # Stop all update tasks
            for entity_id in list(self.update_tasks.keys()):
                await self._stop_update_task(entity_id)

        logger.info(f"Simulation {'enabled' if enabled else 'disabled'}")

    async def publish_all_states(self) -> int:
        """Publish current state for all entities."""
        success_count = 0
        for entity_id, handler in self.entities.items():
            try:
                if handler.config.enabled and await handler.publish_state():
                    success_count += 1
            except Exception as e:
                logger.error(f"Error publishing state for {entity_id}: {e}")

        logger.info(f"Published state for {success_count}/{len(self.entities)} entities")
        return success_count

    def get_entity_states(self) -> Dict:
        """Get current state information for all entities."""
        states = {}

        for entity_id, handler in self.entities.items():
            entity_info = {
                "entity_id": entity_id,
                "name": handler.config.name,
                "domain": handler.config.domain,
                "device_class": handler.config.device_class,
                "enabled": handler.config.enabled,
                "last_updated": datetime.now().isoformat(),
            }

            # Add HA-compatible state format
            entity_info["state"] = self._get_entity_state(handler)
            entity_info["attributes"] = self._get_entity_attributes(handler)
            entity_info["supported_features"] = self._get_supported_features(handler)
            entity_info["available_services"] = self._get_available_services(handler)

            states[entity_id] = entity_info

        return states

    def _get_entity_state(self, handler) -> str:
        """Get the main state value for an entity."""
        if handler.config.domain == "sensor" and hasattr(handler, 'current_value'):
            return str(handler.current_value)
        elif handler.config.domain == "light":
            return handler.state.lower()
        elif handler.config.domain == "switch":
            return handler.state.lower()
        elif handler.config.domain == "cover":
            return handler.state.lower()
        elif handler.config.domain == "climate":
            return handler.hvac_mode
        elif handler.config.domain == "camera":
            return "idle"
        else:
            return "unknown"

    def _get_entity_attributes(self, handler) -> Dict:
        """Get entity attributes in HA format."""
        attrs = {
            "friendly_name": handler.config.name,
            "device_class": handler.config.device_class,
        }

        # Add domain-specific attributes
        if handler.config.domain == "sensor" and hasattr(handler, 'current_value'):
            # Get unit from handler, which uses DEVICE_CLASS_CONFIG
            attrs["unit_of_measurement"] = handler.unit if hasattr(handler, 'unit') else '°C'
            attrs["state_class"] = handler.state_class if hasattr(handler, 'state_class') else "measurement"
        elif handler.config.domain == "light":
            if hasattr(handler, 'brightness'):
                attrs["brightness"] = handler.brightness
            if hasattr(handler, 'color_mode'):
                attrs["color_mode"] = handler.color_mode
            if hasattr(handler, 'color_temp'):
                attrs["color_temp"] = handler.color_temp
            if hasattr(handler, 'hs_color'):
                attrs["hs_color"] = handler.hs_color
            if hasattr(handler, 'rgb_color'):
                attrs["rgb_color"] = handler.rgb_color
            if hasattr(handler, 'xy_color'):
                attrs["xy_color"] = handler.xy_color
            if hasattr(handler, 'effect') and handler.effect != "none":
                attrs["effect"] = handler.effect
            if hasattr(handler, 'transition') and handler.transition > 0:
                attrs["transition"] = handler.transition

            # Add supported color modes
            attrs["supported_color_modes"] = ["color_temp", "hs", "rgb", "xy"]
            attrs["min_mireds"] = 153
            attrs["max_mireds"] = 500
            attrs["effect_list"] = ["none", "rainbow", "colorloop", "strobe", "flash"]
        elif handler.config.domain == "cover":
            if hasattr(handler, 'position'):
                attrs["current_position"] = handler.position
        elif handler.config.domain == "climate":
            if hasattr(handler, 'target_temperature'):
                attrs["temperature"] = handler.target_temperature
            if hasattr(handler, 'current_temperature'):
                attrs["current_temperature"] = handler.current_temperature
            if hasattr(handler, 'fan_mode'):
                attrs["fan_mode"] = handler.fan_mode

        # Add custom attributes
        attrs.update(handler.config.attributes)
        return attrs

    def _get_supported_features(self, handler) -> int:
        """Get supported features bitmask for the entity."""
        if handler.config.domain == "light":
            # Home Assistant light features:
            # SUPPORT_BRIGHTNESS = 1
            # SUPPORT_COLOR_TEMP = 2
            # SUPPORT_EFFECT = 4
            # SUPPORT_FLASH = 8
            # SUPPORT_COLOR = 16
            # SUPPORT_TRANSITION = 32
            # SUPPORT_WHITE_VALUE = 128
            features = 1 | 2 | 4 | 8 | 16 | 32  # All features except white_value
            return features
        elif handler.config.domain == "cover":
            return 15  # OPEN | CLOSE | STOP | SET_POSITION
        elif handler.config.domain == "climate":
            return 17  # TARGET_TEMPERATURE | HVAC_MODE
        else:
            return 0

    def _get_available_services(self, handler) -> List[Dict]:
        """Get available services for the entity."""
        services = []

        if handler.config.domain == "light":
            services.extend([
                {
                    "service": "turn_on",
                    "service_data": {
                        "entity_id": handler.config.id,
                        "brightness": "1-255 (optional)",
                        "color_temp": "153-500 mireds (optional)",
                        "hs_color": "[hue(0-360), saturation(0-100)] (optional)",
                        "rgb_color": "[r(0-255), g(0-255), b(0-255)] (optional)",
                        "xy_color": "[x(0-1), y(0-1)] (optional)",
                        "effect": "none|rainbow|colorloop|strobe|flash (optional)",
                        "transition": "seconds (optional)"
                    }
                },
                {
                    "service": "turn_off",
                    "service_data": {
                        "entity_id": handler.config.id,
                        "transition": "seconds (optional)"
                    }
                },
                {
                    "service": "toggle",
                    "service_data": {
                        "entity_id": handler.config.id,
                        "transition": "seconds (optional)"
                    }
                }
            ])
        elif handler.config.domain == "switch":
            services.extend([
                {
                    "service": "turn_on",
                    "service_data": {
                        "entity_id": handler.config.id
                    }
                },
                {
                    "service": "turn_off",
                    "service_data": {
                        "entity_id": handler.config.id
                    }
                },
                {
                    "service": "toggle",
                    "service_data": {
                        "entity_id": handler.config.id
                    }
                }
            ])
        elif handler.config.domain == "cover":
            services.extend([
                {
                    "service": "open_cover",
                    "service_data": {
                        "entity_id": handler.config.id
                    }
                },
                {
                    "service": "close_cover",
                    "service_data": {
                        "entity_id": handler.config.id
                    }
                },
                {
                    "service": "stop_cover",
                    "service_data": {
                        "entity_id": handler.config.id
                    }
                },
                {
                    "service": "set_cover_position",
                    "service_data": {
                        "entity_id": handler.config.id,
                        "position": "0-100"
                    }
                }
            ])
        elif handler.config.domain == "climate":
            services.extend([
                {
                    "service": "set_temperature",
                    "service_data": {
                        "entity_id": handler.config.id,
                        "temperature": "16-30"
                    }
                },
                {
                    "service": "set_hvac_mode",
                    "service_data": {
                        "entity_id": handler.config.id,
                        "hvac_mode": "off|heat|cool|auto|dry|fan_only"
                    }
                },
                {
                    "service": "set_fan_mode",
                    "service_data": {
                        "entity_id": handler.config.id,
                        "fan_mode": "low|medium|high|auto"
                    }
                }
            ])

        return services

    async def save_to_config(self):
        """Save current entities to configuration file."""
        try:
            config = get_config()

            # Update entities in config
            config.entities = [handler.config for handler in self.entities.values()]
            config.simulation_enabled = self.simulation_enabled

            # Save to file
            config_path = config.get_config_path()
            config.save_to_file(config_path)
            logger.info("Saved entity configuration to file")

        except Exception as e:
            logger.error(f"Error saving configuration: {e}")

    async def shutdown(self):
        """Shutdown the registry and all entities."""
        logger.info("Shutting down entity registry...")

        # Stop all update tasks
        for entity_id in list(self.update_tasks.keys()):
            await self._stop_update_task(entity_id)

        # Shutdown camera manager
        await self.camera_manager.shutdown()

        # Clear entities
        self.entities.clear()

        logger.info("Entity registry shutdown complete")


# Global registry instance
entity_registry: Optional[EntityRegistry] = None

def get_entity_registry() -> EntityRegistry:
    """Get the global entity registry instance."""
    global entity_registry
    if entity_registry is None:
        entity_registry = EntityRegistry()
    return entity_registry