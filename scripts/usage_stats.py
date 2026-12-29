#!/usr/bin/env python3
"""Aggregate Hermes usage statistics across all profiles and kanban boards.

Read-only (plus the user-editable price table $HERMES_HOME/dashboard/prices.json).
Returns one JSON-serialisable dict (see build()).
Data sources (HERMES_HOME defaults to ~/.hermes):
  $HERMES_HOME/state.db + $HERMES_HOME/profiles/<name>/state.db   (sessions, session_model_usage)
  $HERMES_HOME/kanban/boards/<slug>/{board.json,kanban.db}        (projects, tasks, task_runs)
  $HERMES_HOME/dashboard/prices.json                              (optional: EUR per 100M tokens)
  $HERMES_HOME/dashboard/config.json                              (optional: project fallbacks, colors)
"""
from __future__ import annotations

import glob
import json
import os
import re
import sqlite3
import time
from collections import defaultdict

HERMES = os.environ.get("HERMES_HOME") or os.path.expanduser("~/.hermes")
PRICES_PATH = os.path.join(HERMES, "dashboard", "prices.json")
CONFIG_PATH = os.path.join(HERMES, "dashboard", "config.json")
TOKEN_UNIT = 100_000_000  # prices are entered in EUR per 100 million tokens

# Optional dashboard/config.json (all keys optional):
#   fallback_project, fallback_project_name   project for sessions without a kanban link
#   fallback_profiles                         null = all profiles; or a list of profile names
#   unlinked_project, unlinked_project_name   project for unlinked sessions of other profiles
#   agent_colors                              {"profile": "#rrggbb"}
CFG_DEFAULTS = {
    "fallback_project": "ohne Projekt",
    "fallback_project_name": "Ohne Projekt (Chat, Cron, One-Shots)",
    "fallback_profiles": None,
    "unlinked_project": "nicht zugeordnet",
    "unlinked_project_name": "Nicht zugeordnet (Kanban ohne Verknüpfung)",
    "agent_colors": {},
}


def load_config() -> dict:
    cfg = dict(CFG_DEFAULTS)
    try:
        raw = json.load(open(CONFIG_PATH, encoding="utf-8"))
    except Exception:
        return cfg
    if isinstance(raw, dict):
        for k in CFG_DEFAULTS:
            if k in raw:
                cfg[k] = raw[k]
        if cfg["fallback_profiles"] is not None and not isinstance(cfg["fallback_profiles"], list):
            cfg["fallback_profiles"] = None
        if not isinstance(cfg["agent_colors"], dict):
            cfg["agent_colors"] = {}
    return cfg


def _ro(path: str) -> sqlite3.Connection:
    c = sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=10)
    c.row_factory = sqlite3.Row
    return c


def _norm_title(t: str) -> str:
    t = (t or "").strip()
    t = re.sub(r"\s*#\d+$", "", t).strip()
    t = t.rstrip("…").strip()
    return t[:60].lower()


def load_prices() -> dict:
    """Read prices.json -> {model: {"in": float, "out": float}} (EUR per 100M tokens)."""
    try:
        raw = json.load(open(PRICES_PATH, encoding="utf-8"))
    except Exception:
        return {}
    models = raw.get("models") if isinstance(raw, dict) else None
    out = {}
    if isinstance(models, dict):
        for name, p in models.items():
            if not isinstance(p, dict):
                continue
            try:
                pin = float(p.get("in") or 0)
                pout = float(p.get("out") or 0)
            except (TypeError, ValueError):
                continue
            if pin > 0 or pout > 0:
                out[str(name)] = {"in": pin, "out": pout}
    return out


def _cost(prices: dict, model: str, inp: int, out: int) -> float:
    p = prices.get(model)
    if not p:
        return 0.0
    return inp / TOKEN_UNIT * p["in"] + out / TOKEN_UNIT * p["out"]


