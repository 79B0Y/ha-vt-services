"""Base classes for value simulators."""

from abc import ABC, abstractmethod
from typing import Any
from ..models import SimulatorConfig


class ValueSimulator(ABC):
    """Base class for value simulators."""

    def __init__(self, config: SimulatorConfig):
        self.config = config
        self.current_value = (config.min_value + config.max_value) / 2

    @abstractmethod
    def next_value(self) -> float:
        """Generate the next value in the simulation."""
        pass

    def clamp(self, value: float) -> float:
        """Clamp value to configured min/max range."""
        return max(self.config.min_value, min(self.config.max_value, value))

    def reset(self):
        """Reset simulator to initial state."""
        self.current_value = (self.config.min_value + self.config.max_value) / 2