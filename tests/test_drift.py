import random

import pytest

from analysis.abtest import mcnemar_test
from analysis.drift import bin_shares, psi, quantile_edges


def sample(mu, n=5000, seed=0):
    rng = random.Random(seed)
    return [rng.gauss(mu, 1.0) for _ in range(n)]


def test_identical_distributions_have_near_zero_psi():
    assert psi(sample(0, seed=1), sample(0, seed=2)) < 0.02


def test_psi_grows_with_shift():
    ref = sample(0, seed=1)
    small, large = psi(ref, sample(0.3, seed=2)), psi(ref, sample(1.0, seed=3))
    assert 0.05 < small < 0.20
    assert large >= 0.20
    assert large > small


def test_quantile_bins_hold_equal_reference_mass():
    ref = sample(0)
    shares = bin_shares(ref, quantile_edges(ref, 10))
    assert all(s == pytest.approx(0.1, abs=0.01) for s in shares)


def test_psi_rejects_bad_input():
    with pytest.raises(ValueError):
        quantile_edges([], 10)
    with pytest.raises(ValueError):
        quantile_edges([1, 2, 3], 1)


def test_mcnemar_matches_hand_calculation():
    # 70 fraud cases only the challenger caught, 12 only the champion caught
    r = mcnemar_test(b=12, c=70)
    assert r.chi2 == pytest.approx((58 - 1) ** 2 / 82)
    assert r.p_value < 1e-9


def test_mcnemar_no_discordant_pairs():
    assert mcnemar_test(0, 0).p_value == 1.0
