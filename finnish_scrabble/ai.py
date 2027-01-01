"""Siirtojen haku ja tietokonevastustaja.

Haku perustuu Appelin ja Jacobsonin algoritmiin: jokaiselta riviltä etsitään
ankkuriruudut (tyhjät ruudut laattojen vieressä), ja sanat kasvatetaan
niiden ympärille sanaston trie-puuta pitkin.
"""

from collections import Counter
from typing import NamedTuple

from .game import Placement
from .lexicon import END
from .tiles import (
    ALPHABET, BINGO_BONUS, BLANK, CENTER, MIN_BAG_FOR_EXCHANGE, POINTS, RACK_SIZE, SIZE, VOWELS,
    letter_multiplier, word_multiplier,
)

LEVELS = ("helppo", "keskitaso", "vaikea", "paras")


class Move(NamedTuple):
    placements: tuple
    score: int


def find_moves(board, rack, lexicon):
    """Palauttaa kaikki sallitut siirrot pisteineen."""
    moves = {}
    for transposed in (False, True):
        grid = [list(line) for line in zip(*board)] if transposed else board
        for row in range(SIZE):
            _LineSearch(grid, row, transposed, rack, lexicon, moves).run()
    return [Move(tuple(sorted(key)), score) for key, score in moves.items()]


class _LineSearch:
    def __init__(self, grid, row, transposed, rack, lexicon, moves):
        self.grid, self.row, self.transposed = grid, row, transposed
        self.line = grid[row]
        self.rack = Counter(rack)
        self.lexicon = lexicon
        self.moves = moves
        self.placed = []  # [(sarake, kirjain, tyhjä)]
        # Sarake -> (sallitut kirjaimet, ristisanan vanhat pisteet) tai None
        self.cross = [self._cross_check(col) for col in range(SIZE)]

    def _cross_check(self, col):
        if self.line[col]:
            return None
        above, below = self.row, self.row + 1
        while above > 0 and self.grid[above - 1][col]:
            above -= 1
        while below < SIZE and self.grid[below][col]:
            below += 1
        if below - above == 1:
            return None
        before = [self.grid[r][col] for r in range(above, self.row)]
        after = [self.grid[r][col] for r in range(self.row + 1, below)]
        prefix = "".join(cell.letter for cell in before)
        suffix = "".join(cell.letter for cell in after)
        allowed = {ch for ch in ALPHABET if prefix + ch + suffix in self.lexicon}
        return allowed, sum(cell.points for cell in before + after)

    def _is_anchor(self, col):
        if self.line[col]:
            return False
        return (
            self.cross[col] is not None
            or (col > 0 and self.line[col - 1] is not None)
            or (col < SIZE - 1 and self.line[col + 1] is not None)
        )

    def run(self):
        center = CENTER[0]
        if self.grid[center][center] is None:  # avaussiirto
            anchors = [center] if self.row == center else []
        else:
            anchors = [col for col in range(SIZE) if self._is_anchor(col)]
        previous = -1
        for anchor in anchors:
            if anchor > 0 and self.line[anchor - 1]:
                start = anchor
                while start > 0 and self.line[start - 1]:
                    start -= 1
                self._extend(start, self.lexicon.trie, anchor)
            else:
                # Edelliseen ankkuriin asti ulottuvat sanat on jo löydetty siitä.
                for start in range(previous + 1, anchor + 1):
                    if anchor - start < RACK_SIZE and not (start > 0 and self.line[start - 1]):
                        self._extend(start, self.lexicon.trie, anchor)
            previous = anchor

    def _extend(self, col, node, anchor):
        if col > anchor and END in node and (col == SIZE or not self.line[col]):
            self._record(col)
        if col == SIZE:
            return
        if cell := self.line[col]:
            if child := node.get(cell.letter):
                self._extend(col + 1, child, anchor)
            return
        allowed = self.cross[col][0] if self.cross[col] else None
        has_blank = self.rack[BLANK] > 0
        for letter, child in node.items():
            if letter == END or (allowed is not None and letter not in allowed):
                continue
            if self.rack[letter] > 0:
                self._place(col, letter, False, child, anchor)
            if has_blank:
                self._place(col, letter, True, child, anchor)

    def _place(self, col, letter, blank, child, anchor):
        tile = BLANK if blank else letter
        self.rack[tile] -= 1
        self.placed.append((col, letter, blank))
        self._extend(col + 1, child, anchor)
        self.placed.pop()
        self.rack[tile] += 1

    def _record(self, end):
        """Tallentaa sanan, joka päättyy sarakkeeseen end - 1."""
        if not self.placed:
            return
        key = frozenset(
            Placement(col, self.row, letter, blank) if self.transposed
            else Placement(self.row, col, letter, blank)
            for col, letter, blank in self.placed
        )
        if key in self.moves:  # sama yhden laatan siirto toisesta suunnasta
            return
        new = {col: (letter, blank) for col, letter, blank in self.placed}
        main, multiplier, crosses = 0, 1, 0
        start = self.placed[0][0]
        while start > 0 and self.line[start - 1]:
            start -= 1
        for col in range(start, end):
            if col not in new:
                main += self.line[col].points
                continue
            letter, blank = new[col]
            # Erikoisruudut ovat symmetrisiä, joten transponointi ei vaikuta.
            points = (0 if blank else POINTS.get(letter, 0)) * letter_multiplier(self.row, col)
            word = word_multiplier(self.row, col)
            main += points
            multiplier *= word
            if self.cross[col]:
                crosses += (self.cross[col][1] + points) * word
        bonus = BINGO_BONUS if len(new) == RACK_SIZE else 0
        self.moves[key] = main * multiplier + crosses + bonus


