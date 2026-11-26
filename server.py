#!/usr/bin/env python3
"""
Turtle-Labyrinth - Klassenspiel für den Programmier-Einstieg (GTurtle-Stil).

Start:   python3 server.py        (nur Standardbibliothek, nichts installieren)
Beamer:  http://localhost:8000/beamer
Lehrer:  http://localhost:8000/admin    (nur am Lehrerrechner erreichbar)
Kinder:  http://<IP-des-Lehrerrechners>:8000   (wird beim Start angezeigt)
"""
import ast
import csv
import json
import math
import operator
import random
import re
import socket
import sys
import threading
import time
import uuid
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

# ----------------------------------------------------------------- Einstellungen
PORT = 8000
CELL = 50                      # Zellgröße: forward(50) = ein Feld
DEFAULT_COLS, DEFAULT_ROWS = 8, 6
DEFAULT_EXTRA = 4              # zusätzliche Durchgänge -> mehrere moegliche Wege
MAX_MOVES = 400                # max. Bewegungen/Drehungen pro Fahrt
MAX_STEPS = 20000              # max. ausgeführte Anweisungen (gegen Endlosschleifen)
TURN_SECONDS = 60               # Zeit pro Zug in Sekunden (0 = kein Zeitlimit), in /admin änderbar
COLORS = ["rot", "gelb", "gruen", "blau"]
TEAM_NAMES = {"rot": "Rot", "gelb": "Gelb", "gruen": "Grün", "blau": "Blau"}
LOCAL_IPS = ("127.0.0.1", "::1", "::ffff:127.0.0.1")   # Lehrerrechner: keine Geräte-Regel
STATIC = Path(__file__).parent / "static"
PLAYER_LOG = Path(__file__).parent / "spieler.csv"   # jede Anmeldung wird hier angehängt

lock = threading.Lock()


# ----------------------------------------------------------------- Labyrinth
def make_maze(cols, rows, extra):
    # v[r][c]: Wand links von Zelle (c,r), c = 0..cols
    # h[r][c]: Wand unter Zelle (c,r),   r = 0..rows   (r = 0 ist unten)
    v = [[True] * (cols + 1) for _ in range(rows)]
    h = [[True] * cols for _ in range(rows + 1)]
    seen = {(0, 0)}
    stack = [(0, 0)]
    while stack:
        c, r = stack[-1]
        nb = [(dc, dr) for dc, dr in ((1, 0), (-1, 0), (0, 1), (0, -1))
              if 0 <= c + dc < cols and 0 <= r + dr < rows and (c + dc, r + dr) not in seen]
        if not nb:
            stack.pop()
            continue
        dc, dr = random.choice(nb)
        if dc == 1:
            v[r][c + 1] = False
        elif dc == -1:
            v[r][c] = False
        elif dr == 1:
            h[r + 1][c] = False
        else:
            h[r][c] = False
        seen.add((c + dc, r + dr))
        stack.append((c + dc, r + dr))
    inner = [("v", r, c) for r in range(rows) for c in range(1, cols) if v[r][c]]
    inner += [("h", r, c) for r in range(1, rows) for c in range(cols) if h[r][c]]
    random.shuffle(inner)
    for kind, r, c in inner[:extra]:
        if kind == "v":
            v[r][c] = False
        else:
            h[r][c] = False
    walls = []
    for r in range(rows):
        for c in range(cols + 1):
            if v[r][c]:
                walls.append([c * CELL, r * CELL, c * CELL, (r + 1) * CELL])
    for r in range(rows + 1):
        for c in range(cols):
            if h[r][c]:
                walls.append([c * CELL, r * CELL, (c + 1) * CELL, r * CELL])
    gx, gy = (cols - 1) * CELL, (rows - 1) * CELL
    return {"cols": cols, "rows": rows, "cell": CELL, "walls": walls,
            "goal": [gx, gy, gx + CELL, gy + CELL], "start": [CELL / 2, CELL / 2]}


def seg_hit(px, py, qx, qy, ax, ay, bx, by):
    """Parameter t in [0,1], an dem die Strecke p->q die Wand a-b trifft, sonst None."""
    rx, ry = qx - px, qy - py
    sx, sy = bx - ax, by - ay
    den = rx * sy - ry * sx
    if abs(den) < 1e-12:
        return None
    wx, wy = ax - px, ay - py
    t = (wx * sy - wy * sx) / den
    u = (wx * ry - wy * rx) / den
    if 0 <= t <= 1 and -1e-9 <= u <= 1 + 1e-9:
        return t
    return None


