"""Score answers made by generate.py.

usage: python scripts/score.py swift     ANSWERS.json   (needs Xcode with the iOS Simulator SDK)
       python scripts/score.py humaneval ANSWERS.json

The first ```swift / ```python block of each answer is extracted (or the whole answer if there is none).
- SwiftUI tasks (ui*): pass if the code type-checks against the iOS simulator SDK, target iOS 17.
- Plain Swift tasks (sw*): pass if the code compiles and the task's precondition() asserts all hold at run time.
- HumanEval: pass if the official HumanEval check() runs without error.
Model code runs inside macOS sandbox-exec with network access and writes outside a temp folder denied.
A per-task breakdown is written next to the answers as ANSWERS.score.json.
"""
import json, os, re, subprocess, sys, tempfile
from guard import run_guarded

HERE = os.path.dirname(os.path.abspath(__file__))
TASKS = os.path.join(HERE, "..", "tasks")
def _xdev():
    if os.environ.get("DEVELOPER_DIR"):
        return os.environ["DEVELOPER_DIR"]
    if os.path.isdir("/Applications/Xcode.app/Contents/Developer"):
        return "/Applications/Xcode.app/Contents/Developer"
    r = subprocess.run(["xcode-select", "-p"], capture_output=True, text=True)  # Command Line Tools: plain Swift only
    return r.stdout.strip()


XDEV = _xdev()
XENV = dict(os.environ, DEVELOPER_DIR=XDEV)
PLUGINS = XDEV + "/Platforms/MacOSX.platform/Developer/usr/lib/swift/host/plugins"
SANDBOX = '(version 1)(allow default)(deny network*)(deny file-write* (require-not (subpath "%s")))'


def extract(text, lang):
    m = re.search(r"```(?:%s)?[^\n]*\n(.*?)(?:```|$)" % lang, text, re.S)
    return (m.group(1) if m else text).strip()


def sim_sdk():
    r = subprocess.run(["xcrun", "--sdk", "iphonesimulator", "--show-sdk-path"], capture_output=True, text=True, env=XENV)
    if r.returncode:
        raise SystemExit("iOS Simulator SDK not found: install Xcode (and the iOS platform), or set DEVELOPER_DIR")
    return r.stdout.strip()


def swiftui_check(code, sdk):
    with tempfile.TemporaryDirectory() as d:
        f = os.path.join(d, "main.swift"); open(f, "w").write(code)
        err = "compile failed"
        for flags in ([], ["-parse-as-library"]):
            rc, so, se, why = run_guarded(["swiftc", "-typecheck", "-sdk", sdk, "-target", "arm64-apple-ios17.0-simulator",
                                           "-plugin-path", PLUGINS, *flags, f], 120, 2500, env=XENV)
            if why:
                err = why; continue
            if rc == 0:
                return True, ""
            err = se
        return False, "\n".join(l for l in err.splitlines() if "error:" in l)[:200]


def swift_build_run(src, timeout=60):
    with tempfile.TemporaryDirectory() as d:
        d = os.path.realpath(d); f = os.path.join(d, "main.swift"); open(f, "w").write(src)
        rc, so, se, why = run_guarded(["swiftc", "-o", os.path.join(d, "t"), f], 240, 2500, env=XENV, cwd=d)
        if why or rc:
            return False, "COMPILE " + (why or "\n".join(l for l in se.splitlines() if "error:" in l))[:200]
        rc, so, se, why = run_guarded(["sandbox-exec", "-p", SANDBOX % d, os.path.join(d, "t")], timeout, 800, cwd=d)
        if why:
            return False, why.upper()
        return (True, "") if rc == 0 else (False, "RUNFAIL " + se[-150:])


def run_py(src, timeout=10):
    with tempfile.TemporaryDirectory() as d:
        d = os.path.realpath(d); f = os.path.join(d, "t.py"); open(f, "w").write(src)
        try:
            r = subprocess.run(["sandbox-exec", "-p", SANDBOX % d, "/usr/bin/python3", "-I", f],
                               cwd=d, capture_output=True, text=True, timeout=timeout)
            return r.returncode == 0
        except subprocess.TimeoutExpired:
            return False


