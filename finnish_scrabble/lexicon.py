"""Kotuksen Nykysuomen sanalistan lukeminen ja sanahaku."""

from pathlib import Path

from .tiles import ALPHABET, SIZE

DEFAULT_PATH = Path(__file__).parent / "data" / "nykysuomensanalista2024.txt"

# Pienellä kirjoitetut lyhenteet. Kotuksen lista luokittelee ne substantiiveiksi,
# mutta Scrabblen säännöt kieltävät lyhenteet.
ABBREVIATIONS = {"atk", "oy", "oyj", "ry", "tv", "www"}

END = ""  # trie-solmun avain, joka merkitsee sanan loppua


class Lexicon:
    def __init__(self, words):
        self.words = frozenset(word.upper() for word in words)
        self.trie = {}
        for word in self.words:
            node = self.trie
            for letter in word:
                node = node.setdefault(letter, {})
            node[END] = True

    def __contains__(self, word):
        return word in self.words

    def __len__(self):
        return len(self.words)

    @classmethod
    def load(cls, path=DEFAULT_PATH):
        with open(path, encoding="utf-8") as file:
            next(file)  # otsikkorivi
            headwords = {line.split("\t", 1)[0].strip() for line in file}
        return cls(word for word in headwords if is_playable(word))


_LOWERCASE = frozenset(ALPHABET.lower())


def is_playable(word):
    """Karsii erisnimet, lyhenteet, yhdysosat, sanaliitot ja liian pitkät sanat."""
    return (
        2 <= len(word) <= SIZE
        and _LOWERCASE.issuperset(word)
        and word not in ABBREVIATIONS
    )