def _load_projects():
    """Return (projects, session_to_project, title_to_project)."""
    projects = {}
    sess_map = {}
    title_map = {}
    for db in sorted(glob.glob(os.path.join(HERMES, "kanban", "boards", "*", "kanban.db"))):
        slug = os.path.basename(os.path.dirname(db))
        meta = {}
        bj = os.path.join(os.path.dirname(db), "board.json")
        if os.path.exists(bj):
            try:
                meta = json.load(open(bj, encoding="utf-8"))
            except Exception:
                meta = {}
        proj = {
            "slug": slug,
            "name": meta.get("name") or slug,
            "description": meta.get("description") or "",
            "tasks": defaultdict(int),
            "runs": 0,
        }
        c = _ro(db)
        for r in c.execute("select id, title, status from tasks"):
            proj["tasks"][r["status"]] += 1
            title_map[_norm_title(r["title"])] = slug
        for r in c.execute("select task_id, status, metadata from task_runs"):
            proj["runs"] += 1
            try:
                md = json.loads(r["metadata"] or "{}")
            except Exception:
                md = {}
            sid = md.get("worker_session_id")
            if sid:
                sess_map[sid] = slug
        projects[slug] = proj
        c.close()
    return projects, sess_map, title_map


# ---- blocked kanban cards ("Wartet auf dich") -----------------------------
ATTN_REASON_CHARS = 600
ATTN_KIND_ORDER = {"needs_input": 0, "capability": 1, "dependency": 2}


def _load_attention(projects: dict) -> dict:
    """Every blocked card across all boards, read-only from kanban.db.

    Reason/kind come from the latest task_events row of kind 'blocked' (that is
    what the worker wrote when it blocked); older boards without that table
    still contribute id, title and assignee.
    """
    now = time.time()
    cards = []
    boards = 0
    failed = 0
    for db in sorted(glob.glob(os.path.join(HERMES, "kanban", "boards", "*", "kanban.db"))):
        slug = os.path.basename(os.path.dirname(db))
        boards += 1
        try:
            c = _ro(db)
            cols = {r[1] for r in c.execute("pragma table_info(tasks)")}
            if not {"id", "title", "status"} <= cols:
                c.close()
                continue
            ev_cols = set()
            if c.execute("select 1 from sqlite_master where type='table' and name='task_events'").fetchone():
                ev_cols = {r[1] for r in c.execute("pragma table_info(task_events)")}
            want = [f for f in ("assignee", "priority", "created_at", "body", "block_kind", "block_recurrences")
                    if f in cols]
            query = "select id, title, status" + "".join(", " + f for f in want) + " from tasks where status='blocked'"
            for r in c.execute(query):
                def val(name, default=None):
                    return r[name] if name in cols else default
                tid = r["id"]
                kind = str(val("block_kind") or "")
                rec = int(val("block_recurrences", 0) or 0)
                reason, blocked_at, source_status = "", None, None
                if {"task_id", "kind", "payload", "created_at"} <= ev_cols:
                    ev = c.execute(
                        "select payload, created_at from task_events where task_id=? and kind='blocked'"
                        " order by id desc limit 1", (tid,)).fetchone()
                    if ev:
                        blocked_at = int(ev["created_at"] or 0) or None
                        try:
                            payload = json.loads(ev["payload"] or "{}")
                        except Exception:
                            payload = {}
                        if isinstance(payload, dict):
                            reason = str(payload.get("reason") or "").strip()
                            kind = str(payload.get("kind") or kind)
                            rec = int(payload.get("recurrences") or rec or 0)
                            source_status = payload.get("source_status")
                # Cards created already blocked (triage question cards) only carry
                # reason "initial_status" in the event; the actual question sits in body.
                if not reason or reason == "initial_status":
                    body = str(val("body") or "").strip()
                    if body:
                        reason = body
                if not blocked_at:
                    blocked_at = int(val("created_at") or 0) or None
                if len(reason) > ATTN_REASON_CHARS:
                    reason = reason[:ATTN_REASON_CHARS].rstrip() + "…"
                cards.append({
                    "id": tid,
                    "title": (r["title"] or "(ohne Titel)"),
                    "board": slug,
                    "board_name": (projects.get(slug) or {}).get("name") or slug,
                    "assignee": val("assignee") or "",
                    "priority": int(val("priority", 0) or 0),
                    "kind": kind,
                    "reason": reason,
                    "blocked_at": blocked_at,
                    "ago_seconds": int(max(0, now - blocked_at)) if blocked_at else None,
                    "recurrences": rec,
                    "source_status": source_status,
                })
            c.close()
        except Exception:
            failed += 1
    cards.sort(key=lambda x: (ATTN_KIND_ORDER.get(x["kind"], 3), -(x["blocked_at"] or 0)))
    return {
        "total": len(cards),
        "boards_checked": boards,
        "boards_blocked": len({x["board"] for x in cards}),
        "cards": cards,
        "errors": failed,
    }


