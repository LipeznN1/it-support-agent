"""Tools for the IP address spreadsheets (.xlsx / .csv).

A spreadsheet is read again whenever the file changes.
"""
import csv
import ipaddress
import os
import re

from config import CFG, resolve_path
from text import normalize
from tools import tool

_IP = re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")
_cache = {}    # file -> (mtime, [(sheet, {column: value})])
ERRORS = {}    # file -> message, shown in the status panel


def _files():
    for line in CFG.get("spreadsheets", "paths", fallback="").splitlines():
        if not line.strip():
            continue
        p = resolve_path(line)
        if os.path.isdir(p):
            for name in sorted(os.listdir(p)):
                if name.lower().endswith((".xlsx", ".xlsm", ".csv")) and not name.startswith("~$"):
                    yield os.path.join(p, name)
        elif os.path.isfile(p):
            yield p
        else:
            ERRORS[p] = "file or folder not found"


def _cell(v) -> str:
    if v is None:
        return ""
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    return str(v).strip()


def _with_header(sheet, rows):
    """The first row with 2 or more filled cells is the header, which skips
    titles placed above the table."""
    header = None
    for values in rows:
        values = [_cell(v) for v in values]
        if not any(values):
            continue
        if header is None:
            if sum(1 for v in values if v) >= 2:
                header = [v or f"Column{i + 1}" for i, v in enumerate(values)]
            continue
        yield sheet, {c: v for c, v in zip(header, values) if v}


def _read(path):
    if path.lower().endswith(".csv"):
        for enc in ("utf-8-sig", "cp1252"):
            try:
                with open(path, encoding=enc, newline="") as f:
                    text = f.read()
                break
            except UnicodeDecodeError:
                continue
        try:
            dialect = csv.Sniffer().sniff(text[:4096], delimiters=";,\t")
        except csv.Error:
            dialect = csv.excel
        return list(_with_header("csv", csv.reader(text.splitlines(), dialect)))

    from openpyxl import load_workbook
    wb = load_workbook(path, read_only=True, data_only=True)
    try:
        rows = []
        for ws in wb.worksheets:
            rows += _with_header(ws.title, ws.iter_rows(values_only=True))
        return rows
    finally:
        wb.close()


def all_rows():
    """[(file, sheet, {column: value})] of all configured spreadsheets."""
    ERRORS.clear()
    rows = []
    for path in _files():
        try:
            mtime = os.path.getmtime(path)
            if path not in _cache or _cache[path][0] != mtime:
                _cache[path] = (mtime, _read(path))
        except Exception as e:  # noqa: BLE001
            ERRORS[path] = f"{type(e).__name__}: {e}"
            if path not in _cache:
                continue
        name = os.path.basename(path)
        rows += [(name, sheet, row) for sheet, row in _cache[path][1]]
    return rows


def row_matches(term: str, row: dict) -> bool:
    """Tells whether a row answers the search. A complete IP must match exactly
    (10.0.5.1 does not return 10.0.5.10); other terms match part of any cell."""
    t = normalize(term)
    if not t:
        return False
    if _IP.fullmatch(t):
        return any(t in _IP.findall(v) for v in row.values())
    return any(t in normalize(v) for v in row.values())


@tool(
    "Searches the company's IP address spreadsheet. Use it to find the IP of a computer, "
    "which computer, user or department uses an IP, or to list the devices of a department.",
    term="What to look for, e.g. '10.0.5.12', 'FIN-PC03', 'finance', 'printer'",
)
def search_ip_spreadsheet(term: str) -> str:
    rows = all_rows()
    if not rows:
        return "No spreadsheet loaded. Set 'paths' under [spreadsheets] in config.ini."
    found = [r for r in rows if row_matches(term, r[2])]
    if not found:
        return f"Nothing found for '{term}' ({len(rows)} rows searched)."
    limit = 30
    text = "\n".join(
        f"- [{name} / {sheet}] " + " | ".join(f"{k}: {v}" for k, v in row.items())
        for name, sheet, row in found[:limit])
    if len(found) > limit:
        text += f"\n... and {len(found) - limit} more rows. Ask the user to refine the search."
    return f"{len(found)} result(s):\n{text}"


@tool(
    "Lists IPs of a network range that are NOT in any spreadsheet (candidates for a free IP). "
    "Use it when a free or available IP is requested.",
    network="Network range, e.g. '10.0.5.0/24' or just '10.0.5'",
    amount="How many free IPs to show (default 10)",
)
def list_free_ips(network: str, amount: int = 10) -> str:
    network = network.strip()
    if re.fullmatch(r"(\d{1,3}\.){2}\d{1,3}\.?", network):
        network = network.rstrip(".") + ".0/24"
    try:
        net = ipaddress.ip_network(network, strict=False)
    except ValueError:
        return f"Invalid range: '{network}'. Use something like 10.0.5.0/24."
    if net.num_addresses > 4096:
        return "Range too large (maximum /20)."
    used = set()
    for _, _, row in all_rows():
        for v in row.values():
            used.update(_IP.findall(v))
    free = [str(ip) for ip in net.hosts() if str(ip) not in used]
    if not free:
        return f"All IPs of {net} are in the spreadsheet."
    shown = free[: max(1, min(amount, 100))]
    return (
        f"{len(free)} IPs of {net} are not in the spreadsheet. First ones: {', '.join(shown)}.\n"
        "Note: not being in the spreadsheet does not guarantee that the IP is free. "
        "Test it with the ping tool before using it."
    )
