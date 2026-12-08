# traceroute-world-mapper

[![CI](https://github.com/Ruzen05/traceroute-world-mapper/actions/workflows/ci.yml/badge.svg)](https://github.com/Ruzen05/traceroute-world-mapper/actions/workflows/ci.yml)
![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue)
![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)

A cross-platform traceroute analyzer and world map visualizer that parses `tracert` and `traceroute` hops, resolves public router IPs with SQLite-cached GeoIP lookups, computes great-circle fiber distances vs. observed RTT, and plots routes onto both an offline inline SVG world map and an interactive Leaflet HTML map.

## Architecture

```mermaid
flowchart LR
    Input["System tracert/traceroute, Raw File, or Demo"] --> Parser["Multi-Platform Hop & RTT Parser"]
    Parser --> Filter{"Private / RFC1918?"}
    Filter -- Yes --> HopLAN["Marked LAN / Private"]
    Filter -- No --> Geo["SQLite GeoIP Cache + HTTP Resolver"]
    Geo --> Math["Haversine Great-Circle Fiber Distance"]
    Math --> Render["Inline SVG World Map + Leaflet HTML + FastAPI UI"]
```

## Quickstart

```bash
uv sync --dev

# Generate a transcontinental sample world map completely offline
uv run trace-map demo -o reports/demo.html

# Trace a real host and plot its hops on a world map
uv run trace-map trace 8.8.8.8 -o reports/google_dns.html

# Launch the FastAPI interactive viewer on http://127.0.0.1:8000
uv run trace-map serve
```

## Running Tests

```bash
uv run ruff check .
uv run ruff format --check .
uv run pytest -v
```
