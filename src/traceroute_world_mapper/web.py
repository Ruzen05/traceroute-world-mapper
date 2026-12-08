"""FastAPI Traceroute World Mapper UI and JSON endpoints."""

from __future__ import annotations

from fastapi import FastAPI
from fastapi.responses import HTMLResponse
from pydantic import BaseModel

from traceroute_world_mapper.config import TraceConfig
from traceroute_world_mapper.services.geo import GeoIpResolver
from traceroute_world_mapper.services.mapper import build_html_map
from traceroute_world_mapper.services.tracer import (
    generate_sample_trace,
    parse_traceroute_output,
    run_system_traceroute,
)


class RawTracePayload(BaseModel):
    """Raw traceroute output submitted for geolocation & mapping."""

    target: str = "custom-trace"
    output: str


def create_web_app(config: TraceConfig | None = None) -> FastAPI:
    """Create the FastAPI interactive traceroute map web app."""
    cfg = config or TraceConfig.from_env()
    resolver = GeoIpResolver(config=cfg)
    app = FastAPI(title="Traceroute World Mapper", version="0.1.0")

    def _sample_result():
        target, raw = generate_sample_trace()
        hops = parse_traceroute_output(raw)
        return resolver.enrich_hops(target, hops)

    @app.get("/", response_class=HTMLResponse)
    def home() -> str:
        return build_html_map(_sample_result())

    @app.get("/api/demo")
    def demo_trace() -> dict[str, object]:
        return _sample_result().model_dump(mode="json")

    @app.post("/api/parse")
    def parse_trace(payload: RawTracePayload) -> dict[str, object]:
        hops = parse_traceroute_output(payload.output)
        return resolver.enrich_hops(payload.target, hops).model_dump(mode="json")

    @app.get("/api/trace/{target}")
    def live_trace(target: str) -> dict[str, object]:
        hops = run_system_traceroute(target, max_hops=cfg.max_hops)
        return resolver.enrich_hops(target, hops).model_dump(mode="json")

    return app
