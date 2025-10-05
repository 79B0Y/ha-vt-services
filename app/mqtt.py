"""MQTT client and Home Assistant discovery system."""

import json
import logging
import ssl
import asyncio
from typing import Dict, Optional, Callable, Any
from pathlib import Path

import paho.mqtt.client as mqtt
from paho.mqtt.client import Client

from .models import MQTTConfig, get_config

logger = logging.getLogger(__name__)


class MQTTManager:
    """Manages MQTT connection and Home Assistant discovery."""

    def __init__(self, config: MQTTConfig):
        self.config = config
        self.client: Optional[Client] = None
        self.connected = False
        self.subscriptions: Dict[str, Callable] = {}
        self.device_info = {
            "identifiers": ["ha-virtual"],
            "manufacturer": "VirtualLab",
            "model": "SimKit",
            "name": "HA Virtual Hub",
            "sw_version": "1.0.0"
        }

    async def connect(self) -> bool:
        """Connect to MQTT broker."""
        try:
            # Store reference to current event loop for async callbacks
            import asyncio
            self._main_loop = asyncio.get_running_loop()

            self.client = mqtt.Client()
            self.client.on_connect = self._on_connect
            self.client.on_disconnect = self._on_disconnect
            self.client.on_message = self._on_message

            if self.config.username and self.config.password:
                self.client.username_pw_set(self.config.username, self.config.password)

            if self.config.tls_enabled:
                context = ssl.create_default_context()
                if self.config.ca_file and Path(self.config.ca_file).exists():
                    context.load_verify_locations(self.config.ca_file)
                self.client.tls_set_context(context)

            # Connect synchronously but handle in async context
            result = self.client.connect(self.config.host, self.config.port, 60)
            if result != mqtt.MQTT_ERR_SUCCESS:
                logger.error(f"Failed to connect to MQTT broker: {result}")
                return False

            # Start the network loop in a separate thread
            self.client.loop_start()

            # Wait for connection
            for _ in range(10):  # Wait up to 10 seconds
                if self.connected:
                    break
                await asyncio.sleep(1)

            if self.connected:
                logger.info(f"Connected to MQTT broker at {self.config.host}:{self.config.port}")
                await self._publish_availability("online")
                return True
            else:
                logger.error("Failed to establish MQTT connection within timeout")
                return False

        except Exception as e:
            logger.error(f"Error connecting to MQTT broker: {e}")
            return False

    async def disconnect(self):
        """Disconnect from MQTT broker."""
        if self.client and self.connected:
            await self._publish_availability("offline")
            self.client.loop_stop()
            self.client.disconnect()
            self.connected = False
            logger.info("Disconnected from MQTT broker")

    def _on_connect(self, client, userdata, flags, rc):
        """Callback for MQTT connection."""
        if rc == 0:
            self.connected = True
            logger.info("MQTT connection established")
            # Resubscribe to all topics
            for topic in self.subscriptions:
                client.subscribe(topic, self.config.qos)
        else:
            logger.error(f"MQTT connection failed with code {rc}")

    def _on_disconnect(self, client, userdata, rc):
        """Callback for MQTT disconnection."""
        self.connected = False
        if rc != 0:
            logger.warning(f"Unexpected MQTT disconnection: {rc}")
        else:
            logger.info("MQTT disconnected")

    def _on_message(self, client, userdata, msg):
        """Callback for MQTT message received."""
        topic = msg.topic
        payload = msg.payload.decode('utf-8')

        if topic in self.subscriptions:
            try:
                callback = self.subscriptions[topic]
                # Handle async callbacks properly
                import asyncio
                import threading
                if asyncio.iscoroutinefunction(callback):
                    # We need to schedule this in the main event loop
                    # Store a reference to the main loop during initialization
                    if hasattr(self, '_main_loop') and self._main_loop:
                        asyncio.run_coroutine_threadsafe(callback(topic, payload), self._main_loop)
                    else:
                        logger.warning(f"No main loop available for async callback on topic {topic}")
                else:
                    callback(topic, payload)
            except Exception as e:
                logger.error(f"Error handling message for topic {topic}: {e}")

    async def publish(self, topic: str, payload: str, retain: Optional[bool] = None) -> bool:
        """Publish message to MQTT topic."""
        if not self.connected or not self.client:
            logger.warning(f"Cannot publish to {topic}: not connected")
            return False

        retain_flag = retain if retain is not None else self.config.retain

        try:
            info = self.client.publish(topic, payload, qos=self.config.qos, retain=retain_flag)
            if info.rc != mqtt.MQTT_ERR_SUCCESS:
                logger.error(f"Failed to publish to {topic}: {info.rc}")
                return False
            return True
        except Exception as e:
            logger.error(f"Error publishing to {topic}: {e}")
            return False

    async def publish_json(self, topic: str, data: Dict[str, Any], retain: Optional[bool] = None) -> bool:
        """Publish JSON data to MQTT topic."""
        payload = json.dumps(data, separators=(',', ':'))
        return await self.publish(topic, payload, retain)

    async def publish_discovery(self, domain: str, object_id: str, config: Dict[str, Any]) -> bool:
        """Publish Home Assistant discovery configuration."""
        # Use proper discovery topic format: {discovery_prefix}/{domain}/{node_id}/{object_id}/config
        topic = f"{self.config.discovery_prefix}/{domain}/virtual/{object_id}/config"

        # Add device info but ensure object_id is preserved as entity_id
        config["device"] = self.device_info

        # Add availability topic
        config["availability_topic"] = "virtual/availability"

        return await self.publish_json(topic, config, retain=True)

    async def remove_discovery(self, domain: str, object_id: str) -> bool:
        """Remove Home Assistant discovery configuration."""
        topic = f"{self.config.discovery_prefix}/{domain}/virtual/{object_id}/config"
        return await self.publish(topic, "", retain=True)

    def subscribe(self, topic: str, callback: Callable[[str, str], None]):
        """Subscribe to MQTT topic with callback."""
        self.subscriptions[topic] = callback
        if self.connected and self.client:
            self.client.subscribe(topic, self.config.qos)

    def unsubscribe(self, topic: str):
        """Unsubscribe from MQTT topic."""
        if topic in self.subscriptions:
            del self.subscriptions[topic]
        if self.connected and self.client:
            self.client.unsubscribe(topic)

    async def _publish_availability(self, status: str):
        """Publish availability status."""
        await self.publish("virtual/availability", status, retain=True)

    def is_connected(self) -> bool:
        """Check if MQTT client is connected."""
        return self.connected