# ----------------------------------------------------------------- Turtle + Interpreter
class RunError(Exception):
    def __init__(self, msg, node=None):
        super().__init__(msg)
        self.line = getattr(node, "lineno", None)


class Finished(Exception):
    pass


class Turtle:
    def __init__(self, maze):
        self.maze = maze
        self.x, self.y = maze["start"]
        self.h = 0.0                     # 0 = nach oben, wie in GTurtle
        self.path = [[self.x, self.y, 0.0]]
        self.moves = 0
        self.crashed = False
        self.won = False

    def _rec(self):
        self.path.append([round(self.x, 2), round(self.y, 2), round(self.h, 2)])

    def _count(self):
        self.moves += 1
        if self.moves > MAX_MOVES:
            raise RunError(f"Mehr als {MAX_MOVES} Bewegungen - das ist zu viel")

    def turn(self, a):
        self._count()
        self.h += a
        self._rec()

    def move(self, d):
        self._count()
        length = abs(d)
        if length < 1e-9:
            return
        rad = math.radians(self.h)
        px, py = self.x, self.y
        qx, qy = px + d * math.sin(rad), py + d * math.cos(rad)
        tmin = None
        for w in self.maze["walls"]:
            t = seg_hit(px, py, qx, qy, *w)
            if t is not None and (tmin is None or t < tmin):
                tmin = t
        tend = 1.0 if tmin is None else max(0.0, tmin - 3.0 / length)
        ex, ey = px + (qx - px) * tend, py + (qy - py) * tend
        g = self.maze["goal"]
        n = min(4000, int(length * tend / 2) + 1)
        for i in range(n + 1):
            x = px + (ex - px) * i / n
            y = py + (ey - py) * i / n
            if g[0] <= x <= g[2] and g[1] <= y <= g[3]:
                self.x, self.y = x, y
                self._rec()
                self.won = True
                raise Finished()
        self.x, self.y = ex, ey
        self._rec()
        if tmin is not None:
            self.crashed = True
            raise Finished()


BINOPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
          ast.Div: operator.truediv, ast.FloorDiv: operator.floordiv, ast.Mod: operator.mod,
          ast.Pow: operator.pow}
CMPOPS = {ast.Eq: operator.eq, ast.NotEq: operator.ne, ast.Lt: operator.lt,
          ast.LtE: operator.le, ast.Gt: operator.gt, ast.GtE: operator.ge}
HELPERS = {"abs": abs, "int": int, "round": round, "min": min, "max": max}
IGNORED = {"makeTurtle", "penUp", "penDown", "pu", "pd", "hideTurtle", "showTurtle", "ht", "st",
           "setPenColor", "setPenWidth", "setColor", "speed", "delay", "print", "clean"}


def is_num(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool)


