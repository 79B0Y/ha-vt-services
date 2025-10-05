"""Tests for value simulators."""

import math
import pytest
from unittest.mock import patch

from app.models import SimulatorConfig
from app.simulators import (
    ConstantSimulator, RandomWalkSimulator,
    SineWaveSimulator, GaussianNoiseSimulator
)


class TestConstantSimulator:
    """Test constant value simulator."""

    def test_constant_value(self):
        """Test that constant simulator returns consistent value."""
        config = SimulatorConfig(
            type="constant",
            min_value=10.0,
            max_value=20.0
        )
        simulator = ConstantSimulator(config)

        # Should return the middle value consistently
        expected_value = 15.0
        for _ in range(10):
            assert simulator.next_value() == expected_value

    def test_reset(self):
        """Test reset functionality."""
        config = SimulatorConfig(min_value=5.0, max_value=15.0)
        simulator = ConstantSimulator(config)

        initial_value = simulator.next_value()
        simulator.reset()
        reset_value = simulator.next_value()

        assert initial_value == reset_value == 10.0


class TestRandomWalkSimulator:
    """Test random walk simulator."""

    def test_value_bounds(self):
        """Test that random walk stays within bounds."""
        config = SimulatorConfig(
            type="random_walk",
            min_value=0.0,
            max_value=10.0,
            step_size=1.0
        )
        simulator = RandomWalkSimulator(config)

        # Test many iterations to ensure bounds are respected
        for _ in range(100):
            value = simulator.next_value()
            assert config.min_value <= value <= config.max_value

    def test_step_size(self):
        """Test that step size is respected."""
        config = SimulatorConfig(
            type="random_walk",
            min_value=0.0,
            max_value=100.0,
            step_size=5.0
        )
        simulator = RandomWalkSimulator(config)

        initial_value = simulator.current_value

        # Generate several values and check that changes are step_size
        for _ in range(20):
            new_value = simulator.next_value()
            # The change should be exactly +/- step_size (unless clamped to bounds)
            change = abs(new_value - simulator.current_value)
            if change > 0:  # If not at boundary
                assert change <= config.step_size


class TestSineWaveSimulator:
    """Test sine wave simulator."""

    def test_sine_wave_range(self):
        """Test that sine wave stays within expected range."""
        config = SimulatorConfig(
            type="sine",
            min_value=0.0,
            max_value=10.0,
            frequency=1.0
        )
        simulator = SineWaveSimulator(config)

        # Test over time to ensure full wave coverage
        for _ in range(100):
            value = simulator.next_value()
            assert config.min_value <= value <= config.max_value

    @patch('time.time')
    def test_sine_wave_pattern(self, mock_time):
        """Test sine wave pattern over time."""
        config = SimulatorConfig(
            type="sine",
            min_value=-1.0,
            max_value=1.0,
            frequency=1.0  # 1 Hz
        )

        # Mock time to control the sine wave
        mock_time.return_value = 0.0
        simulator = SineWaveSimulator(config)

        # At t=0, sin(0) = 0, so value should be center (0)
        value_0 = simulator.next_value()
        assert abs(value_0) < 0.01  # Close to 0

        # At t=0.25s, sin(π/2) = 1, so value should be max
        mock_time.return_value = 0.25
        value_quarter = simulator.next_value()
        assert value_quarter > 0.9  # Close to 1

    def test_reset_changes_start_time(self):
        """Test that reset updates the start time."""
        config = SimulatorConfig(type="sine", frequency=1.0)
        simulator = SineWaveSimulator(config)

        original_start = simulator.start_time
        simulator.reset()
        new_start = simulator.start_time

        # Start time should be updated (though might be very close)
        assert new_start >= original_start


class TestGaussianNoiseSimulator:
    """Test Gaussian noise simulator."""

    def test_gaussian_bounds(self):
        """Test that Gaussian noise respects bounds."""
        config = SimulatorConfig(
            type="gaussian",
            min_value=10.0,
            max_value=20.0,
            noise_std=1.0
        )
        simulator = GaussianNoiseSimulator(config)

        # Test many iterations
        for _ in range(100):
            value = simulator.next_value()
            assert config.min_value <= value <= config.max_value

    def test_gaussian_center(self):
        """Test that Gaussian noise centers around middle value."""
        config = SimulatorConfig(
            type="gaussian",
            min_value=0.0,
            max_value=20.0,
            noise_std=1.0
        )
        simulator = GaussianNoiseSimulator(config)

        # Generate many values and check they center around 10.0
        values = [simulator.next_value() for _ in range(1000)]
        mean_value = sum(values) / len(values)

        # Should be close to center value (10.0) with some tolerance
        assert abs(mean_value - 10.0) < 1.0

    def test_small_range_clamping(self):
        """Test behavior with very small range."""
        config = SimulatorConfig(
            type="gaussian",
            min_value=9.9,
            max_value=10.1,
            noise_std=5.0  # Large noise, small range
        )
        simulator = GaussianNoiseSimulator(config)

        # All values should be clamped to the small range
        for _ in range(50):
            value = simulator.next_value()
            assert 9.9 <= value <= 10.1


class TestSimulatorFactory:
    """Test simulator creation and configuration."""

    def test_all_simulator_types(self):
        """Test that all simulator types can be created."""
        simulators = [
            ("constant", ConstantSimulator),
            ("random_walk", RandomWalkSimulator),
            ("sine", SineWaveSimulator),
            ("gaussian", GaussianNoiseSimulator),
        ]

        for sim_type, sim_class in simulators:
            config = SimulatorConfig(type=sim_type)
            simulator = sim_class(config)
            assert isinstance(simulator, sim_class)
            assert simulator.config.type == sim_type

    def test_simulator_inheritance(self):
        """Test that all simulators inherit from base correctly."""
        from app.simulators.base import ValueSimulator

        config = SimulatorConfig()
        simulators = [
            ConstantSimulator(config),
            RandomWalkSimulator(config),
            SineWaveSimulator(config),
            GaussianNoiseSimulator(config),
        ]

        for simulator in simulators:
            assert isinstance(simulator, ValueSimulator)
            assert hasattr(simulator, 'next_value')
            assert hasattr(simulator, 'clamp')
            assert hasattr(simulator, 'reset')

    def test_clamp_function(self):
        """Test the clamping function."""
        config = SimulatorConfig(min_value=0.0, max_value=10.0)
        simulator = ConstantSimulator(config)

        # Test values within range
        assert simulator.clamp(5.0) == 5.0

        # Test values outside range
        assert simulator.clamp(-5.0) == 0.0
        assert simulator.clamp(15.0) == 10.0