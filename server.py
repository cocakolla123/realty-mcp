"""realty_mcp — MCP server exposing a ZHVI-based real-estate deal-evaluation engine.

Lets any MCP client (Claude Desktop, etc.) estimate a home's current fair-market
value, judge whether an asking price is a good deal, and explore local market
trends — powered by local Zillow Home Value Index (ZHVI) data, no API keys needed.

Run (stdio): python server.py
"""

import json
from enum import Enum
from typing import Annotated, Optional

from mcp.server.fastmcp import FastMCP
from pydantic import Field

import zhvi

mcp = FastMCP("realty_mcp")

_DATE_PATTERN = r"^\d{4}-\d{2}(-\d{2})?$"


class ResponseFormat(str, Enum):
    MARKDOWN = "markdown"
    JSON = "json"


def _no_data_msg() -> str:
    return (
        "Error: ZHVI dataset not found. Set REALTY_DATA_FILE to the path of "
        "housing_data.json, or place it at ./data/housing_data.json."
    )


def _no_match_msg(zip_code, city_name) -> str:
    where = f"ZIP '{zip_code}'" if zip_code else f"city '{city_name}'"
    return (
        f"Error: no ZHVI series found for {where}. "
        "Call realty_list_markets to see covered cities and ZIP codes "
        "(coverage is the Austin, TX metro)."
    )


