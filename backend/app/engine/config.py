"""Reconciliation configuration — weights, thresholds, and optional modules.

``MatchFeatures`` is the UI/CLI toggle surface: each flag is an independent
module the product can enable without forking the engine.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any, Literal


@dataclass(frozen=True)
class ScoringWeights:
    """Point values awarded for each evidence type during candidate scoring.

    The maximum possible score is the sum of the strongest non-overlapping
    evidence path (exact reference + exact date + exact description).
    Cross-field bank-narration hints are alternate paths, not additive on top
    of exact reference.
    """

    amount_exact: float = 60.0
    reference_exact: float = 25.0
    date_exact: float = 15.0
    date_window: float = 10.0
    description_exact: float = 5.0
    ref_in_bank_description: float = 20.0
    description_partial: float = 10.0

    @property
    def max_score(self) -> float:
        """Theoretical maximum when all primary exact evidence types match."""
        return (
            self.amount_exact
            + self.reference_exact
            + self.date_exact
            + self.description_exact
        )


@dataclass(frozen=True)
class ResidualMatchPolicy:
    """Soft residual pass over leftovers after primary analysis.

    Gates (all required when the module is enabled):
      - ≥ ``min_shared_tokens`` meaningful shared words
      - date gap ≤ ``max_date_delta_days``
      - absolute amount variance ≤ ``max_amount_variance``
    """

    max_date_delta_days: int = 7
    max_amount_variance: Decimal = Decimal("5.00")
    min_shared_tokens: int = 2
    base_score: float = 72.0
    token_bonus: float = 2.0
    date_bonus_per_day_close: float = 1.0
    amount_bonus_per_unit_close: float = 1.0


@dataclass(frozen=True)
class OrderConflictPolicy:
    """Lower-confidence handling for sequence-crossing matched pairs."""

    score_penalty: float = 15.0
    score_floor: float = 55.0
    # Keep as MATCHED when true (user intent); otherwise may fall to REVIEW.
    force_matched: bool = True


@dataclass(frozen=True)
class MatchFeatures:
    """Optional engine modules — map 1:1 to UI checkboxes / CLI flags."""

    enable_cross_field_text: bool = True
    enable_order_conflict_match: bool = True
    enable_residual_soft_match: bool = True


@dataclass(frozen=True)
class ReconciliationConfig:
    """Top-level configuration for a reconciliation run."""

    scoring_weights: ScoringWeights = field(default_factory=ScoringWeights)
    max_date_delta_days: int = 2
    match_threshold: float = 70.0
    review_amount_tolerance: float = 0.10
    report_title: str = "ReconSmart Reconciliation Report"
    report_currency: str = "USD"
    reconciliation_mode: Literal["SCORING", "DETERMINISTIC"] = "SCORING"
    features: MatchFeatures = field(default_factory=MatchFeatures)
    residual: ResidualMatchPolicy = field(default_factory=ResidualMatchPolicy)
    order_conflict: OrderConflictPolicy = field(default_factory=OrderConflictPolicy)

    @staticmethod
    def from_dict(data: dict[str, Any]) -> ReconciliationConfig:
        """Build a config from a plain dictionary (e.g. parsed YAML/JSON)."""
        weights_data = data.get("scoring_weights", {})
        weights = ScoringWeights(
            amount_exact=float(weights_data.get("amount_exact", 60.0)),
            reference_exact=float(weights_data.get("reference_exact", 25.0)),
            date_exact=float(weights_data.get("date_exact", 15.0)),
            date_window=float(weights_data.get("date_window", 10.0)),
            description_exact=float(weights_data.get("description_exact", 5.0)),
            ref_in_bank_description=float(weights_data.get("ref_in_bank_description", 20.0)),
            description_partial=float(weights_data.get("description_partial", 10.0)),
        )
        mode = str(data.get("reconciliation_mode", "SCORING")).upper()
        if mode not in {"SCORING", "DETERMINISTIC"}:
            raise ValueError("reconciliation_mode must be 'SCORING' or 'DETERMINISTIC'")

        features_data = data.get("features", {})
        features = MatchFeatures(
            enable_cross_field_text=bool(
                features_data.get("enable_cross_field_text", True)
            ),
            enable_order_conflict_match=bool(
                features_data.get("enable_order_conflict_match", True)
            ),
            enable_residual_soft_match=bool(
                features_data.get("enable_residual_soft_match", True)
            ),
        )

        residual_data = data.get("residual", {})
        residual = ResidualMatchPolicy(
            max_date_delta_days=int(residual_data.get("max_date_delta_days", 7)),
            max_amount_variance=Decimal(
                str(residual_data.get("max_amount_variance", "5.00"))
            ),
            min_shared_tokens=int(residual_data.get("min_shared_tokens", 2)),
            base_score=float(residual_data.get("base_score", 72.0)),
            token_bonus=float(residual_data.get("token_bonus", 2.0)),
            date_bonus_per_day_close=float(
                residual_data.get("date_bonus_per_day_close", 1.0)
            ),
            amount_bonus_per_unit_close=float(
                residual_data.get("amount_bonus_per_unit_close", 1.0)
            ),
        )

        oc_data = data.get("order_conflict", {})
        order_conflict = OrderConflictPolicy(
            score_penalty=float(oc_data.get("score_penalty", 15.0)),
            score_floor=float(oc_data.get("score_floor", 55.0)),
            force_matched=bool(oc_data.get("force_matched", True)),
        )

        return ReconciliationConfig(
            scoring_weights=weights,
            max_date_delta_days=int(data.get("max_date_delta_days", 2)),
            match_threshold=float(data.get("match_threshold", 70.0)),
            review_amount_tolerance=float(data.get("review_amount_tolerance", 0.10)),
            report_title=str(data.get("report_title", "ReconSmart Reconciliation Report")),
            report_currency=str(data.get("report_currency", "USD")),
            reconciliation_mode=mode,  # type: ignore[arg-type]
            features=features,
            residual=residual,
            order_conflict=order_conflict,
        )

    def to_audit_dict(self) -> dict[str, object]:
        """Flat serialisation for audit trails and UI feature panels."""
        return {
            "reconciliation_mode": self.reconciliation_mode,
            "max_date_delta_days": self.max_date_delta_days,
            "match_threshold": self.match_threshold,
            "report_title": self.report_title,
            "report_currency": self.report_currency,
            "features": {
                "enable_cross_field_text": self.features.enable_cross_field_text,
                "enable_order_conflict_match": self.features.enable_order_conflict_match,
                "enable_residual_soft_match": self.features.enable_residual_soft_match,
            },
            "residual": {
                "max_date_delta_days": self.residual.max_date_delta_days,
                "max_amount_variance": str(self.residual.max_amount_variance),
                "min_shared_tokens": self.residual.min_shared_tokens,
                "base_score": self.residual.base_score,
            },
            "order_conflict": {
                "score_penalty": self.order_conflict.score_penalty,
                "score_floor": self.order_conflict.score_floor,
                "force_matched": self.order_conflict.force_matched,
            },
            "scoring_weights": {
                "amount_exact": self.scoring_weights.amount_exact,
                "reference_exact": self.scoring_weights.reference_exact,
                "date_exact": self.scoring_weights.date_exact,
                "date_window": self.scoring_weights.date_window,
                "description_exact": self.scoring_weights.description_exact,
                "ref_in_bank_description": self.scoring_weights.ref_in_bank_description,
                "description_partial": self.scoring_weights.description_partial,
            },
        }
