"""Paikallinen palvelin: JSON-rajapinta pelimoottorille ja selainkäyttöliittymän tiedostot.

Palvelin kuuntelee vain tätä konetta. Pelit ovat muistissa ja katoavat, kun se suljetaan.
"""

import json
import re
import secrets
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from .ai import LEVELS, best_move, take_turn
from .game import Game, IllegalMove, Placement, Player
from .lexicon import Lexicon
from .tiles import LAYOUT, MIN_BAG_FOR_EXCHANGE, POINTS

STATIC = Path(__file__).parent / "static"
FILES = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/app.js": ("app.js", "text/javascript; charset=utf-8"),
    "/style.css": ("style.css", "text/css; charset=utf-8"),
}
MAX_GAMES = 50
MAX_BODY = 20_000


class App:
    def __init__(self, lexicon):
        self.lexicon = lexicon
        self.games = {}
        self.lock = threading.Lock()

    def create(self, data):
        players = []
        for entry in data["players"]:
            name = str(entry["name"]).strip()[:20]
            level = entry.get("level")
            if not name:
                raise IllegalMove("Anna jokaiselle pelaajalle nimi.")
            if level is not None and level not in LEVELS:
                raise ValueError("Tuntematon taso")
            players.append(Player(name, level))
        if all(player.is_ai for player in players):
            raise IllegalMove("Mukana pitää olla ainakin yksi ihmispelaaja.")
        game = Game(players, self.lexicon, challenge_mode=bool(data.get("challenge")))
        while len(self.games) >= MAX_GAMES:
            del self.games[next(iter(self.games))]
        game_id = secrets.token_hex(8)
        self.games[game_id] = game
        return {"id": game_id, **view(game)}

    def act(self, game, action, data):
        if action == "ai":
            if not game.finished and game.current.is_ai:
                take_turn(game)
            return view(game)
        if action == "preview":
            return preview(game, parse_placements(data))
        if action != "challenge" and not game.finished and game.current.is_ai:
            raise IllegalMove("Nyt on tietokoneen vuoro.")
        if action == "best":
            if game.finished:
                raise IllegalMove("Peli on päättynyt.")
            move = best_move(game)
            return {"placements": [p._asdict() for p in move.placements] if move else []}
        if action == "play":
            mover = game.turn
            evaluation = game.play(parse_placements(data))
            # Tietokone tuntee sanalistan, joten se haastaa aina väärän sanan.
            ai = next((i for i, p in enumerate(game.players) if p.is_ai and i != mover), None)
            if game.challengeable and ai is not None and game.invalid_words(evaluation):
                game.challenge(ai)
        elif action == "exchange":
            game.exchange([str(tile) for tile in data["tiles"]])
        elif action == "pass":
            game.pass_turn()
        elif action == "challenge":
            game.challenge(challenger_for(game))
        else:
            raise KeyError(action)
        return view(game)


def parse_placements(data):
    return [
        Placement(int(p["row"]), int(p["col"]), str(p["letter"]), bool(p.get("blank")))
        for p in data["placements"]
    ]


def challenger_for(game):
    """Vuorossa oleva ihminen, tai pelin päätyttyä joku muu kuin siirron tekijä."""
    if not game.finished and not game.current.is_ai:
        return game.turn
    mover = next((h["player"] for h in reversed(game.history) if h["type"] == "play"), None)
    for index, player in enumerate(game.players):
        if not player.is_ai and index != mover:
            return index
    raise IllegalMove("Edellistä siirtoa ei voi haastaa.")


def preview(game, placements):
    try:
        evaluation = game.evaluate(placements)
    except IllegalMove as error:
        return {"ok": False, "message": str(error)}
    # Haastepelissä käyttöliittymä ei saa paljastaa, onko sana listalla.
    invalid = [] if game.challenge_mode else game.invalid_words(evaluation)
    return {
        "ok": not invalid,
        "score": evaluation.score,
        "words": evaluation.words,
        "message": "Ei sanalistalla: " + ", ".join(invalid) if invalid else "",
    }


def view(game):
    """Pelin tila selaimelle. Muiden pelaajien laattoja tai pussin sisältöä ei lähetetä."""
    humans = [i for i, player in enumerate(game.players) if not player.is_ai]
    if not game.current.is_ai:
        viewer = game.turn
    else:
        viewer = humans[0] if len(humans) == 1 else None
    return {
        "layout": LAYOUT,
        "points": POINTS,
        "board": [[[c.letter, c.blank] if c else None for c in row] for row in game.board],
        "players": [
            {
                "name": p.name, "level": p.level, "score": p.score, "tiles": len(p.rack),
                "rack": p.rack if game.finished else None,
            }
            for p in game.players
        ],
        "turn": game.turn,
        "viewer": viewer,
        "rack": game.players[viewer].rack if viewer is not None else [],
        "bag": len(game.bag),
        "canExchange": len(game.bag) >= MIN_BAG_FOR_EXCHANGE,
        "challengeMode": game.challenge_mode,
        "challengeable": game.challengeable,
        "finished": game.finished,
        "winners": game.winners,
        "history": game.history,
    }


def make_handler(app):
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            if not self._local():
                return
            if self.path in FILES:
                name, content_type = FILES[self.path]
                self._send(200, (STATIC / name).read_bytes(), content_type)
            elif match := re.fullmatch(r"/api/games/(\w+)", self.path):
                with app.lock:
                    game = app.games.get(match[1])
                    result = {"id": match[1], **view(game)} if game else None
                self._json(200 if result else 404, result or {"error": "Peliä ei löydy."})
            else:
                self._json(404, {"error": "Ei löydy."})

        def do_POST(self):
            if not self._local():
                return
            length = int(self.headers.get("Content-Length") or 0)
            # JSON-tyypin vaatiminen estää muita sivustoja lähettämästä lomakkeita tänne.
            if self.headers.get_content_type() != "application/json" or length > MAX_BODY:
                self.close_connection = True
                return self._json(400, {"error": "Virheellinen pyyntö."})
            try:
                data = json.loads(self.rfile.read(length) or b"{}")
                with app.lock:
                    if self.path == "/api/games":
                        return self._json(200, app.create(data))
                    match = re.fullmatch(r"/api/games/(\w+)/(\w+)", self.path)
                    game = app.games.get(match[1]) if match else None
                    if not game:
                        return self._json(404, {"error": "Peliä ei löydy."})
                    self._json(200, app.act(game, match[2], data))
            except IllegalMove as error:
                self._json(422, {"error": str(error)})
            except (KeyError, TypeError, ValueError, AttributeError):
                self._json(400, {"error": "Virheellinen pyyntö."})

        def _local(self):
            host = (self.headers.get("Host") or "").rsplit(":", 1)[0]
            if host in ("localhost", "127.0.0.1"):
                return True
            self._json(403, {"error": "Kielletty."})
            return False

        def _json(self, status, data):
            self._send(status, json.dumps(data, ensure_ascii=False).encode(), "application/json; charset=utf-8")

        def _send(self, status, body, content_type):
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass

    return Handler


def serve(port, open_browser=True):
    print("Ladataan sanalistaa...", flush=True)
    app = App(Lexicon.load())
    server = ThreadingHTTPServer(("127.0.0.1", port), make_handler(app))
    url = f"http://localhost:{port}"
    print(f"{len(app.lexicon)} sanaa. Peli on osoitteessa {url} (Ctrl+C lopettaa).", flush=True)
    if open_browser:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
