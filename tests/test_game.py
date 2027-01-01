import random
import unittest
from collections import Counter

from finnish_scrabble.ai import best_move, choose_move, find_moves, take_turn
from finnish_scrabble.game import Cell, Game, IllegalMove, Placement, Player
from finnish_scrabble.lexicon import Lexicon, is_playable
from finnish_scrabble.tiles import BLANK, LAYOUT, SIZE, full_bag

LEXICON = Lexicon.load()


def new_game(players=2, lexicon=LEXICON, seed=1, level=None, **kwargs):
    people = [Player(f"P{i}", level) for i in range(players)]
    game = Game(people, lexicon, rng=random.Random(seed), **kwargs)
    game.turn = 0
    return game


def across(row, col, word, blanks=()):
    return [Placement(row, col + i, ch, i in blanks) for i, ch in enumerate(word)]


def down(row, col, word):
    return [Placement(row + i, col, ch) for i, ch in enumerate(word)]


def put(game, placements):
    for p in placements:
        game.board[p.row][p.col] = Cell(p.letter, p.blank)


def all_tiles(game):
    board = [BLANK if c.blank else c.letter for row in game.board for c in row if c]
    return Counter(board + game.bag + [t for p in game.players for t in p.rack])


class TilesTest(unittest.TestCase):
    def test_bag_has_100_tiles(self):
        self.assertEqual(len(full_bag()), 100)

    def test_layout_is_symmetric(self):
        self.assertEqual(Counter("".join(LAYOUT)), {"3": 8, "2": 17, "t": 12, "d": 24, ".": 164})
        self.assertEqual(["".join(col) for col in zip(*LAYOUT)], list(LAYOUT))
        self.assertEqual(LAYOUT, LAYOUT[::-1])


class LexiconTest(unittest.TestCase):
    def test_words(self):
        for word in ("AALTO", "YÖ", "ÖLJY", "KISSA"):
            self.assertIn(word, LEXICON)
        for word in ("KISSOILLE", "EU", "TV", "KORAANI", "X"):
            self.assertNotIn(word, LEXICON)

    def test_rejects_hyphens_and_long_words(self):
        for word in ("3D-tulostin", "ala‑", "a" * 16, "DVD", "ad hoc"):
            self.assertFalse(is_playable(word))


class PlacementTest(unittest.TestCase):
    def setUp(self):
        self.game = new_game()

    def rejects(self, placements, message):
        with self.assertRaisesRegex(IllegalMove, message):
            self.game.evaluate(placements)

    def test_opening(self):
        self.rejects(across(0, 0, "TALO"), "keskiruudun")
        self.rejects(across(7, 7, "A"), "vähintään kaksi")
        self.game.evaluate(down(7, 7, "TALO"))

    def test_geometry(self):
        self.rejects([], "vähintään yksi")
        self.rejects(across(7, 7, "AB") + down(8, 8, "C"), "samalla")
        self.rejects(across(7, 7, "A") + across(7, 9, "B"), "väliin")
        self.rejects(across(7, 13, "ABC"), "ulkopuolella")
        put(self.game, across(7, 7, "TALO"))
        self.rejects(across(7, 7, "A"), "varattu")
        self.rejects(across(0, 0, "TALO"), "liittyä")
        self.rejects(across(6, 11, "AB"), "liittyä")  # vain kulmittain

    def test_blank_needs_letter(self):
        self.rejects([Placement(7, 7, BLANK, True)], "kirjain")


