"""Cross-platform Windows `tracert` and Unix `traceroute` parser & runner."""

from __future__ import annotations

import ipaddress
import platform
import re
import subprocess

from traceroute_world_mapper.models import TracerouteHop

_HOP_NUM_RE = re.compile(r"^\s*(\d{1,2})\s+(.*)$")
_IP_RE = re.compile(r"\b(\d{1,3}(?:\.\d{1,3}){3})\b")
_RTT_RE = re.compile(r"(?:(<\s*1)|(\d+(?:\.\d+)?))\s*ms\b", re.IGNORECASE)
_HOST_PAREN_RE = re.compile(r"([A-Za-z0-9._-]+)\s+\((\d{1,3}(?:\.\d{1,3}){3})\)")
_WIN_HOST_RE = re.compile(r"([A-Za-z0-9._-]+)\s+\[(\d{1,3}(?:\.\d{1,3}){3})\]")


_LAN_NETS = (
    ipaddress.ip_network("10.0.0.0/8"),
    ipaddress.ip_network("172.16.0.0/12"),
    ipaddress.ip_network("192.168.0.0/16"),
    ipaddress.ip_network("127.0.0.0/8"),
    ipaddress.ip_network("169.254.0.0/16"),
    ipaddress.ip_network("100.64.0.0/10"),
)


def is_private_ip(ip_str: str) -> bool:
    """Return True for RFC 1918, loopback, CGNAT, or link-local IPv4 addresses."""
    try:
        addr = ipaddress.ip_address(ip_str)
    except ValueError:
        return False
    return any(addr in net for net in _LAN_NETS)


def parse_traceroute_output(text: str) -> list[TracerouteHop]:
    """Parse Windows `tracert` or Linux/macOS `traceroute` stdout into TracerouteHop models."""
    hops: list[TracerouteHop] = []

    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        m_hop = _HOP_NUM_RE.match(line)
        if not m_hop:
            continue

        hop_num = int(m_hop.group(1))
        rest = m_hop.group(2)

        rtts: list[float] = []
        for lt_one, val in _RTT_RE.findall(rest):
            if lt_one:
                rtts.append(0.5)
            elif val:
                rtts.append(float(val))

        hostname: str | None = None
        ip_str: str | None = None

        m_unix = _HOST_PAREN_RE.search(rest)
        m_win = _WIN_HOST_RE.search(rest)
        if m_unix:
            hostname, ip_str = m_unix.groups()
        elif m_win:
            hostname, ip_str = m_win.groups()
        else:
            m_ip = _IP_RE.search(rest)
            if m_ip:
                ip_str = m_ip.group(1)

        timed_out = ip_str is None and "*" in rest or "timed out" in rest.lower()
        avg_rtt = round(sum(rtts) / len(rtts), 2) if rtts else None

        hops.append(
            TracerouteHop(
                hop=hop_num,
                ip=ip_str,
                hostname=hostname if hostname != ip_str else None,
                rtts_ms=rtts,
                avg_rtt_ms=avg_rtt,
                timed_out=timed_out and ip_str is None,
                is_private=is_private_ip(ip_str) if ip_str else False,
            )
        )

    return hops


def run_system_traceroute(target: str, max_hops: int = 30) -> list[TracerouteHop]:
    """Execute system `tracert` (Windows) or `traceroute` (Unix), handling missing tools."""
    is_win = platform.system() == "Windows"
    cmd = (
        ["tracert", "-d", "-h", str(max_hops), "-w", "1500", target]
        if is_win
        else ["traceroute", "-n", "-m", str(max_hops), "-w", "2", target]
    )
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=45, check=False)
        return parse_traceroute_output(proc.stdout)
    except (FileNotFoundError, subprocess.TimeoutExpired, OSError):
        return []


def generate_sample_trace() -> tuple[str, str]:
    """Return `(target, sample_traceroute_text)` simulating NYC -> London -> Frankfurt -> Tokyo."""
    sample = """Tracing route to dns.google [8.8.8.8] over a maximum of 30 hops:

  1    <1 ms    <1 ms     1 ms  192.168.1.1
  2     4 ms     5 ms     4 ms  10.20.0.1
  3    11 ms    12 ms    11 ms  nyc-core-01.isp.net [198.51.100.10]
  4     *        *        *     Request timed out.
  5    82 ms    81 ms    83 ms  lon-linx-02.backbone.net [203.0.113.10]
  6    96 ms    97 ms    95 ms  fra-decix-04.backbone.net [203.0.113.50]
  7   142 ms   140 ms   141 ms  sin-pop-01.backbone.net [203.0.113.90]
  8   198 ms   197 ms   199 ms  dns.google [8.8.8.8]

Trace complete.
"""
    return "8.8.8.8", sample
