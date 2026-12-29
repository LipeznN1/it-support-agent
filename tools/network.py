"""Read-only network tests: ping and DNS."""
import ipaddress
import re
import socket
import subprocess
import sys

from tools import tool

_VALID_HOST = re.compile(r"[A-Za-z0-9][A-Za-z0-9.\-_]{0,252}")


def _valid(host: str) -> bool:
    # keeps the model from passing options or commands as a host name
    return bool(_VALID_HOST.fullmatch(host))


@tool(
    "Tests whether a device responds on the network (ping). Use it to find out if it is online "
    "or to check that a 'free' IP is really not in use.",
    host="IP or name of the device",
)
def ping(host: str) -> str:
    host = host.strip()
    if not _valid(host):
        return f"Invalid host: '{host}'."
    windows = sys.platform == "win32"
    command = ["ping", "-n", "2", "-w", "1000", host] if windows else ["ping", "-c", "2", "-W", "1", host]
    r = subprocess.run(command, capture_output=True, text=True, timeout=15,
                       encoding="cp850" if windows else "utf-8", errors="replace")
    # on Windows the exit code is also 0 for "destination host unreachable"
    if r.returncode == 0 and "TTL=" in r.stdout.upper():
        return f"{host} RESPONDS to ping."
    return f"{host} did NOT respond to ping (it may be off or its firewall may block ping)."


@tool("Queries the DNS: name to IP, or IP to name.", host="Device name or IP address")
def resolve_name(host: str) -> str:
    host = host.strip()
    if not _valid(host):
        return f"Invalid host: '{host}'."
    try:
        ipaddress.ip_address(host)
        is_ip = True
    except ValueError:
        is_ip = False
    try:
        if is_ip:
            return f"{host} -> {socket.gethostbyaddr(host)[0]}"
        name, _, ips = socket.gethostbyname_ex(host)
        return f"{host} ({name}) -> {', '.join(ips)}"
    except OSError as e:
        return f"DNS lookup failed for '{host}': {e}"