# --------------------------------------------------------------------------- #
# Tool 1: estimate current value                                              #
# --------------------------------------------------------------------------- #
@mcp.tool(
    name="realty_estimate_value",
    annotations={"title": "Estimate Current Home Value", "readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False},
)
async def realty_estimate_value(
    sold_price: Annotated[float, Field(description="Last known sale price in USD (e.g., 415000)", gt=0)],
    sold_date: Annotated[str, Field(description="Date of that sale, 'YYYY-MM-DD' or 'YYYY-MM' (e.g., '2021-06-15')", pattern=_DATE_PATTERN)],
    zip_code: Annotated[Optional[str], Field(description="5-digit ZIP code, preferred for accuracy (e.g., '78660')")] = None,
    city: Annotated[Optional[str], Field(description="City name, used if ZIP is missing or unmatched (e.g., 'Round Rock')")] = None,
    response_format: Annotated[ResponseFormat, Field(description="'markdown' for human-readable or 'json' for machine-readable")] = ResponseFormat.MARKDOWN,
) -> str:
    """Estimate a property's current fair-market value from its last sale price.

    Indexes the sale price to local ZHVI appreciation for the property's ZIP
    (preferred) or city (fallback). Provide at least one of zip_code or city.
    """
    if zhvi.load_data() is None:
        return _no_data_msg()
    if not zip_code and not city:
        return "Error: provide at least one of 'zip_code' or 'city'."

    result = zhvi.estimate_value(sold_price, sold_date, zip_code, city)
    if result is None:
        return _no_match_msg(zip_code, city)

    if response_format == ResponseFormat.JSON:
        return json.dumps(result, indent=2)

    appreciation = (result["appreciation_ratio"] - 1) * 100
    return (
        f"## Estimated Value: ${result['estimated_value']:,}\n\n"
        f"- Based on last sale of ${int(result['sold_price']):,} on {result['sold_date']}\n"
        f"- ZHVI basis: {result['basis_label']} ({result['basis_level']}-level)\n"
        f"- Area appreciation since sale: {appreciation:+.1f}% "
        f"(index {result['sold_zhvi']:,} -> {result['current_zhvi']:,} as of {result['current_zhvi_date']})"
    )


# --------------------------------------------------------------------------- #
# Tool 2: evaluate a deal (headline workflow tool)                            #
# --------------------------------------------------------------------------- #
@mcp.tool(
    name="realty_evaluate_deal",
    annotations={"title": "Evaluate Whether a Listing Is a Good Deal", "readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False},
)
async def realty_evaluate_deal(
    asking_price: Annotated[float, Field(description="Current asking/list price in USD (e.g., 525000)", gt=0)],
    last_sold_price: Annotated[float, Field(description="Most recent sale price in USD (e.g., 415000)", gt=0)],
    last_sold_date: Annotated[str, Field(description="Date of the last sale, 'YYYY-MM-DD' or 'YYYY-MM'", pattern=_DATE_PATTERN)],
    zip_code: Annotated[Optional[str], Field(description="5-digit ZIP code, preferred (e.g., '78660')")] = None,
    city: Annotated[Optional[str], Field(description="City name, used if ZIP is missing or unmatched")] = None,
    threshold_pct: Annotated[float, Field(description="Percent band around fair value for the 'fairly priced' verdict", ge=0, le=50)] = 5.0,
    response_format: Annotated[ResponseFormat, Field(description="'markdown' or 'json'")] = ResponseFormat.MARKDOWN,
) -> str:
    """Judge whether an asking price is under-, fairly, or over-priced.

    Estimates current fair-market value from the last sale (via ZHVI), compares
    the asking price against it, and returns a verdict with the spread. Provide
    at least one of zip_code or city.
    """
    if zhvi.load_data() is None:
        return _no_data_msg()
    if not zip_code and not city:
        return "Error: provide at least one of 'zip_code' or 'city'."

    est = zhvi.estimate_value(last_sold_price, last_sold_date, zip_code, city)
    if est is None:
        return _no_match_msg(zip_code, city)

    fair = est["estimated_value"]
    delta = asking_price - fair
    pct = (delta / fair * 100) if fair else 0.0

    if pct <= -threshold_pct:
        verdict = "Undervalued"
    elif pct >= threshold_pct:
        verdict = "Overpriced"
    else:
        verdict = "Fairly priced"

    payload = {
        "verdict": verdict,
        "asking_price": asking_price,
        "estimated_fair_value": fair,
        "spread": round(delta),
        "spread_pct": round(pct, 2),
        "threshold_pct": threshold_pct,
        "basis_label": est["basis_label"],
        "basis_level": est["basis_level"],
        "last_sold_price": last_sold_price,
        "last_sold_date": last_sold_date,
    }
    if response_format == ResponseFormat.JSON:
        return json.dumps(payload, indent=2)

    direction = "below" if delta < 0 else "above"
    return (
        f"## Verdict: {verdict}\n\n"
        f"- Asking: ${int(asking_price):,}\n"
        f"- Estimated fair value: ${fair:,}\n"
        f"- Asking is ${abs(round(delta)):,} ({abs(pct):.1f}%) {direction} fair value\n"
        f"- Basis: {est['basis_label']} ({est['basis_level']}-level ZHVI), "
        f"last sale ${int(last_sold_price):,} on {last_sold_date}"
    )


# --------------------------------------------------------------------------- #
# Tool 3: market trends                                                        #
# --------------------------------------------------------------------------- #
@mcp.tool(
    name="realty_market_trends",
    annotations={"title": "Get Market Trend for a ZIP or City", "readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False},
)
async def realty_market_trends(
    zip_code: Annotated[Optional[str], Field(description="5-digit ZIP code (e.g., '78660')")] = None,
    city: Annotated[Optional[str], Field(description="City name (e.g., 'Georgetown')")] = None,
    response_format: Annotated[ResponseFormat, Field(description="'markdown' or 'json'")] = ResponseFormat.MARKDOWN,
) -> str:
    """Current ZHVI value, year-over-year change, and history depth for a market.

    Provide at least one of zip_code or city.
    """
    if zhvi.load_data() is None:
        return _no_data_msg()
    if not zip_code and not city:
        return "Error: provide at least one of 'zip_code' or 'city'."

    summary = zhvi.market_summary(zip_code, city)
    if summary is None:
        return _no_match_msg(zip_code, city)

    if response_format == ResponseFormat.JSON:
        return json.dumps(summary, indent=2)

    return (
        f"## {summary['market']}\n\n"
        f"- Current value: ${summary['current_value']:,} (as of {summary['current_date']})\n"
        f"- Year-over-year: {summary['yoy_change_pct']:+.1f}% "
        f"(${summary['year_ago_value']:,} -> ${summary['current_value']:,})\n"
        f"- History: {summary['history_months']} months from {summary['series_start']}"
    )


# --------------------------------------------------------------------------- #
# Tool 4: compare markets                                                      #
# --------------------------------------------------------------------------- #
@mcp.tool(
    name="realty_compare_markets",
    annotations={"title": "Compare Multiple Markets", "readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False},
)
async def realty_compare_markets(
    cities: Annotated[Optional[list[str]], Field(description="City names to compare (e.g., ['Austin', 'Kyle'])", max_length=12)] = None,
    zip_codes: Annotated[Optional[list[str]], Field(description="ZIP codes to compare (e.g., ['78660', '78613'])", max_length=12)] = None,
    sort_by: Annotated[str, Field(description="Rank by 'yoy' (appreciation) or 'value' (current price)", pattern=r"^(yoy|value)$")] = "yoy",
    response_format: Annotated[ResponseFormat, Field(description="'markdown' or 'json'")] = ResponseFormat.MARKDOWN,
) -> str:
    """Compare current value and year-over-year appreciation across markets, ranked.

    Provide cities and/or zip_codes. Unmatched entries are reported separately.
    """
    if zhvi.load_data() is None:
        return _no_data_msg()
    if not cities and not zip_codes:
        return "Error: provide at least one of 'cities' or 'zip_codes'."

    rows, misses = [], []
    for z in zip_codes or []:
        s = zhvi.market_summary(zip_code=z)
        rows.append(s) if s else misses.append(z)
    for c in cities or []:
        s = zhvi.market_summary(city_name=c)
        rows.append(s) if s else misses.append(c)

    if not rows:
        return f"Error: none of the requested markets matched. Unmatched: {', '.join(misses)}. Try realty_list_markets."

    key = "yoy_change_pct" if sort_by == "yoy" else "current_value"
    rows.sort(key=lambda r: (r[key] is None, -(r[key] or 0)))

    if response_format == ResponseFormat.JSON:
        return json.dumps({"ranked": rows, "unmatched": misses}, indent=2)

    label = "appreciation" if sort_by == "yoy" else "current value"
    lines = [f"## Market comparison (ranked by {label})\n"]
    for i, r in enumerate(rows, 1):
        lines.append(f"{i}. **{r['market']}** — ${r['current_value']:,}, {r['yoy_change_pct']:+.1f}% YoY")
    if misses:
        lines.append(f"\n_Unmatched: {', '.join(misses)}_")
    return "\n".join(lines)


# --------------------------------------------------------------------------- #
# Tool 5: discover available markets (paginated)                              #
# --------------------------------------------------------------------------- #
@mcp.tool(
    name="realty_list_markets",
    annotations={"title": "List Available Markets", "readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False},
)
async def realty_list_markets(
    limit: Annotated[int, Field(description="Max ZIP entries to return", ge=1, le=100)] = 25,
    offset: Annotated[int, Field(description="ZIP entries to skip (for pagination)", ge=0)] = 0,
    response_format: Annotated[ResponseFormat, Field(description="'markdown' or 'json'")] = ResponseFormat.MARKDOWN,
) -> str:
    """List the cities and ZIP codes covered by the dataset (ZIPs paginated)."""
    if zhvi.load_data() is None:
        return _no_data_msg()

    markets = zhvi.list_markets()
    cities, all_zips = markets["cities"], markets["zips"]
    page = all_zips[offset : offset + limit]
    has_more = offset + len(page) < len(all_zips)
    next_offset = offset + len(page) if has_more else None

    if response_format == ResponseFormat.JSON:
        return json.dumps(
            {"cities": cities, "zip_total": len(all_zips), "zip_count": len(page),
             "offset": offset, "has_more": has_more, "next_offset": next_offset, "zips": page},
            indent=2,
        )

    lines = [f"## Covered markets ({len(cities)} cities, {len(all_zips)} ZIPs)\n",
             f"**Cities:** {', '.join(cities)}\n", f"**ZIPs {offset + 1}-{offset + len(page)}:**"]
    for z in page:
        lines.append(f"- {z['zip']} — {z['city']} ({z['county']})")
    if has_more:
        lines.append(f"\n_More available: call again with offset={next_offset}._")
    return "\n".join(lines)


if __name__ == "__main__":
    mcp.run()
