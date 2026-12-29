"""Queries to the OCS Inventory MySQL database (read-only).

Tables used (OCS default schema): hardware, bios, networks, drives,
software + software_name (OCS 2.9+) or softwares (older versions).
"""
from config import CFG
from tools import tool


def _ocs(key, default=""):
    return CFG.get("ocs", key, fallback=default).strip()


def _query(sql, params=()):
    if _ocs("mode", "off").lower() != "mysql":
        raise RuntimeError(
            "OCS Inventory is not configured. Fill in the [ocs] section of config.ini "
            "(mode = mysql, host, user and password) and restart the agent."
        )
    import pymysql

    con = pymysql.connect(
        host=_ocs("host"), port=int(_ocs("port", "3306") or 3306),
        user=_ocs("user"), password=CFG.get("ocs", "password", fallback=""),
        database=_ocs("database", "ocsweb") or "ocsweb", charset="utf8mb4",
        connect_timeout=5, read_timeout=30,
        cursorclass=pymysql.cursors.DictCursor,
    )
    try:
        with con.cursor() as cur:
            try:  # extra protection besides the read-only user
                cur.execute("SET SESSION TRANSACTION READ ONLY")
            except pymysql.MySQLError:
                pass
            cur.execute(sql, params)
            return cur.fetchall()
    finally:
        con.close()


def _like(term: str) -> str:
    term = term.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{term}%"


def _table(rows, columns):
    """List of dicts -> markdown table."""
    if not rows:
        return "(no results)"
    header = "| " + " | ".join(columns) + " |\n|" + "---|" * len(columns)
    body = "\n".join(
        "| " + " | ".join(str(r.get(c) if r.get(c) is not None else "") for c in columns) + " |"
        for r in rows
    )
    return f"{header}\n{body}"


def _link(id_):
    url = _ocs("web_url").rstrip("/")
    return f"{url}/index.php?function=computer&head=1&systemid={id_}" if url else ""


@tool(
    "Finds computers in OCS Inventory by computer name, IP, MAC address, "
    "logged-in user or serial number. Returns a short list.",
    term="Name (or part of it), IP, MAC, user or serial number",
)
def search_computer_ocs(term: str) -> str:
    like = _like(term)
    rows = _query(
        """SELECT h.ID, h.NAME AS Name, h.IPADDR AS IP, h.USERID AS User,
                  h.OSNAME AS OS, h.LASTCOME AS LastContact,
                  b.SMANUFACTURER AS Manufacturer, b.SMODEL AS Model, b.SSN AS Serial
           FROM hardware h LEFT JOIN bios b ON b.HARDWARE_ID = h.ID
           WHERE h.NAME LIKE %s OR h.IPADDR LIKE %s OR h.USERID LIKE %s OR b.SSN LIKE %s
              OR h.ID IN (SELECT n.HARDWARE_ID FROM networks n
                          WHERE n.IPADDRESS LIKE %s OR n.MACADDR LIKE %s)
           ORDER BY h.LASTCOME DESC LIMIT 25""",
        (like,) * 6,
    )
    if not rows:
        return f"No computer in OCS matches '{term}'."
    cols = ["ID", "Name", "IP", "User", "OS", "LastContact", "Manufacturer", "Model", "Serial"]
    return f"{len(rows)} computer(s) (max. 25):\n" + _table(rows, cols)


@tool(
    "Shows the full record of ONE computer in OCS: processor, memory, "
    "system, network cards, disks and number of installed programs.",
    computer="Exact computer name or OCS ID",
)
def computer_details_ocs(computer: str) -> str:
    computer = computer.strip()
    field = "h.ID = %s" if computer.isdigit() else "h.NAME = %s"
    hw = _query(
        f"""SELECT h.ID, h.NAME, h.IPADDR, h.USERID, h.WORKGROUP, h.OSNAME, h.OSVERSION,
                   h.PROCESSORT, h.PROCESSORN, h.MEMORY, h.LASTDATE, h.LASTCOME,
                   b.SMANUFACTURER, b.SMODEL, b.SSN, b.BVERSION
            FROM hardware h LEFT JOIN bios b ON b.HARDWARE_ID = h.ID
            WHERE {field} LIMIT 1""",
        (computer,),
    )
    if not hw:
        return f"Computer '{computer}' not found. Use search_computer_ocs to find the exact name."
    h = hw[0]
    id_ = h["ID"]
    networks = _query(
        "SELECT DESCRIPTION, IPADDRESS, MACADDR, STATUS FROM networks WHERE HARDWARE_ID = %s", (id_,))
    disks = _query(
        "SELECT LETTER, TYPE, TOTAL, FREE FROM drives WHERE HARDWARE_ID = %s AND TOTAL > 0", (id_,))
    try:
        count = _query("SELECT COUNT(*) AS n FROM software WHERE HARDWARE_ID = %s", (id_,))[0]["n"]
    except Exception:  # noqa: BLE001 - older OCS
        count = _query("SELECT COUNT(*) AS n FROM softwares WHERE HARDWARE_ID = %s", (id_,))[0]["n"]

    memory = f"{round((h['MEMORY'] or 0) / 1024, 1)} GB" if h.get("MEMORY") else "?"
    parts = [
        f"Name: {h['NAME']} (OCS ID {id_})",
        f"User: {h['USERID']} | Domain/Workgroup: {h['WORKGROUP']}",
        f"Main IP: {h['IPADDR']}",
        f"System: {h['OSNAME']} {h['OSVERSION'] or ''}",
        f"Processor: {h['PROCESSORT']} ({h['PROCESSORN']} CPU) | Memory: {memory}",
        f"Manufacturer/Model: {h['SMANUFACTURER']} {h['SMODEL']} | Serial: {h['SSN']} | BIOS: {h['BVERSION']}",
        f"Last inventory: {h['LASTDATE']} | Last contact: {h['LASTCOME']}",
        f"Installed programs: {count}",
        "Network cards:\n" + _table(networks, ["DESCRIPTION", "IPADDRESS", "MACADDR", "STATUS"]),
        "Disks (MB):\n" + _table(disks, ["LETTER", "TYPE", "TOTAL", "FREE"]),
    ]
    if _link(id_):
        parts.append(f"OCS link: {_link(id_)}")
    return "\n".join(parts)


