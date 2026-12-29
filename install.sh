#!/usr/bin/env bash
# Install the dashboard into an existing Hermes Agent home.
#   ./install.sh                 -> installs into $HERMES_HOME (default ~/.hermes)
#   HERMES_HOME=/path ./install.sh
# Copies scripts/ + dashboard/index.html, renders the systemd user units and
# (re)starts the service. Safe to re-run after a git pull.
set -euo pipefail

SRC="$(cd "$(dirname "$0")" && pwd)"
HERMES_HOME="${HERMES_HOME:-$HOME/.hermes}"
PYTHON="${PYTHON:-$(command -v python3)}"
UNIT_DIR="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user"

[ -d "$HERMES_HOME" ] || { echo "Hermes home not found: $HERMES_HOME (set HERMES_HOME)" >&2; exit 1; }
[ -f "$HERMES_HOME/state.db" ] || echo "Warning: $HERMES_HOME/state.db not found - is Hermes installed?" >&2

mkdir -p "$HERMES_HOME/scripts" "$HERMES_HOME/dashboard"
install -m 0755 "$SRC/scripts/usage_stats.py" "$SRC/scripts/usage_server.py" "$SRC/scripts/usage_snapshot.py" "$HERMES_HOME/scripts/"
# keep a local config.json / prices.json if present
install -m 0644 "$SRC/dashboard/index.html" "$HERMES_HOME/dashboard/index.html"

if command -v systemctl >/dev/null 2>&1; then
  mkdir -p "$UNIT_DIR"
  for unit in hermes-usage-dashboard.service hermes-usage-snapshot.service; do
    sed -e "s|@PYTHON@|$PYTHON|g" -e "s|@HERMES_HOME@|$HERMES_HOME|g" \
        "$SRC/systemd/$unit" > "$UNIT_DIR/$unit"
  done
  install -m 0644 "$SRC/systemd/hermes-usage-snapshot.timer" "$UNIT_DIR/hermes-usage-snapshot.timer"
  systemctl --user daemon-reload
  systemctl --user enable hermes-usage-dashboard.service hermes-usage-snapshot.timer >/dev/null
  systemctl --user restart hermes-usage-dashboard.service
  systemctl --user start hermes-usage-snapshot.timer
  echo "Service running: $(systemctl --user is-active hermes-usage-dashboard.service)"
  echo "Dashboard: http://$(hostname -I 2>/dev/null | awk '{print $1}'):${USAGE_DASH_PORT:-8643}/"
else
  echo "systemd not found - start manually: HERMES_HOME=$HERMES_HOME python3 $HERMES_HOME/scripts/usage_server.py"
fi