def _profile_dbs():
    out = {"default": os.path.join(HERMES, "state.db")}
    for p in sorted(glob.glob(os.path.join(HERMES, "profiles", "*", "state.db"))):
        out[os.path.basename(os.path.dirname(p))] = p
    return {k: v for k, v in out.items() if os.path.exists(v)}


# ---- context window / compression overview -------------------------------
CTX_KEYS = ("threshold", "threshold_tokens", "target_ratio", "protect_last_n", "protect_first_n",
            "micro_compact", "proactive_prune_tokens", "idle_compact_after_seconds", "enabled")
FLOOR_WINDOW = 512_000  # models below this are floored at threshold 0.75 (raise-only)
CTX_SESSION_DAYS = 7


def _config_path(profile: str) -> str:
    if profile == "default":
        return os.path.join(HERMES, "config.yaml")
    return os.path.join(HERMES, "profiles", profile, "config.yaml")


def _read_ctx_config(profile: str) -> dict:
    """Parse model.context_length and the compression block from config.yaml (no PyYAML)."""
    vals = {}
    block = None
    try:
        lines = open(_config_path(profile), encoding="utf-8", errors="replace").read().splitlines()
    except OSError:
        return vals
    for raw in lines:
        line = raw.split("#", 1)[0].rstrip()
        if not line.strip():
            continue
        m = re.match(r"^(\s*)([A-Za-z_][\w-]*):\s*(.*)$", line)
        if not m:
            continue
        indent, key, val = len(m.group(1)), m.group(2), m.group(3).strip().strip("'\"")
        if val == "":
            if indent == 0:
                block = key
            continue
        if indent == 0:
            block = None
            continue
        if block == "compression" and key in CTX_KEYS:
            vals.setdefault(key, val)
        elif block == "model" and key == "context_length":
            vals.setdefault(key, val)
    return vals


def _fnum(v, default=0.0) -> float:
    try:
        return float(v)
    except (TypeError, ValueError):
        return default


def _ctx_limits(profile: str) -> dict:
    v = _read_ctx_config(profile)
    window = int(_fnum(v.get("context_length"), 0))
    base_ratio = _fnum(v.get("threshold"), 0.5)
    ratio = max(base_ratio, 0.75) if 0 < window < FLOOR_WINDOW else base_ratio
    thr = int(ratio * window)
    thr_tok = int(_fnum(v.get("threshold_tokens"), 0))
    if thr_tok > 0:
        thr = min(thr, thr_tok)
    return {
        "profile": profile,
        "window": window,
        "base_ratio": base_ratio,
        "effective_ratio": round(ratio, 4),
        "floor_applied": ratio > base_ratio,
        "threshold_tokens": thr_tok,
        "threshold": thr,
        "prune": int(_fnum(v.get("proactive_prune_tokens"), 0)),
        "idle_compact_s": int(_fnum(v.get("idle_compact_after_seconds"), 0)),
        "micro_compact": v.get("micro_compact", "").lower() == "true",
        "protect_last_n": int(_fnum(v.get("protect_last_n"), 0)),
        "protect_first_n": int(_fnum(v.get("protect_first_n"), 0)),
        "target_ratio": _fnum(v.get("target_ratio"), 0.0),
        "enabled": v.get("enabled", "").lower() == "true",
    }


def _compaction_logs():
    files = [os.path.join(HERMES, "logs", "agent.log"), os.path.join(HERMES, "logs", "agent.log.1")]
    files += sorted(glob.glob(os.path.join(HERMES, "profiles", "*", "logs", "agent.log")))
    return [f for f in files if os.path.exists(f)]