def leave_value(tiles):
    """Arvio telineeseen jäävien laattojen hyödystä seuraavilla vuoroilla."""
    counts = Counter(tiles)
    value = 20.0 * counts.pop(BLANK, 0)
    for letter, count in counts.items():
        value -= POINTS[letter] * count * 0.4
        value -= 2.0 * (count - 1)
    vowels = sum(count for letter, count in counts.items() if letter in VOWELS)
    consonants = sum(counts.values()) - vowels
    return value - 1.5 * max(0, abs(vowels - consonants) - 1)


def _leave_after(rack, used):
    remaining = list(rack)
    for tile in used:
        remaining.remove(tile)
    return remaining


def _outlook(game, move):
    """Arvio siitä, paljonko siirron jälkeen käteen jäävät laatat hyödyttävät."""
    leave = _leave_after(game.current.rack, (p.tile for p in move.placements))
    if not game.bag:  # lopussa käteen jäävät laatat ovat pelkkää miinusta
        return -2 * sum(POINTS[tile] for tile in leave) + (20 if not leave else 0)
    return leave_value(leave)


def best_move(game):
    """Vuorossa olevan pelaajan eniten pisteitä antava siirto, tai None.

    Haku käy läpi kaikki sallitut siirrot, joten parempaa pistemäärää ei ole.
    Tasapisteissä valitaan siirto, josta jää käteen paremmat laatat.
    """
    moves = find_moves(game.board, game.current.rack, game.lexicon)
    return max(moves, key=lambda m: (m.score, _outlook(game, m), m.placements), default=None)


def choose_move(game, rng=None):
    """Valitsee siirron nykyiselle pelaajalle tason mukaan, tai None."""
    rng = rng or game.rng
    player = game.current
    if player.level == "paras":
        return best_move(game)
    moves = find_moves(game.board, player.rack, game.lexicon)
    if not moves:
        return None
    moves.sort(key=lambda move: (move.score, move.placements))
    if player.level == "helppo":
        return rng.choice(moves[: max(1, len(moves) * 3 // 4)])
    if player.level == "keskitaso":
        return rng.choice(moves[-max(1, len(moves) // 10):])
    return max(moves, key=lambda move: move.score + _outlook(game, move))


def take_turn(game):
    """Pelaa nykyisen tietokonepelaajan vuoron."""
    if move := choose_move(game):
        game.play(move.placements)
    elif len(game.bag) >= MIN_BAG_FOR_EXCHANGE:
        game.exchange([tile for tile in game.current.rack if tile != BLANK])
    else:
        game.pass_turn()
