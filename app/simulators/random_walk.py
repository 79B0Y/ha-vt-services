"""Random walk simulator."""

import random
from .base import ValueSimulator


class RandomWalkSimulator(ValueSimulator):
    """Simulator that performs a random walk within bounds."""

    def next_value(self) -> float:
        """Generate next value using random walk."""
        # Random step up or down
        direction = random.choice([-1, 1])
        step = direction * self.config.step_size

        # Apply step and clamp to bounds
        new_value = self.current_value + step
        self.current_value = self.clamp(new_value)

        return self.current_value