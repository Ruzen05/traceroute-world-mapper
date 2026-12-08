"""SQLite-cached GeoIP lookup, offline fallback table, and great-circle distance math."""

from __future__ import annotations

import math
import sqlite3
from datetime import UTC, datetime

import httpx

from traceroute_world_mapper.config import TraceConfig
from traceroute_world_mapper.models import GeoPoint, TraceMapResult, TracerouteHop
from traceroute_world_mapper.services.tracer import is_private_ip

# Built-in fallback coordinates for common public resolvers & synthetic demo IPs
KNOWN_GEO_POINTS: dict[str, GeoPoint] = {
    "8.8.8.8": GeoPoint(
        ip="8.8.8.8",
        city="Tokyo (Anycast)",
        country="Japan",
        isp="Google LLC",
        asn="AS15169",
        lat=35.6762,
        lon=139.6503,
    ),
    "1.1.1.1": GeoPoint(
        ip="1.1.1.1",
        city="San Francisco",
        country="United States",
        isp="Cloudflare",
        asn="AS13335",
        lat=37.7749,
        lon=-122.4194,
    ),
    "198.51.100.10": GeoPoint(
        ip="198.51.100.10",
        city="New York",
        country="United States",
        isp="Atlantic Transit",
        asn="AS64512",
        lat=40.7128,
        lon=-74.0060,
    ),
    "203.0.113.10": GeoPoint(
        ip="203.0.113.10",
        city="London",
        country="United Kingdom",
        isp="LINX Backbone",
        asn="AS64513",
        lat=51.5072,
        lon=-0.1276,
    ),
    "203.0.113.50": GeoPoint(
        ip="203.0.113.50",
        city="Frankfurt",
        country="Germany",
        isp="DE-CIX Edge",
        asn="AS64514",
        lat=50.1109,
        lon=8.6821,
    ),
    "203.0.113.90": GeoPoint(
        ip="203.0.113.90",
        city="Singapore",
        country="Singapore",
        isp="Equinix SG1",
        asn="AS64515",
        lat=1.3521,
        lon=103.8198,
    ),
}


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Compute great-circle distance in kilometers between two coordinates."""
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return round(2 * r * math.asin(min(1.0, math.sqrt(a))), 2)


class GeoIpResolver:
    """Resolves public IP hops via built-in map, SQLite cache, and HTTP GeoIP endpoint."""

    def __init__(
        self,
        config: TraceConfig | None = None,
        http_client: httpx.Client | None = None,
    ) -> None:
        self.config = config or TraceConfig.from_env()
        self.config.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._client = http_client
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.config.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS geo_cache (
                    ip TEXT PRIMARY KEY,
                    city TEXT NOT NULL,
                    country TEXT NOT NULL,
                    isp TEXT NOT NULL,
                    asn TEXT NOT NULL,
                    lat REAL NOT NULL,
                    lon REAL NOT NULL,
                    cached_at TEXT NOT NULL
                )
                """
            )

    def _get_cached(self, ip: str) -> GeoPoint | None:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM geo_cache WHERE ip = ?", (ip,)).fetchone()
        if row is None:
            return None
        return GeoPoint(
            ip=row["ip"],
            city=row["city"],
            country=row["country"],
            isp=row["isp"],
            asn=row["asn"],
            lat=row["lat"],
            lon=row["lon"],
        )

    def _save_cache(self, pt: GeoPoint) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO geo_cache (ip, city, country, isp, asn, lat, lon, cached_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    pt.ip,
                    pt.city,
                    pt.country,
                    pt.isp,
                    pt.asn,
                    pt.lat,
                    pt.lon,
                    datetime.now(UTC).isoformat(),
                ),
            )

    def resolve_ip(self, ip: str) -> GeoPoint | None:
        """Resolve public IP coordinates using SQLite cache, known backbone IPs, or GeoIP HTTP."""
        if ip in KNOWN_GEO_POINTS:
            pt = KNOWN_GEO_POINTS[ip]
            self._save_cache(pt)
            return pt

        if is_private_ip(ip):
            return None

        cached = self._get_cached(ip)
        if cached is not None:
            return cached

        if not self.config.allow_remote_geoip:
            return None

        url = self.config.geoip_url_template.format(ip=ip)
        try:
            client = self._client or httpx.Client(timeout=3.0)
            resp = client.get(url)
            if self._client is None:
                client.close()
            if resp.status_code == 200:
                data = resp.json()
                if data.get("status") == "success" and "lat" in data and "lon" in data:
                    pt = GeoPoint(
                        ip=ip,
                        city=str(data.get("city") or "Unknown"),
                        country=str(data.get("country") or "Unknown"),
                        isp=str(data.get("isp") or "Unknown"),
                        asn=str(data.get("as") or ""),
                        lat=float(data["lat"]),
                        lon=float(data["lon"]),
                    )
                    self._save_cache(pt)
                    return pt
        except (httpx.HTTPError, ValueError):
            pass
        return None

    def enrich_hops(self, target: str, hops: list[TracerouteHop]) -> TraceMapResult:
        """Geolocate hops and compute hop-by-hop great-circle fiber distances."""
        prev_geo: GeoPoint | None = None
        total_km = 0.0
        geo_count = 0
        enriched: list[TracerouteHop] = []

        for hop in hops:
            geo = self.resolve_ip(hop.ip) if hop.ip else None
            dist = 0.0
            if geo is not None:
                geo_count += 1
                if prev_geo is not None:
                    dist = haversine_km(prev_geo.lat, prev_geo.lon, geo.lat, geo.lon)
                    total_km += dist
                prev_geo = geo

            enriched.append(
                hop.model_copy(
                    update={
                        "geo": geo,
                        "distance_from_prev_km": dist,
                    }
                )
            )

        # Speed of light in silica fiber ~200,000 km/s => 200 km per ms one-way => 100 km/ms RTT
        est_rtt = round(total_km / 100.0, 2) if total_km > 0 else 0.0
        return TraceMapResult(
            target=target,
            hops=enriched,
            geo_hops_count=geo_count,
            total_distance_km=round(total_km, 2),
            estimated_fiber_rtt_ms=est_rtt,
        )
