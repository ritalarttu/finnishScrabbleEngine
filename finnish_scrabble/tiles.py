"""Suomenkielisen Scrabblen laatat ja pelilaudan erikoisruudut."""

BLANK = "*"
ALPHABET = "ABCDEFGHIJKLMNOPQRSTUVWXYZÅÄÖ"
VOWELS = set("AEIOUYÄÖÅ")

RACK_SIZE = 7
BINGO_BONUS = 50
MIN_BAG_FOR_EXCHANGE = 7

# Alkuperäinen 100 laatan sarja: kirjain -> (määrä, pisteet)
DISTRIBUTION = {
    "A": (10, 1), "I": (10, 1), "N": (9, 1), "T": (9, 1), "E": (8, 1), "S": (7, 1),
    "K": (5, 2), "L": (5, 2), "O": (5, 2), "Ä": (5, 2),
    "U": (4, 3), "M": (3, 3),
    "H": (2, 4), "J": (2, 4), "P": (2, 4), "R": (2, 4), "V": (2, 4), "Y": (2, 4),
    "D": (1, 7), "Ö": (1, 7),
    "B": (1, 8), "F": (1, 8), "G": (1, 8),
    "C": (1, 10),
    BLANK: (2, 0),
}

POINTS = {letter: points for letter, (_, points) in DISTRIBUTION.items()}

SIZE = 15
CENTER = (7, 7)

# 3 = sana x3, 2 = sana x2, t = kirjain x3, d = kirjain x2
LAYOUT = (
    "3..d...3...d..3",
    ".2...t...t...2.",
    "..2...d.d...2..",
    "d..2...d...2..d",
    "....2.....2....",
    ".t...t...t...t.",
    "..d...d.d...d..",
    "3..d...2...d..3",
    "..d...d.d...d..",
    ".t...t...t...t.",
    "....2.....2....",
    "d..2...d...2..d",
    "..2...d.d...2..",
    ".2...t...t...2.",
    "3..d...3...d..3",
)


def full_bag():
    return [letter for letter, (count, _) in DISTRIBUTION.items() for _ in range(count)]


def word_multiplier(row, col):
    return {"3": 3, "2": 2}.get(LAYOUT[row][col], 1)


def letter_multiplier(row, col):
    return {"t": 3, "d": 2}.get(LAYOUT[row][col], 1)