class Interp:
    def __init__(self, turtle):
        self.t = turtle
        self.env = {}
        self.steps = 0
        self.cur_line = None

    def tick(self, node):
        self.steps += 1
        if self.steps > MAX_STEPS:
            raise RunError("Das Programm läuft zu lange (Endlosschleife?)", node)

    def block(self, body):
        for s in body:
            self.stmt(s)

    def stmt(self, s):
        self.tick(s)
        self.cur_line = s.lineno
        if isinstance(s, ast.Expr):
            if isinstance(s.value, ast.Call):
                self.call(s.value)
                return
            raise RunError("Diese Zeile macht nichts", s)
        if isinstance(s, (ast.Import, ast.ImportFrom, ast.Pass)):
            return
        if isinstance(s, ast.Assign):
            if len(s.targets) != 1 or not isinstance(s.targets[0], ast.Name):
                raise RunError("So eine Zuweisung kennt das Spiel nicht", s)
            self.env[s.targets[0].id] = self.eval(s.value)
            return
        if isinstance(s, ast.AugAssign):
            if not isinstance(s.target, ast.Name) or s.target.id not in self.env:
                raise RunError("Variable ist noch unbekannt", s)
            op = BINOPS.get(type(s.op))
            if not op:
                raise RunError("Diesen Rechenoperator kennt das Spiel nicht", s)
            self.env[s.target.id] = self.arith(op, self.env[s.target.id], self.eval(s.value), s)
            return
        if isinstance(s, ast.For):
            it = s.iter
            if not (isinstance(s.target, ast.Name) and isinstance(it, ast.Call)
                    and isinstance(it.func, ast.Name) and it.func.id == "range"):
                raise RunError("Schleifen bitte mit repeat oder for i in range(...)", s)
            args = [self.eval(a) for a in it.args]
            if not args or len(args) > 3 or not all(is_num(a) and float(a).is_integer() for a in args):
                raise RunError("repeat / range braucht eine ganze Zahl", s)
            for i in range(*[int(a) for a in args]):
                self.tick(s)
                self.env[s.target.id] = i
                self.block(s.body)
            return
        if isinstance(s, ast.While):
            while self.eval(s.test):
                self.tick(s)
                self.block(s.body)
            return
        if isinstance(s, ast.If):
            self.block(s.body if self.eval(s.test) else s.orelse)
            return
        raise RunError("Das kennt das Spiel nicht", s)

    def arith(self, op, a, b, node):
        if not (is_num(a) and is_num(b)):
            raise RunError("Rechnen geht nur mit Zahlen", node)
        if op is operator.pow and abs(b) > 10:
            raise RunError("Zu große Hochzahl", node)
        try:
            return op(a, b)
        except ZeroDivisionError:
            raise RunError("Division durch 0", node)

    def call(self, c):
        if not isinstance(c.func, ast.Name):
            raise RunError("Diesen Befehl kenne ich nicht", c)
        name = c.func.id
        if c.keywords:
            raise RunError(f"{name}: bitte nur eine Zahl in die Klammer", c)
        if name in IGNORED:
            return None
        args = [self.eval(a) for a in c.args]
        t = self.t
        cmds = {"forward": t.move, "fd": t.move,
                "back": lambda d: t.move(-d), "bk": lambda d: t.move(-d), "backward": lambda d: t.move(-d),
                "left": lambda a: t.turn(-a), "lt": lambda a: t.turn(-a),
                "right": t.turn, "rt": t.turn}
        if name in cmds:
            if len(args) != 1 or not is_num(args[0]):
                raise RunError(f"{name} braucht genau eine Zahl, z.B. {name}(50)", c)
            self.cur_line = c.lineno
            cmds[name](float(args[0]))
            return None
        if name in HELPERS:
            try:
                return HELPERS[name](*args)
            except Exception:
                raise RunError(f"{name}(...) passt so nicht", c)
        if name == "repeat":
            raise RunError("repeat schreibt man so:  repeat 4:", c)
        raise RunError(f"Unbekannter Befehl: {name}", c)

    def eval(self, e):
        if isinstance(e, ast.Constant):
            if is_num(e.value) or isinstance(e.value, bool):
                return e.value
            raise RunError("Hier wird eine Zahl erwartet", e)
        if isinstance(e, ast.Name):
            if e.id in self.env:
                return self.env[e.id]
            raise RunError(f"'{e.id}' ist unbekannt", e)
        if isinstance(e, ast.BinOp):
            op = BINOPS.get(type(e.op))
            if not op:
                raise RunError("Diesen Rechenoperator kennt das Spiel nicht", e)
            return self.arith(op, self.eval(e.left), self.eval(e.right), e)
        if isinstance(e, ast.UnaryOp):
            v = self.eval(e.operand)
            if isinstance(e.op, ast.USub):
                return -v
            if isinstance(e.op, ast.UAdd):
                return v
            if isinstance(e.op, ast.Not):
                return not v
        if isinstance(e, ast.Compare):
            left = self.eval(e.left)
            for op, right in zip(e.ops, e.comparators):
                r = self.eval(right)
                f = CMPOPS.get(type(op))
                if not f or not f(left, r):
                    return False
                left = r
            return True
        if isinstance(e, ast.BoolOp):
            vals = (self.eval(x) for x in e.values)
            return all(vals) if isinstance(e.op, ast.And) else any(vals)
        if isinstance(e, ast.Call):
            return self.call(e)
        raise RunError("Diesen Ausdruck kennt das Spiel nicht", e)


REPEAT_RE = re.compile(r"^(\s*)repeat\b\s*(.*?)\s*:\s*(#.*)?$")


