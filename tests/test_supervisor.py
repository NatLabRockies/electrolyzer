"""Tests for the decision controller's power allocation policies."""

from pathlib import Path

import numpy as np
import pytest

from electrolyzer.simulation.supervisor import Supervisor
from electrolyzer.tools.validation import load_modeling_yaml


@pytest.fixture
def supervisor():
    """Build a controller using the standard seven-stack fixture."""
    path = Path(__file__).parent / "inputs" / "test_modeling_options.yaml"
    options = load_modeling_yaml(str(path))
    return Supervisor.from_dict(options["electrolyzer"])


@pytest.mark.parametrize(
    "even, baseline, extra, expected",
    [
        (True, False, 0, [0, 0, 0]),
        (True, False, 1.5, [0.5, 0.5, 0.5]),
        (False, True, 1.5, [0.5, 0.5, 0.5]),
        (False, False, 1.5, [1, 0.5, 0]),
        (False, False, 0, [0, 0, 0]),
        (False, False, 1, [1, 0, 0]),
        (False, False, 3, [1, 1, 1]),
        (False, False, 4, [1, 1, 1]),
        (True, False, 4, [1, 1, 1]),
    ],
)
def test_distribute_power(supervisor, even, baseline, extra, expected):
    """Allocate spare power in units of one stack's headroom."""
    supervisor.even_dist = even
    supervisor.baseline = baseline
    active = np.array([0, 1, 0, 1, 1, 0, 0], dtype=float)
    supervisor.active = active.copy()
    minimum = supervisor.stack_min_power
    headroom = supervisor.stack_rating - minimum
    power = supervisor.distribute_power(3 * minimum + extra * headroom)
    target = np.zeros_like(active)
    target[active == 1] = minimum + np.array(expected) * headroom
    np.testing.assert_allclose(power, target)
    np.testing.assert_array_equal(supervisor.active, active)


@pytest.mark.parametrize("even", [True, False])
def test_no_active_stacks(supervisor, even):
    """An empty dispatch leaves the input power unallocated."""
    supervisor.even_dist = even
    supervisor.baseline = False
    supervisor.active.fill(0)
    power = supervisor.distribute_power(supervisor.stack_rating)
    np.testing.assert_array_equal(power, np.zeros(supervisor.n_stacks))


def test_no_headroom(supervisor, monkeypatch):
    """Stacks at their rating cannot accept more power."""
    supervisor.even_dist = False
    supervisor.baseline = False
    supervisor.active.fill(1)
    monkeypatch.setattr(supervisor, "stack_min_power", supervisor.stack_rating)
    available = (supervisor.n_stacks + 1) * supervisor.stack_rating
    power = supervisor.distribute_power(available)
    np.testing.assert_array_equal(power, supervisor.active * supervisor.stack_rating)


@pytest.mark.parametrize("even", [True, False])
def test_insufficient_power(supervisor, even):
    """Preserve how each policy handles a shortfall after activation."""
    supervisor.even_dist = even
    supervisor.baseline = False
    supervisor.active.fill(1)
    minimum = supervisor.stack_min_power
    power = supervisor.distribute_power(supervisor.n_stacks * minimum / 2)
    expected = minimum / 2 if even else minimum
    np.testing.assert_allclose(power, np.full(supervisor.n_stacks, expected))
