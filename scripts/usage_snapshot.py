#!/usr/bin/env python3
"""Write a self-contained snapshot of the usage dashboard (data inlined).

Usage: usage_snapshot.py [out_path]   (default: ~/.hermes/dashboard/snapshot.html)
The snapshot opens offline (e.g. as an attachment in the Hermes app); the live
version is served at http://<host>:8643/.
"""
from __future__ import annotations

import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import usage_stats  # noqa: E402

HERMES = os.environ.get("HERMES_HOME") or os.path.expanduser("~/.hermes")
INDEX = os.path.join(HERMES, "dashboard", "index.html")
OUT = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERMES, "dashboard", "snapshot.html")

html = open(INDEX, encoding="utf-8").read()
data = json.dumps(usage_stats.build(), ensure_ascii=False).replace("</", "<\\/")
inject = "<script>window.__DATA__ = " + data + ";</script>\n<script>"
out = html.replace("<script>", inject, 1)
with open(OUT, "w", encoding="utf-8") as fh:
    fh.write(out)
print(f"snapshot: {OUT} ({len(out)} Zeichen, Stand {time.strftime('%Y-%m-%d %H:%M %Z')})")