def syntax_msg(e):
    m = (e.msg or "").lower()
    if "expected an indented block" in m:
        return "Nach einer Zeile mit ':' muss die nächste Zeile eingerückt sein"
    if "unexpected indent" in m:
        return "Unerwartete Einrückung"
    if "unindent" in m:
        return "Die Einrückung passt zu keiner Zeile darüber"
    if "expected ':'" in m:
        return "Da fehlt ein Doppelpunkt ':'"
    if "never closed" in m or "unexpected eof" in m or "unmatched" in m:
        return "Da stimmt etwas mit den Klammern nicht"
    return "Schreibfehler (Syntaxfehler) - Schreibweise prüfen"


TURTLE_CMDS = {"forward", "fd", "back", "bk", "backward", "left", "lt", "right", "rt"}
STMTS = (ast.Expr, ast.Import, ast.ImportFrom, ast.Pass, ast.Assign, ast.AugAssign,
         ast.For, ast.While, ast.If)


def static_check(tree):
    """Prüft auch Zeilen, die (z.B. wegen eines Wand-Crashs) gar nicht ausgeführt werden."""
    lines_used = set()
    for n in ast.walk(tree):                    # nur ein Befehl pro Zeile (kein ; und kein "repeat 4: fd(50)")
        if isinstance(n, ast.stmt):
            if n.lineno in lines_used:
                return "Nur ein Befehl pro Zeile (kein ; und nichts hinter dem ':')", n.lineno
            lines_used.add(n.lineno)
    known = set()
    for n in ast.walk(tree):
        if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store):
            known.add(n.id)
    for n in ast.walk(tree):
        line = getattr(n, "lineno", None)
        if isinstance(n, ast.stmt) and not isinstance(n, STMTS):
            return "Das kennt das Spiel nicht", line
        if isinstance(n, ast.Call):
            if not isinstance(n.func, ast.Name):
                return "Diesen Befehl kenne ich nicht", line
            name = n.func.id
            if name == "repeat":
                return "repeat schreibt man so:  repeat 4:", line
            if name not in TURTLE_CMDS and name not in HELPERS and name not in IGNORED and name != "range":
                return f"Unbekannter Befehl: {name}", line
            if name in TURTLE_CMDS and len(n.args) != 1:
                return f"{name} braucht genau eine Zahl, z.B. {name}(50)", line
        if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load) and n.id not in known \
                and n.id not in TURTLE_CMDS and n.id not in HELPERS and n.id not in IGNORED \
                and n.id not in ("range", "True", "False"):
            return f"'{n.id}' ist unbekannt", line
    return None


def run_program(code, maze):
    lines = []
    for i, line in enumerate(code.split("\n")):
        m = REPEAT_RE.match(line)
        if m:
            if not m.group(2):
                return {"ok": False, "error": "repeat braucht eine Anzahl, z.B.  repeat 4:", "line": i + 1}
            line = f"{m.group(1)}for _wh in range({m.group(2)}):"
        elif re.match(r"^\s*repeat\b[^:#]*:\s*[^\s#]", line):
            return {"ok": False, "error": "Nur ein Befehl pro Zeile (kein ; und nichts hinter dem ':')",
                    "line": i + 1}
        lines.append(line)
    try:
        tree = ast.parse("\n".join(lines))
    except SyntaxError as e:
        return {"ok": False, "error": syntax_msg(e), "line": e.lineno}
    problem = static_check(tree)
    if problem:
        return {"ok": False, "error": problem[0], "line": problem[1]}
    t = Turtle(maze)
    it = Interp(t)
    try:
        it.block(tree.body)
    except Finished:
        pass
    except RunError as e:
        return {"ok": False, "error": str(e), "line": e.line or it.cur_line}
    except RecursionError:
        return {"ok": False, "error": "Das Programm ist zu verschachtelt", "line": None}
    except Exception as e:  # Sicherheitsnetz
        return {"ok": False, "error": f"Fehler: {e}", "line": it.cur_line}
    return {"ok": True, "path": t.path, "crashed": t.crashed, "won": t.won,
            "stop_line": it.cur_line if (t.crashed or t.won) else None}


