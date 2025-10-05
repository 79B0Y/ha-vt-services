"""Base classes for Home Assistant domain handlers."""

from abc import ABC, abstractmethod
from typing import Dict, Any, Optional
import json
import logging

from ..models import EntityConfig, SimulatorConfig
from ..mqtt import get_mqtt_manager, DiscoveryConfigGenerator
from ..simulators import (
    ValueSimulator, ConstantSimulator, RandomWalkSimulator,
    SineWaveSimulator, GaussianNoiseSimulator
)

logger = logging.getLogger(__name__)


class DomainHandler(ABC):
    """Base class for domain-specific entity handlers."""

    def __init__(self, entity_config: EntityConfig):
        self.config = entity_config
        self.mqtt = get_mqtt_manager()
        self.simulator: Optional[ValueSimulator] = None
        self.current_state: Dict[str, Any] = {}

        # Initialize simulator if needed
        if self.config.simulator:
            self.simulator = self._create_simulator(self.config.simulator)

    def _create_simulator(self, sim_config: SimulatorConfig) -> ValueSimulator:
        """Create a simulator instance based on configuration."""
        simulators = {
            "constant": ConstantSimulator,
            "random_walk": RandomWalkSimulator,
            "sine": SineWaveSimulator,
            "gaussian": GaussianNoiseSimulator,
        }

        simulator_class = simulators.get(sim_config.type)
        if not simulator_class:
            raise ValueError(f"Unknown simulator type: {sim_config.type}")

        return simulator_class(sim_config)

    @abstractmethod
    async def publish_discovery(self) -> bool:
        """Publish Home Assistant discovery configuration."""
        pass

    @abstractmethod
    async def publish_state(self) -> bool:
        """Publish current state to MQTT."""
        pass

    @abstractmethod
    async def handle_command(self, topic: str, payload: str):
        """Handle incoming command from Home Assistant."""
        pass

    @abstractmethod
    def get_discovery_config(self) -> Dict[str, Any]:
        """Get discovery configuration for this entity."""
        pass

    async def remove_discovery(self) -> bool:
        """Remove discovery configuration."""
        return await self.mqtt.remove_discovery(self.config.domain, self.config.id)

    def subscribe_to_commands(self):
        """Subscribe to command topics."""
        # Default implementation - override in subclasses that need commands
        pass

    def unsubscribe_from_commands(self):
        """Unsubscribe from command topics."""
        # Default implementation - override in subclasses that need commands
        pass

    def get_state_attributes(self) -> Dict[str, Any]:
        """Get additional state attributes."""
        attrs = {
            "entity_id": self.config.id,
            "domain": self.config.domain,
            "simulator_type": self.config.simulator.type if self.config.simulator else None,
        }
        attrs.update(self.config.attributes)
        return attrs