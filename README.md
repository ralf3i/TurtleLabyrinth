# 🐢 Turtle-Labyrinth

Klassenspiel: 4 Teams (UNO-Farben) fügen abwechselnd je **eine Zeile** ein (oder ändern eine) und steuern ihre Turtle durchs Labyrinth.

## Start (Lehrerrechner)

```
python3 server.py
```

Nur Python 3, keine Installation nötig. Der Server zeigt die Adresse für die Kinder an (z.B. `http://192.168.1.23:8000`).
Beim ersten Start fragt macOS evtl., ob eingehende Verbindungen erlaubt sind → **Erlauben**.

| Seite | Adresse | Wer |
|---|---|---|
| Beamer (Labyrinth + Turtles) | http://localhost:8000/beamer | Lehrerrechner, am Beamer |
| Lehrer-Steuerung | http://localhost:8000/admin | nur am Lehrerrechner |
| Schüler | http://IP-des-Lehrerrechners:8000 | Kinder |

## Ablauf

> **Vorschlag:** Vor dem Spiel jedes Kind eine UNO-Karte ziehen lassen (nur Farbkarten Rot/Gelb/Grün/Blau mit Zahl, ohne Aktions- und schwarze Karten). Die **Farbe** bestimmt das Team. Die **Zahl** wird mit in `spieler.csv` gespeichert und kann später für andere Team-Zusammenstellungen verwendet werden (z.B. gerade/ungerade). So entstehen zufällige, etwa gleich große Gruppen – vorher so viele Karten pro Farbe bereitlegen, wie Gruppen gleich groß sein sollen.

1. Beamer-Seite öffnen (Vollbild) – dort steht die Adresse für die Kinder.
2. Kinder melden sich an: Name, Farbe und Zahl der gezogenen UNO-Karte.
3. In `/admin` auf **Spiel starten**.
4. Reihum (Rot → Gelb → Grün → Blau) darf das Team, das dran ist, genau **eine neue Zeile** irgendwo einfügen **oder genau eine bestehende Zeile ändern**. Einrückungen ändern ist zusätzlich immer erlaubt (z.B. `repeat 4:` einfügen und die Zeilen darunter einrücken).
5. Nach **Absenden** fährt die Turtle das ganze Programm von vorne – die Fahrt wird am Beamer animiert.
6. Wer tippen soll, wird angezeigt (Reihenfolge nach Kartenzahl, nur zur Info).

## Regeln im Detail

- Ein Feld ist 50 groß → `forward(50)` = ein Feld. Start links unten, Blick nach oben, Ziel rechts oben.
- Kommentare (`# …`) sind immer erlaubt und zählen nicht als Veränderung – weder als neue noch als geänderte Zeile.
- Pro Zeile nur ein Befehl: `forward(50); left(90)` oder `repeat 4: forward(50)` in einer Zeile wird abgelehnt.
- Fährt die Turtle gegen eine Wand, bleibt sie dort stehen (💥). Der Zug zählt trotzdem.
- Fehlerhafter Code (Tippfehler, Einrückungsfehler, unbekannte Befehle, Endlosschleife) wird **nicht** angenommen – das Team bleibt dran und kann ausbessern.
- Zeitlimit pro Zug (Standard 60 s, in `/admin` änderbar, 0 = aus). Läuft es ab, verfällt der Zug. Die Zeit beginnt erst nach der Animation am Beamer.
- Teams im Ziel bekommen einen Platz und werden danach übersprungen.
- Befehle: `forward/fd`, `back/bk`, `left/lt`, `right/rt`, `repeat n:`, `for i in range(n):`, `while`, `if`, Variablen. `makeTurtle()`, `from gturtle import *`, `penUp()` usw. werden ignoriert.

## Anmeldung und Schutz gegen Teamwechsel

- **Vor dem Start** dürfen sich die Kinder beliebig neu anmelden und Name, Farbe, Zahl korrigieren. Eine neue Anmeldung vom selben Gerät (gleiche IP) ersetzt die alte – es bleiben keine „Geister“ in den Teams.
- **Während des Spiels** landet jede neue Anmeldung bzw. jeder Wechsel auf einer **Warteliste** in `/admin` (Freigeben / Ablehnen). Ist das Gerät schon als anderes Kind angemeldet, steht dort z.B. „⚠️ dasselbe Gerät wie Max (Team Blau)“. Beim Freigeben ersetzt die neue Anmeldung die alte vom selben Gerät.
- Der Lehrerrechner (`localhost`) ist von der Geräte-Regel ausgenommen – dort kann man zum Testen mehrere Spieler anmelden.
- Jede Anmeldung (auch abgelehnte Versuche) steht mit Zeit und IP in `spieler.csv`.

## Lehrer-Steuerung

- **Zug überspringen** – wenn ein Team zu lange braucht.
- **Neues Labyrinth** – Größe und „Extra-Durchgänge“ (mehr = mehrere Wege, leichter) einstellbar.
- **Code als Lehrer speichern** – Code eines Teams direkt korrigieren (ohne die Ein-Zeilen-Regel).
- Spieler entfernen, alles zurücksetzen.

Einstellungen (Port, Feldgröße, Grenzen) stehen oben in `server.py`.

## Lizenz

MIT – siehe [LICENSE](LICENSE). Frei verwendbar und veränderbar, auch im eigenen Unterricht.