# ----------------------------------------------------------------- Regel: genau eine neue Zeile
def sig(code):
    """Code ohne Einrückung, Leerzeichen und Kommentare - nur das zählt als Veränderung."""
    out = []
    for l in code.split("\n"):
        l = re.sub(r"\s+", "", l.split("#", 1)[0])
        if l:
            out.append(l)
    return out


def check_one_line(old, new):
    """Erlaubt: genau eine Zeile neu ODER genau eine Zeile geändert. Einrückung zählt nicht."""
    a, b = sig(old), sig(new)
    if len(b) < len(a):
        return "Ihr habt Zeilen gelöscht - das ist nicht erlaubt"
    if len(b) > len(a) + 1:
        return f"Nur EINE neue Zeile ist erlaubt (ihr habt {len(b) - len(a)})"
    if len(b) == len(a) + 1:                     # eine Zeile eingefügt?
        for i in range(len(b)):
            if b[:i] + b[i + 1:] == a:
                return None
        return "Neue Zeile UND geänderte Zeile geht nicht - nur eines von beiden"
    changed = sum(x != y for x, y in zip(a, b))  # gleich viele Zeilen: eine geändert?
    if changed == 0:
        return "Ihr müsst eine Zeile hinzufügen oder eine Zeile ändern (Kommentare zählen nicht)"
    if changed > 1:
        return f"Nur EINE Zeile darf geändert werden (ihr habt {changed} geändert)"
    return None


def normalize(code):
    lines = [l.replace("\t", "    ").rstrip() for l in code.replace("\r", "").split("\n")]
    while lines and not lines[-1]:
        lines.pop()
    return "\n".join(lines)


# ----------------------------------------------------------------- Spielzustand
def new_team():
    return {"code": "", "version": 0, "path": None, "crashed": False, "won": False,
            "turns": 0, "stop_line": None}


S = {"phase": "lobby", "maze": make_maze(DEFAULT_COLS, DEFAULT_ROWS, DEFAULT_EXTRA),
     "players": {}, "teams": {c: new_team() for c in COLORS}, "order": [], "turn_idx": 0,
     "run_id": 0, "last_run": None, "winners": [], "join_url": "",
     "turn_seconds": TURN_SECONDS, "turn_started": 0.0, "timeout": None, "timeout_id": 0,
     "requests": {}}   # Anmeldungen während des Spiels, die der Lehrer freigeben muss


def members(color):
    ps = [p for p in S["players"].values() if p["color"] == color]
    return sorted(ps, key=lambda p: (p["number"], p["name"].lower()))


def next_typer(color):
    ms = members(color)
    return ms[S["teams"][color]["turns"] % len(ms)]["name"] if ms else None


def current_team():
    if S["phase"] != "playing" or not S["order"]:
        return None
    return S["order"][S["turn_idx"] % len(S["order"])]


def anim_seconds(path):
    """So lange zeigt der Beamer die Fahrt (gleiche Formel wie in beamer.html)."""
    total = 0.0
    for a, b in zip(path, path[1:]):
        total += math.hypot(b[0] - a[0], b[1] - a[1]) / 160 + abs(b[2] - a[2]) / 540
    return min(total, 10.0)


def advance_turn(delay=0.0):
    """Nächstes Team ist dran. delay: Sekunden, bevor dessen Zeit zu laufen beginnt."""
    S["turn_started"] = time.time() + delay
    order = S["order"]
    for _ in range(len(order)):
        S["turn_idx"] = (S["turn_idx"] + 1) % len(order)
        c = order[S["turn_idx"]]
        if not S["teams"][c]["won"] and members(c):
            return
    S["phase"] = "finished"


def check_timeout():
    if S["phase"] != "playing" or S["turn_seconds"] <= 0:
        return
    if time.time() > S["turn_started"] + S["turn_seconds"]:
        cur = current_team()
        if cur:
            S["teams"][cur]["turns"] += 1      # beim nächsten Mal tippt jemand anderer
            S["timeout_id"] += 1
            S["timeout"] = {"team": cur, "id": S["timeout_id"]}
            advance_turn()


def timeout_loop():
    while True:
        time.sleep(0.5)
        with lock:
            check_timeout()


def time_left():
    if S["phase"] != "playing" or S["turn_seconds"] <= 0:
        return None
    left = S["turn_started"] + S["turn_seconds"] - time.time()
    return max(0, min(S["turn_seconds"], math.ceil(left)))


