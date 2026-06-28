# realty_mcp

An **MCP (Model Context Protocol) server** that exposes a ZHVI-based real-estate
deal-evaluation engine as tools any MCP client (Claude Desktop, etc.) can call.
Ask an LLM *"is this house a good deal?"* and it estimates the property's current
fair-market value, compares it to the asking price, and explores local market
trends — powered by local Zillow Home Value Index (ZHVI) data, **no API keys required**.

Built on the valuation logic from my Housing Market Analyzer & Deal Evaluation Engine:
a property's last sale price is indexed to ZHVI appreciation for its ZIP (preferred)
or city (fallback) to project a current value.

## Tools

| Tool | What it does |
|------|--------------|
| `realty_estimate_value` | Estimate a home's current value from its last sale price + ZIP/city |
| `realty_evaluate_deal` | Verdict (Undervalued / Fairly priced / Overpriced) on an asking price vs. estimated fair value |
| `realty_market_trends` | Current value, year-over-year change, and history depth for a ZIP or city |
| `realty_compare_markets` | Rank multiple markets by appreciation or current value |
| `realty_list_markets` | Discover the cities and ZIP codes the dataset covers (paginated) |

All tools are read-only and support `response_format` of `markdown` (default) or `json`.

**Coverage:** Austin, TX metro — 12 cities and 62 ZIP codes, 110 months of ZHVI
(Jan 2017 – Feb 2026). Swap in a wider `housing_data.json` to extend it.

## Setup

```bash
python3 -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

## Run

```bash
python server.py                 # starts the server over stdio
```

By default it loads `./data/housing_data.json`. Override with:

```bash
export REALTY_DATA_FILE=/path/to/housing_data.json
```

## Use with Claude Desktop

Add this to your `claude_desktop_config.json`
(macOS: `~/Library/Application Support/Claude/claude_desktop_config.json`),
using **absolute paths** to the venv's Python and `server.py`:

```json
{
  "mcpServers": {
    "realty": {
      "command": "/ABSOLUTE/PATH/realty-mcp/.venv/bin/python",
      "args": ["/ABSOLUTE/PATH/realty-mcp/server.py"]
    }
  }
}
```

Restart Claude Desktop, then try: *"A house in ZIP 78660 last sold for $415k in
June 2021 and is now listed at $525k — is that a good deal?"*

## How valuation works

```
estimated_value = last_sold_price × (current_ZHVI / ZHVI_at_sale_month)
```

The ZHVI series is resolved by ZIP first, then by city substring match. The deal
verdict bands the asking price within ±`threshold_pct` (default 5%) of the
estimated fair value.

> ZHVI indexing reflects area-wide appreciation, not property-specific condition,
> renovations, or lot differences — it's a comp-based estimate, not an appraisal.

## Project layout

```
realty-mcp/
├── server.py            # FastMCP server + 5 tool definitions
├── zhvi.py              # ZHVI valuation logic (ported from the housing engine)
├── data/housing_data.json
├── evaluation.xml       # sample eval questions (MCP guide Phase 4)
├── requirements.txt
└── README.md
```
