# HermesUsageLense

*Nutzungs-Dashboard für Hermes Agent.*

Ein kleines, eigenständiges Web-Dashboard, das die Nutzung deines
[Hermes Agent](https://hermes-agent.nousresearch.com/docs) sichtbar macht:
Sessions, API-Calls, Tokens, Tool-Calls, geschätzte Kosten, Projekte,
Modelle – plus ein Tab, der zeigt, wie voll das Kontextfenster gerade ist und
wann komprimiert wurde.

Läuft als einzelner Python-Prozess (nur Standardbibliothek, keine
Abhängigkeiten), liest die Hermes-Datenbanken **rein lesend** und wird im
Browser am Desktop oder Handy im LAN geöffnet.

![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)
![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-informational.svg)
![Keine Abhängigkeiten](https://img.shields.io/badge/dependencies-none-success.svg)

> **Demo im Browser:** <https://seemingly-ai.github.io/HermesUsageLense/> –
> ein komplett eigenständiger Snapshot mit erfundenen Beispieldaten (3 Agenten,
> 4 Projekte, 2 Modelle, eingetragene Preise, Kontext-Tab), gehostet über GitHub
> Pages aus [`docs/index.html`](docs/index.html). Kein Server nötig, keine echten
> Daten enthalten. Die Datei lässt sich auch herunterladen und offline öffnen.

## Inhaltsverzeichnis

- [Was es kann](#was-es-kann)
- [Voraussetzungen](#voraussetzungen)
- [Installation](#installation)
- [Konfiguration](#konfiguration)
- [Preise eintragen und Kosten](#preise-eintragen-und-kosten)
- [Den Kontext-Tab verstehen](#den-kontext-tab-verstehen)
- [Hover-Infos (Glossar)](#hover-infos-glossar)
- [Woher die Daten kommen](#woher-die-daten-kommen)
- [HTTP-API](#http-api)
- [Offline-Snapshot](#offline-snapshot)
- [Datenschutz und Sicherheit](#datenschutz-und-sicherheit)
- [Projektstruktur](#projektstruktur)
- [Tests](#tests)
- [Bekannte Grenzen](#bekannte-grenzen)
- [Lizenz](#lizenz)

## Was es kann

Das Dashboard ist eine einzelne HTML-Datei mit acht Tabs:

| Tab | Zeigt |
| --- | --- |
| **Übersicht** | KPI-Kacheln (Sessions, API-Calls, Input/Output-Tokens, Tool-Calls, Reasoning, geschätzte Kosten) und Balken: Input-Tokens nach Agent, Quelle und Projekt; ganz oben – sobald es welche gibt – die blockierten Kanban-Karten |
| **Wartet auf dich** | Alle Kanban-Karten im Status `blocked` über sämtliche Boards: Grund-Typ (`needs_input`, `capability`, `dependency`), Begründung aus dem letzten `blocked`-Ereignis (bzw. dem Kartentext bei Triage-Rückfragen), zuständiges Profil, wie lange blockiert, Board und fertiger Freigabe-Befehl `hermes kanban --board <slug> unblock <id>` |
| **Kontext** | Zuletzt aktive Session mit Auslastung des Kontextfensters (belegt / Schwelle / Rest / Nachrichten), Schwellen je Profil, die letzten Kompressionen |
| **Agenten** | Tabelle je Profil (z. B. `default`, `researcher`, `reviewer`): Sessions, Calls, Tokens, Tools, Ø Input/Call, Kosten |
| **Projekte** | Balken + Projekt-Karten aus den Kanban-Boards: Tokens, Sessions, Kosten, erledigte/offene/blockierte Aufgaben |
| **Modelle** | Preiseingabe (€ pro 100 Mio Tokens), Tabelle je Modell/Provider, separate Tabelle für Nebenaufgaben (Kompression, Review, Titel …) |
| **Verlauf** | Gestapeltes Balkendiagramm „Input-Tokens pro Tag" nach Agent (letzte 30 Tage) und Tagestabelle |
| **Sessions** | Die 15 Sessions mit dem größten Input (Titel, Agent, Projekt, Quelle, Tokens, Kosten) |

Dazu:

- **Live** über `http://<host>:8643/` (Server cached die Aggregation 15 s) **oder**
  als **Offline-Snapshot** (`snapshot.html`, Daten eingebettet, per Chat/Datei teilbar).
- **Rein lesend**: SQLite wird mit `mode=ro` geöffnet, nichts wird in die
  Hermes-Datenbanken geschrieben.
- **Dunkles, responsives Layout**, auch am Handy brauchbar.
- **Deutsche Oberfläche** (Titel und Labels sind in `dashboard/index.html` hart kodiert).
- **Hover-Infos für Fachbegriffe**: Zeiger über KPI, Spaltenkopf oder Kompressionswert → kurze Erklärung samt Wirkung; am Handy reicht ein Tippen.

## Voraussetzungen

- **Hermes Agent** mit existierendem `~/.hermes` (oder `HERMES_HOME`), also
  mindestens:
  - `state.db` (Hauptprofil `default`) und optional `profiles/<name>/state.db`
  - optional `kanban/boards/<slug>/kanban.db` + `board.json` für die Projektzuordnung
  - optional `config.yaml` je Profil für den Kontext-Tab
  - optional `logs/agent.log[.1]` für die Kompressionsliste
- **Python ≥ 3.9** – nur Standardbibliothek (kein `pip install`).
- **Linux** mit systemd (User-Service) für `install.sh`; unter macOS/Windows
  startest du den Server einfach direkt per `python3` (siehe unten).
- `node` nur, wenn du den Render-Test ausführen willst.

## Installation

### Schnellweg (Linux, systemd-User-Service)

```bash
git clone git@github.com:seemingly-ai/HermesUsageLense.git
cd HermesUsageLense
./install.sh
```

`install.sh` kopiert

- `scripts/usage_stats.py`, `scripts/usage_server.py`, `scripts/usage_snapshot.py`
  → `$HERMES_HOME/scripts/`
- `dashboard/index.html` → `$HERMES_HOME/dashboard/index.html`

und legt drei systemd-User-Units unter `~/.config/systemd/user/` an
(Pfade werden automatisch eingesetzt):

- `hermes-usage-dashboard.service` – der HTTP-Server (`Restart=always`)
- `hermes-usage-snapshot.service` – schreibt den Offline-Snapshot
- `hermes-usage-snapshot.timer` – stündlich (`OnCalendar=hourly`)

Danach ist das Dashboard unter `http://<IP-des-Rechners>:8643/` erreichbar.

```bash
systemctl --user status hermes-usage-dashboard
systemctl --user restart hermes-usage-dashboard     # nach Code-Änderungen
journalctl --user -u hermes-usage-dashboard -f      # Logs
```

Damit der Service auch nach einem Neustart ohne Login läuft:
`loginctl enable-linger "$USER"`.

Nach einem `git pull` einfach `./install.sh` erneut ausführen – vorhandene
`config.json` und `prices.json` werden nie überschrieben. `install.sh` nutzt
`HERMES_HOME` (Default `~/.hermes`), `PYTHON` (Default `python3`) und
`XDG_CONFIG_HOME` für den Unit-Ordner; überschreibbar per Umgebungsvariable.

### Manuell

```bash
mkdir -p ~/.hermes/scripts ~/.hermes/dashboard
install -m 0755 scripts/usage_stats.py scripts/usage_server.py scripts/usage_snapshot.py ~/.hermes/scripts/
install -m 0644 dashboard/index.html ~/.hermes/dashboard/index.html

# starten (hört auf 0.0.0.0:8643, siehe Konfiguration)
python3 ~/.hermes/scripts/usage_server.py
```

### Windows / macOS ohne systemd

Dateien wie oben kopieren (unter Windows z. B. nach
`%USERPROFILE%\.hermes\scripts` und `…\dashboard`) und starten:

```bat
set HERMES_HOME=%USERPROFILE%\.hermes
python scripts\usage_server.py
```

Snapshots erzeugst du mit `python scripts\usage_snapshot.py`
(Default: `%HERMES_HOME%\dashboard\snapshot.html`). Die systemd-Teile des
`install.sh` sind dann nicht relevant.

## Konfiguration

### Umgebungsvariablen

| Variable | Default | Bedeutung |
| --- | --- | --- |
| `HERMES_HOME` | `~/.hermes` | Hermes-Verzeichnis mit `state.db`, `profiles/`, `kanban/`, `logs/` |
| `USAGE_DASH_HOST` | `0.0.0.0` | Bind-Adresse des HTTP-Servers (`127.0.0.1` = nur lokal) |
| `USAGE_DASH_PORT` | `8643` | Port |

In der systemd-Unit setzt `install.sh` `HERMES_HOME` als `Environment=`.
Andere Adresse/Port: in `~/.config/systemd/user/hermes-usage-dashboard.service`
ergänzen, z. B. `Environment=USAGE_DASH_PORT=9000`, dann
`systemctl --user daemon-reload && systemctl --user restart hermes-usage-dashboard`.

### `dashboard/config.json` (optional)

Steuert, wie Sessions ohne Kanban-Verknüpfung gruppiert und wie Balken
eingefärbt werden. Alle Schlüssel sind optional; fehlt die Datei, gelten die
Defaults.

```json
{
  "fallback_project": "ohne-projekt",
  "fallback_project_name": "Hermes-Betrieb (Chat, Cron, One-Shots)",
  "fallback_profiles": ["default"],
  "unlinked_project": "nicht-zugeordnet",
  "unlinked_project_name": "Nicht zugeordnet (Kanban ohne Verknüpfung)",
  "agent_colors": {"ohne-projekt": "#94a3b8", "builder": "#059669"}
}
```

| Schlüssel | Default | Bedeutung |
| --- | --- | --- |
| `fallback_project` | `ohne Projekt` | Projekt-Slug für Sessions ohne Kanban-Link |
| `fallback_project_name` | `Ohne Projekt (Chat, Cron, One-Shots)` | Anzeigename dazu |
| `fallback_profiles` | `null` (alle) | Liste von Profilen, die auf `fallback_project` fallen; `null` = alle Profile |
| `unlinked_project` | `nicht zugeordnet` | Projekt-Slug für nicht verknüpfte Sessions **anderer** Profile (zählt als „ohne Projektzuordnung") |
| `unlinked_project_name` | `Nicht zugeordnet (Kanban ohne Verknüpfung)` | Anzeigename dazu |
| `agent_colors` | `{}` | Farbe je Agent **oder** Projekt-Slug (`"#rrggbb"`), wird über die Standardpalette gelegt |

Die Datei gehört nicht ins Repo (`.gitignore`) – jeder Installation bleibt
ihre eigene.

## Preise eintragen und Kosten

Hermes selbst liefert keine Abrechnung. Das Dashboard zeigt €-Werte daher nur
für Modelle, für die du Preise hinterlegt hast; ohne Preise bleibt die
Kosten-Spalte weg.

**Weg 1 – Oberfläche:** Tab **Modelle** → „Preise eintragen (€ pro 100 Mio
Tokens)" → pro Modell zwei Felder (Input / Output) → „Preise speichern".
Gespeichert wird in `$HERMES_HOME/dashboard/prices.json`.

**Weg 2 – API:**

```bash
curl -X POST http://localhost:8643/api/prices \
  -H 'Content-Type: application/json' \
  -d '{"models": {"deepseek-ai/DeepSeek-V4.1-Flash": {"in": 13, "out": 52}, "Qwen3-235B": {"in": 5, "out": 18}}}'
# -> {"ok": true, "saved": 2}
```

**Einheit:** immer **€ pro 100 Mio Tokens**. Listenpreise je 1 Mio Tokens
also mit 100 multiplizieren (0,15 → 15). Währung ist fest EUR; eine Umrechnung
aus USD findet nicht statt – du trägst den Euro-Wert ein, den du für richtig
hältst.

**Rechnung:**

```
Kosten = Input-Tokens / 100 000 000 × Input-Preis + Output-Tokens / 100 000 000 × Output-Preis
```

**`prices.json` (vom Server geschrieben):**

```json
{
  "currency": "EUR",
  "unit": "per_100m_tokens",
  "updated_at": 1767000000,
  "models": {"deepseek-ai/DeepSeek-V4.1-Flash": {"in": 13.0, "out": 52.0}}
}
```

Die Schlüssel sind die **Modellnamen, wie Hermes sie in `sessions.model`
schreibt** (inkl. Provider-Präfix wie `deepseek-ai/`). Das Dashboard zeigt in
Tabellen nur den kurzen Namen, die Preisfelder nutzen den vollen Namen.
Kosten sind eine **Schätzung**: Session-Tokens plus Nebenaufgaben
(`session_model_usage` mit `task != ''`), keine Provider-Rechnung. Die
Kostenzahl wird auf alle Tabs (KPI, Agenten, Projekte, Sessions, Verlauf)
durchgereicht.

## Den Kontext-Tab verstehen

Der Tab **Kontext** beantwortet zwei Fragen: *Wie voll ist das Kontextfenster
gerade?* und *Wann wurde zuletzt komprimiert?*

- **Zuletzt aktive Session:** die jüngste Session mit einem gespeicherten
  Usage-Anchor (`sessions.model_config._usage_anchor.prompt_tokens`). Karte mit
  Fortschrittsbalken gegen die Schwelle (Farbe: grün < 80 %, gelb ≥ 80 %,
  rot ≥ 95 %), Rest bis zur Schwelle, Nachrichtenzahl, Alter.
- **Sessions der letzten 7 Tage:** bis zu 15 Sessions mit Auslastung
  (belegt / Schwelle / % der Schwelle / Rest).
- **Schwellen je Profil:** für jedes Profil `window`, `threshold`,
  `threshold_tokens`, Pruning-Schwelle, Idle-Kompakt, Micro, letzte N, Ziel-Tail.

**Wie die Schwelle berechnet wird** (aus `config.yaml`, ohne PyYAML, per Regex):

```
ratio   = threshold (Default 0.5), aber mindestens 0.75 wenn window < 512000
threshold = ratio × model.context_length
wenn compression.threshold_tokens > 0:  threshold = min(threshold, threshold_tokens)
```

Beispiel aus der Demo: `context_length: 262144`, `threshold: 0.5`,
`threshold_tokens: 80000` → Floor greift (0,75), aber `threshold_tokens`
kappt auf **80.000**. Das Modellfenster ist 262.144, komprimiert wird aber
schon ab 80.000 – der Tab zeigt daher beides getrennt: % der Schwelle und
(in der Profiltabelle) das Fenster.

**Kompressionen** werden aus den Agent-Logs gelesen (`logs/agent.log[.1]` je
Profil) – erkannt an den Zeilen
`context compression started: … tokens=~X` und
`context compression done: … rough_tokens=~Y`.

## Hover-Infos (Glossar)

Jeder Fachbegriff im Dashboard ist leicht eingefärbt (Akzentton, beim Überfahren
vollständig Akzentfarbe) – ohne Unterstreichung oder `?`-Zeichen.
Mauszeiger darüber (oder Tippen/Fokusieren auf dem Handy) öffnet ein kleines
Fenster mit zwei Teilen: was der Wert misst und – wo sinnvoll – welchen Einfluss
eine Änderung der Einstellung hat.

Abgedeckt sind:

- **Kennzahlen** (Sessions, API-Calls, Input-/Output-/Reasoning-Tokens, Tool-Calls, geschätzte Kosten)
- **Kontextwerte** (belegt, Schwelle, Fenster, Rest, Auslastung) und die Profil-Spalten
  (`threshold`, `threshold_tokens`, Pruning ab, Idle-Kompakt, Micro, letzte N, Ziel-Tail)
  inklusive der Formel und der Richtung „kleiner = frühere Kompression, größer = mehr Detail“.
- **Tabellenköpfe, Projektkarten, Modelle/Nebenaufgaben, Verlaufs-Chart, Sessions** und die Tabs selbst.

Technisch steckt alles in **einem** Objekt `GLOSSARY` in `dashboard/index.html`:
Schlüssel → `[Beschriftung, Erklärung]`. Die Tabs `tab-*` und KPI-Kacheln hängen am
Schlüssel, nicht am Text; ein neuer Begriff ist damit ein Einzeiler:

```js
// in dashboard/index.html, Objekt GLOSSARY
'k-cache': ['Cache-Hits', 'Tokens, die der Provider aus dem Prompt-Cache beantwortet hat – deutlich günstiger als Miss.'],
```

Einbau im Markup:

```js
${T('k-cache')}                          // Beschriftung aus dem Glossar
${T('col-cost', 'Kosten (EUR)')}         // eigener Text, Erklärung aus dem Glossar
```

`T()` escapet die Beschriftung, der Tooltip sitzt in `#tip` (Position `fixed`,
wird am Viewport-Rand geklemmt, schließt bei Scroll/Escape). Der Test
`node tests/render_check.js` prüft, dass jeder verwendete Schlüssel existiert und
mindestens 25 Zeichen Erklärung hat.

## Woher die Daten kommen

`usage_stats.py` öffnet nur Dateien innerhalb von `HERMES_HOME`:

| Quelle | Genutzt für |
| --- | --- |
| `state.db` + `profiles/*/state.db`, Tabelle `sessions` | Token-, Call-, Tool-, Message-, Reasoning-Zahlen je Session; `model`, `billing_provider`, `source`, `title`, `started_at`, `last_activity_at`, `model_config` |
| dieselben DBs, Tabelle `session_model_usage` (`task != ''`) | Nebenaufgaben (Kompression, Review, Approval, Titel …) |
| `kanban/boards/<slug>/kanban.db` – `tasks`, `task_runs` | Projektnamen/-beschreibung (`board.json`), Aufgabenstatus, Worker-Session-IDs |
| `config.yaml` / `profiles/*/config.yaml` | Kontextfenster und Kompressionsregeln |
| `logs/agent.log[.1]`, `profiles/*/logs/agent.log` | Liste der Kompressionen (Tokens vorher/nachher, Nachrichten) |
| `dashboard/prices.json`, `dashboard/config.json` | Preise, Gruppierung, Farben (nur lesen) |

**Projektzuordnung** einer Session:

1. über `task_runs.metadata.worker_session_id` → Board-Slug, oder
2. über den Titel: normalisierter Task-Titel (erste 60 Zeichen, klein,
   abschließendes `#123`/`…` entfernt) gleich Session-Titel, oder
3. je nach Profil `fallback_project` bzw. `unlinked_project` (siehe
   `config.json`). Sessions in `unlinked_project` werden gezählt und in der
   Fußzeile als „ohne Projektzuordnung" ausgewiesen.

**Zeitfilter:** Sessions-Top-Liste und Tagesdiagramm nutzen alle vorhandenen
Tage (Diagramm: letzte 30 Tage), der Kontext-Tab nur Sessions der letzten
7 Tage (`CTX_SESSION_DAYS = 7`).

## HTTP-API

| Methode | Pfad | Antwort |
| --- | --- | --- |
| `GET` | `/` oder `/index.html` | `dashboard/index.html` |
| `GET` | `/data.json` | Aggregation als JSON (15 s gecacht) |
| `GET` | `/health` | `ok\n` |
| `POST` | `/api/prices` | speichert Preise, `{"ok": true, "saved": N}`; bei Fehler 400 `{"ok": false, "error": "…"}` |

Alle Antworten tragen `Cache-Control: no-store`. Der Server ist ein
`ThreadingHTTPServer`; Fehler beim Lesen der Datenbanken werden als 500
beantwortet, statt den Prozess zu beenden.

`/data.json` enthält:

```jsonc
{
  "generated_at": 1767000000, "generated_local": "2026-12-29 12:40 CET",
  "kpis": {"sessions": 132, "api_calls": 3375, "input": 253017337, "output": 2524615,
           "reasoning": 1079544, "tools": 3230, "messages": 5806, "cache_read": 0, "cost": 0.0},
  "currency": "EUR", "token_unit": 100000000, "has_prices": false, "prices": {},
  "agent_colors": {},
  "by_agent":   [{"agent": "default", "sessions": 0, "api_calls": 0, "input": 0, "output": 0, "cost": 0.0, "…": 0}],
  "by_project": [{"slug": "…", "name": "…", "description": "…", "sessions": 0, "input": 0,
                  "tasks_done": 0, "tasks_open": 0, "tasks_blocked": 0, "runs": 0, "…": 0}],
  "by_model":   [{"model": "…", "provider": "…", "sessions": 0, "input": 0, "cost": 0.0}],
  "by_model_total": [{"model": "…", "price_in": 0, "price_out": 0, "cost": 0.0}],
  "by_task":    [{"task": "compression", "model": "…", "api_calls": 0, "input": 0, "output": 0, "cost": 0.0}],
  "by_source":  [{"source": "cli", "sessions": 0, "input": 0, "output": 0}],
  "daily":      [{"date": "2026-12-29", "input": 0, "output": 0, "sessions": 0, "cost": 0.0,
                  "by_agent": {"default": [0, 0]}}],
  "agents_seen": ["default"], "sessions_top": [{"title": "…", "agent": "…", "project": "…", "input": 0}],
  "unlinked_sessions": 0,
  "context": {
    "main_profile": "default",
    "profiles": [{"profile": "default", "window": 262144, "base_ratio": 0.5, "effective_ratio": 0.75,
                  "floor_applied": true, "threshold_tokens": 80000, "threshold": 80000, "prune": 48000,
                  "idle_compact_s": 1800, "micro_compact": true, "protect_last_n": 20,
                  "protect_first_n": 0, "target_ratio": 0.2, "enabled": false}],
    "sessions": [{"title": "…", "agent": "…", "project": "…", "used": 0, "threshold": 0, "window": 0,
                  "pct_threshold": 0.0, "pct_window": 0.0, "headroom": 0, "messages": 0,
                  "last_activity": 0, "ago_seconds": 0}],
    "sessions_count": 0,
    "compactions": [{"time": "12-29 11:47", "title": "…", "agent": "…", "messages_from": 77,
                     "messages_to": 19, "before": 83450, "after": 46884}],
    "compactions_total": 0
  }
}
```

Zum Debuggen ohne Browser: `python3 ~/.hermes/scripts/usage_stats.py | less`
druckt dasselbe JSON auf stdout.

## Offline-Snapshot

```bash
python3 ~/.hermes/scripts/usage_snapshot.py                # -> $HERMES_HOME/dashboard/snapshot.html
python3 ~/.hermes/scripts/usage_snapshot.py /tmp/stand.html  # eigener Zielpfad (out_path)
```

Der Snapshot ist eine einzelne HTML-Datei, in die die aktuelle Aggregation
als `window.__DATA__` eingebettet ist – sie öffnet sich offline (z. B. als
Anhang in der Hermes-App) und zeigt den Stand vom Zeitpunkt der Erstellung.
Der mitgelieferte systemd-Timer schreibt ihn stündlich neu.

## Datenschutz und Sicherheit

- **Nur lesend:** alle SQLite-Dateien werden mit `file:…?mode=ro` geöffnet;
  geschrieben wird ausschließlich `dashboard/prices.json` (atomar via
  `.tmp` + `os.replace`), und nur auf ausdrücklichen POST.
- **Keine Netzwerkverbindungen nach außen**, keine Telemetrie, kein CDN:
  HTML/CSS/JS stecken in einer Datei, alles andere kommt aus dem lokalen
  Hermes-Verzeichnis.
- **Kein Login.** Der Server hört standardmäßig auf `0.0.0.0:8643` und ist
  damit für alle im LAN erreichbar. Nicht ins Internet weiterleiten (kein
  Port-Forwarding/Reverse-Proxy ohne Auth). Für „nur lokal":
  `USAGE_DASH_HOST=127.0.0.1`.
- **Was sichtbar ist:** Session-Titel, Projektnamen, Modellnamen, Token- und
  Kostenzahlen. Wer den Snapshot oder die URL teilt, teilt diese Metadaten.
- `.env`, `state.db`, `prices.json`, `config.json` und `snapshot.html` sind
  in `.gitignore` und gehören nicht ins Repo.

## Projektstruktur

```
HermesUsageLense/
├── README.md
├── LICENSE                       MIT
├── install.sh                    kopiert Dateien, rendert & startet systemd-Units
├── scripts/
│   ├── usage_stats.py            Aggregation (SQLite read-only → ein JSON-Dict)
│   ├── usage_server.py           HTTP-Server: /, /data.json, /health, POST /api/prices
│   └── usage_snapshot.py         schreibt die eigenständige snapshot.html
├── dashboard/
│   └── index.html                das komplette Frontend (HTML+CSS+JS, ohne Build)
├── systemd/                      (Unit-Namen bleiben `hermes-usage-dashboard.*`)
│   ├── hermes-usage-dashboard.service
│   ├── hermes-usage-snapshot.service
│   └── hermes-usage-snapshot.timer
├── docs/
│   └── index.html                 eigenständiger Demo-Snapshot (erfundene Daten), via GitHub Pages
├── examples/
│   └── demo-data.json            die zugrunde liegenden Beispieldaten
└── tests/
    ├── test_usage_stats.py       Smoke-Test gegen ein synthetisches HERMES_HOME
    └── render_check.js           rendert alle Tabs einer HTML-Datei im Node-VM
```

## Tests

```bash
python3 tests/test_usage_stats.py    # baut ein Wegwerf-HERMES_HOME, prüft Summen, Projekte, Kontext, Kosten
node tests/render_check.js           # rendert docs/index.html in allen 8 Tabs, sucht undefined/NaN, prüft Glossar/Tooltips
node tests/render_check.js path/zu/index.html   # optional anderer Datei mit eingebetteten Daten
```

Beide Tests brauchen keine installierte Hermes-Instanz und keine Netzverbindung.

## Bekannte Grenzen

- **Oberfläche nur auf Deutsch**, Zahlenformat `de-DE` (Punkt = Tausender).
- **Kosten sind Schätzungen** auf Basis selbst eingetragener Preise in EUR;
  keine Währungsumrechnung, keine provider-seitige Abrechnung.
- **Kompressionen** kommen aus den Logs. Nach einer Log-Rotation
  (`agent.log` → `agent.log.1` → weg) verschwinden ältere Einträge; nur
  `agent.log` und `agent.log.1` werden gelesen.
- **Kontextwert** ist der zuletzt von Hermes gespeicherte Usage-Anchor; er
  wird nicht live aus dem laufenden Prozess gelesen.
- **Projektzuordnung** ist eine Heuristik (Worker-Session-ID, sonst Titel);
  Sessions ohne Treffer landen im Fallback-Projekt.
- **Kein Login**, nur für vertrauenswürdige Netze gedacht.
- **`cache_read_tokens`** wird erfasst, aber die Kostenrechnung unterscheidet
  nicht zwischen Cache-Treffern und -Fehlschlägen.
- **Modellnamen** müssen exakt den Hermes-Schlüsseln entsprechen, damit ein
  Preis greift.

## Lizenz

[MIT](LICENSE) – nutze, ändere und teile es frei.

---

*In English: a self-contained, dependency-free usage dashboard for the Hermes
Agent. It reads the local Hermes SQLite databases read-only and serves a
single-file web UI (7 tabs: overview, context window, agents, projects,
models/prices, history, sessions) plus an offline snapshot. Install with
`./install.sh` on Linux (systemd user units) or run
`python3 scripts/usage_server.py` directly. Prices are entered in EUR per 100
million tokens via the Models tab or `POST /api/prices`; costs are estimates.
There is no authentication — keep it on a trusted LAN. See
[`docs/index.html`](docs/index.html) for a demo with synthetic data.*
