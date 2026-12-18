"""Pure domain helpers for Indian B2B sales math, INR formatting, GST quotes, and validation."""

from __future__ import annotations

import re
from datetime import date
from typing import Any

STAGE_ORDER = ("Lead", "Qualified", "Proposal", "Negotiation", "Closed Won", "Closed Lost")

STAGE_DEFAULT_PROBABILITY = {
    "Lead": 15,
    "Qualified": 35,
    "Proposal": 60,
    "Negotiation": 80,
    "Closed Won": 100,
    "Closed Lost": 0,
}

ISO_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def format_inr(amount: float | int, *, compact: bool = False) -> str:
    """Format a number in Indian Rupees with standard lakh/crore grouping."""
    value = float(amount)
    negative = value < 0
    abs_val = abs(value)
    sign = "-" if negative else ""

    if compact:
        if abs_val >= 10_000_000:
            return f"{sign}₹{abs_val / 10_000_000:.2f} Cr"
        if abs_val >= 100_000:
            return f"{sign}₹{abs_val / 100_000:.2f} L"

    rounded = round(abs_val)
    digits = str(rounded)
    if len(digits) <= 3:
        grouped = digits
    else:
        last_three = digits[-3:]
        rest = digits[:-3]
        chunks: list[str] = []
        while len(rest) > 2:
            chunks.append(rest[-2:])
            rest = rest[:-2]
        if rest:
            chunks.append(rest)
        chunks.reverse()
        grouped = f"{','.join(chunks)},{last_three}"
    return f"{sign}₹{grouped}"


def clamp_probability(stage: str, probability: int | float | None = None) -> int:
    """Clamp win probability to valid bounds while enforcing closed-stage overrides."""
    if stage == "Closed Won":
        return 100
    if stage == "Closed Lost":
        return 0
    if probability is None:
        return STAGE_DEFAULT_PROBABILITY.get(stage, 15)
    try:
        numeric = round(float(probability))
    except (TypeError, ValueError):
        return STAGE_DEFAULT_PROBABILITY.get(stage, 15)
    return max(0, min(100, numeric))


def calculate_gst_breakdown(subtotal: float | int, gst_rate_pct: float | int = 18) -> dict[str, Any]:
    """Compute subtotal, GST tax amount, and total payable in INR."""
    clean_subtotal = max(0.0, float(subtotal))
    clean_rate = max(0.0, min(28.0, float(gst_rate_pct)))
    gst_amount = round(clean_subtotal * (clean_rate / 100.0))
    total = round(clean_subtotal + gst_amount)
    return {
        "subtotal": round(clean_subtotal),
        "gst_rate_pct": clean_rate,
        "gst_amount": gst_amount,
        "total_payable": total,
        "formatted": {
            "subtotal": format_inr(clean_subtotal),
            "gst_amount": format_inr(gst_amount),
            "total_payable": format_inr(total),
        },
    }


def compute_pipeline_summary(deals: list[dict[str, Any]]) -> dict[str, Any]:
    """Aggregate open pipeline, weighted forecast, closed-won, and closed-lost totals."""
    open_value = 0.0
    weighted_forecast = 0.0
    won_value = 0.0
    lost_value = 0.0
    open_count = 0
    won_count = 0
    lost_count = 0

    for deal in deals:
        stage = str(deal.get("stage", "Lead"))
        amount = float(deal.get("amount") or 0)
        probability = clamp_probability(stage, deal.get("probability"))
        if stage == "Closed Won":
            won_value += amount
            won_count += 1
        elif stage == "Closed Lost":
            lost_value += amount
            lost_count += 1
        else:
            open_value += amount
            weighted_forecast += amount * (probability / 100.0)
            open_count += 1

    return {
        "open_value": round(open_value),
        "weighted_forecast": round(weighted_forecast),
        "won_value": round(won_value),
        "lost_value": round(lost_value),
        "open_count": open_count,
        "won_count": won_count,
        "lost_count": lost_count,
        "total_deals": len(deals),
        "open_formatted": format_inr(open_value, compact=True),
        "forecast_formatted": format_inr(weighted_forecast, compact=True),
        "won_formatted": format_inr(won_value, compact=True),
    }


def is_valid_iso_date(value: str | None) -> bool:
    """Validate strict YYYY-MM-DD calendar date strings."""
    if not value or not ISO_DATE_RE.match(value):
        return False
    try:
        date.fromisoformat(value)
        return True
    except ValueError:
        return False


def is_valid_email(value: str | None) -> bool:
    """Validate basic email formatting."""
    if not value:
        return True
    return bool(EMAIL_RE.match(value.strip()))
