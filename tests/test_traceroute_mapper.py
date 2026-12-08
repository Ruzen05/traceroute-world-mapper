"""Tests for traceroute parsing, GeoIP caching/distance, SVG/HTML map rendering, API, and CLI."""

from __future__ import annotations

from pathlib import Path

import httpx
from fastapi.testclient import TestClient
from typer.testing import CliRunner

from traceroute_world_mapper.cli import app as cli_app
from traceroute_world_mapper.config import TraceConfig
from traceroute_world_mapper.services.geo import GeoIpResolver, haversine_km
from traceroute_world_mapper.services.mapper import write_html_map
from traceroute_world_mapper.services.tracer import (
    generate_sample_trace,
    parse_traceroute_output,
)
from traceroute_world_mapper.web import create_web_app


def test_parse_windows_and_unix_traceroutes_and_geo_distance(tmp_path: Path) -> None:
    target, win_raw = generate_sample_trace()
    hops = parse_traceroute_output(win_raw)
    assert len(hops) == 8
    assert hops[0].is_private is True
    assert hops[3].timed_out is True
    assert hops[7].ip == "8.8.8.8"

    cfg = TraceConfig(db_path=tmp_path / "geo.db", allow_remote_geoip=False)
    resolver = GeoIpResolver(config=cfg)
    mapped = resolver.enrich_hops(target, hops)

    assert mapped.geo_hops_count == 5
    # NYC -> London -> Frankfurt -> Singapore -> Tokyo is > 15,000 km
    assert mapped.total_distance_km > 15000.0
    assert haversine_km(40.7128, -74.0060, 51.5072, -0.1276) > 5500.0

    html_out = write_html_map(mapped, tmp_path / "map.html")
    text = html_out.read_text(encoding="utf-8")
    assert "<svg" in text
    assert "London" in text
    assert "Singapore" in text


def test_remote_geoip_cache_web_api_and_cli(tmp_path: Path) -> None:
    remote_calls = 0

    def geo_handler(req: httpx.Request) -> httpx.Response:
        nonlocal remote_calls
        remote_calls += 1
        return httpx.Response(
            200,
            json={
                "status": "success",
                "city": "Sydney",
                "country": "Australia",
                "isp": "Optus",
                "as": "AS4804",
                "lat": -33.8688,
                "lon": 151.2093,
            },
        )

    cfg = TraceConfig(db_path=tmp_path / "remote.db", allow_remote_geoip=True)
    resolver = GeoIpResolver(
        config=cfg,
        http_client=httpx.Client(transport=httpx.MockTransport(geo_handler)),
    )
    unix_sample = " 1  192.168.0.1  1.1 ms  1.2 ms\n 2  core.au (203.2.1.5)  42.0 ms  41.5 ms\n"
    hops = parse_traceroute_output(unix_sample)
    res1 = resolver.enrich_hops("203.2.1.5", hops)
    assert res1.hops[1].geo is not None
    assert res1.hops[1].geo.city == "Sydney"
    assert remote_calls == 1

    # Second lookup must hit SQLite cache
    resolver.enrich_hops("203.2.1.5", hops)
    assert remote_calls == 1

    client = TestClient(create_web_app(config=TraceConfig(db_path=tmp_path / "web.db")))
    assert client.get("/").status_code == 200
    assert client.get("/api/demo").json()["geo_hops_count"] == 5

    runner = CliRunner()
    out_map = tmp_path / "cli_demo.html"
    cli_res = runner.invoke(cli_app, ["demo", "-o", str(out_map)])
    assert cli_res.exit_code == 0
    assert out_map.exists()
