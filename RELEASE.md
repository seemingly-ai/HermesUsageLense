# Release-Stand – HermesUsageLense

## Projektstatus
- **Bereich:** privat · **Größe:** klein · **Aktiv:** nein – ruhend (im Einsatz)
- **Fokusregel:** höchstens 1 großes + 1 kleines privates Projekt gleichzeitig aktiv, bis es benutzbar ist. Uni- und Arbeitsprojekte zählen nicht mit.

> **Vorschlag (Stand 2026-12-31)**, abgeleitet aus `README.md`, Commit-Historie und Kanban-Board `hermesusagelense`. Wartet auf Bestätigung durch den Nutzer;
> bei Bestätigung Status auf „bestätigt" setzen und ohne diese Kennzeichnung führen.

## Zielversion
- **Dashboard mit Verlaufs-Diagramm und Skills-Tab** – Status: **technisch bereit**; Nutzung im Alltag offen.

## Nutzensatz
Die Nutzung von Hermes Agent sichtbar machen: Sessions, API-Calls, Tokens, Tool-Calls, geschätzte Kosten, Projekte, Modelle, Kontextfenster-Auslastung, Skills und blockierte Kanban-Karten.

## Kernfunktionen (Stand)
- Einzelner Python-Prozess, Standardbibliothek, read-only; Demo über GitHub Pages.
- Tab „Skills": Bestand, Index-Größe, Nutzung, Deaktivierte.
- Verlaufs-Diagramm mit linearer Skala, Achsen/Ticks, Raster und linear/log-Umschalter.
- Tab „Wartet auf dich": blockierte Kanban-Karten aller Boards (read-only).
- Kanban: 6 erledigt, 2 archiviert, keine offene Karte.

## Bewusst ausgeschlossen (bis nach Abnahme)
- Schreibende Eingriffe in Hermes/Kanban, weitere Tabs ohne bestätigten Bedarf, Drittbibliotheken.

## Abnahmekriterien (überprüfbar)
- [x] Start als einzelner Prozess mit Standardbibliothek möglich.
- [x] Tabs „Skills", Diagramm und „Wartet auf dich" umgesetzt und reviewed (Board).
- [ ] Dashboard über einige Tage mit echten Daten ausprobiert und als brauchbar bewertet.

## Zeitbudget
- Aufwand bis zur Abnahme: ca. 0,5 h (Sichtprüfung). Entwicklung: abgeschlossen.

## Spätere Versionen (Kandidaten, unverbindlich)
Noch keine – erste Ideen-Durchsicht steht aus.

## Sitzungsende (letzter Stand, 2026-12-31)
- Geprüft fertig: laut Board 6 Aufgaben erledigt (Skills-Tab, Diagramm, Wartet-auf-dich-Tab, Deploy).
- Offene Kriterien: Alltagsnutzung.
- Blocker: keiner.
- Nächste Aufgabe: Dashboard eine Woche lang öffnen und Lücken notieren (Ideen in die Merkliste, keine Umbauten).
