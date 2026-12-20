import subprocess, time, os, signal
def run_guarded(cmd, timeout, mem_mb, **kw):
    """Run cmd; kill it (and its group) if wall time > timeout or RSS (incl. children) > mem_mb. Returns (rc, stdout, stderr, reason)."""
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, start_new_session=True, **kw)
    t0 = time.time(); reason = ""
    while p.poll() is None:
        time.sleep(0.25)
        try:
            out = subprocess.run(["ps", "-o", "rss=", "-g", str(os.getpgid(p.pid))], capture_output=True, text=True).stdout
            rss = sum(int(x) for x in out.split()) / 1024
        except Exception:
            rss = 0
        if rss > mem_mb: reason = f"memory>{mem_mb}MB"
        elif time.time() - t0 > timeout: reason = "timeout"
        if reason:
            try: os.killpg(os.getpgid(p.pid), signal.SIGKILL)
            except Exception: pass
            break
    so, se = p.communicate()
    return p.returncode, so, se, reason
