#!/usr/bin/env python3
"""Smoke test for usage_stats.build() against a synthetic HERMES_HOME.

    python3 tests/test_usage_stats.py

No real profile paths or personal data: everything lives in a temp directory.
The skills index measurement needs hermes-agent (absent in the temp home), so
active/index_bytes are expected to be null here; the config parser, tool_calls
aggregation and history throttling are tested against synthetic data.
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
    create table messages (id text, tool_calls text, timestamp real);
    """
    kschema = """
    create table tasks (id text, title text, status text);
    create table task_runs (task_id text, status text, metadata text);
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
    # skill calls: JSON-string arguments, dict arguments, malformed entry, unrelated tool
    c.execute("insert into messages values (?,?,?)", ("m1", json.dumps([
        {"type": "function", "function": {"name": "skill_view", "arguments": json.dumps({"name": "skill-a"})}},
        {"type": "function", "function": {"name": "skill_manage", "arguments": {"name": "skill-b"}}},
        {"type": "function", "function": {"name": "terminal", "arguments": {"command": "ls"}}},
    ]), 1100.5))
    c.execute("insert into messages values (?,?,?)", ("m2", json.dumps([
        {"function": {"name": "skill_view", "arguments": json.dumps({"name": "skill-a"})}},
    ]), 1200.0))
    c.execute("insert into messages values (?,?,?)", ("m3", json.dumps([
        {"function": {"name": "skill_view", "arguments": "{not json"}},
    ]), 1300.0))
    c.execute("insert into messages values (?,?,?)", ("m4", "not a json list", 1400.0))
    c.commit(); c.close()

    k = sqlite3.connect(os.path.join(board, "kanban.db"))
    k.executescript(kschema)
    k.execute("insert into tasks values ('t1', 'Do something', 'done')")
    k.execute("insert into task_runs values ('t1', 'done', ?)", (json.dumps({"worker_session_id": "s-worker"}),))
    k.commit(); k.close()

    # worker profile db
    w = sqlite3.connect(os.path.join(root, "profiles", "worker", "state.db"))
    w.executescript(schema)
    w.execute("insert into sessions values (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
              ("s-prof", "cron", "model-a", "prov", "Cron session", now - 50, now, 2, 0, 1,
               500_000, 10_000, 0, 0, now, json.dumps({"_usage_anchor": {"prompt_tokens": 50000}})))
    w.execute("insert into messages values (?,?,?)", ("w1", json.dumps([
        {"function": {"name": "skill_view", "arguments": json.dumps({"name": "skill-c"})}},
    ]), 900.0))
    w.commit(); w.close()

    open(os.path.join(root, "config.yaml"), "w").write(
        "model:\n  context_length: 262144\ncompression:\n  threshold: 0.5\n  threshold_tokens: 80000\n"
        "  proactive_prune_tokens: 48000\n  idle_compact_after_seconds: 1800\n  micro_compact: true\n"
        "  protect_last_n: 20\n  target_ratio: 0.2\n"
        "skills:\n"
        "  # disabled: commented-out-block\n"
        "  creation_nudge_interval: 15\n"
        "  disabled:\n"
        "    - alpha\n"
        "    - \"beta\"\n"
        "    # - commented-out-entry\n"
        "  external_dirs:\n"
        "    - should-not-count\n"
        "other:\n"
        "  disabled:\n"
        "    - not-in-skills-block\n")
    open(os.path.join(root, "profiles", "worker", "config.yaml"), "w").write(
        "model:\n  context_length: 131072\ncompression:\n  threshold: 0.5\n  threshold_tokens: 196608\n"
        "skills:\n  disabled:\n    - gamma\n")
    open(os.path.join(root, "logs", "agent.log"), "w").write(
        "2026-01-01 10:00:00,000 context compression started: session=s-chat messages=60 tokens=~80,141 model=model-a\n"
        "2026-01-01 10:00:05,000 context compression done: session=s-chat messages=60->19 rough_tokens=~50,033\n")
    json.dump({"currency": "EUR", "unit": "per_100m_tokens", "models": {"model-a": {"in": 10, "out": 50}}},
              open(os.path.join(root, "dashboard", "prices.json"), "w"))
    json.dump({"fallback_project": "general", "fallback_profiles": ["default"],
               "unlinked_project": "nicht-zugeordnet", "agent_colors": {"worker": "#ff0000"}},
              open(os.path.join(root, "dashboard", "config.json"), "w"))


def run_build(env: dict) -> dict:
    out = subprocess.run([sys.executable, "-c",
                          "import json, usage_stats; print(json.dumps(usage_stats.build()))"],
                         cwd=SCRIPTS, env=env, capture_output=True, text=True, check=True)
    return json.loads(out.stdout)


def main() -> int:
    fails = []
    with tempfile.TemporaryDirectory() as root:
        make_home(root)
        env = dict(os.environ, HERMES_HOME=root)
        d = run_build(env)
        d2 = run_build(env)   # second build within the hour must not append history again
        hist_path = os.path.join(root, "dashboard", "skills-history.jsonl")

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
        for key in ("generated_at", "generated_local", "currency", "token_unit", "prices",
                    "by_agent", "by_project", "by_model", "by_model_total", "by_task",
                    "by_source", "daily", "agents_seen", "sessions_top", "unlinked_sessions",
                    "context", "skills"):
            ok(key in d, f"missing top-level key {key}")
        projs = {p["slug"]: p for p in d["by_project"]}
        ok("demo-project" in projs and projs["demo-project"]["name"] == "Demo Projekt", "kanban project name")
        ok(projs["demo-project"]["sessions"] == 1, "worker session linked via worker_session_id")
        ok(projs["demo-project"]["tasks_done"] == 1, "task counts")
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

        # ---- skills block ----
        sk = d["skills"]
        for key in ("profiles", "top", "never_used", "disabled", "history", "note"):
            ok(key in sk, f"skills missing key {key}")
        ok(isinstance(sk.get("note"), str) and len(sk["note"]) > 20, "skills note")
        profs = sk["profiles"]
        ok([p["profile"] for p in profs] == ["default", "worker"], f"skills profile order {[p['profile'] for p in profs]}")
        by_p = {p["profile"]: p for p in profs}
        # no hermes-agent in the temp home -> index measurement is null, build still succeeds
        ok(by_p["default"]["active"] is None and by_p["default"]["index_bytes"] is None, "null index without agent")
        ok(by_p["default"]["index_tokens"] is None and by_p["default"]["delta_bytes"] is None, "null derived values")
        ok(by_p["default"]["baseline_skills"] == 77 and by_p["default"]["baseline_bytes"] == 6114, "default baseline")
        ok(by_p["worker"]["baseline_bytes"] is None and by_p["worker"]["delta_bytes"] is None, "unknown baseline null")
        # config parser: comments/commented keys ignored, only skills.disabled list counted
        ok(by_p["default"]["disabled"] == 2, f"default disabled {by_p['default']['disabled']}")
        ok(by_p["worker"]["disabled"] == 1, f"worker disabled {by_p['worker']['disabled']}")
        dis = sk["disabled"]
        ok(dis == [{"profile": "default", "skill": "alpha"}, {"profile": "default", "skill": "beta"},
                   {"profile": "worker", "skill": "gamma"}], f"disabled list {dis}")
        # tool_calls aggregation
        top = {(t["profile"], t["skill"]): t for t in sk["top"]}
        ok(top.get(("default", "skill-a"), {}).get("calls") == 2, f"skill-a calls {top.get(('default', 'skill-a'))}")
        ok(top.get(("default", "skill-a"), {}).get("last_used") == 1200, "skill-a last_used max")
        ok(top.get(("default", "skill-b"), {}).get("calls") == 1, "skill-b dict arguments")
        ok(top.get(("worker", "skill-c"), {}).get("calls") == 1, "worker skill call")
        ok(not any(t["skill"] == "terminal" for t in sk["top"]), "non-skill tool ignored")
        ok(sk["never_used"] == [], "never_used empty when index unavailable")

        # history: exactly one line after two builds inside the hour
        ok(os.path.exists(hist_path), "history file exists")
        lines = [l for l in open(hist_path, encoding="utf-8").read().splitlines() if l.strip()]
        ok(len(lines) == 1, f"history throttle lines {len(lines)}")
        ok(json.loads(lines[0])["profiles"]["default"]["active"] is None, "history entry content")
        ok(len(d["skills"]["history"]) == 1 and len(d2["skills"]["history"]) == 1, "history returned")
        ok(set(d["skills"]["history"][0]) == {"ts", "date", "profiles"}, "history keys/date")

        # corrupt history line is tolerated
        with open(hist_path, "a", encoding="utf-8") as fh:
            fh.write("not json at all\n")
        d3 = run_build(env)
        ok(len(d3["skills"]["history"]) == 1, f"corrupt line tolerated {len(d3['skills']['history'])}")

        # stale entry (> 1h) triggers append, sorted ascending
        old_ts = int(time.time()) - 7200
        with open(hist_path, "w", encoding="utf-8") as fh:
            fh.write(json.dumps({"ts": old_ts, "profiles": {"default": {"active": 1, "index_bytes": 10}}}) + "\n")
        d4 = run_build(env)
        hts = [h["ts"] for h in d4["skills"]["history"]]
        ok(len(d4["skills"]["history"]) == 2 and hts == sorted(hts), f"stale append {hts}")
        ok(len([l for l in open(hist_path, encoding="utf-8").read().splitlines() if l.strip()]) == 2, "stale appended one line")

        # unwritable history path (directory) must not crash build()
        os.remove(hist_path)
        os.makedirs(hist_path)
        d5 = run_build(env)
        ok("skills" in d5 and d5["skills"]["history"] == [], "unwritable history tolerated")
        os.rmdir(hist_path)

    if fails:
        print("FAILED:", "; ".join(fails))
        return 1
    print("usage_stats smoke test: ALL OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
