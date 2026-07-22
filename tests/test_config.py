"""Tests for ReconciliationConfig."""

from backend.app.engine.config import ReconciliationConfig, ScoringWeights


def test_default_config_values() -> None:
    config = ReconciliationConfig()
    assert config.max_date_delta_days == 2
    assert config.match_threshold == 70.0
    assert config.report_currency == "USD"
    assert config.scoring_weights.amount_exact == 60.0
    assert config.scoring_weights.max_score == 105.0


def test_config_is_frozen() -> None:
    config = ReconciliationConfig()
    try:
        config.match_threshold = 50.0  # type: ignore[misc]
        raise AssertionError("Expected FrozenInstanceError")
    except AttributeError:
        pass


def test_config_from_dict() -> None:
    data = {
        "match_threshold": 80.0,
        "max_date_delta_days": 3,
        "report_currency": "KES",
        "scoring_weights": {
            "amount_exact": 50.0,
            "reference_exact": 30.0,
        },
    }
    config = ReconciliationConfig.from_dict(data)
    assert config.match_threshold == 80.0
    assert config.max_date_delta_days == 3
    assert config.report_currency == "KES"
    assert config.scoring_weights.amount_exact == 50.0
    assert config.scoring_weights.reference_exact == 30.0
    # Unspecified weights keep defaults
    assert config.scoring_weights.date_exact == 15.0


def test_config_from_dict_ignores_unknown_keys() -> None:
    data = {"unknown_future_key": "should not break", "match_threshold": 75.0}
    config = ReconciliationConfig.from_dict(data)
    assert config.match_threshold == 75.0


def test_scoring_weights_max_score() -> None:
    weights = ScoringWeights(
        amount_exact=100.0,
        reference_exact=50.0,
        date_exact=25.0,
        date_window=10.0,
        description_exact=15.0,
    )
    # max_score excludes date_window (mutually exclusive with date_exact)
    assert weights.max_score == 190.0
