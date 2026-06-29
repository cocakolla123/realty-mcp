# realty-mcp

> Ask an AI *"is this house a good deal?"* — and get a grounded answer from real housing data, not a guess.

**realty-mcp** is a [Model Context Protocol](https://modelcontextprotocol.io) server that turns a ZHVI-based real-estate deal-evaluation engine into tools any MCP client (Claude Desktop, etc.) can call. It estimates a home's current fair-market value, judges whether an asking price is over- or under-priced, and explores local market trends — powered by local Zillow Home Value Index (ZHVI) data, with **no API keys required** to run.

Built on the valuation logic from my Housing Market Analyzer: a property's last sale price is indexed to ZHVI appreciation for its ZIP (preferred) or city (fallback) to project a current value.

<sub>Python · FastMCP · Model Context Protocol · stdio</sub>

---

## Why

Out of the box, an LLM will happily invent a home valuation. Wiring this server in gives the model a real pricing model to call instead — so *"what's a house in 78660 worth?"* returns a number backed by ten years of housing-index data and a transparent calculation, not a hallucination.

## Example

Ask Claude Desktop:

> *A house in ZIP 78660 last sold for $415k in June 2021 and is now listed at $480k — is that a good deal?*

It calls `realty_evaluate_deal` and answers:

```
## Verdict: Overpriced

- Asking: $480,000
- Estimated fair value: $391,893
- Asking is $88,107 (22.5%) above fair value
- Basis: 78660 (Pflugerville) (zip-level ZHVI), last sale $415,000 on 2021-06-15
```

## Tools

| Tool | Description |
|------|-------------|
| `realty_evaluate_deal` | Verdict — **Undervalued / Fairly priced / Overpriced** — on an asking price vs. estimated fair value |
| `realty_estimate_value` | Estimate a home's current value from its last sale price + ZIP/city |
| `realty_market_trends` | Current value, year-over-year change, and history depth for a ZIP or city |
| `realty_compare_markets` | Rank multiple markets by appreciation or current value |
| `realty_list_markets` | Discover the cities and ZIP codes the dataset covers (paginated) |

All tools are read-only and support `response_format` of `markdown` (default) or `json`.

## Quickstart

```bash
git clone https://github.com/<your-username>/realty-mcp.git
cd realty-mcp

python3 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt

python server.py                   # runs over stdio
```

The server loads `./data/housing_data.json` by default. Point it elsewhere with:

```bash
export REALTY_DATA_FILE=/path/to/housing_data.json
```

## Use with Claude Desktop

Add this to `claude_desktop_config.json`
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

Restart Claude Desktop and the five `realty_*` tools appear.

## How valuation works

```
estimated_value = last_sold_price × (current_ZHVI / ZHVI_at_sale_month)
```

The ZHVI series is resolved by ZIP first, then by city substring match. The deal
verdict bands the asking price within ±`threshold_pct` (default 5%) of the
estimated fair value.

## Coverage & limitations

- **Coverage:** Austin, TX metro — 12 cities and 62 ZIP codes, 110 months of ZHVI (Jan 2017 – Feb 2026). The server handles any market in the data file; swap in a wider `housing_data.json` (Zillow's source CSVs are national) to extend it without code changes.
- **It's a comp-based estimate, not an appraisal.** ZHVI indexing reflects area-wide appreciation — it doesn't account for a specific property's condition, renovations, or lot.
- **Read-only.** The server analyzes; it doesn't fetch live listings or write anything.

## Tech

Python · [FastMCP](https://github.com/modelcontextprotocol/python-sdk) (MCP Python SDK) · Pydantic · stdio transport

## Project structure

```
realty-mcp/
├── server.py            # FastMCP server + 5 tool definitions
├── zhvi.py              # ZHVI valuation logic
├── data/housing_data.json
├── evaluation.xml       # sample eval questions
├── requirements.txt
└── README.md
```

## Data

Home value data derived from the public [Zillow Home Value Index (ZHVI)](https://www.zillow.com/research/data/).
