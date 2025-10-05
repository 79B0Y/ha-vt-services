"""Gaussian noise simulator."""

import random
from .base import ValueSimulator


class GaussianNoiseSimulator(ValueSimulator):
    """Simulator that adds Gaussian noise around a center value."""

    def __init__(self, config):
        super().__init__(config)
        # Center value is the middle of the range
        self.center = (config.min_value + config.max_value) / 2

    def next_value(self) -> float:
        """Generate next value with Gaussian noise."""
        # Generate Gaussian noise around the center value
        noise = random.gauss(0, self.config.noise_std)
        new_value = self.center + noise

        # Clamp to bounds
        self.current_value = self.clamp(new_value)

        return self.current_value