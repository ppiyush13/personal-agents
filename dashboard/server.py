#!/usr/bin/env python3
"""Command center for the Personal Agents Hackathon.

Reads live state from this machine only:
  keys present, service health, Harbour jobs, traceroot traces, smol machines,
  repo status, board, evidence files.

    python3 dashboard/server.py          # http://127.0.0.1:8099

No dependencies. Nothing is faked: unknown state is grey, not green.
"""

from __future__ import annotations

import json
import os
import re
import shlex
import subprocess
import threading
import time
from datetime import datetime, time as dtime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ENV_FILE = Path.home() / ".hackathon-env"
FREEZE = datetime.now().replace(hour=17, minute=0, second=0, microsecond=0)
PORT = int(os.environ.get("DASHBOARD_PORT", "8099"))

CACHE = {"at": 0.0, "data": None}
LOCK = threading.Lock()


def load_env() -> dict[str, str]:
    env = dict(os.environ)
    if ENV_FILE.exists():
        for line in ENV_FILE.read_text(errors="ignore").splitlines():
            m = re.match(r"^export ([A-Z0-9_]+)=(.*)$", line.strip())
            if not m:
                continue
            try:
                env[m.group(1)] = shlex.split(m.group(2))[0]
            except Exception:
                pass
    return env


ENV = load_env()


def run(cmd: str, timeout: int = 10, extra_env: dict[str, str] | None = None):
    started = time.time()
    try:
        p = subprocess.run(
            cmd, shell=True, capture_output=True, text=True, timeout=timeout,
            env={**ENV, **(extra_env or {})},
        )
        return {
            "code": p.returncode,
            "out": (p.stdout or "").strip(),
            "err": (p.stderr or "").strip(),
            "ms": int((time.time() - started) * 1000),
        }
    except subprocess.TimeoutExpired:
        return {"code": 124, "out": "", "err": "timeout", "ms": timeout * 1000}


def run_zsh(cmd: str, timeout: int = 15):
    """CLI checks need the login shell: notte/traceroot live on PATH set by .zshrc."""
    started = time.time()
    try:
        p = subprocess.run(["zsh", "-ic", cmd], capture_output=True, text=True,
                           timeout=timeout, env=ENV)
        return {"code": p.returncode, "out": (p.stdout or "").strip(),
                "err": (p.stderr or "").strip(), "ms": int((time.time() - started) * 1000)}
    except subprocess.TimeoutExpired:
        return {"code": 124, "out": "", "err": "timeout", "ms": timeout * 1000}


def http_status(url: str, headers: dict[str, str], timeout: int = 8):
    h = " ".join(f'-H {shlex.quote(f"{k}: {v}")}' for k, v in headers.items())
    return run(f"curl -s -o /dev/null -w '%{{http_code}}' -m {timeout} {h} {shlex.quote(url)}", timeout + 2)


def check_keys() -> dict:
    wanted = ["OPENAI_API_KEY", "ANTHROPIC_API_KEY", "NOTTE_API_KEY",
              "TRACEROOT_API_KEY", "SMOL_CLOUD_TOKEN", "PHOTON_API_KEY", "PRIMITIVE_API_KEY"]
    items = [{"name": k.replace("_API_KEY", "").replace("_TOKEN", ""), "ok": bool(ENV.get(k)),
              "detail": f"{len(ENV.get(k, ''))} chars" if ENV.get(k) else "missing"} for k in wanted]
    return {"ok": all(i["ok"] for i in items), "items": items}


def check_services() -> list[dict]:
    out = []
    oa = http_status("https://api.openai.com/v1/models",
                     {"Authorization": f"Bearer {ENV.get('OPENAI_API_KEY', '')}"})
    out.append({"name": "OpenAI", "code": oa["out"] or "ERR", "ms": oa["ms"],
                "ok": oa["out"] == "200", "hint": {"429": "rate limited", "401": "bad key"}.get(oa["out"], "")})
    an = http_status("https://api.anthropic.com/v1/models",
                     {"x-api-key": ENV.get("ANTHROPIC_API_KEY", ""), "anthropic-version": "2023-06-01"})
    out.append({"name": "Anthropic", "code": an["out"] or "ERR", "ms": an["ms"],
                "ok": an["out"] == "200", "hint": {"429": "rate limited", "401": "bad key"}.get(an["out"], "")})

    sm = http_status("https://api.smolmachines.com/v1/machines",
                     {"Authorization": f"Bearer {ENV.get('SMOL_CLOUD_TOKEN', '')}"})
    out.append({"name": "smol machines", "code": sm["out"] or "ERR", "ms": sm["ms"],
                "ok": sm["out"] == "200", "hint": ""})

    tr = run_zsh("traceroot traces list 2>&1 | tail -1", timeout=20)
    m = re.search(r"(\d+)\s+traces", tr["out"])
    traces = int(m.group(1)) if m else None
    out.append({"name": "traceroot", "code": f"{traces} traces" if traces is not None else "ERR",
                "ms": tr["ms"], "ok": traces is not None and traces > 0 if traces is not None else False,
                "hint": "no traces yet" if traces == 0 else ""})

    nt = run_zsh("NOTTE_API_URL=https://api.notte.cc NOTTE_REQUEST_ORIGIN=cli notte usage 2>&1", timeout=25)
    bal = re.search(r"Balance\s+\$([\d.]+)", nt["out"])
    suspended = "suspended" in nt["out"].lower()
    out.append({"name": "Notte",
                "code": "SUSPENDED" if suspended else (f"${bal.group(1)} balance" if bal else "ERR"),
                "ms": nt["ms"], "ok": bool(bal) and not suspended,
                "hint": "account suspended — contact support" if suspended else ("" if bal else "CLI check failed")})
    return out


