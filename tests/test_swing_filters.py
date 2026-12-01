import pandas as pd

from quant.patterns import retracement_run
from scripts.scan_setups import (
    has_swing_structure,
    pullback_retests_level,
)


def test_retracement_run_accepts_two_or_more_and_returns_full_run_extreme():
    df = pd.DataFrame(
        [
            (10.0, 10.2, 9.5, 9.6),
            (9.6, 9.8, 9.0, 9.2),
            (9.2, 10.0, 9.1, 9.9),
        ],
        columns=["open", "high", "low", "close"],
    )

    count, pullback_low = retracement_run(df, 2, "bearish")

    assert count == 2
    assert pullback_low == 9.0


def test_doji_breaks_the_retracement_run():
    df = pd.DataFrame(
        [
            (10.0, 10.2, 9.5, 9.6),
            (9.6, 9.8, 9.0, 9.2),
            (9.2, 9.8, 9.0, 9.18),
            (9.2, 10.0, 9.1, 9.9),
        ],
        columns=["open", "high", "low", "close"],
    )

    count, pullback_low = retracement_run(df, 3, "bearish")

    assert count == 0
    assert pullback_low is None


def test_swing_structure_uses_only_confirmed_pivots_before_cutoff():
    swings = [
        {"idx": 1, "kind": "low", "price": 1.00},
        {"idx": 2, "kind": "high", "price": 2.00},
        {"idx": 3, "kind": "low", "price": 1.10},
        {"idx": 4, "kind": "high", "price": 2.10},
        {"idx": 5, "kind": "low", "price": 1.05},
        {"idx": 6, "kind": "high", "price": 2.05},
    ]

    assert has_swing_structure(swings, cutoff_idx=4, direction="buy")
    assert not has_swing_structure(swings, cutoff_idx=5, direction="buy")
    assert not has_swing_structure(swings, cutoff_idx=4, direction="sell")

    down_swings = [
        {"idx": 1, "kind": "high", "price": 2.00},
        {"idx": 2, "kind": "low", "price": 1.00},
        {"idx": 3, "kind": "high", "price": 1.90},
        {"idx": 4, "kind": "low", "price": 0.90},
    ]
    assert has_swing_structure(down_swings, cutoff_idx=4, direction="sell")


def test_retest_must_be_near_the_level_without_crossing_it():
    assert pullback_retests_level("buy", 1.08, 1.00, 0.10)
    assert not pullback_retests_level("buy", 0.99, 1.00, 0.10)
    assert not pullback_retests_level("buy", 1.11, 1.00, 0.10)
    assert pullback_retests_level("sell", 1.92, 2.00, 0.10)
    assert not pullback_retests_level("sell", 2.01, 2.00, 0.10)
    assert not pullback_retests_level("sell", 1.89, 2.00, 0.10)