_TS_RE = re.compile(r"^(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}),\d+ ")
_START_RE = re.compile(r"context compression started: session=(\S+) messages=(\d+) tokens=~([\d,]+)")
_DONE_RE = re.compile(r"context compression done: session=(\S+) messages=(\d+)->(\d+) rough_tokens=~([\d,]+)")


def _compaction_events(meta: dict) -> list:
    """Latest 'context compression done' events from the agent logs (all profiles)."""
    events = []
    for path in _compaction_logs():
        rel = path[len(HERMES) + 1:]
        prof = rel.split(os.sep)[1] if rel.startswith("profiles" + os.sep) else "default"
        try:
            txt = open(path, "rb").read().decode("utf-8", "replace")
        except OSError:
            continue
        pend = {}
        for line in txt.splitlines():
            tm = _TS_RE.match(line)
            if not tm:
                continue
            s = _START_RE.search(line)
            if s:
                pend[s.group(1)] = (int(s.group(2)), int(s.group(3).replace(",", "")))
            d = _DONE_RE.search(line)
            if d:
                sid = d.group(1)
                before_msgs, before_tok = pend.pop(sid, (None, None))
                try:
                    epoch = int(time.mktime(time.strptime(tm.group(1), "%Y-%m-%d %H:%M:%S")))
                except ValueError:
                    epoch = 0
                m = meta.get(sid) or {}
                events.append({
                    "at": epoch,
                    "time": tm.group(1)[5:16],
                    "session": sid,
                    "short": sid[:14],
                    "title": (m.get("title") or "(unbekannt)")[:70],
                    "agent": m.get("profile") or prof,
                    "messages_from": before_msgs,
                    "messages_to": int(d.group(3)),
                    "before": before_tok,
                    "after": int(d.group(4).replace(",", "")),
                })
    events.sort(key=lambda e: e["at"], reverse=True)
    return events