class ScoringTest(unittest.TestCase):
    def setUp(self):
        self.game = new_game()

    def score(self, placements):
        return self.game.evaluate(placements).score

    def test_center_doubles(self):
        self.assertEqual(self.score(across(7, 7, "TALO")), 12)  # (1+1+2+2) * 2
        self.assertEqual(self.score(across(7, 7, "TALO", blanks={2})), 8)

    def test_bingo(self):
        # K tuplakirjaimella (7,3): (4+1+1+1+1+1+1) * 2 + 50
        result = self.game.evaluate(across(7, 3, "KAIINIT"))
        self.assertEqual((result.score, result.bingo), (70, True))

    def test_premium_used_only_once_and_cross_words(self):
        put(self.game, across(7, 7, "TALO"))
        # TALOT: T ruudussa (7,11) x2 -> 6+2
        # TE alaspäin: sama T lasketaan molempiin sanoihin
        result = self.game.evaluate(down(7, 11, "TE"))
        self.assertEqual(dict(result.words), {"TE": 3, "TALOT": 8})
        self.assertEqual(result.score, 11)

    def test_two_triple_words(self):
        put(self.game, across(7, 7, "TALO"))
        put(self.game, across(0, 1, "AAAAAA"))
        # Sarakkeet 0 ja 7 ovat x3-ruutuja, yhteensä x9
        self.assertEqual(self.score([Placement(0, 0, "A"), Placement(0, 7, "A")]), 72)


class TurnTest(unittest.TestCase):
    def test_play_updates_state(self):
        game = new_game()
        game.players[0].rack = list("TALOXYZ")
        game.play(across(7, 7, "TALO"))
        self.assertEqual(game.players[0].score, 12)
        self.assertEqual(len(game.players[0].rack), 7)
        self.assertEqual(game.turn, 1)

    def test_invalid_word_and_missing_tiles(self):
        game = new_game()
        game.players[0].rack = list("TALOEEE")
        with self.assertRaisesRegex(IllegalMove, "sanalistalla: TAO"):
            game.play(across(7, 7, "TAO"))
        with self.assertRaisesRegex(IllegalMove, "ei ole"):
            game.play(across(7, 7, "KISSA"))
        self.assertEqual(game.turn, 0)
        self.assertTrue(game.is_empty)

    def test_exchange(self):
        game = new_game()
        game.exchange(game.current.rack[:3])
        self.assertEqual(game.turn, 1)
        self.assertEqual(all_tiles(game), Counter(full_bag()))
        game.bag = game.bag[:6]
        with self.assertRaisesRegex(IllegalMove, "vähintään 7"):
            game.exchange(game.current.rack[:1])

    def test_everyone_passing_twice_ends_game(self):
        game = new_game(players=3)
        game.players[0].rack, game.players[1].rack, game.players[2].rack = ["A"], ["D"], [BLANK]
        for _ in range(5):
            game.pass_turn()
        self.assertFalse(game.finished)
        game.pass_turn()
        self.assertTrue(game.finished)
        self.assertEqual([p.score for p in game.players], [-1, -7, 0])
        self.assertEqual(game.winners, [2])

    def test_going_out_collects_opponents_tiles(self):
        game = new_game()
        game.bag = []
        game.players[0].rack, game.players[1].rack = list("TALO"), list("DÖ")
        game.play(across(7, 7, "TALO"))
        self.assertTrue(game.finished)
        self.assertEqual([p.score for p in game.players], [12 + 14, -14])

    def test_tie_is_broken_by_score_before_adjustments(self):
        game = new_game()
        game.players[0].rack, game.players[1].rack = ["A"], ["D"]
        game.players[0].score, game.players[1].score = 10, 16
        game._finish(None)
        self.assertEqual(game.winners, [1])

    def test_start_is_drawn(self):
        starters = {Game([Player("a"), Player("b")], LEXICON, rng=random.Random(s)).turn
                    for s in range(20)}
        self.assertEqual(starters, {0, 1})


