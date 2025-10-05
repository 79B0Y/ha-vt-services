"""Sine wave simulator."""

import math
import time
from .base import ValueSimulator


class SineWaveSimulator(ValueSimulator):
    """Simulator that generates a sine wave pattern."""

    def __init__(self, config):
        super().__init__(config)
        self.start_time = time.time()

    def next_value(self) -> float:
        """Generate next value using sine wave."""
        elapsed = time.time() - self.start_time

        # Calculate sine wave value
        # frequency is in Hz, so we need to convert to radians per second
        angle = 2 * math.pi * self.config.frequency * elapsed
        sine_value = math.sin(angle)

        # Scale sine wave (-1 to 1) to our min/max range
        range_size = self.config.max_value - self.config.min_value
        center = (self.config.min_value + self.config.max_value) / 2

        self.current_value = center + (sine_value * range_size / 2)

        return self.current_value

    def reset(self):
        """Reset the sine wave start time."""
        super().reset()
        self.start_time = time.time()