"""Web server of the IT Support Agent (Python standard library only).

  GET  /                           chat page
  POST /api/chat                   chat used by the page (NDJSON events)
  POST /api/learn                  saves a note to the knowledge base
  GET  /api/status                 state of the data sources
  GET  /v1/models, POST /v1/chat/completions
                                   OpenAI-compatible API, for use in Open WebUI
"""
import json
import os
import time
import urllib.request
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import agent
import tools
from config import BASE, CFG
from tools import knowledge, spreadsheets

MODEL_NAME = "it-support-agent"
TOOL_MARK = "> 🔧"  # informative lines, not sent back to the model


def _text_of(content):
    """Open WebUI may send the content as a list [{type: text, text: ...}]."""
    if isinstance(content, list):
        return "\n".join(p.get("text", "") for p in content if isinstance(p, dict))
    return str(content or "")


def _clean_history(messages):
    out = []
    for m in messages or []:
        if m.get("role") not in ("user", "assistant"):
            continue
        text = _text_of(m.get("content"))
        if m["role"] == "assistant":
            text = "\n".join(l for l in text.splitlines() if not l.startswith(TOOL_MARK)).strip()
        if text:
            out.append({"role": m["role"], "content": text})
    return out


def _format_args(args):
    return ", ".join(f"{k}={v!r}" for k, v in (args or {}).items())


def _status():
    try:
        with urllib.request.urlopen(agent.OLLAMA + "/api/version", timeout=3) as r:
            ollama = "ok (version " + json.loads(r.read())["version"] + ")"
    except Exception:  # noqa: BLE001
        ollama = "OFF"
    by_file = {}
    for name, _, _ in spreadsheets.all_rows():
        by_file[name] = by_file.get(name, 0) + 1
    return {
        "model": agent.MODEL,
        "ollama": ollama,
        "spreadsheets": [{"file": f, "rows": n} for f, n in by_file.items()],
        "spreadsheet_errors": spreadsheets.ERRORS,
        "ocs": CFG.get("ocs", "mode", fallback="off"),
        "knowledge": knowledge.statistics(),
        "tools": list(tools.REGISTRY),
    }


class Handler(BaseHTTPRequestHandler):
    server_version = "ITSupportAgent/1.0"

    def log_message(self, fmt, *args):
        print(time.strftime("%H:%M:%S"), self.address_string(), fmt % args)

    def _json(self, obj, code=200):
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _read_json(self):
        n = int(self.headers.get("Content-Length") or 0)
        return json.loads(self.rfile.read(n) or b"{}")

    def _start_stream(self, content_type):
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()

    def _send(self, data: bytes):
        self.wfile.write(data)
        self.wfile.flush()

    def do_GET(self):
        if self.path in ("/", "/index.html"):
            with open(os.path.join(BASE, "web", "index.html"), "rb") as f:
                body = f.read()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        elif self.path == "/api/status":
            self._json(_status())
        elif self.path.rstrip("/") == "/v1/models":
            self._json({"object": "list", "data": [
                {"id": MODEL_NAME, "object": "model", "created": 0, "owned_by": "local"}]})
        else:
            self._json({"error": "not found"}, 404)

    def do_POST(self):
        # requiring JSON keeps other websites from posting through the user's browser
        if self.headers.get_content_type() != "application/json":
            return self._json({"error": "send application/json"}, 415)
        try:
            body = self._read_json()
        except ValueError:
            return self._json({"error": "invalid JSON"}, 400)
        if self.path == "/api/chat":
            self._chat_page(body)
        elif self.path == "/api/learn":
            subject, info = body.get("subject", "").strip(), body.get("information", "").strip()
            if not subject or not info:
                return self._json({"error": "Fill in the subject and the information."}, 400)
            try:
                self._json({"ok": knowledge.save(subject, info)})
            except ValueError as e:
                self._json({"error": str(e)}, 400)
        elif self.path.rstrip("/") == "/v1/chat/completions":
            self._chat_openai(body)
        else:
            self._json({"error": "not found"}, 404)

    def _chat_page(self, body):
        self._start_stream("application/x-ndjson; charset=utf-8")
        try:
            for kind, data in agent.answer(_clean_history(body.get("messages"))):
                self._send((json.dumps({"type": kind, "data": data}, ensure_ascii=False) + "\n").encode())
        except Exception as e:  # noqa: BLE001
            self._send((json.dumps({"type": "error", "data": str(e)}, ensure_ascii=False) + "\n").encode())

    def _chat_openai(self, body):
        history = _clean_history(body.get("messages"))
        id_ = "chatcmpl-" + uuid.uuid4().hex[:12]

        def parts():
            try:
                for kind, data in agent.answer(history):
                    if kind == "text":
                        yield data
                    elif kind == "tool":
                        yield f"\n{TOOL_MARK} `{data['name']}({_format_args(data['args'])})`\n\n"
            except Exception as e:  # noqa: BLE001
                yield f"\n\n**Error:** {e}"

        if not body.get("stream"):
            text = "".join(parts())
            return self._json({
                "id": id_, "object": "chat.completion", "created": int(time.time()), "model": MODEL_NAME,
                "choices": [{"index": 0, "finish_reason": "stop",
                             "message": {"role": "assistant", "content": text}}],
            })

        self._start_stream("text/event-stream; charset=utf-8")

        def sse(delta, finish=None):
            packet = {"id": id_, "object": "chat.completion.chunk", "created": int(time.time()),
                      "model": MODEL_NAME, "choices": [{"index": 0, "delta": delta, "finish_reason": finish}]}
            self._send(f"data: {json.dumps(packet, ensure_ascii=False)}\n\n".encode())

        sse({"role": "assistant"})
        for p in parts():
            sse({"content": p})
        sse({}, "stop")
        self._send(b"data: [DONE]\n\n")


def main():
    host = CFG.get("server", "host", fallback="127.0.0.1")
    port = CFG.getint("server", "port", fallback=8090)
    server = ThreadingHTTPServer((host, port), Handler)
    print(f"IT Support Agent running at http://{'127.0.0.1' if host == '0.0.0.0' else host}:{port}")
    print(f"Model: {agent.MODEL} | Tools: {', '.join(tools.REGISTRY)}")
    print("Close this window to stop.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