def reset_teams():
    for r in S["requests"].values():          # offene Anfragen verfallen (vor dem Start ist Anmelden frei)
        if r["status"] == "pending":
            r["status"] = "expired"
    S["teams"] = {c: new_team() for c in COLORS}
    S["order"], S["turn_idx"], S["winners"], S["last_run"] = [], 0, [], None
    S["run_id"] += 1


def request_warnings(r):
    w = []
    old = S["players"].get(r["pid"])
    if old:
        w.append(f"ist schon angemeldet als {old['name']} (Team {TEAM_NAMES[old['color']]})")
    for k in same_device(r["ip"], r["pid"]):
        p = S["players"][k]
        w.append(f"dasselbe Gerät wie {p['name']} (Team {TEAM_NAMES[p['color']]})")
    return w


def public_state(pid, admin, rid=""):
    me = S["players"].get(pid)
    teams = {}
    start = S["maze"]["start"]
    for c in COLORS:
        t = S["teams"][c]
        d = {"members": [{"name": p["name"], "number": p["number"]} for p in members(c)],
             "next_typer": next_typer(c), "lines": len(sig(t["code"])),
             "path": t["path"] or [[start[0], start[1], 0]], "crashed": t["crashed"], "won": t["won"],
             "place": S["winners"].index(c) + 1 if c in S["winners"] else None, "turns": t["turns"]}
        if admin or (me and me["color"] == c):
            d["code"], d["version"], d["stop_line"] = t["code"], t["version"], t["stop_line"]
        teams[c] = d
    cur = current_team()
    out = {"phase": S["phase"], "join_url": S["join_url"], "maze": S["maze"], "teams": teams,
           "current": cur, "typer": next_typer(cur) if cur else None, "order": S["order"],
           "winners": S["winners"], "run_id": S["run_id"], "last_run": S["last_run"], "admin": admin,
           "me": dict(me, pid=pid) if me else None,
           "turn_seconds": S["turn_seconds"], "time_left": time_left(), "timeout": S["timeout"]}
    req = S["requests"].get(rid)
    if req:
        out["request"] = {"status": req["status"], "pid": req["pid"] if req["status"] == "approved" else None}
    if admin:
        out["players"] = [dict(p, pid=k) for k, p in S["players"].items()]
        out["requests"] = [dict(name=r["name"], color=r["color"], number=r["number"], ip=r["ip"], rid=k,
                                warnings=request_warnings(r))
                           for k, r in S["requests"].items() if r["status"] == "pending"]
    return out


# ----------------------------------------------------------------- Aktionen
def log_player(name, color, number, ip):
    """Hängt eine Zeile an spieler.csv an (Semikolon + BOM, damit Excel Umlaute richtig zeigt)."""
    try:
        new = not PLAYER_LOG.exists()
        with open(PLAYER_LOG, "a", newline="", encoding="utf-8-sig" if new else "utf-8") as f:
            w = csv.writer(f, delimiter=";")
            if new:
                w.writerow(["Zeitpunkt", "Name", "Farbe", "Zahl", "IP-Adresse"])
            w.writerow([datetime.now().strftime("%Y-%m-%d %H:%M:%S"), name, color, number, ip])
    except OSError as e:
        print("Konnte spieler.csv nicht schreiben:", e)


def same_device(ip, exclude_pid=None):
    """Andere Spieler, die vom selben Gerät (IP) angemeldet sind. Lehrerrechner zählt nie."""
    if not ip or ip in LOCAL_IPS:
        return []
    return [k for k, p in S["players"].items() if p.get("ip") == ip and k != exclude_pid]


def add_player(pid, name, color, number, ip):
    for k in same_device(ip, pid):            # alte Anmeldung vom selben Gerät wird ersetzt
        S["players"].pop(k, None)
    S["players"][pid] = {"name": name, "color": color, "number": number, "ip": ip}
    if S["phase"] == "playing" and color not in S["order"]:
        cur = current_team()       # Nachzügler mit neuer Farbe: in Farbreihenfolge einreihen
        S["order"] = [c for c in COLORS if c in S["order"] or c == color]
        S["turn_idx"] = S["order"].index(cur) if cur in S["order"] else 0


