# 🐢 Turtle-Labyrinth

Klassenspiel: 4 Teams (UNO-Farben) programmieren abwechselnd je **eine Zeile** und steuern ihre Turtle durchs Labyrinth.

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

1. Beamer-Seite öffnen (Vollbild) – dort steht die Adresse für die Kinder.
2. Kinder melden sich an: Name, Farbe und Zahl der gezogenen UNO-Karte.
3. In `/admin` auf **Spiel starten**.
4. Reihum (Rot → Gelb → Grün → Blau) darf das Team, das dran ist, genau **eine neue Zeile** irgendwo einfügen. Einrückungen ändern ist erlaubt (z.B. `repeat 4:` einfügen und die Zeilen darunter einrücken).
5. Nach **Absenden** fährt die Turtle das ganze Programm von vorne – die Fahrt wird am Beamer animiert.
6. Wer tippen soll, wird angezeigt (Reihenfolge nach Kartenzahl, nur zur Info).

## Regeln im Detail

- Ein Feld ist 50 groß → `forward(50)` = ein Feld. Start links unten, Blick nach oben, Ziel rechts oben.
- Fährt die Turtle gegen eine Wand, bleibt sie dort stehen (💥). Der Zug zählt trotzdem.
- Fehlerhafter Code (Tippfehler, Einrückungsfehler, unbekannte Befehle, Endlosschleife) wird **nicht** angenommen – das Team bleibt dran und kann ausbessern.
- Teams im Ziel bekommen einen Platz und werden danach übersprungen.
- Befehle: `forward/fd`, `back/bk`, `left/lt`, `right/rt`, `repeat n:`, `for i in range(n):`, `while`, `if`, Variablen. `makeTurtle()`, `from gturtle import *`, `penUp()` usw. werden ignoriert.

## Lehrer-Steuerung

- **Zug überspringen** – wenn ein Team zu lange braucht.
- **Neues Labyrinth** – Größe und „Extra-Durchgänge“ (mehr = mehrere Wege, leichter) einstellbar.
- **Code als Lehrer speichern** – Code eines Teams direkt korrigieren (ohne Ein-Zeilen-Regel).
- Spieler entfernen, alles zurücksetzen.

Einstellungen (Port, Feldgröße, Grenzen) stehen oben in `server.py`.
