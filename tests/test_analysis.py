import json
from pathlib import Path

import pytest

from analysis.abtest import load_arms, two_proportion_test
from analysis.fairness import flagged, load_regions
from analysis.monitoring import diagnose, load_weekly

DATA = Path(__file__).resolve().parent.parent / "data"


@pytest.fixture(scope="module")
def weekly():
    return load_weekly(DATA / "weekly_metrics.csv")


def test_review_signal_precedes_psi_threshold(weekly):
    dx = diagnose(weekly)
    assert dx.earliest_review_week == 6
    assert dx.psi_threshold_week == 9
    assert "wrongful_decline_rate" in dx.breaches_at_earliest


def test_baseline_weeks_raise_no_signal(weekly):
    dx = diagnose(weekly[:5] + weekly[:5], baseline_weeks=5)
    assert dx.earliest_review_week is None


def test_two_proportion_test_known_values():
    t = two_proportion_test(370, 500, 428, 500)
    assert t.diff == pytest.approx(0.116)
    assert t.z == pytest.approx(4.57, abs=0.01)
    assert t.p_value < 1e-5
    assert t.ci_low > 0


def test_ab_arms_and_cost():
    cfg = json.loads((DATA / "ab_test.json").read_text())
    arms = load_arms(cfg)
    champ, chall = arms["champion"], arms["challenger"]
    assert champ.recall == pytest.approx(0.74)
    assert chall.precision == pytest.approx(428 / 1108)
    assert champ.net_cost(450, 30) == 130 * 450 + 1134 * 30
    assert chall.net_cost(450, 30) < champ.net_cost(450, 30)
    assert chall.p95_ms > cfg["sla_p95_ms"]


def test_fairness_flags_west_only():
    rates = load_regions(DATA / "fairness_by_region.csv")
    assert [r.region for r in flagged(rates)] == ["West"]


def test_paired_outcomes_are_consistent_with_arms():
    cfg = json.loads((DATA / "ab_test.json").read_text())
    p = cfg["paired_fraud_outcomes"]
    assert sum(p.values()) == cfg["n_fraud"]
    assert p["both_caught"] + p["champion_only"] == cfg["arms"]["champion"]["tp"]
    assert p["both_caught"] + p["challenger_only"] == cfg["arms"]["challenger"]["tp"]
