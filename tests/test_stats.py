import pytest

from analysis.calibration import (
    bayes_threshold,
    best_threshold,
    ece,
    expected_cost,
    fit_platt,
    simulate_scores,
)
from analysis.power import achieved_power, mde, n_per_arm, paired_bootstrap_recall_diff


def test_sample_size_matches_textbook_value():
    # 0.65 -> 0.85, alpha 0.05, power 0.80: Fleiss formula gives 73 per arm
    assert n_per_arm(0.65, 0.85) == 73


def test_power_and_sample_size_are_inverses():
    n = n_per_arm(0.74, 0.80)
    assert achieved_power(0.74, 0.80, n) == pytest.approx(0.80, abs=0.01)


def test_mde_shrinks_with_more_data():
    assert mde(0.74, 2000) < mde(0.74, 500)


def test_paired_bootstrap_ci_contains_estimate_and_excludes_zero():
    ci = paired_bootstrap_recall_diff(358, 12, 70, 60, reps=2000)
    assert ci.estimate == pytest.approx(0.116)
    assert ci.low < ci.estimate < ci.high
    assert ci.low > 0


def test_bootstrap_is_reproducible():
    a = paired_bootstrap_recall_diff(358, 12, 70, 60, reps=500, seed=1)
    b = paired_bootstrap_recall_diff(358, 12, 70, 60, reps=500, seed=1)
    assert a == b


@pytest.fixture(scope="module")
def split():
    s, y = simulate_scores()  # same seeded set as the report
    h = len(y) // 2
    return s[:h], y[:h], s[h:], y[h:]


def test_platt_scaling_reduces_calibration_error(split):
    fs, fy, es, ey = split
    platt = fit_platt(fs, fy)
    assert ece([platt(x) for x in es], ey) < ece(es, ey) / 2


def test_bayes_threshold_is_near_optimal_after_calibration(split):
    fs, fy, es, ey = split
    platt = fit_platt(fs, fy)
    cal = [platt(x) for x in es]
    t = bayes_threshold(450, 30)
    assert t == pytest.approx(0.0625)
    _, best = best_threshold(cal, ey, 450, 30)
    # chosen from costs alone, without looking at labels: within 5% of the hindsight optimum
    assert expected_cost(cal, ey, t, 450, 30) <= best * 1.05
    assert expected_cost(cal, ey, 0.5, 450, 30) > best * 1.15
