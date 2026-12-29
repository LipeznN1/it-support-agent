"""Agent loop: talks to Ollama and runs the tools the model asks for.

Steps for each question:
  1. build the system prompt (rules.md + relevant knowledge base excerpts)
  2. send the conversation and the list of tools to the model
  3. if the model asks for tools, run them, return the results and go back to 2
  4. when the model answers with text, finish
"""
import datetime
import json
import os
import urllib.error
import urllib.request

import tools
from config import BASE, CFG
from tools import knowledge

tools.load_all()

MODEL = CFG.get("ai", "model", fallback="qwen2.5:7b")
OLLAMA = CFG.get("ai", "ollama_url", fallback="http://127.0.0.1:11434").rstrip("/")
MAX_STEPS = CFG.getint("ai", "max_steps", fallback=6)
_supports_think = {"value": True}


def _rules() -> str:
    """Read on every question, so changes to rules.md apply immediately."""
    try:
        with open(os.path.join(BASE, "rules.md"), encoding="utf-8-sig") as f:
            return f.read()
    except FileNotFoundError:
        return "You are the company's IT assistant."


def _ollama(messages):
    """Calls /api/chat in streaming mode and yields each chunk (dict)."""
    payload = {
        "model": MODEL,
        "messages": messages,
        "tools": tools.schemas(),
        "stream": True,
        "keep_alive": "15m",  # keeps the model loaded between questions
        "options": {
            "temperature": CFG.getfloat("ai", "temperature", fallback=0.2),
            "num_ctx": CFG.getint("ai", "context", fallback=8192),
        },
    }
    if _supports_think["value"]:
        payload["think"] = False  # reasoning models are too slow with tools
    req = urllib.request.Request(
        OLLAMA + "/api/chat", data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    try:
        response = urllib.request.urlopen(req, timeout=600)
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", "replace")
        if "think" in body and _supports_think["value"]:
            _supports_think["value"] = False
            yield from _ollama(messages)
            return
        raise RuntimeError(f"Ollama rejected the request: {body}") from e
    except urllib.error.URLError as e:
        raise RuntimeError(f"Could not reach Ollama at {OLLAMA}. Is it running? ({e.reason})") from e
    with response:
        for line in response:
            if line.strip():
                chunk = json.loads(line)
                if "error" in chunk:
                    raise RuntimeError(chunk["error"])
                yield chunk


def answer(history):
    """history = [{"role": "user"|"assistant", "content": "..."}].

    Yields events (type, data):
      ("text", "part of the answer")
      ("tool", {"name": ..., "args": {...}})
      ("result", {"name": ..., "result": "..."})
    """
    last = next((m["content"] for m in reversed(history) if m["role"] == "user"), "")
    now = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
    system = f"{_rules()}\n\nCurrent date and time: {now}."
    excerpts = knowledge.automatic_context(last)
    if excerpts:
        system += ("\n\n# Knowledge base excerpts that may help with this question\n"
                   "(ignore them if they are not relevant)\n\n" + excerpts)

    messages = [{"role": "system", "content": system}] + history[-20:]

    for _ in range(MAX_STEPS):
        text, calls = "", []
        for chunk in _ollama(messages):
            msg = chunk.get("message") or {}
            if msg.get("content"):
                text += msg["content"]
                yield "text", msg["content"]
            calls += msg.get("tool_calls") or []
        if not calls:
            return

        messages.append({"role": "assistant", "content": text, "tool_calls": calls})
        for c in calls:
            name = c["function"]["name"]
            args = c["function"].get("arguments") or {}
            yield "tool", {"name": name, "args": args}
            result = tools.run(name, args)
            yield "result", {"name": name, "result": result[:3000]}
            messages.append({"role": "tool", "tool_name": name, "content": result[:8000]})

    yield "text", "\n\n_(Stopped: too many lookups in a row. Try a more specific question.)_"
