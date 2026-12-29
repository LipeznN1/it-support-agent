"""Knowledge base: .md / .txt files in the knowledge folder.

New or edited files are used from the next question on. The search ranks the
excerpts by words (BM25), with no additional model.
"""
import datetime
import math
import os
import re
from collections import Counter

from config import CFG, resolve_path
from text import normalize
from tools import tool

FOLDER = resolve_path(CFG.get("knowledge", "folder", fallback="knowledge"))
LEARNED_FILE = os.path.join(FOLDER, "learned-from-chat.md")
SOLVED_FILE = os.path.join(FOLDER, "issues", "solved-from-chat.md")

_STOPWORDS = set(
    # English
    "a an and are as at be by can do does for from how i in is it my of on or that the this to "
    "was what when where which who why will with you your "
    # Portuguese
    "o e de da das dos em no na nos nas um uma uns umas para por com sem que qual quais "
    "como onde quando quem se ao aos os ou mais menos meu minha seu sua isso esse "
    "essa este esta tem ter foi sao pra pro".split()
)
_cache = {"signature": None, "excerpts": [], "idf": {}, "average": 1.0}


def _tokens(text):
    out = []
    # IPs and names such as 'srv-files01' stay as a single word
    for t in re.findall(r"[a-z0-9]+(?:[.\-_][a-z0-9]+)*", normalize(text)):
        if t in _STOPWORDS or len(t) < 2:
            continue
        if len(t) > 4 and t.endswith("s") and not t[-2].isdigit():
            t = t[:-1]  # simple plural: printers -> printer
        out.append(t)
    return out


def _files():
    found = []
    for root, _, names in os.walk(FOLDER):
        # files starting with "_" (e.g. _TEMPLATE.md) are ignored
        found += [os.path.join(root, n) for n in names
                  if n.lower().endswith((".md", ".txt")) and not n.startswith("_")]
    return sorted(found)


def _split(text, name):
    """Splits the file into excerpts, one per '#' or '##' heading.

    '###' headings (Symptoms, Cause, Solution) stay inside the excerpt, so the
    search returns the whole issue. Long excerpts are cut at a blank line after
    about 2000 characters."""
    excerpts, title, buffer = [], name, []

    def close():
        body = "\n".join(buffer).strip()
        if body:
            excerpts.append((title, body))
        buffer.clear()

    for line in text.splitlines():
        level = len(line) - len(line.lstrip("#"))
        if 1 <= level <= 2:
            close()
            title = line.strip("# \t") or name
            continue
        buffer.append(line)
        if not line.strip() and sum(len(x) for x in buffer) > 2000:
            close()
    close()
    return excerpts


def _load():
    files = _files()
    signature = tuple((f, os.path.getmtime(f)) for f in files)
    if signature == _cache["signature"]:
        return
    excerpts = []
    for path in files:
        try:
            with open(path, encoding="utf-8-sig") as f:
                text = f.read()
        except UnicodeDecodeError:
            with open(path, encoding="cp1252") as f:
                text = f.read()
        name = os.path.relpath(path, FOLDER)
        for title, body in _split(text, name):
            excerpts.append({"file": name, "title": title, "text": body,
                             "tf": Counter(_tokens(title + " " + body))})
    n = max(len(excerpts), 1)
    df = Counter(t for e in excerpts for t in e["tf"])
    _cache.update(
        signature=signature, excerpts=excerpts,
        idf={t: math.log(1 + (n - d + 0.5) / (d + 0.5)) for t, d in df.items()},
        average=sum(sum(e["tf"].values()) for e in excerpts) / n or 1.0,
    )


def search(question, limit=4, minimum=0.0):
    """Returns the most relevant [(score, excerpt)] (BM25)."""
    _load()
    terms = set(_tokens(question))
    k1, b = 1.5, 0.75
    scored = []
    for e in _cache["excerpts"]:
        size = sum(e["tf"].values())
        score = 0.0
        for t in terms:
            f = e["tf"].get(t)
            if f:
                score += _cache["idf"][t] * f * (k1 + 1) / (f + k1 * (1 - b + b * size / _cache["average"]))
        if score > minimum:
            scored.append((score, e))
    scored.sort(key=lambda x: -x[0])
    return scored[:limit]


def _format(results):
    return "\n\n".join(f"[Source: {e['file']} > {e['title']}]\n{e['text']}" for _, e in results)


def automatic_context(question) -> str:
    """Relevant excerpts added to the prompt, since small models sometimes
    forget to call the search tool."""
    return _format(search(question, limit=3, minimum=2.5))


def statistics():
    _load()
    return {"files": len(_cache["signature"] or ()), "excerpts": len(_cache["excerpts"])}


def has_password(text: str) -> bool:
    return bool(re.search(r"\b(passwords?|passwd|pwd|senhas?)\b", normalize(text)))


def save(subject: str, information: str) -> str:
    """Adds a note to the knowledge base. Raises ValueError if it mentions a password."""
    if has_password(subject + " " + information):
        raise ValueError("Not saved: the text mentions a password. Do not store passwords in the knowledge base.")
    os.makedirs(FOLDER, exist_ok=True)
    new = not os.path.exists(LEARNED_FILE)
    with open(LEARNED_FILE, "a", encoding="utf-8") as f:
        if new:
            f.write("# Learned from the chat\n\nNotes saved by the agent. They can be edited or deleted.\n\n")
        date = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
        f.write(f"## {subject.strip()}\n_Saved on {date}_\n\n{information.strip()}\n\n")
    return "Saved to the knowledge base."


@tool(
    "Searches the internal IT knowledge base: procedures, tutorials, contacts, suppliers, "
    "company rules, network ranges, servers. Use it for 'how to' questions and for "
    "information that is not about a specific computer.",
    question="Keywords or the user's question",
)
def search_knowledge(question: str) -> str:
    return _format(search(question)) or "Nothing about this in the knowledge base."


@tool(
    "Saves new information to the knowledge base. Use it ONLY when the user explicitly "
    "asks to remember, note, learn or save something.",
    subject="Short title, e.g. 'HR printer'",
    information="The complete text to save, e.g. 'The HR printer is an HP M428, IP 10.0.20.11.'",
)
def save_knowledge(subject: str, information: str) -> str:
    try:
        return save(subject, information)
    except ValueError as e:
        return str(e)


@tool(
    "Records an issue that was SOLVED and how it was solved. Use it ONLY when the user asks "
    "to record the solution of an issue or ticket.",
    issue="Short title of the issue, e.g. 'HR printer does not print'",
    symptoms="How the issue appears, in the user's words, and error messages",
    solution="What solved it, in steps",
    cause="The cause, if known",
)
def record_solution(issue: str, symptoms: str, solution: str, cause: str = "") -> str:
    if has_password(" ".join((issue, symptoms, solution, cause))):
        return "Not saved: the text mentions a password. Remove it and try again."
    os.makedirs(os.path.dirname(SOLVED_FILE), exist_ok=True)
    new = not os.path.exists(SOLVED_FILE)
    date = datetime.datetime.now().strftime("%Y-%m-%d")
    with open(SOLVED_FILE, "a", encoding="utf-8") as f:
        if new:
            f.write("# Solved issues (recorded from the chat)\n\n"
                    "Review from time to time: correct, merge duplicates and delete what is outdated.\n\n")
        f.write(f"## {issue.strip()}\n_Recorded on {date}_\n\n### Symptoms\n{symptoms.strip()}\n\n")
        if cause.strip():
            f.write(f"### Cause\n{cause.strip()}\n\n")
        f.write(f"### Solution\n{solution.strip()}\n\n")
    return "Solution recorded in the knowledge base."
