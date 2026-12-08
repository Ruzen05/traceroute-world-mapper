# Changelog

## 0.1.0 - 2026-12-08

- Initial release of `traceroute-world-mapper`.
- Added Windows `tracert` and Linux/macOS `traceroute` text parsers supporting timeout (`* * *`) hops and multi-probe RTTs.
- Added SQLite-cached GeoIP lookup with offline backbone prefix fallback and Haversine fiber distance calculator.
- Added standalone SVG world map + Leaflet interactive HTML map generator, Rich CLI, and FastAPI web viewer.