class DiscoveryConfigGenerator:
    """Generates Home Assistant discovery configurations for different domains."""

    @staticmethod
    def sensor(object_id: str, name: str, device_class: str = "temperature",
               unit: str = "°C", state_class: str = "measurement") -> Dict[str, Any]:
        """Generate sensor discovery config."""
        return {
            "name": name,
            "object_id": object_id,
            "unique_id": object_id,
            "state_topic": f"virtual/sensor/{object_id}/state",
            "json_attributes_topic": f"virtual/sensor/{object_id}/attr",
            "device_class": device_class,
            "state_class": state_class,
            "unit_of_measurement": unit,
        }

    @staticmethod
    def light(object_id: str, name: str, support_brightness: bool = True,
              support_color_temp: bool = True, support_color: bool = True) -> Dict[str, Any]:
        """Generate light discovery config with full features."""
        config = {
            "name": name,
            "object_id": object_id,
            "unique_id": object_id,
            "command_topic": f"virtual/light/{object_id}/set",
            "state_topic": f"virtual/light/{object_id}/state",
            "schema": "json"
        }

        # Configure supported color modes for HA 2021.4+
        # Home Assistant requires specific color mode configurations
        supported_color_modes = []
        
        # Determine primary color mode
        if support_color and support_color_temp:
            # Both color and color temp supported - use HS + color_temp
            supported_color_modes = ["hs", "color_temp"]
        elif support_color:
            # Only color supported
            supported_color_modes = ["hs"]
        elif support_color_temp:
            # Only color temperature supported
            supported_color_modes = ["color_temp"]
        elif support_brightness:
            # Only brightness supported (dimmable white light)
            supported_color_modes = ["brightness"]
        else:
            # Simple on/off light
            supported_color_modes = ["onoff"]
        
        config["supported_color_modes"] = supported_color_modes

        # Add brightness scale for non-onoff lights
        if "onoff" not in supported_color_modes:
            config["brightness"] = True
            config["brightness_scale"] = 255

        # Add color temperature range if color_temp is supported
        if "color_temp" in supported_color_modes:
            config["min_mireds"] = 153  # 6500K (cool white)
            config["max_mireds"] = 500  # 2000K (warm white)

        # Add effect support
        config["effect"] = True
        config["effect_list"] = ["none", "rainbow", "colorloop", "strobe", "flash"]

        return config

    @staticmethod
    def switch(object_id: str, name: str) -> Dict[str, Any]:
        """Generate switch discovery config."""
        return {
            "name": name,
            "object_id": object_id,
            "unique_id": object_id,
            "command_topic": f"virtual/switch/{object_id}/set",
            "state_topic": f"virtual/switch/{object_id}/state",
        }

    @staticmethod
    def cover(object_id: str, name: str) -> Dict[str, Any]:
        """Generate cover discovery config."""
        return {
            "name": name,
            "object_id": object_id,
            "unique_id": object_id,
            "command_topic": f"virtual/cover/{object_id}/set",
            "state_topic": f"virtual/cover/{object_id}/state",
            "set_position_topic": f"virtual/cover/{object_id}/pos_set",
            "position_topic": f"virtual/cover/{object_id}/pos",
        }

    @staticmethod
    def climate(object_id: str, name: str, min_temp: float = 16, max_temp: float = 30) -> Dict[str, Any]:
        """Generate climate discovery config."""
        return {
            "name": name,
            "object_id": object_id,
            "unique_id": object_id,
            "mode_state_topic": f"virtual/climate/{object_id}/mode_state",
            "mode_command_topic": f"virtual/climate/{object_id}/mode_set",
            "modes": ["off", "cool", "heat", "auto", "dry", "fan_only"],
            "temperature_state_topic": f"virtual/climate/{object_id}/target_temp",
            "temperature_command_topic": f"virtual/climate/{object_id}/target_temp_set",
            "current_temperature_topic": f"virtual/climate/{object_id}/current_temp",
            "fan_mode_state_topic": f"virtual/climate/{object_id}/fan_state",
            "fan_mode_command_topic": f"virtual/climate/{object_id}/fan_set",
            "fan_modes": ["low", "medium", "high", "auto"],
            "min_temp": min_temp,
            "max_temp": max_temp,
        }

    @staticmethod
    def camera(object_id: str, name: str) -> Dict[str, Any]:
        """Generate camera discovery config."""
        return {
            "name": name,
            "object_id": object_id,
            "unique_id": object_id,
            "topic": f"virtual/camera/{object_id}/image",
        }

    @staticmethod
    def binary_sensor(object_id: str, name: str, device_class: str = "motion") -> Dict[str, Any]:
        """Generate binary sensor discovery config."""
        config = {
            "name": name,
            "object_id": object_id,
            "unique_id": object_id,
            "state_topic": f"virtual/binary_sensor/{object_id}/state",
            "json_attributes_topic": f"virtual/binary_sensor/{object_id}/attr",
            "payload_on": "ON",
            "payload_off": "OFF",
        }
        
        if device_class:
            config["device_class"] = device_class
        
        return config


# Global MQTT manager instance
mqtt_manager: Optional[MQTTManager] = None

def get_mqtt_manager() -> MQTTManager:
    """Get the global MQTT manager instance."""
    global mqtt_manager
    if mqtt_manager is None:
        config = get_config()
        mqtt_manager = MQTTManager(config.mqtt)
    return mqtt_manager

async def initialize_mqtt() -> bool:
    """Initialize MQTT connection."""
    manager = get_mqtt_manager()
    return await manager.connect()

async def shutdown_mqtt():
    """Shutdown MQTT connection."""
    manager = get_mqtt_manager()
    await manager.disconnect()