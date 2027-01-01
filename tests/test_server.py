import json
import unittest

from finnish_scrabble.game import IllegalMove
from finnish_scrabble.lexicon import Lexicon
from finnish_scrabble.server import App

ANNA = {"name": "Anna", "level": None}
KONE = {"name": "Kone", "level": "vaikea"}


def tiles(word):
    return {"placements": [{"row": 7, "col": 7 + i, "letter": ch} for i, ch in enumerate(word)]}


class AppTest(unittest.TestCase):
    def setUp(self):
        self.app = App(Lexicon(["talo", "ota"]))

    def start(self, players, challenge=False):
        state = self.app.create({"players": players, "challenge": challenge})
        game = self.app.games[state["id"]]
        game.turn = 0
        game.players[0].rack = list("TALOEEE")
        return game

    def test_computers_can_play_without_humans(self):
        self.app.lexicon = Lexicon.load()
        state = self.app.create({"players": [KONE, KONE]})
        game = self.app.games[state["id"]]
        for _ in range(300):
            self.assertEqual((state["viewer"], state["rack"]), (None, []))
            if state["finished"]:
                break
            state = self.app.act(game, "ai", {})
        self.assertTrue(state["finished"])

    def test_other_racks_are_hidden(self):
        game = self.start([ANNA, KONE])
        game.players[1].rack = ["C"] * 7
        state = self.app.act(game, "play", tiles("TALO"))
        self.assertEqual(state["viewer"], 0)
        self.assertNotIn("C", state["rack"][:3])
        self.assertTrue(all(player["rack"] is None for player in state["players"]))
        json.dumps(state)

    def test_human_cannot_act_on_computers_turn(self):
        game = self.start([ANNA, KONE])
        game.turn = 1
        with self.assertRaises(IllegalMove):
            self.app.act(game, "pass", {})

    def test_best_move_is_shown_but_not_played(self):
        game = self.start([ANNA, KONE])
        result = self.app.act(game, "best", {})
        json.dumps(result)
        self.assertEqual("".join(p["letter"] for p in result["placements"]), "TALO")
        self.assertEqual((game.turn, game.players[0].score, game.is_empty), (0, 0, True))
        self.app.act(game, "play", result)
        self.assertGreater(game.players[0].score, 0)

        game.players[0].rack, game.turn = ["C"] * 7, 0
        self.assertEqual(self.app.act(game, "best", {}), {"placements": []})
        game.turn = 1  # tietokoneen laattoja ei paljasteta
        with self.assertRaises(IllegalMove):
            self.app.act(game, "best", {})

    def test_computer_challenges_invalid_word(self):
        game = self.start([ANNA, KONE], challenge=True)
        state = self.app.act(game, "play", tiles("TAO"))
        self.assertEqual(state["history"][-1]["type"], "challenge_won")
        self.assertEqual((game.players[0].score, game.turn), (0, 1))

    def test_preview_reveals_invalid_words_only_without_challenges(self):
        open_game = self.start([ANNA, KONE])
        self.assertFalse(self.app.act(open_game, "preview", tiles("TAO"))["ok"])
        challenge_game = self.start([ANNA, KONE], challenge=True)
        self.assertTrue(self.app.act(challenge_game, "preview", tiles("TAO"))["ok"])


if __name__ == "__main__":
    unittest.main()