def do_join(body, ip=""):
    name = str(body.get("name", "")).strip()[:20]
    color = body.get("color")
    try:
        number = int(body.get("number"))
    except (TypeError, ValueError):
        return {"ok": False, "error": "Bitte die Zahl deiner Karte wählen"}
    if not name:
        return {"ok": False, "error": "Bitte gib deinen Namen ein"}
    if color not in COLORS:
        return {"ok": False, "error": "Bitte die Farbe deiner Karte wählen"}
    log_player(name, color, number, ip)
    pid = body.get("pid") if body.get("pid") in S["players"] else None

    if S["phase"] != "playing":               # vor dem Start: frei anmelden und korrigieren
        pid = pid or uuid.uuid4().hex
        add_player(pid, name, color, number, ip)
        return {"ok": True, "pid": pid}

    if pid:                                   # nichts geändert -> einfach weiter
        p = S["players"][pid]
        if (p["name"], p["color"], p["number"]) == (name, color, number):
            return {"ok": True, "pid": pid}
    # Spiel läuft: Lehrer muss freigeben. Ältere offene Anfrage desselben Geräts/Spielers ersetzen.
    for r in S["requests"].values():
        if r["status"] == "pending" and ((pid and r["pid"] == pid) or
                                         (ip not in LOCAL_IPS and r["ip"] == ip)):
            r["status"] = "replaced"
    rid = uuid.uuid4().hex
    S["requests"][rid] = {"name": name, "color": color, "number": number, "ip": ip, "pid": pid,
                          "status": "pending"}
    return {"ok": False, "pending": True, "rid": rid,
            "error": "Das Spiel läuft schon - warte, bis dich der Lehrer freigibt …"}


def do_submit(body):
    me = S["players"].get(body.get("pid"))
    if not me:
        return {"ok": False, "error": "Du bist nicht (mehr) angemeldet"}
    if S["phase"] != "playing":
        return {"ok": False, "error": "Das Spiel läuft gerade nicht"}
    color = me["color"]
    if current_team() != color:
        return {"ok": False, "error": "Ihr seid gerade nicht dran"}
    team = S["teams"][color]
    if body.get("version") != team["version"]:
        return {"ok": False, "error": "Euer Code wurde inzwischen geändert - bitte neu laden"}
    code = normalize(str(body.get("code", "")))
    problem = check_one_line(team["code"], code)
    if problem:
        return {"ok": False, "error": problem}
    res = run_program(code, S["maze"])
    if not res["ok"]:
        return {"ok": False, "error": res["error"], "line": res["line"]}
    team.update(code=code, path=res["path"], crashed=res["crashed"], won=res["won"],
                stop_line=res["stop_line"])
    team["version"] += 1
    team["turns"] += 1
    S["run_id"] += 1
    S["last_run"] = {"team": color, "run_id": S["run_id"], "crashed": res["crashed"], "won": res["won"]}
    if res["won"] and color not in S["winners"]:
        S["winners"].append(color)
    advance_turn(anim_seconds(res["path"]))   # Zeit läuft erst nach der Animation am Beamer
    if res["won"]:
        msg = "Ziel erreicht!"
    elif res["crashed"]:
        msg = "Abgeschickt - eure Turtle ist gegen eine Wand gefahren."
    else:
        msg = "Abgeschickt - schaut auf den Beamer!"
    return {"ok": True, "msg": msg}


