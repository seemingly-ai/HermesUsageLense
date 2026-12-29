#!/usr/bin/env python3
"""Smoke test for usage_stats.build() against a synthetic HERMES_HOME.

    python3 tests/test_usage_stats.py
"""
import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.join(os.path.dirname(HERE), "scripts")


def make_home(root: str) -> None:
    now = int(time.time())
    os.makedirs(os.path.join(root, "profiles", "worker"), exist_ok=True)
    os.makedirs(os.path.join(root, "dashboard"), exist_ok=True)
    os.makedirs(os.path.join(root, "logs"), exist_ok=True)
    board = os.path.join(root, "kanban", "boards", "demo-project")
    os.makedirs(board, exist_ok=True)
    json.dump({"name": "Demo Projekt", "description": "Testboard"}, open(os.path.join(board, "board.json"), "w"))

    schema = """
    create table sessions (id text, source text, model text, billing_provider text, title text,
      started_at int, ended_at int, message_count int, tool_call_count int, api_call_count int,
      input_tokens int, output_tokens int, cache_read_tokens int, reasoning_tokens int,
      last_activity_at int, model_config text);
    create table session_model_usage (model text, billing_provider text, task text,
      api_call_count int, input_tokens int, output_tokens int);
    """
    kschema = """
    create table tasks (id text, title text, status text, assignee text, priority int,
      created_at int, body text, block_kind text, block_recurrences int);
    create table task_runs (task_id text, status text, metadata text);
    create table task_events (id integer primary key, task_id text, run_id text, kind text,
      payload text, created_at int);
    """
    c = sqlite3.connect(os.path.join(root, "state.db"))
    c.executescript(schema)
    c.execute("insert into sessions values (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
              ("s-chat", "cli", "model-a", "prov", "Chat session", now - 100, now, 10, 4, 8,
               1_000_000, 20_000, 0, 500, now, json.dumps({"_usage_anchor": {"prompt_tokens": 60000}})))
    c.execute("insert into sessions values (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
              ("s-worker", "cli", "model-a", "prov", "Worker session", now - 100, now, 5, 1, 3,
               2_000_000, 40_000, 0, 800, now, json.dumps({"_usage_anchor": {"prompt_tokens": 1234}})))
    c.execute("insert into session_model_usage values (?,?,?,?,?,?)",
              ("model-a", "prov", "compression", 1, 100_000, 5_000))
    c.commit(); c.close()

    k = sqlite3.connect(os.path.join(board, "kanban.db"))
    k.executescript(kschema)
    k.execute("insert into tasks values ('t1', 'Do something', 'done', null, 0, ?, null, null, 0)", (now - 200,))
    k.execute("insert into tasks values ('t2', 'Warte auf Antwort', 'blocked', 'builder', 1, ?, null, 'needs_input', 2)",
              (now - 500,))
    k.execute("insert into tasks values ('t3', 'Rueckfrage an Nutzer', 'blocked', 'triage', 0, ?, ?, null, 0)",
              (now - 300, "**Frage:** Soll X oder Y gelten?"))
    k.execute("insert into task_events (task_id, run_id, kind, payload, created_at) values (?,?,?,?,?)",
              ("t3", "r2", "blocked", json.dumps({"reason": "initial_status", "status": "blocked"}), now - 300))
    k.execute("insert into task_events (task_id, run_id, kind, payload, created_at) values (?,?,?,?,?)",
              ("t2", "r1", "blocked",
               json.dumps({"reason": "Braucht Entscheidung: SQLite oder JSON?", "kind": "needs_input", "recurrences": 2}),
               now - 400))
    k.execute("insert into task_runs values ('t1', 'done', ?)", (json.dumps({"worker_session_id": "s-worker"}),))
    k.commit(); k.close()

    # worker profile db
    w = sqlite3.connect(os.path.join(root, "profiles", "worker", "state.db"))
    w.executescript(schema)
    w.execute("insert into sessions values (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
              ("s-prof", "cron", "model-a", "prov", "Cron session", now - 50, now, 2, 0, 1,
               500_000, 10_000, 0, 0, now, json.dumps({"_usage_anchor": {"prompt_tokens": 50000}})))
    w.commit(); w.close()

    open(os.path.join(root, "config.yaml"), "w").write(
        "model:\n  context_length: 262144\ncompression:\n  threshold: 0.5\n  threshold_tokens: 80000\n"
        "  proactive_prune_tokens: 48000\n  idle_compact_after_seconds: 1800\n  micro_compact: true\n"
        "  protect_last_n: 20\n  target_ratio: 0.2\n")
    open(os.path.join(root, "profiles", "worker", "config.yaml"), "w").write(
        "model:\n  context_length: 131072\ncompression:\n  threshold: 0.5\n  threshold_tokens: 196608\n")
    open(os.path.join(root, "logs", "agent.log"), "w").write(
        "2026-01-01 10:00:00,000 context compression started: session=s-chat messages=60 tokens=~80,141 model=model-a\n"
        "2026-01-01 10:00:05,000 context compression done: session=s-chat messages=60->19 rough_tokens=~50,033\n")
    json.dump({"currency": "EUR", "unit": "per_100m_tokens", "models": {"model-a": {"in": 10, "out": 50}}},
              open(os.path.join(root, "dashboard", "prices.json"), "w"))
    json.dump({"fallback_project": "general", "fallback_profiles": ["default"],
               "unlinked_project": "nicht-zugeordnet", "agent_colors": {"worker": "#ff0000"}},
              open(os.path.join(root, "dashboard", "config.json"), "w"))


