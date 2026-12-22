# LRP-Werkzeuge (Lichtraumprofil Dachbodenbahn)

Ordnerlage (wie im Repo): `Dachbodenbahn/` mit den Ebenen-Dateien und `lrp_tools/`; `blender_Grundlagen/` mit `Schienen2.blend` und `Schienen.blend` liegt eine Ebene darüber. Pfade stehen in `config.json`.

## Aufruf (im Terminal, im Ordner `lrp_tools`)
1. Mittellinien aus den Gleis-Originalen lesen (nur einmal oder wenn sich Schienen2 ändert):
   `blender -b -P lrp_00_mittellinien.py -- config.json`
2. Netz bauen, Stränge bilden, Probleme listen:
   `blender -b -P lrp_01_netz.py -- config.json`

Ergebnis in `../lrp_out/`: `netz.blend` (Ansicht), `staenge.csv`, `stuecke.csv`, `knoten.csv`, `probleme.csv`, `bericht.txt`.
Der Bericht nennt die Blender-Version und die wichtigsten Zahlen.

## Steuerung
- `config.json`: Pfade und Schwellen (10 mm Verbindung, 45 mm Flexgleis-Lücke, 20° Winkel, 8 mm Höhe, 15 mm Prellbock).
- `ausschluss.csv`: Gleise ausser Betrieb (Ebene; Objekt oder Bereich `6122.012-6122.030`; Grund).
- `klassen.csv`: Wagenklasse pro Gleis (gr, kl, kurz, Berg); fehlende gelten als gr.
Trennzeichen in den CSV-Dateien ist das Semikolon.
