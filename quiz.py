"""Take the Viperfish benchmarks yourself, in your browser.

usage: python3 quiz.py            then open http://localhost:8765

Answers are checked on this Mac by the same scorer the models get. Only the
Python standard library is needed; Swift tasks need Xcode (SwiftUI tasks also
need the iOS platform), plain Swift also works with the Command Line Tools.
The server listens on this computer only (127.0.0.1).
"""
import glob, json, os, re, sys, threading, webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "scripts"))
import score  # noqa: E402

PORT = int(os.environ.get("QUIZ_PORT", "8765"))
NAMES = {
    "sunlight-1.5b": "Viperfish Sunlight 1.5B",
    "qwen2.5-coder-1.5b": "Qwen2.5-Coder 1.5B (base)",
    "twilight": "Viperfish Twilight",
    "qwen3.5-4b": "Qwen3.5-4B (base)",
}
SUITES = {"swiftui": "SwiftUI", "swift": "Plain Swift", "humaneval": "Python (HumanEval)"}
MODEL_ONLY = re.compile(r"\s*Reply with (only )?the .*$", re.S)  # formatting instruction meant for models

TASKS = score.load_tasks()
CHECK_LOCK = threading.Lock()  # one compile at a time keeps memory low


def load_results():
    """model -> {task id: {"ok": bool, "answer": str}} from results/*/."""
    out = {}
    for d in sorted(glob.glob(os.path.join(HERE, "results", "*"))):
        m = os.path.basename(d); r = {}
        for suite in ("swift", "humaneval"):
            sp, ap = os.path.join(d, suite + ".score.json"), os.path.join(d, suite + ".json")
            if os.path.exists(sp) and os.path.exists(ap):
                sc, an = json.load(open(sp)), json.load(open(ap))
                for tid, v in sc.items():
                    r[tid] = {"ok": bool(v["ok"]), "answer": an.get(tid, "")}
        if r:
            out[m] = r
    return out


RESULTS = load_results()


def task_list():
    items = []
    for t in TASKS.values():
        prompt = t["prompt"]
        if t["suite"] == "humaneval":
            start, text = prompt, "Complete this Python function so that it does what its docstring says."
        else:
            start, text = "", MODEL_ONLY.sub("", prompt).strip()
        items.append({"id": t["id"], "suite": t["suite"], "level": t.get("level", ""), "text": text, "start": start})
    order = {"swift": 0, "swiftui": 1, "humaneval": 2}
    lv = {"easy": 0, "medium": 1, "hard": 2, "": 3}
    items.sort(key=lambda x: (order[x["suite"]], lv[x["level"]], x["id"]))
    return items


def reveal(tid):
    t = TASKS[tid]
    r = {"models": [{"name": NAMES.get(m, m), "ok": v[tid]["ok"], "answer": v[tid]["answer"]}
                    for m, v in RESULTS.items() if tid in v]}
    if t["suite"] == "swift":
        r["tests"], r["solution"] = t["test"], t["reference"]
    elif t["suite"] == "humaneval":
        r["tests"], r["solution"] = t["test"], t["prompt"] + t["canonical_solution"]
    return r  # SwiftUI tasks have no tests or model solution beyond "it compiles"


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _local(self):
        host = (self.headers.get("Host") or "").split(":")[0]
        return host in ("localhost", "127.0.0.1")  # blocks DNS-rebinding pages

    def _send(self, code, body, ctype="application/json"):
        data = body.encode() if isinstance(body, str) else body
        self.send_response(code)
        self.send_header("Content-Type", ctype + "; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if not self._local():
            return self._send(403, "{}")
        path = self.path.split("?")[0]
        if path in ("/", "/index.html"):
            return self._send(200, open(os.path.join(HERE, "quiz.html"), "rb").read(), "text/html")
        if path == "/api/tasks":
            return self._send(200, json.dumps({"tasks": task_list(), "suites": SUITES,
                                               "models": [NAMES.get(m, m) for m in RESULTS]}))
        m = re.fullmatch(r"/api/reveal/(.+)", path)
        if m and m.group(1).replace("%2F", "/") in TASKS:
            return self._send(200, json.dumps(reveal(m.group(1).replace("%2F", "/"))))
        self._send(404, "{}")

    def do_POST(self):
        # JSON body only: browsers must preflight that cross-site, and we never answer preflights,
        # so other websites can't make this server run code.
        if not self._local() or self.path != "/api/check" or \
                not (self.headers.get("Content-Type") or "").startswith("application/json"):
            return self._send(403, "{}")
        n = int(self.headers.get("Content-Length") or 0)
        if n > 200_000:
            return self._send(413, "{}")
        req = json.loads(self.rfile.read(n) or b"{}")
        t = TASKS.get(req.get("id"))
        if not t:
            return self._send(404, "{}")
        try:
            with CHECK_LOCK:
                ok, msg = score.check_one(t, req.get("code", ""))
        except SystemExit as e:  # missing Xcode / SDK
            ok, msg = False, str(e)
        except FileNotFoundError:
            ok, msg = False, "swiftc not found: install Xcode or the Command Line Tools (xcode-select --install)"
        self._send(200, json.dumps({"ok": ok, "msg": msg}))


def main():
    srv = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    url = f"http://localhost:{PORT}"
    print(f"Viperfish quiz running at {url}  (Ctrl+C to stop)")
    if not os.environ.get("QUIZ_NO_BROWSER"):
        webbrowser.open(url)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
