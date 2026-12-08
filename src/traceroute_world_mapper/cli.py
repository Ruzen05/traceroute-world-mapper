"""Typer + Rich CLI for tracing routes and rendering world map visualizations."""

from __future__ import annotations

from pathlib import Path
from typing import Annotated

import typer
import uvicorn
from rich.console import Console
from rich.table import Table

from traceroute_world_mapper.config import TraceConfig
from traceroute_world_mapper.services.geo import GeoIpResolver
from traceroute_world_mapper.services.mapper import write_html_map
from traceroute_world_mapper.services.tracer import (
    generate_sample_trace,
    parse_traceroute_output,
    run_system_traceroute,
)
from traceroute_world_mapper.web import create_web_app

app = typer.Typer(
    name="trace-map",
    help="Run or parse traceroutes and plot every geolocated hop onto a world map.",
    no_args_is_help=True,
)
console = Console()


def _render_table(result) -> None:
    table = Table(title=f"Traceroute Hops -> {result.target}")
    table.add_column("Hop", justify="right")
    table.add_column("IP", style="cyan")
    table.add_column("Location", style="green")
    table.add_column("RTT", justify="right")
    table.add_column("Leg km", justify="right")
    for h in result.hops:
        loc = "LAN/Private" if h.is_private else "*"
        if h.geo:
            loc = f"{h.geo.city}, {h.geo.country}"
        rtt = f"{h.avg_rtt_ms} ms" if h.avg_rtt_ms is not None else "*"
        table.add_row(str(h.hop), h.ip or "*", loc, rtt, f"{h.distance_from_prev_km:.1f}")
    console.print(table)
    console.print(
        f"Total fiber distance: [bold cyan]{result.total_distance_km:,.1f} km[/bold cyan] | "
        f"Est. min fiber RTT: {result.estimated_fiber_rtt_ms} ms"
    )


@app.command()
def trace(
    target: Annotated[str, typer.Argument(help="Target hostname or IPv4 address")],
    output: Annotated[Path, typer.Option("-o", "--output")] = Path("reports/trace_map.html"),
    from_file: Annotated[Path | None, typer.Option("--from-file")] = None,
    sample: Annotated[bool, typer.Option("--sample")] = False,
) -> None:
    """Trace a destination (or parse a file/sample) and export an interactive world map."""
    resolver = GeoIpResolver(TraceConfig.from_env())
    if sample:
        tgt, raw = generate_sample_trace()
        hops = parse_traceroute_output(raw)
    elif from_file is not None:
        tgt = target
        hops = parse_traceroute_output(from_file.read_text(encoding="utf-8", errors="replace"))
    else:
        tgt = target
        hops = run_system_traceroute(target)

    result = resolver.enrich_hops(tgt, hops)
    _render_table(result)
    written = write_html_map(result, output)
    console.print(f"[green]World map saved to[/green] {written}")


@app.command()
def demo(
    output: Annotated[Path, typer.Option("-o", "--output")] = Path("reports/demo_map.html"),
) -> None:
    """Run an offline transcontinental NYC -> London -> Frankfurt -> Singapore -> Tokyo map."""
    cfg = TraceConfig.from_env().model_copy(update={"allow_remote_geoip": False})
    resolver = GeoIpResolver(cfg)
    tgt, raw = generate_sample_trace()
    result = resolver.enrich_hops(tgt, parse_traceroute_output(raw))
    _render_table(result)
    written = write_html_map(result, output)
    console.print(f"[green]Demo world map written to[/green] {written}")


@app.command()
def serve(
    host: Annotated[str, typer.Option()] = "127.0.0.1",
    port: Annotated[int, typer.Option()] = 8000,
) -> None:
    """Start the FastAPI interactive traceroute map viewer."""
    uvicorn.run(create_web_app(), host=host, port=port)
