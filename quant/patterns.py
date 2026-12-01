"""
quant/patterns.py

Candle-level pattern rules: bearish/bullish classification, doji exclusion,
the consecutive retracement run, and the engulfing confirmation candle.

Retracement runs stop at the first doji or candle in the other direction.
"""

from __future__ import annotations
import pandas as pd

DOJI_BODY_FRACTION = 0.1  # body smaller than 10% of the bar's range = doji, excluded


def candle_kind(o: float, c: float, h: float, l: float) -> str:
    """'bullish', 'bearish', or 'doji'."""
    rng = h - l
    if rng == 0:
        return "doji"
    if abs(c - o) < DOJI_BODY_FRACTION * rng:
        return "doji"
    return "bullish" if c > o else "bearish"


def retracement_run(
    df: pd.DataFrame, idx: int, want_kind: str
) -> tuple[int, float | None]:
    """Return the consecutive pre-confirmation run length and its extreme."""
    count = 0
    extreme = None
    for j in range(idx - 1, -1, -1):
        row = df.iloc[j]
        if candle_kind(row["open"], row["close"], row["high"], row["low"]) != want_kind:
            break
        count += 1
        price = row["low"] if want_kind == "bearish" else row["high"]
        extreme = price if extreme is None else (
            min(extreme, price) if want_kind == "bearish" else max(extreme, price)
        )
    return count, extreme


def is_confirmation(df: pd.DataFrame, idx: int, direction: str) -> bool:
    """
    Engulfing confirmation at bar idx.
    direction: 'buy' -> bullish engulfing, 'sell' -> bearish engulfing.
    """
    if idx - 1 < 0:
        return False
    cur, prev = df.iloc[idx], df.iloc[idx - 1]
    if direction == "buy":
        return (cur["close"] > cur["open"]
                and cur["open"] <= prev["close"]
                and cur["close"] >= prev["open"])
    else:
        return (cur["close"] < cur["open"]
                and cur["open"] >= prev["close"]
                and cur["close"] <= prev["open"])
