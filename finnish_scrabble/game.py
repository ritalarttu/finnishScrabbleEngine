"""Scrabblen säännöt: vuorot, siirtojen tarkistus, pisteet ja pelin päättyminen."""

import copy
import random
from collections import Counter
from dataclasses import dataclass, field
from typing import NamedTuple

from .tiles import (
    ALPHABET, BINGO_BONUS, BLANK, CENTER, MIN_BAG_FOR_EXCHANGE, POINTS, RACK_SIZE, SIZE,
    full_bag, letter_multiplier, word_multiplier,
)


class IllegalMove(Exception):
    """Sääntöjen vastainen siirto. Viesti on tarkoitettu pelaajalle."""


class Placement(NamedTuple):
    row: int
    col: int
    letter: str
    blank: bool = False

    @property
    def tile(self):
        return BLANK if self.blank else self.letter


class Cell(NamedTuple):
    letter: str
    blank: bool = False

    @property
    def points(self):
        return 0 if self.blank else POINTS.get(self.letter, 0)


class Evaluation(NamedTuple):
    words: list  # [(sana, pisteet)], pääsana ensin
    score: int
    bingo: bool


@dataclass
class Player:
    name: str
    level: str | None = None  # None = ihminen, muuten tekoälyn taso
    rack: list = field(default_factory=list)
    score: int = 0

    @property
    def is_ai(self):
        return self.level is not None


