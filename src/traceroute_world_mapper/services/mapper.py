"""Inline SVG Equirectangular World Map and interactive Leaflet HTML exporter."""

from __future__ import annotations

import html
import json
from pathlib import Path

from traceroute_world_mapper.models import TraceMapResult


def _project_xy(lat: float, lon: float, width: int = 900, height: int = 440) -> tuple[float, float]:
    x = ((lon + 180.0) / 360.0) * width
    y = ((90.0 - lat) / 180.0) * height
    return round(x, 1), round(y, 1)


def render_world_map_svg(result: TraceMapResult) -> str:
    """Render an offline standalone SVG world map plotting geolocated traceroute arcs."""
    width, height = 900, 440
    geo_hops = [h for h in result.hops if h.geo is not None]

    # Simple stylized continent silhouettes for offline geographic orientation
    continents = (
        '<path d="M90,90 L220,75 L255,140 L205,210 L150,210 L110,165 Z" fill="#1e293b" />'
        '<path d="M210,235 L275,245 L295,335 L245,405 L215,375 L200,285 Z" fill="#1e293b" />'
        '<path d="M415,85 L520,75 L540,145 L435,160 L410,130 Z" fill="#1e293b" />'
        '<path d="M420,175 L525,180 L555,270 L500,360 L445,345 L415,245 Z" fill="#1e293b" />'
        '<path d="M520,85 L770,80 L800,195 L665,240 L555,205 L535,145 Z" fill="#1e293b" />'
        '<path d="M715,280 L815,285 L825,355 L740,360 L705,320 Z" fill="#1e293b" />'
    )

    grid_lines: list[str] = []
    for lon in (-120, -60, 0, 60, 120):
        gx, _ = _project_xy(0, lon, width, height)
        grid_lines.append(
            f'<line x1="{gx}" y1="0" x2="{gx}" y2="{height}" '
            f'stroke="#1e293b" stroke-dasharray="3,4" />'
        )
    for lat in (-60, -30, 0, 30, 60):
        _, gy = _project_xy(lat, 0, width, height)
        grid_lines.append(
            f'<line x1="0" y1="{gy}" x2="{width}" y2="{gy}" '
            f'stroke="#1e293b" stroke-dasharray="3,4" />'
        )

    arcs: list[str] = []
    markers: list[str] = []
    coords = [_project_xy(h.geo.lat, h.geo.lon, width, height) for h in geo_hops if h.geo]

    for idx in range(1, len(coords)):
        x1, y1 = coords[idx - 1]
        x2, y2 = coords[idx]
        cx = (x1 + x2) / 2
        cy = min(y1, y2) - max(18.0, abs(x2 - x1) * 0.14)
        arcs.append(
            f'<path d="M{x1},{y1} Q{cx:.1f},{cy:.1f} {x2},{y2}" '
            f'fill="none" stroke="#38bdf8" stroke-width="2.4" stroke-opacity="0.85" />'
        )

    for hop, (x, y) in zip(geo_hops, coords, strict=True):
        assert hop.geo is not None
        label = html.escape(f"#{hop.hop} {hop.geo.city}")
        markers.append(
            f'<circle cx="{x}" cy="{y}" r="6" fill="#22c55e" stroke="#0f172a" stroke-width="2" />'
            f'<text x="{x + 9}" y="{y + 4}" font-size="11" fill="#f8fafc">{label}</text>'
        )

    return (
        f'<svg viewBox="0 0 {width} {height}" width="100%" '
        f'style="background:#020617;border-radius:10px;border:1px solid #334155">'
        + "".join(grid_lines)
        + continents
        + "".join(arcs)
        + "".join(markers)
        + "</svg>"
    )


def build_html_map(result: TraceMapResult) -> str:
    """Generate a rich HTML report combining an offline SVG map, Leaflet map, and hop table."""
    svg_map = render_world_map_svg(result)
    leaflet_points = [
        {
            "hop": h.hop,
            "ip": h.ip,
            "city": h.geo.city,
            "country": h.geo.country,
            "lat": h.geo.lat,
            "lon": h.geo.lon,
            "rtt": h.avg_rtt_ms,
        }
        for h in result.hops
        if h.geo is not None
    ]
    rows = "".join(
        f"<tr><td>{h.hop}</td><td>{html.escape(h.ip or '*')}</td>"
        f"<td>{html.escape(h.geo.city + ', ' + h.geo.country if h.geo else 'LAN / Unmapped')}</td>"
        f"<td>{f'{h.avg_rtt_ms} ms' if h.avg_rtt_ms is not None else '*'}</td>"
        f"<td>{h.distance_from_prev_km} km</td></tr>"
        for h in result.hops
    )
    points_json = json.dumps(leaflet_points)

    return (
        "<!doctype html><html><head><meta charset='utf-8'>"
        f"<title>Traceroute Map: {html.escape(result.target)}</title>"
        "<link rel='stylesheet' href='https://unpkg.com/leaflet@1.9.4/dist/leaflet.css'/>"
        "<style>body{font-family:system-ui,sans-serif;max-width:1040px;margin:2rem auto;"
        "padding:0 1rem;background:#0f172a;color:#e2e8f0}table{width:100%;"
        "border-collapse:collapse;margin:1rem 0}th,td{border:1px solid #334155;padding:.5rem;"
        "text-align:left}th{background:#1e293b}#map{height:380px;border-radius:10px;"
        "margin:1rem 0}</style></head><body>"
        f"<h1>Traceroute World Mapper: {html.escape(result.target)}</h1>"
        f"<p>Geolocated Hops: <strong>{result.geo_hops_count}</strong> | "
        f"Total Fiber Path: <strong>{result.total_distance_km:,.1f} km</strong> | "
        f"Theoretical Min Fiber RTT: <strong>{result.estimated_fiber_rtt_ms} ms</strong></p>"
        f"{svg_map}"
        "<div id='map'></div>"
        "<h2>Hop-by-Hop Breakdown</h2><table><thead><tr><th>Hop</th><th>IP</th>"
        "<th>Location</th><th>Avg RTT</th><th>Leg Distance</th></tr></thead>"
        f"<tbody>{rows}</tbody></table>"
        "<script src='https://unpkg.com/leaflet@1.9.4/dist/leaflet.js'></script>"
        "<script>"
        f"const pts = {points_json};"
        "if (window.L && pts.length) {"
        "  const map = L.map('map').setView([pts[0].lat, pts[0].lon], 2);"
        "  L.tileLayer('https://{s}.basemaps.cartocdn.com/dark_all/{z}/{x}/{y}{r}.png').addTo(map);"
        "  const latlngs = pts.map(p => [p.lat, p.lon]);"
        "  L.polyline(latlngs, {color:'#38bdf8', weight:3}).addTo(map);"
        "  pts.forEach(p => L.circleMarker([p.lat, p.lon], {radius:6, color:'#22c55e'})"
        "    .bindPopup(`Hop #${p.hop}: ${p.city} (${p.ip}) - ${p.rtt ?? '*'} ms`).addTo(map));"
        "}"
        "</script></body></html>"
    )


def write_html_map(result: TraceMapResult, output_path: Path) -> Path:
    """Write standalone HTML world map file to disk."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(build_html_map(result), encoding="utf-8")
    return output_path