class ChallengeTest(unittest.TestCase):
    def setUp(self):
        self.game = new_game(challenge_mode=True)
        self.game.players[0].rack = list("TALOEEE")

    def test_successful_challenge_retracts_move(self):
        self.game.play(across(7, 7, "TAO"))
        self.assertTrue(self.game.challenge())
        self.assertTrue(self.game.is_empty)
        self.assertEqual(self.game.players[0].score, 0)
        self.assertEqual(sorted(self.game.players[0].rack), sorted("TALOEEE"))
        self.assertEqual(self.game.turn, 1)
        self.assertFalse(self.game.challengeable)

    def test_failed_challenge_costs_turn(self):
        self.game.play(across(7, 7, "TALO"))
        self.assertFalse(self.game.challenge())
        self.assertEqual(self.game.players[0].score, 12)
        self.assertEqual(self.game.turn, 0)

    def test_window_closes_after_next_turn(self):
        self.game.play(across(7, 7, "TAO"))
        self.game.pass_turn()
        with self.assertRaises(IllegalMove):
            self.game.challenge()

    def test_final_move_can_be_challenged(self):
        self.game.bag = []
        self.game.players[0].rack = list("TAO")
        self.game.play(across(7, 7, "TAO"))
        self.assertTrue(self.game.finished)
        self.assertTrue(self.game.challenge())
        self.assertFalse(self.game.finished)
        self.assertEqual(self.game.turn, 1)
        self.assertEqual(self.game.players[0].rack, list("TAO"))


class MoveSearchTest(unittest.TestCase):
    def test_matches_rules_engine(self):
        """Jokainen löydetty siirto on laillinen ja pisteet täsmäävät."""
        game = new_game(seed=3, level="keskitaso")
        for _ in range(8):
            rack = [tile for tile in game.current.rack if tile != BLANK] + [BLANK]
            for move in find_moves(game.board, rack[-6:], LEXICON):
                result = game.evaluate(move.placements)
                self.assertEqual(result.score, move.score)
                self.assertEqual(game.invalid_words(result), [])
            take_turn(game)

    def test_finds_every_move(self):
        """Vertailu raakaan hakuun, joka kokeilee kaikki sijoittelut."""
        from itertools import permutations
        lexicon = Lexicon(["talo", "ota", "ta", "at", "lato", "alat", "tatalo", "oo", "latota"])
        game = new_game(lexicon=lexicon)
        put(game, across(7, 6, "TALO") + down(8, 7, "TA"))
        rack = list("TAOL")
        expected = set()
        for dr, dc in ((0, 1), (1, 0)):
            for row in range(SIZE):
                for col in range(SIZE):
                    squares = [(row + i * dr, col + i * dc) for i in range(SIZE)]
                    squares = [(r, c) for r, c in squares
                               if r < SIZE and c < SIZE and not game.board[r][c]]
                    for n in range(1, 5):
                        for letters in permutations(rack, n):
                            placed = [Placement(r, c, ch) for (r, c), ch in zip(squares, letters)]
                            try:
                                result = game.evaluate(placed)
                            except IllegalMove:
                                continue
                            if not game.invalid_words(result):
                                expected.add((tuple(sorted(placed)), result.score))
        found = {tuple(move) for move in find_moves(game.board, rack, lexicon)}
        self.assertGreater(len(expected), 20)
        self.assertEqual(found, expected)

    def test_best_move_has_the_highest_score(self):
        game = new_game(seed=11, level="vaikea")
        turns = 0
        while not game.finished:
            moves = find_moves(game.board, game.current.rack, game.lexicon)
            best = best_move(game)
            self.assertEqual(best is None, not moves)
            if best:
                # Pisteet lasketaan sääntömoottorilla, ei haun omalla laskurilla.
                scores = [game.evaluate(move.placements).score for move in moves]
                self.assertEqual(game.evaluate(best.placements).score, max(scores))
            take_turn(game)
            turns += 1
        self.assertGreater(turns, 10)

    def test_best_level_plays_best_move(self):
        game = new_game(seed=3, level="paras")
        best = best_move(game)
        take_turn(game)
        self.assertEqual(game.players[0].score, best.score)

    def test_no_moves(self):
        game = new_game(lexicon=Lexicon(["talo"]))
        game.players[0].rack = list("EEEEEEE")
        self.assertIsNone(choose_move(game))

    def test_full_games(self):
        for seed, level in enumerate(("helppo", "keskitaso", "vaikea")):
            with self.subTest(level=level):
                game = new_game(players=seed + 2, seed=seed, level=level)
                for _ in range(300):
                    if game.finished:
                        break
                    take_turn(game)
                    self.assertEqual(all_tiles(game), Counter(full_bag()))
                self.assertTrue(game.finished)


if __name__ == "__main__":
    unittest.main()
