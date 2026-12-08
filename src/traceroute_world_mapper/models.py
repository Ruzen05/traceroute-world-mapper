"""Pydantic domain models for traceroute hops, GeoIP coordinates, and mapped routes."""

from __future__ import annotations

from pydantic import BaseModel, Field


class GeoPoint(BaseModel):
    """Geographic metadata resolved for a public IP hop."""

    ip: str
    city: str = "Unknown"
    country: str = "Unknown"
    isp: str = "Unknown"
    asn: str = ""
    lat: float
    lon: float


class TracerouteHop(BaseModel):
    """Single parsed router hop along a traceroute path."""

    hop: int
    ip: str | None = None
    hostname: str | None = None
    rtts_ms: list[float] = Field(default_factory=list)
    avg_rtt_ms: float | None = None
    timed_out: bool = False
    is_private: bool = False
    geo: GeoPoint | None = None
    distance_from_prev_km: float = 0.0


class TraceMapResult(BaseModel):
    """Geolocated traceroute summary with total fiber distance and hop details."""

    target: str
    hops: list[TracerouteHop]
    geo_hops_count: int
    total_distance_km: float
    estimated_fiber_rtt_ms: float
