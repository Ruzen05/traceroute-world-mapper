"""Runtime configuration for traceroute-world-mapper."""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv
from pydantic import BaseModel, Field

load_dotenv()


class TraceConfig(BaseModel):
    """Settings for GeoIP SQLite cache, remote GeoIP API, and traceroute hops."""

    db_path: Path = Field(default_factory=lambda: Path("data/geo_cache.db"))
    max_hops: int = Field(default=30, ge=1, le=64)
    geoip_url_template: str = (
        "http://ip-api.com/json/{ip}?fields=status,country,city,lat,lon,isp,as"
    )
    allow_remote_geoip: bool = True

    @classmethod
    def from_env(cls) -> TraceConfig:
        """Load configuration from environment variables."""
        return cls(
            db_path=Path(os.getenv("TRACE_DB_PATH", "data/geo_cache.db")),
            max_hops=int(os.getenv("TRACE_MAX_HOPS", "30")),
            geoip_url_template=os.getenv(
                "TRACE_GEOIP_URL",
                "http://ip-api.com/json/{ip}?fields=status,country,city,lat,lon,isp,as",
            ),
        )
