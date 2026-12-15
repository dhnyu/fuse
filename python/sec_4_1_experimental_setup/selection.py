from decimal import Decimal
from typing import Mapping, Any


def _binary64_decimal(value: float) -> Decimal:
    return Decimal.from_float(value)


def evaluate_selection_candidate(
    candidate: Mapping[str, Any], best: Mapping[str, Any] | None, tolerance: float
) -> tuple[bool, str]:
    """Apply the canonical V2-C candidate ordering for replay/import adapters."""
    if best is None:
        return True, "retrieval_loss_improved"
    loss = _binary64_decimal(candidate["validation_retrieval_loss"])
    best_loss = _binary64_decimal(best["validation_retrieval_loss"])
    equivalent = abs(loss - best_loss) < _binary64_decimal(tolerance)
    if not equivalent:
        return (
            loss < best_loss,
            "retrieval_loss_improved" if loss < best_loss else "retrieval_loss_not_improved",
        )
    margin = _binary64_decimal(candidate["mean_source_separation_margin"])
    best_margin = _binary64_decimal(best["mean_source_separation_margin"])
    if margin > best_margin:
        return True, "equivalent_loss_margin_improved"
    if margin < best_margin:
        return False, "equivalent_loss_margin_not_improved"
    earlier = candidate["completed_epoch"] < best["completed_epoch"]
    return earlier, (
        "equivalent_loss_earlier_epoch_improved" if earlier else "equivalent_loss_earlier_epoch_retained"
    )


def qualifies_patience_reset(
    candidate: Mapping[str, Any], previous_best: Mapping[str, Any] | None, tolerance: float
) -> bool:
    """Return whether the dissertation's primary-loss patience rule resets."""

    if previous_best is None:
        return True
    improvement = _binary64_decimal(previous_best["validation_retrieval_loss"]) - _binary64_decimal(
        candidate["validation_retrieval_loss"]
    )
    return improvement >= _binary64_decimal(tolerance)