def find_jobs() -> list[dict]:
    jobs = []
    roots = [ROOT / "jobs", Path.home() / "jobs", ROOT / "work"]
    for base in roots:
        if not base.exists():
            continue
        for grade in base.rglob("grade.json"):
            try:
                data = json.loads(grade.read_text())
            except Exception:
                data = {}
            jobs.append({
                "path": str(grade.relative_to(Path.home())),
                "dir": str(grade.parent.relative_to(Path.home())),
                "reward": data.get("reward", data.get("score")),
                "trusted": data.get("trusted_completion"),
                "done": data.get("task_completion"),
                "mtime": int(grade.stat().st_mtime),
            })
    return sorted(jobs, key=lambda j: j["mtime"], reverse=True)[:12]


def check_evidence() -> dict:
    shots = sorted({*ROOT.glob("artifacts/**/*.png"), *ROOT.glob("artifacts/**/*.jpg")})
    grades = list(ROOT.rglob("grade.json"))
    logs = sorted(ROOT.glob("artifacts/**/*.log"))
    return {
        "screenshots": [{"path": str(p.relative_to(ROOT)), "kb": p.stat().st_size // 1024,
                         "mtime": int(p.stat().st_mtime)} for p in shots[-8:]],
        "counts": {"screenshots": len(shots), "grades": len(grades), "logs": len(logs)},
        "ok": len(shots) > 0 or len(grades) > 0,
    }


def check_repo() -> dict:
    st = run(f"git -C {shlex.quote(str(ROOT))} status --porcelain")
    changed = [l for l in st["out"].splitlines() if l.strip()]
    commit = run(f"git -C {shlex.quote(str(ROOT))} log -1 --format='%h %s'")
    return {"dirty": len(changed), "files": changed[:10], "last": commit["out"], "ok": True}


def check_board() -> dict:
    p = ROOT / "board.md"
    if not p.exists():
        return {"ok": False, "rows": [], "note": "no board.md"}
    rows = []
    for line in p.read_text(errors="ignore").splitlines():
        if line.startswith("|") and "---" not in line:
            cells = [c.strip() for c in line.strip("|").split("|")]
            if len(cells) >= 3 and cells[0].lower() not in ("owner", "id"):
                rows.append({"owner": cells[0], "work": cells[1], "status": cells[2][:80]})
    return {"ok": True, "rows": rows, "note": ""}


def check_tools() -> dict:
    tools = {}
    for name, cmd in {
        "harbor": "command -v harbor || echo missing",
        "docker": "docker info >/dev/null 2>&1 && echo running || echo stopped",
        "colima": "colima status 2>&1 | head -1 || echo missing",
        "notte": "command -v notte || echo missing",
        "traceroot": "command -v traceroot || echo missing",
        "uv": "command -v uv || echo missing",
    }.items():
        r = run_zsh(cmd, timeout=15)
        tools[name] = {"out": r["out"] or r["err"], "code": r["code"]}
    return tools


def snapshot() -> dict:
    now = datetime.now()
    left = int((FREEZE - now).total_seconds())
    return {
        "now": now.strftime("%H:%M:%S"),
        "date": now.strftime("%a %d %b"),
        "freeze_in": left,
        "freeze_at": FREEZE.strftime("%H:%M"),
        "keys": check_keys(),
        "services": check_services(),
        "jobs": find_jobs(),
        "evidence": check_evidence(),
        "repo": check_repo(),
        "board": check_board(),
        "tools": check_tools(),
        "generated": int(time.time()),
    }


def cached() -> dict:
    with LOCK:
        if CACHE["data"] and time.time() - CACHE["at"] < 12:
            return CACHE["data"]
    data = snapshot()
    with LOCK:
        CACHE.update({"at": time.time(), "data": data})
    return data


HTML = (Path(__file__).parent / "index.html").read_text()


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, code, body: bytes, ctype="application/json"):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path.startswith("/api/status"):
            self._send(200, json.dumps(cached(), indent=2).encode())
        elif self.path.startswith("/api/refresh"):
            with LOCK:
                CACHE["at"] = 0
            self._send(200, json.dumps(cached(), indent=2).encode())
        elif self.path in ("/", "/index.html"):
            self._send(200, HTML.encode(), "text/html; charset=utf-8")
        else:
            self._send(404, b'{"error":"not found"}')


if __name__ == "__main__":
    print(f"command center → http://127.0.0.1:{PORT}")
    ThreadingHTTPServer(("127.0.0.1", PORT), Handler).serve_forever()