def load_tasks():
    """id -> task, for every suite."""
    t = {x["id"]: dict(x, suite="swiftui") for x in json.load(open(os.path.join(TASKS, "swiftui.json")))}
    t.update({x["id"]: dict(x, suite="swift") for x in json.load(open(os.path.join(TASKS, "swift.json")))})
    t.update({x["task_id"]: dict(x, id=x["task_id"], suite="humaneval") for x in json.load(open(os.path.join(TASKS, "humaneval.json")))})
    return t


def check_python(code, h):
    imports = "\n".join(l for l in h["prompt"].splitlines() if l.startswith(("import ", "from ")))
    body = code if re.search(r"def\s+%s\b" % re.escape(h["entry_point"]), code) else h["prompt"] + code
    return run_py(imports + "\n" + body + "\n\n" + h["test"] + "\ncheck(%s)\n" % h["entry_point"])


def check_one(task, code):
    """Check one answer (raw code, no markdown). Returns (ok, message)."""
    if task["suite"] == "humaneval":
        return check_python(code, task), ""
    if task["suite"] == "swiftui":
        ok, msg = swiftui_check(code, sim_sdk())
    else:
        ok, msg = swift_build_run(code + "\n\n" + task["test"])
    return ok, re.sub(r"/(?:private/)?var/folders/\S*", "main.swift", msg)


def score_swift(answers, out):
    tasks = {t["id"]: t for t in json.load(open(os.path.join(TASKS, "swiftui.json"))) + json.load(open(os.path.join(TASKS, "swift.json")))}
    sdk = sim_sdk()
    for tid, txt in answers.items():
        if tid in out:
            continue
        t = tasks[tid]; code = extract(txt, "swift")
        ok, msg = swiftui_check(code, sdk) if tid.startswith("ui") else swift_build_run(code + "\n\n" + t["test"])
        msg = re.sub(r"/(?:private/)?var/folders/\S*", "main.swift", msg)  # drop local temp paths
        out[tid] = {"ok": ok, "level": t["level"], "msg": msg}
        yield tid, ok, msg

    def rate(f):
        v = [x for k, x in out.items() if f(k, x)]
        return f"{sum(x['ok'] for x in v)}/{len(v)}"
    print("SwiftUI", rate(lambda k, x: k.startswith("ui")), "| plain Swift", rate(lambda k, x: k.startswith("sw")),
          "| easy", rate(lambda k, x: x["level"] == "easy"), "medium", rate(lambda k, x: x["level"] == "medium"),
          "hard", rate(lambda k, x: x["level"] == "hard"), "| total", rate(lambda k, x: True))


def score_humaneval(answers, out):
    he = {h["task_id"]: h for h in json.load(open(os.path.join(TASKS, "humaneval.json")))}
    for tid, txt in answers.items():
        if tid in out:
            continue
        ok = check_python(extract(txt, "python"), he[tid])
        out[tid] = {"ok": ok}
        yield tid, ok, ""
    n = sum(x["ok"] for x in out.values())
    print(f"HumanEval {n}/{len(out)} = {100 * n / len(out):.1f}%")


def main():
    if len(sys.argv) != 3 or sys.argv[1] not in ("swift", "humaneval"):
        raise SystemExit(__doc__)
    suite, path = sys.argv[1:]
    answers = json.load(open(path))
    outp = os.path.splitext(path)[0] + ".score.json"
    out = json.load(open(outp)) if os.path.exists(outp) else {}  # resumes
    scorer = score_swift if suite == "swift" else score_humaneval
    for tid, ok, msg in scorer(answers, out):
        json.dump(out, open(outp, "w"), indent=1)
        print(tid, "OK" if ok else "FAIL " + msg[:90].replace("\n", " "), flush=True)


if __name__ == "__main__":
    main()