class Game:
    """Yksi peli 2-4 pelaajalle.

    challenge_mode=False: sanalistalta puuttuva sana hylätään ennen siirtoa.
    challenge_mode=True: sanat tarkistetaan vain, kun joku haastaa edellisen siirron.
    """

    def __init__(self, players, lexicon, challenge_mode=False, rng=None):
        if not 2 <= len(players) <= 4:
            raise ValueError("Pelaajia pitää olla 2–4.")
        self.players = players
        self.lexicon = lexicon
        self.challenge_mode = challenge_mode
        self.rng = rng or random.Random()
        self.board = [[None] * SIZE for _ in range(SIZE)]
        self.bag = full_bag()
        self.consecutive_passes = 0
        self.finished = False
        self.winners = []
        self.history = []
        self._undo = None  # tila ennen viimeisintä, vielä haastettavissa olevaa siirtoa

        self.turn, draws = self._draw_for_start()
        self.history.append({"type": "start", "player": self.turn, "draws": draws})
        self.rng.shuffle(self.bag)
        for player in players:
            self._refill(player)

    # --- kyselyt ---

    @property
    def current(self):
        return self.players[self.turn]

    @property
    def is_empty(self):
        return self.board[CENTER[0]][CENTER[1]] is None

    @property
    def challengeable(self):
        return self._undo is not None

    def evaluate(self, placements):
        """Tarkistaa laattojen sijoittelun ja laskee pisteet. Ei tarkista sanoja."""
        if not placements:
            raise IllegalMove("Aseta laudalle vähintään yksi laatta.")
        new = {}
        for p in placements:
            if not (0 <= p.row < SIZE and 0 <= p.col < SIZE):
                raise IllegalMove("Laatta on laudan ulkopuolella.")
            if len(p.letter) != 1 or p.letter not in ALPHABET:
                raise IllegalMove("Tyhjälle laatalle pitää valita kirjain.")
            if self.board[p.row][p.col] or (p.row, p.col) in new:
                raise IllegalMove("Ruutu on jo varattu.")
            new[p.row, p.col] = Cell(p.letter, p.blank)

        rows = {row for row, _ in new}
        cols = {col for _, col in new}
        if len(rows) > 1 and len(cols) > 1:
            raise IllegalMove("Laattojen pitää olla samalla rivillä tai sarakkeella.")

        def cell(row, col):
            if 0 <= row < SIZE and 0 <= col < SIZE:
                return new.get((row, col)) or self.board[row][col]
            return None

        down = len(rows) > 1
        for row in range(min(rows), max(rows) + 1):
            for col in range(min(cols), max(cols) + 1):
                if not cell(row, col):
                    raise IllegalMove("Laattojen väliin ei saa jäädä tyhjiä ruutuja.")

        if self.is_empty:
            if CENTER not in new:
                raise IllegalMove("Ensimmäisen sanan pitää kulkea keskiruudun kautta.")
            if len(new) < 2:
                raise IllegalMove("Ensimmäisessä sanassa pitää olla vähintään kaksi kirjainta.")
        elif not any(
            0 <= r < SIZE and 0 <= c < SIZE and self.board[r][c]
            for row, col in new
            for r, c in ((row - 1, col), (row + 1, col), (row, col - 1), (row, col + 1))
        ):
            raise IllegalMove("Sanan pitää liittyä laudalla oleviin laattoihin.")

        def word_at(row, col, dr, dc):
            while cell(row - dr, col - dc):
                row, col = row - dr, col - dc
            text, total, multiplier = "", 0, 1
            while current := cell(row, col):
                points = current.points
                if (row, col) in new:  # erikoisruutu vaikuttaa vain kerran
                    points *= letter_multiplier(row, col)
                    multiplier *= word_multiplier(row, col)
                text += current.letter
                total += points
                row, col = row + dr, col + dc
            return (text, total * multiplier) if len(text) > 1 else None

        main, cross = ((1, 0), (0, 1)) if down else ((0, 1), (1, 0))
        words = [word_at(*next(iter(new)), *main)]
        words += [word_at(row, col, *cross) for row, col in new]
        words = [word for word in words if word]
        bingo = len(new) == RACK_SIZE
        score = sum(points for _, points in words) + (BINGO_BONUS if bingo else 0)
        return Evaluation(words, score, bingo)

    def invalid_words(self, evaluation):
        return [word for word, _ in evaluation.words if word not in self.lexicon]

    # --- vuoron toiminnot ---

    def play(self, placements):
        self._require_running()
        self._require_tiles(p.tile for p in placements)
        evaluation = self.evaluate(placements)
        if not self.challenge_mode and (invalid := self.invalid_words(evaluation)):
            raise IllegalMove("Ei sanalistalla: " + ", ".join(invalid))

        self._undo = self._snapshot() if self.challenge_mode else None
        player = self.current
        for p in placements:
            self.board[p.row][p.col] = Cell(p.letter, p.blank)
            player.rack.remove(p.tile)
        player.score += evaluation.score
        self._refill(player)
        self.history.append({
            "type": "play",
            "player": self.turn,
            "words": [list(word) for word in evaluation.words],
            "score": evaluation.score,
            "bingo": evaluation.bingo,
            "cells": [[p.row, p.col] for p in placements],
        })
        self.consecutive_passes = 0
        out = self.turn if not player.rack else None
        self._next_turn()
        if out is not None:
            self._finish(out)
        return evaluation

    def exchange(self, tiles):
        self._require_running()
        if not tiles:
            raise IllegalMove("Valitse vaihdettavat laatat.")
        if len(self.bag) < MIN_BAG_FOR_EXCHANGE:
            raise IllegalMove(f"Vaihtoon tarvitaan vähintään {MIN_BAG_FOR_EXCHANGE} laattaa pussissa.")
        self._require_tiles(tiles)
        self._undo = None
        player = self.current
        for tile in tiles:
            player.rack.remove(tile)
        self._refill(player)  # uudet nostetaan ennen vanhojen palautusta
        self.bag.extend(tiles)
        self.rng.shuffle(self.bag)
        self.history.append({"type": "exchange", "player": self.turn, "count": len(tiles)})
        self.consecutive_passes = 0
        self._next_turn()

    def pass_turn(self):
        self._require_running()
        self._undo = None
        self.history.append({"type": "pass", "player": self.turn})
        self.consecutive_passes += 1
        self._next_turn()
        if self.consecutive_passes >= 2 * len(self.players):
            self._finish(None)

    def challenge(self, challenger=None):
        """Haastaa edellisen siirron. Palauttaa True, jos haaste onnistui.

        Onnistunut haaste peruu siirron ja sen tekijä menettää vuoronsa.
        Epäonnistuneesta haasteesta haastaja menettää oman vuoronsa.
        """
        if not self.challengeable:
            raise IllegalMove("Edellistä siirtoa ei voi haastaa.")
        challenger = self.turn if challenger is None else challenger
        move = next(entry for entry in reversed(self.history) if entry["type"] == "play")
        if challenger == move["player"]:
            raise IllegalMove("Omaa siirtoa ei voi haastaa.")
        invalid = [word for word, _ in move["words"] if word not in self.lexicon]
        if not invalid:
            self._undo = None
            self.history.append({"type": "challenge_failed", "player": challenger})
            if not self.finished and challenger == self.turn:
                self._next_turn()
            return False

        self._restore(self._undo)
        self.rng.shuffle(self.bag)
        # Siirto jää historiaan peruttuna, jotta pelaajat näkevät mitä tapahtui.
        self.history.append({**move, "type": "retracted", "cells": []})
        self.history.append({
            "type": "challenge_won", "player": challenger,
            "target": move["player"], "words": invalid,
        })
        self._next_turn()
        return True

    # --- sisäiset ---

    def _draw_for_start(self):
        """Lähinnä A:ta olevan laatan nostanut aloittaa; tyhjä voittaa kaikki."""
        draws = [None] * len(self.players)
        contenders = list(range(len(self.players)))
        while True:
            for index, tile in zip(contenders, self.rng.sample(self.bag, len(contenders))):
                draws[index] = tile
            best = min(ALPHABET.find(draws[i]) for i in contenders)  # tyhjä = -1
            contenders = [i for i in contenders if ALPHABET.find(draws[i]) == best]
            if len(contenders) == 1:
                return contenders[0], draws

    def _refill(self, player):
        while len(player.rack) < RACK_SIZE and self.bag:
            player.rack.append(self.bag.pop())

    def _next_turn(self):
        self.turn = (self.turn + 1) % len(self.players)

    def _require_running(self):
        if self.finished:
            raise IllegalMove("Peli on päättynyt.")

    def _require_tiles(self, tiles):
        if Counter(tiles) - Counter(self.current.rack):
            raise IllegalMove("Sinulla ei ole näitä laattoja.")

    def _finish(self, out):
        before = [player.score for player in self.players]
        adjustments = [-sum(POINTS[tile] for tile in p.rack) for p in self.players]
        if out is not None:
            adjustments[out] = -sum(adjustments)
        for player, adjustment in zip(self.players, adjustments):
            player.score += adjustment
        # Tasapelin ratkaisevat pisteet ennen loppuvähennyksiä.
        ranking = [(player.score, before[i]) for i, player in enumerate(self.players)]
        self.winners = [i for i, rank in enumerate(ranking) if rank == max(ranking)]
        self.finished = True
        self.history.append({"type": "end", "player": out, "adjustments": adjustments})

    _STATE = ("board", "bag", "consecutive_passes", "finished", "winners", "history", "turn")

    def _snapshot(self):
        state = {name: copy.deepcopy(getattr(self, name)) for name in self._STATE}
        state["players"] = [(list(p.rack), p.score) for p in self.players]
        return state

    def _restore(self, state):
        for name in self._STATE:
            setattr(self, name, state[name])
        for player, (rack, score) in zip(self.players, state["players"]):
            player.rack, player.score = rack, score
        self._undo = None
