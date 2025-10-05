"""Constant value simulator."""

from .base import ValueSimulator


class ConstantSimulator(ValueSimulator):
    """Simulator that returns a constant value."""

    def __init__(self, config):
        super().__init__(config)
        # For constant, use the middle of the range
        self.current_value = (config.min_value + config.max_value) / 2

    def next_value(self) -> float:
        """Return the constant value."""
        return self.current_value