def do_admin(action, body):
    if action == "start":
        reset_teams()
        S["order"] = [c for c in COLORS if members(c)]
        if not S["order"]:
            return {"ok": False, "error": "Noch niemand angemeldet"}
        S["phase"] = "playing"
        S["turn_started"] = time.time()
    elif action == "skip":
        cur = current_team()
        if cur:
            S["teams"][cur]["turns"] += 1
            advance_turn()
    elif action == "settimer":
        try:
            S["turn_seconds"] = max(0, min(600, int(body.get("seconds", TURN_SECONDS))))
        except (TypeError, ValueError):
            return {"ok": False, "error": "Ungültige Sekundenzahl"}
        S["turn_started"] = time.time()          # laufender Zug beginnt neu
    elif action == "stop":
        S["phase"] = "finished"
    elif action == "lobby":
        reset_teams()
        S["phase"] = "lobby"
    elif action == "newmaze":
        try:
            cols = max(3, min(20, int(body.get("cols", DEFAULT_COLS))))
            rows = max(3, min(14, int(body.get("rows", DEFAULT_ROWS))))
            extra = max(0, min(200, int(body.get("extra", DEFAULT_EXTRA))))
        except (TypeError, ValueError):
            return {"ok": False, "error": "Ungültige Zahlen"}
        S["maze"] = make_maze(cols, rows, extra)
        reset_teams()
        S["phase"] = "lobby"
    elif action in ("approve", "reject"):
        r = S["requests"].get(body.get("rid"))
        if not r or r["status"] != "pending":
            return {"ok": False, "error": "Diese Anmeldung ist nicht mehr offen"}
        if action == "reject":
            r["status"] = "rejected"
        else:
            pid = r["pid"] if r["pid"] in S["players"] else uuid.uuid4().hex
            add_player(pid, r["name"], r["color"], r["number"], r["ip"])
            r["status"], r["pid"] = "approved", pid
    elif action == "kick":
        S["players"].pop(body.get("pid"), None)
    elif action == "kickall":
        S["players"].clear()
        reset_teams()
        S["phase"] = "lobby"
    elif action == "setcode":
        color = body.get("color")
        if color not in COLORS:
            return {"ok": False, "error": "Unbekanntes Team"}
        code = normalize(str(body.get("code", "")))
        res = run_program(code, S["maze"]) if code else {"ok": True, "path": None, "crashed": False,
                                                          "won": False, "stop_line": None}
        if not res["ok"]:
            return {"ok": False, "error": f"Zeile {res['line']}: {res['error']}"}
        t = S["teams"][color]
        t.update(code=code, path=res["path"], crashed=res["crashed"], won=res["won"],
                 stop_line=res["stop_line"])
        t["version"] += 1
        if res["won"] and color not in S["winners"]:
            S["winners"].append(color)
        S["run_id"] += 1
        S["last_run"] = {"team": color, "run_id": S["run_id"], "crashed": res["crashed"], "won": res["won"]}
    else:
        return {"ok": False, "error": "Unbekannte Aktion"}
    return {"ok": True}


# ----------------------------------------------------------------- HTTP
PAGES = {"/": "index.html", "/beamer": "beamer.html", "/admin": "admin.html"}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def is_admin(self):
        return self.client_address[0] in LOCAL_IPS

    def send(self, status, data, ctype="application/json; charset=utf-8"):
        if not isinstance(data, bytes):
            data = json.dumps(data).encode()
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        u = urlparse(self.path)
        if u.path == "/api/state":
            q = parse_qs(u.query)
            with lock:
                return self.send(200, public_state(q.get("pid", [""])[0], self.is_admin(),
                                                   q.get("rid", [""])[0]))
        if u.path in PAGES:
            if u.path == "/admin" and not self.is_admin():
                return self.send(403, b"Nur am Lehrerrechner", "text/plain; charset=utf-8")
            return self.send(200, (STATIC / PAGES[u.path]).read_bytes(), "text/html; charset=utf-8")
        self.send(404, b"Nicht gefunden", "text/plain; charset=utf-8")

    def do_POST(self):
        u = urlparse(self.path)
        try:
            n = int(self.headers.get("Content-Length", 0))
            body = json.loads(self.rfile.read(n) or b"{}") if n < 200_000 else {}
        except (ValueError, json.JSONDecodeError):
            body = {}
        with lock:
            if u.path == "/api/join":
                return self.send(200, do_join(body, self.client_address[0]))
            if u.path == "/api/submit":
                return self.send(200, do_submit(body))
            if u.path.startswith("/api/admin/"):
                if not self.is_admin():
                    return self.send(403, {"ok": False, "error": "Nur am Lehrerrechner"})
                return self.send(200, do_admin(u.path.rsplit("/", 1)[1], body))
        self.send(404, {"ok": False, "error": "Nicht gefunden"})


def local_ip():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1))
        return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        s.close()


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else PORT
    S["join_url"] = f"http://{local_ip()}:{port}"
    print("Turtle-Labyrinth läuft!")
    print(f"  Kinder:  {S['join_url']}")
    print(f"  Beamer:  http://localhost:{port}/beamer")
    print(f"  Lehrer:  http://localhost:{port}/admin")
    print("Beenden mit Strg+C")
    threading.Thread(target=timeout_loop, daemon=True).start()
    try:
        ThreadingHTTPServer(("", port), Handler).serve_forever()
    except KeyboardInterrupt:
        pass