@tool(
    "Lists which computers have a program installed (e.g. AutoCAD, Office, AnyDesk).",
    software="Name or part of the name of the program",
)
def search_software_ocs(software: str) -> str:
    like = _like(software)
    try:  # OCS 2.9 or later
        rows = _query(
            """SELECT h.NAME AS Computer, h.USERID AS User, n.NAME AS Software, v.VERSION AS Version
               FROM software s JOIN software_name n ON n.ID = s.NAME_ID
               LEFT JOIN software_version v ON v.ID = s.VERSION_ID
               JOIN hardware h ON h.ID = s.HARDWARE_ID
               WHERE n.NAME LIKE %s ORDER BY h.NAME LIMIT 60""", (like,))
    except Exception as e:  # noqa: BLE001
        if "software_name" not in str(e) and "1146" not in str(e):
            raise
        rows = _query(
            """SELECT h.NAME AS Computer, h.USERID AS User, s.NAME AS Software, s.VERSION AS Version
               FROM softwares s JOIN hardware h ON h.ID = s.HARDWARE_ID
               WHERE s.NAME LIKE %s ORDER BY h.NAME LIMIT 60""", (like,))
    if not rows:
        return f"No computer has a program similar to '{software}'."
    note = " (limited to 60 rows)" if len(rows) == 60 else ""
    return f"{len(rows)} installation(s){note}:\n" + _table(rows, ["Computer", "User", "Software", "Version"])


@tool(
    "Lists computers that have not contacted OCS for X days "
    "(possibly turned off, disconnected or discarded).",
    days="Number of days without contact (default 30)",
)
def inactive_computers_ocs(days: int = 30) -> str:
    rows = _query(
        """SELECT NAME AS Name, IPADDR AS IP, USERID AS User, LASTCOME AS LastContact
           FROM hardware WHERE LASTCOME < NOW() - INTERVAL %s DAY
           ORDER BY LASTCOME LIMIT 60""", (int(days),))
    if not rows:
        return f"All computers contacted OCS in the last {days} days."
    return f"{len(rows)} computer(s) without contact for more than {days} days (max. 60):\n" + _table(
        rows, ["Name", "IP", "User", "LastContact"])


_GROUPS = {
    "system": "h.OSNAME",
    "manufacturer": "b.SMANUFACTURER",
    "model": "b.SMODEL",
    "workgroup": "h.WORKGROUP",
    "processor": "h.PROCESSORT",
}


@tool(
    "Counts the computers in OCS grouped by one criterion. Use it for questions "
    "such as 'how many computers run Windows 10?' or 'how many Dell laptops?'.",
    group_by="One of: system, manufacturer, model, workgroup, processor",
)
def count_computers_ocs(group_by: str = "system") -> str:
    column = _GROUPS.get(group_by.strip().lower())
    if not column:  # text from the model never goes into the SQL
        return f"Invalid criterion. Use one of: {', '.join(_GROUPS)}."
    rows = _query(
        f"""SELECT {column} AS Value, COUNT(*) AS Quantity
            FROM hardware h LEFT JOIN bios b ON b.HARDWARE_ID = h.ID
            GROUP BY {column} ORDER BY Quantity DESC LIMIT 40""")
    total = sum(r["Quantity"] for r in rows)
    return f"Total: {total} computers.\n" + _table(rows, ["Value", "Quantity"])