def main() -> int:
    with tempfile.TemporaryDirectory() as root:
        make_home(root)
        env = dict(os.environ, HERMES_HOME=root)
        out = subprocess.run([sys.executable, "-c",
                              "import json, usage_stats; print(json.dumps(usage_stats.build()))"],
                             cwd=SCRIPTS, env=env, capture_output=True, text=True, check=True)
        d = json.loads(out.stdout)

    fails = []
    def ok(cond, msg):
        if not cond:
            fails.append(msg)

    k = d["kpis"]
    ok(k["sessions"] == 3, f"sessions {k['sessions']}")
    ok(k["api_calls"] == 12, f"api_calls {k['api_calls']}")
    ok(k["input"] == 3_500_000, f"input {k['input']}")
    ok(k["output"] == 70_000, f"output {k['output']}")
    ok(d["has_prices"] is True, "has_prices")
    # 3.5M/100M * 10 + 70k/100M * 50 = 0.35 + 0.035 = 0.385; + compression 0.01 + 0.0025
    ok(abs(k["cost"] - 0.3975) < 1e-6, f"cost {k['cost']}")
    ok(d["agent_colors"] == {"worker": "#ff0000"}, "agent_colors passed through")
    projs = {p["slug"]: p for p in d["by_project"]}
    ok("demo-project" in projs and projs["demo-project"]["name"] == "Demo Projekt", "kanban project name")
    ok(projs["demo-project"]["sessions"] == 1, "worker session linked via worker_session_id")
    ok(projs["demo-project"]["tasks_done"] == 1, "task counts")
    ok(projs["demo-project"]["tasks_blocked"] == 2, "blocked task counted")
    att = d["attention"]
    ok(att["total"] == 2 and att["boards_checked"] == 1 and att["boards_blocked"] == 1, f"attention counts {att}")
    cards = {c["id"]: c for c in att["cards"]}
    ok("Soll X oder Y" in cards.get("t3", {}).get("reason", ""), f"initial_status falls back to body {cards.get('t3')}")
    ok(att["cards"][0]["kind"] == "needs_input", "needs_input sorts first")
    card = cards.get("t2") or {}
    ok(card.get("id") == "t2" and card.get("board") == "demo-project"
       and card.get("board_name") == "Demo Projekt" and card.get("assignee") == "builder", f"attention card {card}")
    ok(card.get("kind") == "needs_input" and "SQLite" in card.get("reason", "")
       and card.get("recurrences") == 2 and (card.get("blocked_at") or 0) > 0
       and card.get("ago_seconds") >= 0, f"attention event {card}")
    ok("general" in projs, "fallback project for default profile")
    ok("nicht-zugeordnet" in projs and d["unlinked_sessions"] == 1, "unlinked session of other profile")
    ctx = d["context"]
    ok(ctx["compactions_total"] == 1 and ctx["compactions"][0]["before"] == 80141, "compaction log parsing")
    ok(ctx["sessions_count"] == 3, f"context sessions {ctx['sessions_count']}")
    lim = {p["profile"]: p for p in ctx["profiles"]}
    ok(lim["default"]["threshold"] == 80000, "default threshold")
    ok(lim["default"]["floor_applied"] is True and lim["worker"]["floor_applied"] is True, "floor rule")
    ok(lim["worker"]["threshold"] == 98304, f"worker threshold {lim['worker']['threshold']}")
    ok(lim["default"]["micro_compact"] is True and lim["worker"]["micro_compact"] is False, "micro_compact")
    ok({s["threshold"] for s in ctx["sessions"]} == {80000, 98304}, "context threshold per profile")

    if fails:
        print("FAILED:", "; ".join(fails))
        return 1
    print("usage_stats smoke test: ALL OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