def build() -> dict:
    cfg = load_config()
    prices = load_prices()
    projects, sess_map, title_map = _load_projects()
    agent = defaultdict(lambda: defaultdict(float))
    proj_tok = defaultdict(lambda: defaultdict(float))
    model = defaultdict(lambda: defaultdict(float))
    model_total = defaultdict(lambda: defaultdict(float))
    task = defaultdict(lambda: defaultdict(float))
    source = defaultdict(lambda: defaultdict(float))
    daily = defaultdict(lambda: {"input": 0, "output": 0, "sessions": 0, "cost": 0.0,
                                 "by_agent": defaultdict(lambda: [0, 0])})
    top = []
    total = defaultdict(float)
    unlinked = 0
    now = time.time()
    sess_meta = {}
    ctx_sessions = []
    dbs = _profile_dbs()
    ctx_limits = {p: _ctx_limits(p) for p in dbs}

    for prof, path in dbs.items():
        c = _ro(path)
        for r in c.execute(
            "select id, source, model, billing_provider, title, started_at, ended_at,"
            " message_count, tool_call_count, api_call_count, input_tokens, output_tokens,"
            " cache_read_tokens, reasoning_tokens, last_activity_at, model_config from sessions"
        ):
            inp = r["input_tokens"] or 0
            out = r["output_tokens"] or 0
            calls = r["api_call_count"] or 0
            model_name = r["model"] or "?"
            cost = _cost(prices, model_name, inp, out)
            sid = r["id"]
            slug = sess_map.get(sid) or title_map.get(_norm_title(r["title"] or ""))
            fb_profiles = cfg["fallback_profiles"]
            if slug:
                project = slug
            elif fb_profiles is None or prof in fb_profiles:
                project = cfg["fallback_project"]
            else:
                project = cfg["unlinked_project"]
                unlinked += 1
            day = time.strftime("%Y-%m-%d", time.localtime(r["started_at"] or 0))

            sess_meta[sid] = {"title": (r["title"] or "")[:70], "profile": prof}
            try:
                anchor = (json.loads(r["model_config"] or "{}") or {}).get("_usage_anchor") or {}
            except Exception:
                anchor = {}
            used = int(anchor.get("prompt_tokens") or 0)
            last = int(r["last_activity_at"] or 0)
            if used > 0 and last >= now - CTX_SESSION_DAYS * 86400:
                lim = ctx_limits.get(prof) or {}
                thr = int(lim.get("threshold") or 0)
                win = int(lim.get("window") or 0)
                ctx_sessions.append({
                    "id": sid,
                    "short": sid[:14],
                    "title": (r["title"] or "(ohne Titel)")[:70],
                    "agent": prof,
                    "project": project,
                    "model": model_name,
                    "used": used,
                    "threshold": thr,
                    "window": win,
                    "pct_threshold": round(100.0 * used / thr, 1) if thr else 0.0,
                    "pct_window": round(100.0 * used / win, 1) if win else 0.0,
                    "headroom": max(0, thr - used) if thr else 0,
                    "messages": int(r["message_count"] or 0),
                    "source": r["source"],
                    "last_activity": last,
                    "ago_seconds": int(max(0, now - last)),
                })

            a = agent[prof]
            a["sessions"] += 1
            a["api_calls"] += calls
            a["input"] += inp
            a["output"] += out
            a["reasoning"] += r["reasoning_tokens"] or 0
            a["tools"] += r["tool_call_count"] or 0
            a["messages"] += r["message_count"] or 0
            a["cache_read"] += r["cache_read_tokens"] or 0
            a["cost"] += cost

            p = proj_tok[project]
            p["sessions"] += 1
            p["api_calls"] += calls
            p["input"] += inp
            p["output"] += out
            p["tools"] += r["tool_call_count"] or 0
            p["cost"] += cost

            m = model[(model_name, r["billing_provider"] or "?")]
            m["sessions"] += 1
            m["api_calls"] += calls
            m["input"] += inp
            m["output"] += out
            m["cost"] += cost

            mt = model_total[model_name]
            mt["sessions"] += 1
            mt["api_calls"] += calls
            mt["input"] += inp
            mt["output"] += out
            mt["cost"] += cost

            s = source[r["source"] or "?"]
            s["sessions"] += 1
            s["input"] += inp
            s["output"] += out

            d = daily[day]
            d["input"] += inp
            d["output"] += out
            d["sessions"] += 1
            d["cost"] += cost
            d["by_agent"][prof][0] += inp
            d["by_agent"][prof][1] += out

            for k, v in (("sessions", 1), ("api_calls", calls), ("input", inp), ("output", out),
                         ("reasoning", r["reasoning_tokens"] or 0), ("tools", r["tool_call_count"] or 0),
                         ("messages", r["message_count"] or 0), ("cache_read", r["cache_read_tokens"] or 0),
                         ("cost", cost)):
                total[k] += v
            top.append({
                "title": (r["title"] or "(ohne Titel)")[:90],
                "agent": prof,
                "project": project,
                "source": r["source"],
                "at": int(r["started_at"] or 0),
                "input": inp,
                "output": out,
                "api_calls": calls,
                "tools": r["tool_call_count"] or 0,
                "cost": cost,
            })
        # auxiliary model calls (compression, review, title, vision, ...)
        for r in c.execute(
            "select model, billing_provider, task, api_call_count, input_tokens, output_tokens"
            " from session_model_usage where task != ''"
        ):
            t = task[r["task"] or "?"]
            t["model"] = r["model"]
            t["api_calls"] += r["api_call_count"] or 0
            tin = r["input_tokens"] or 0
            tout = r["output_tokens"] or 0
            t["input"] += tin
            t["output"] += tout
            tcost = _cost(prices, r["model"] or "?", tin, tout)
            t["cost"] += tcost
            total["cost"] += tcost
            model_total[r["model"] or "?"]["cost"] += tcost
        c.close()

    project_rows = []
    for slug in sorted(set(list(projects) + list(proj_tok))):
        meta = projects.get(slug, {})
        t = proj_tok.get(slug, {})
        tasks = meta.get("tasks", {})
        if meta.get("name"):
            pname = meta["name"]
        elif slug == cfg["fallback_project"]:
            pname = cfg["fallback_project_name"]
        elif slug == cfg["unlinked_project"]:
            pname = cfg["unlinked_project_name"]
        else:
            pname = slug
        project_rows.append({
            "slug": slug,
            "name": pname,
            "description": meta.get("description", ""),
            "sessions": int(t.get("sessions", 0)),
            "api_calls": int(t.get("api_calls", 0)),
            "input": int(t.get("input", 0)),
            "output": int(t.get("output", 0)),
            "tools": int(t.get("tools", 0)),
            "cost": round(float(t.get("cost", 0.0)), 4),
            "tasks_done": tasks.get("done", 0) + tasks.get("archived", 0),
            "tasks_open": tasks.get("todo", 0) + tasks.get("ready", 0) + tasks.get("review", 0)
            + tasks.get("blocked", 0) + tasks.get("running", 0) + tasks.get("triage", 0),
            "tasks_blocked": tasks.get("blocked", 0),
            "runs": meta.get("runs", 0),
        })

    top.sort(key=lambda x: x["input"], reverse=True)
    days = sorted(daily)[-30:]
    ctx_sessions.sort(key=lambda s: s["last_activity"], reverse=True)
    compactions = _compaction_events(sess_meta)
    context_block = {
        "main_profile": "default",
        "profiles": [ctx_limits[p] for p in sorted(ctx_limits, key=lambda x: (x != "default", x))],
        "sessions": ctx_sessions[:15],
        "sessions_count": len(ctx_sessions),
        "compactions": compactions[:15],
        "compactions_total": len(compactions),
    }
    return {
        "generated_at": int(time.time()),
        "generated_local": time.strftime("%Y-%m-%d %H:%M %Z"),
        "kpis": {k: (round(v, 4) if k == "cost" else int(v)) for k, v in total.items()},
        "currency": "EUR",
        "token_unit": TOKEN_UNIT,
        "agent_colors": cfg["agent_colors"],
        "prices": prices,
        "has_prices": bool(prices),
        "by_agent": [
            {"agent": k, **{kk: (round(vv, 4) if kk == "cost" else int(vv)) for kk, vv in v.items()}}
            for k, v in sorted(agent.items(), key=lambda kv: -kv[1]["input"])
        ],
        "by_project": sorted(project_rows, key=lambda r: -r["input"]),
        "attention": _load_attention(projects),
        "by_model": [
            {"model": k[0], "provider": k[1],
             **{kk: (round(vv, 4) if kk == "cost" else int(vv)) for kk, vv in v.items()}}
            for k, v in sorted(model.items(), key=lambda kv: -kv[1]["input"])
        ],
        "by_model_total": [
            {
                "model": name,
                "sessions": int(v.get("sessions", 0)),
                "api_calls": int(v.get("api_calls", 0)),
                "input": int(v.get("input", 0)),
                "output": int(v.get("output", 0)),
                "cost": round(float(v.get("cost", 0.0)), 4),
                "price_in": prices.get(name, {}).get("in", 0),
                "price_out": prices.get(name, {}).get("out", 0),
            }
            for name, v in sorted(model_total.items(), key=lambda kv: -kv[1]["input"])
        ],
        "by_task": [
            {"task": k, "model": v.get("model"), "api_calls": int(v.get("api_calls", 0)),
             "input": int(v.get("input", 0)), "output": int(v.get("output", 0)),
             "cost": round(float(v.get("cost", 0.0)), 4)}
            for k, v in sorted(task.items(), key=lambda kv: -kv[1]["input"])
        ],
        "by_source": [
            {"source": k, **{kk: int(vv) for kk, vv in v.items()}}
            for k, v in sorted(source.items(), key=lambda kv: -kv[1]["input"])
        ],
        "daily": [
            {
                "date": d,
                "input": daily[d]["input"],
                "output": daily[d]["output"],
                "sessions": daily[d]["sessions"],
                "cost": round(float(daily[d]["cost"]), 4),
                "by_agent": {a: v for a, v in daily[d]["by_agent"].items()},
            }
            for d in days
        ],
        "agents_seen": sorted(agent),
        "sessions_top": top[:15],
        "unlinked_sessions": unlinked,
        "context": context_block,
    }


if __name__ == "__main__":
    print(json.dumps(build(), ensure_ascii=False, indent=1))
