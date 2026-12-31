"""Normalize ERPNext financial report rows into typed source facts."""

from datetime import date, datetime
from decimal import Decimal
from math import isfinite
from typing import Any, Dict, List, Optional, Tuple

FINANCIAL_REPORT_FIELDS = {
    "Balance Sheet": ("total",),
    "Profit and Loss Statement": ("total",),
}


def _as_text(value: Any) -> Optional[str]:
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    if isinstance(value, str) and value.strip():
        return value
    return None


def _as_time(value: Any) -> Optional[str]:
    text = _as_text(value)
    if text is None:
        return None
    try:
        return date.fromisoformat(text).isoformat()
    except ValueError:
        try:
            normalized = text.replace("Z", "+00:00")
            return datetime.fromisoformat(normalized).isoformat()
        except ValueError:
            return None


def _as_number(value: Any) -> Optional[float]:
    if isinstance(value, bool) or not isinstance(value, (int, float, Decimal)):
        return None
    try:
        number = float(value)
    except (OverflowError, ValueError):
        return None
    return number if isfinite(number) else None


def normalize_financial_report_rows(
    rows: Any,
    value_fields: Tuple[str, ...],
    currency: Optional[str],
    as_of: str,
) -> List[Dict[str, Any]]:
    """Return records with numeric values and their source provenance."""
    facts: List[Dict[str, Any]] = []
    if not isinstance(rows, list):
        return facts

    for row in rows:
        if not isinstance(row, dict):
            continue

        source_id = _as_text(
            row.get("name") or row.get("account") or row.get("account_name")
        )
        unit = _as_text(row.get("currency") or row.get("unit") or currency)
        observed_at = _as_time(
            row.get("as_of")
            or row.get("budget_end_date")
            or row.get("posting_date")
            or row.get("date")
            or as_of
        )
        value = None
        for value_field in value_fields:
            value = _as_number(row.get(value_field))
            if value is not None:
                break
        provenance = (value, source_id, unit, observed_at)
        missing = any(item is None for item in provenance)

        facts.append(
            {
                "source_id": source_id,
                "value": None if missing else value,
                "unit": unit,
                "as_of": observed_at,
                "missing": missing,
            }
        )

    return facts
