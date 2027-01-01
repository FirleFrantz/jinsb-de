# JinSB – Deutsch

Automatischer deutschsprachiger Spiegel der Sammelquelle von Raze-UX:
https://raze-ux.github.io/jinsb_repo/repo.json

## Einrichten
1. Neues öffentliches GitHub-Repository mit dem Namen `jinsb-de` anlegen und diese Dateien auf den Branch `main` hochladen (einschließlich `.github/workflows/sync.yml`).
2. Settings → Pages → Build and deployment → Source: **GitHub Actions**.
3. Actions → JinSB DE aktualisieren → Run workflow (main).
4. Nach erfolgreicher Bereitstellung in JinSB die URL aus der Pages-Deployment-Ausgabe verwenden, gefolgt von `repo.json`. Sie lautet normalerweise `https://<GitHub-Name>.github.io/jinsb-de/repo.json`.

## Aktualisierung
Alle sechs Stunden und manuell. Das M2M100-418M-Übersetzungsmodell läuft im GitHub-Runner (CPU), ohne API-Schlüssel. Der erste Lauf kann länger dauern. Die Übersetzungen werden anhand des Originaltextes in `translations.json` gespeichert; danach werden nur neue und geänderte Texte übersetzt. Ein fehlerhaftes oder ungewöhnlich stark geschrumpftes Repository wird nicht veröffentlicht. GitHub kann Zeitpläne in inaktiven öffentlichen Repos deaktivieren; bei Bedarf den Workflow manuell reaktivieren.

## Grenzen
Übersetzt werden Index-Beschreibungen, Kategorien, mehrsprachige Namenszusätze und sichtbare Textfelder eingebetteter Einstellungen. Originalnamen bleiben zur Erkennung erhalten. Extern verlinkte Paketdateien und ihre Einstellungen werden nicht umgeschrieben. IDs, Versionen, Autoren, Skripte, Optionswerte, Standardwerte und SHA-256-Angaben bleiben unverändert. Die Prüfsummen werden auf Format geprüft; externe Pakete werden nicht heruntergeladen, geprüft oder ausgeführt. Maschinelle Übersetzungen können ungenau sein. Die Skript-Kompatibilität mit JinSB oder Cyanide ist nicht garantiert; das Ausgabeformat ist ausschließlich JinSB.

## Test
`python -m unittest discover -s tests -v`
