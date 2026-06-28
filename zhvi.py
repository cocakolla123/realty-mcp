"""ZHVI-based home valuation logic.

Ported and generalized from the Housing Market Analyzer & Deal Evaluation Engine.
Estimates a property's current fair-market value by indexing its last sale price
to the Zillow Home Value Index (ZHVI) appreciation for its ZIP (preferred) or
city (fallback), using local monthly ZHVI time-series data.

No external API keys required: all computation runs against data/housing_data.json.
"""

import json
import os
from functools import lru_cache
from typing import Optional

# Allow the data path to be overridden via env var; default to ./data/housing_data.json
DATA_FILE = os.environ.get(
    "REALTY_DATA_FILE",
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "housing_data.json"),
)

# City-level ZHVI dataset key inside housing_data.json
_CITY_DATASET_KEY = "all_sfrcondo_middle"


@lru_cache(maxsize=1)
def load_data() -> Optional[dict]:
    """Load and cache the ZHVI dataset. Returns None if the file is missing."""
    if not os.path.exists(DATA_FILE):
        return None
    with open(DATA_FILE) as f:
        return json.load(f)


def get_city_series(city_name: str):
    """Return (matched_label, monthlySeries) for a city via substring match.

    Mirrors the original engine: case-insensitive substring match against the
    city-level dataset, no Austin fallback (callers decide how to handle misses).
    """
    data = load_data()
    if not data:
        return None, None
    dataset = data.get(_CITY_DATASET_KEY, {})
    city_lower = (city_name or "").lower().strip()
    if not city_lower:
        return None, None
    for key in dataset:
        if city_lower in key.lower():
            return key, dataset[key].get("monthlySeries", [])
    return None, None


def get_zip_series(zip_code: str):
    """Return (label, monthlySeries) for a ZIP code, or (None, None) if absent."""
    data = load_data()
    if not data:
        return None, None
    entry = data.get("zip_zhvi", {}).get((zip_code or "").strip())
    if not entry:
        return None, None
    label = f"{zip_code} ({entry.get('city', '')})".strip()
    return label, entry.get("monthlySeries", [])


def zhvi_ratio(series, sold_date: str) -> Optional[float]:
    """Appreciation ratio = current ZHVI / ZHVI at the sale month.

    Walks the monthly series to find the last data point at or before the sale
    month (YYYY-MM), then divides the latest ZHVI by that value. Faithful to the
    original engine's logic.
    """
    if not series or not sold_date:
        return None
    sold_ym = sold_date[:7]
    sold_zhvi = None
    for point in series:
        if point["date"][:7] <= sold_ym:
            sold_zhvi = point["price"]
        else:
            break
    if not sold_zhvi:
        sold_zhvi = series[0]["price"] if series else None
    current_zhvi = series[-1]["price"] if series else None
    if not sold_zhvi or not current_zhvi:
        return None
    return current_zhvi / sold_zhvi


def estimate_value(
    sold_price: float,
    sold_date: str,
    zip_code: Optional[str] = None,
    city_name: Optional[str] = None,
) -> Optional[dict]:
    """Estimate current fair-market value from a past sale.

    Tries ZIP-level ZHVI first, then city-level. Returns a detailed dict so
    callers can show the basis, or None if no ZHVI series matched.
    """
    if not sold_price or not sold_date:
        return None

    basis_label, basis_level, series = None, None, None

    if zip_code:
        label, zip_series = get_zip_series(zip_code)
        if zip_series:
            basis_label, basis_level, series = label, "zip", zip_series

    if series is None and city_name:
        label, city_series = get_city_series(city_name)
        if city_series:
            basis_label, basis_level, series = label, "city", city_series

    if series is None:
        return None

    ratio = zhvi_ratio(series, sold_date)
    if ratio is None:
        return None

    sold_ym = sold_date[:7]
    sold_zhvi = None
    for point in series:
        if point["date"][:7] <= sold_ym:
            sold_zhvi = point["price"]
        else:
            break
    if not sold_zhvi and series:
        sold_zhvi = series[0]["price"]

    return {
        "estimated_value": round(sold_price * ratio),
        "appreciation_ratio": round(ratio, 4),
        "sold_price": sold_price,
        "sold_date": sold_date,
        "basis_label": basis_label,
        "basis_level": basis_level,  # "zip" or "city"
        "sold_zhvi": sold_zhvi,
        "current_zhvi": series[-1]["price"] if series else None,
        "current_zhvi_date": series[-1]["date"] if series else None,
    }


def market_summary(zip_code: Optional[str] = None, city_name: Optional[str] = None) -> Optional[dict]:
    """Current value, year-over-year change, and trend for a ZIP or city."""
    label, level, series = None, None, None
    if zip_code:
        label, series = get_zip_series(zip_code)
        level = "zip"
    if series is None and city_name:
        label, series = get_city_series(city_name)
        level = "city"
    if not series:
        return None

    current = series[-1]
    # Year-over-year: 12 months back if available, else earliest point.
    prior = series[-13] if len(series) >= 13 else series[0]
    change = current["price"] - prior["price"]
    pct = (change / prior["price"] * 100) if prior["price"] else None

    return {
        "market": label,
        "level": level,
        "current_value": current["price"],
        "current_date": current["date"],
        "year_ago_value": prior["price"],
        "year_ago_date": prior["date"],
        "yoy_change": change,
        "yoy_change_pct": round(pct, 2) if pct is not None else None,
        "history_months": len(series),
        "series_start": series[0]["date"],
    }


def list_markets() -> dict:
    """Return all available city and ZIP markets in the dataset."""
    data = load_data()
    if not data:
        return {"cities": [], "zips": []}
    cities = sorted(data.get(_CITY_DATASET_KEY, {}).keys())
    zip_data = data.get("zip_zhvi", {})
    zips = [
        {"zip": z, "city": entry.get("city", ""), "county": entry.get("county", "")}
        for z, entry in sorted(zip_data.items())
    ]
    return {"cities": cities, "zips": zips}
