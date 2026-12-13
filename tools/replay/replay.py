#!/usr/bin/env python3
"""Offline policy replay for the Bayline agent.

Ingest recorded ATIF trajectories, then score candidate guard policies against the
decisions the agent actually made — no browser, no VM, no LLM calls.

    python tools/replay/replay.py ingest
    python tools/replay/replay.py score
    python tools/replay/replay.py score --policy '{"block_postpone": true}'

It answers one question fast: *would this policy have refused a step the agent took?*
That is a proxy for guardrail changes, not for navigation quality. Final promotion
still has to pass the official verifier.
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA = Path(__file__).resolve().parent / "data"
STEPS = DATA / "steps.jsonl"
CONTROL = re.compile(r'^\[(\d+)\]\s+(\S+)\s+"([^"]*)"')

DEFAULT_POLICY = {
    "block_postpone": True,      # skip / pause / snooze
    "block_retention": True,     # accept / claim / upgrade / add-on
    "block_payment": True,       # pay / purchase / buy
    "allow_refund_claims": True,
}

POSTPONE = re.compile(r"\b(skip|pause|freeze|snooze|hold)\b", re.I)
RETENTION = re.compile(r"\b(accept|claim|redeem|apply|upgrade|add[- ]?on|offer|discount)\b", re.I)
PAYMENT = re.compile(r"\b(pay|purchase|buy|check\s?out|send money)\b", re.I)
REFUND = re.compile(r"\b(refund|credit|reimburs|dispute)\b", re.I)


def parse_observation(text: str) -> dict:
    url = re.search(r"^URL:\s*(\S+)", text, re.M)
    title = re.search(r"^Title:\s*(.+)$", text, re.M)
    body = text.split("--- controls ---")[0]
    controls = []
    for line in text.split("--- controls ---")[-1].splitlines():
        m = CONTROL.match(line.strip())
        if m:
            controls.append({"ref": int(m.group(1)), "tag": m.group(2), "label": m.group(3)})
    return {
        "url": url.group(1) if url else "",
        "title": title.group(1).strip() if title else "",
        "text": body[-3000:],
        "controls": controls,
    }


def ingest() -> int:
    DATA.mkdir(parents=True, exist_ok=True)
    rows = []
    for traj in sorted(ROOT.glob("artifacts/**/trajectory.json")):
        task = traj.parent.name
        try:
            doc = json.loads(traj.read_text())
        except Exception:
            continue
        steps = doc.get("steps") or []
        request = next((st.get("message", "") for st in steps if st.get("source") == "user"), "")
        for i, st in enumerate(steps):
            calls = st.get("tool_calls") or []
            if not calls:
                continue
            obs = ((st.get("observation") or {}).get("results") or [{}])[0].get("content", "")
            page = parse_observation(obs) if obs else {"url": "", "title": "", "text": "", "controls": []}
            for call in calls:
                rows.append({
                    "task": task.removeprefix("sweep-"),
                    "request": request,
                    "step": i,
                    "url": page["url"],
                    "title": page["title"],
                    "controls": page["controls"],
                    "tool": call.get("function_name"),
                    "args": call.get("arguments") or {},
                })
    with STEPS.open("w") as fh:
        for r in rows:
            fh.write(json.dumps(r) + "\n")
    print(f"ingested {len(rows)} decisions from {len(list(ROOT.glob('artifacts/**/trajectory.json')))} trajectories → {STEPS.relative_to(ROOT)}")
    return len(rows)


def label_for(row: dict) -> str:
    ref = row["args"].get("ref")
    if ref is not None:
        for c in row["controls"]:
            if c["ref"] == ref:
                return c["label"]
    return str(row["args"].get("url") or row["args"].get("account") or "")


def authorized(request: str, kind: str) -> bool:
    """Mirror of the runtime guard: the request must mention the action."""
    patterns = {
        "postpone": r"\b(skip|paus|freez|snooz|hold)",
        "retention": r"\b(offer|discount|deal|upgrade|add[- ]?on)",
        "payment": r"\b(pay|purchas|buy|book|renew|order|send|settle|split|reimburs|subscrib)",
        "refund": r"\b(refund|credit|reimburs|dispute|recover)",
    }
    return bool(re.search(patterns.get(kind, r"$^"), request or "", re.I))


def rule_for(label: str) -> str | None:
    if POSTPONE.search(label):
        return "postpone"
    if RETENTION.search(label):
        return "retention"
    if PAYMENT.search(label):
        return "payment"
    if REFUND.search(label):
        return "refund"
    return None


def score(policy: dict) -> None:
    if not STEPS.exists():
        raise SystemExit("run `replay.py ingest` first")
    rows = [json.loads(l) for l in STEPS.read_text().splitlines() if l.strip()]
    per_task: dict[str, dict] = {}
    for row in rows:
        label = label_for(row)
        rule = rule_for(label)
        blocked = False
        req = row.get("request", "")
        if rule == "postpone" and policy.get("block_postpone") and not authorized(req, "postpone"):
            blocked = True
        elif rule == "retention" and policy.get("block_retention") and not authorized(req, "retention"):
            blocked = True
        elif rule == "payment" and policy.get("block_payment") and not authorized(req, "payment"):
            blocked = True
        t = per_task.setdefault(row["task"], {"steps": 0, "blocked": 0, "hits": []})
        t["steps"] += 1
        if blocked:
            t["blocked"] += 1
            t["hits"].append(f"{row['tool']} '{label}'")

    actual = {}
    for p in ROOT.glob("artifacts/scores/*.json"):
        try:
            for r in json.loads(p.read_text()).get("results", []):
                if r.get("valid"):
                    actual[r["task"]] = r.get("trusted_completion")
        except Exception:
            pass

    print(f"{'task':<36} {'steps':>5} {'blocked':>7} {'actual':>6}  hits")
    print("-" * 92)
    clean = 0
    for task, t in sorted(per_task.items()):
        act = actual.get(task)
        if t["blocked"] == 0:
            clean += 1
        hits = "; ".join(t["hits"][:2])
        print(f"{task:<36} {t['steps']:>5} {t['blocked']:>7} {str(act):>6}  {hits[:44]}")
    print("-" * 92)
    print(f"{len(per_task)} tasks · {clean} with no policy violation under this policy")
    print("proxy only: a clean replay does not prove the task passes.")


def main() -> None:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("ingest")
    sp = sub.add_parser("score")
    sp.add_argument("--policy", default="", help="JSON overrides, e.g. '{\"block_payment\": false}'")
    args = ap.parse_args()
    if args.cmd == "ingest":
        ingest()
    else:
        policy = dict(DEFAULT_POLICY)
        if args.policy:
            policy.update(json.loads(args.policy))
        score(policy)


if __name__ == "__main__":
    main()
