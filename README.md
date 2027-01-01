# Suomenkielinen Scrabble

Ilmainen suomenkielinen Scrabble, jota pelataan selaimessa omalla koneella: tietokonetta vastaan tai kavereiden kanssa saman koneen ääressä. Sanat tarkistetaan Kotuksen Nykysuomen sanalistasta, ja peli osaa näyttää parhaan siirron. Pelimoottori on tehty Pythonilla, ja koodi on avointa.

[Pelin esittelysivu](https://ritalarttu.github.io/finnishScrabbleEngine/)

*Finnish Scrabble game and engine in Python, with a computer opponent and a best-move finder.*

![Suomenkielinen Scrabble selaimessa: pelilauta, laattateline ja pistetilanne](docs/peli.png)

## Pelaaminen

1. Asenna [Python](https://www.python.org/downloads/) 3.10 tai uudempi. Muuta ei tarvita.
2. [Lataa peli](https://github.com/ritalarttu/finnishScrabbleEngine/archive/refs/heads/main.zip) ja pura paketti.
3. Avaa komentorivi puretussa kansiossa ja käynnistä peli:

```
python -m finnish_scrabble
```

Peli avautuu selaimeen osoitteeseen `http://localhost:8765`. Portin voi vaihtaa: `--port 9000`. Keskeneräinen peli säilyy niin kauan kuin palvelin on käynnissä.

Pelaajia voi olla 2–4, ihmisiä samalla koneella tai tietokonevastustajia (helppo, keskitaso, vaikea, paras siirto). Ihmistä ei tarvita: jos kaikki pelaajat ovat tietokoneita, ne pelaavat keskenään kolmen sekunnin välein ja voit seurata peliä.

Omalla vuorolla **Näytä paras siirto** asettaa laudalle siirron, josta saa eniten pisteitä. Siirto pelataan vasta, kun painat Pelaa sana.

Taso **paras siirto** pelaa joka vuorolla eniten pisteitä antavan siirron. Taso **vaikea** ottaa huomioon myös käteen jäävät laatat, joten se voi jättää pisteitä ottamatta saadakseen niitä myöhemmin enemmän.

## Säännöt

- Lauta on 15 × 15 ruutua, ja laattoja on 100 alkuperäisen suomenkielisen sarjan mukaan (ei W-laattaa, joka lisättiin myöhemmin).
- Aloittaja arvotaan nostamalla laatat: lähinnä A:ta oleva aloittaa, ja tyhjä laatta voittaa kaikki.
- Ensimmäinen sana kulkee keskiruudun kautta, ja myöhempien pitää liittyä laudalla oleviin laattoihin.
- Erikoisruudut vaikuttavat vain sillä vuorolla, jolla ne peitetään.
- Kaikkien seitsemän laatan pelaamisesta saa 50 lisäpistettä.
- Laattoja voi vaihtaa, kun pussissa on vähintään seitsemän laattaa. Vaihto vie vuoron.
- Peli päättyy, kun pussi on tyhjä ja joku pelaa viimeisen laattansa, tai kun kaikki ohittavat vuoronsa kahdesti peräkkäin.
- Lopuksi jokaiselta vähennetään käteen jääneiden laattojen pisteet. Laattansa loppuun pelannut saa muiden vähennykset itselleen.

Sanojen tarkistukseen on kaksi tapaa:

- **Automaattinen**: peli hylkää sanat, joita ei ole listalla.
- **Haastaminen**: väärän sanan voi pelata, mutta sen voi haastaa. Jos haaste onnistuu, siirto perutaan ja sen tekijä menettää vuoronsa. Jos sana olikin oikein, haastaja menettää vuoronsa. Tietokone haastaa aina väärän sanan.

## Hyväksytyt sanat

Kotuksen listalla on hakusanoja, joten **taivutusmuodot eivät käy**: `talo` käy, `talossa` ja `talot` eivät. Listasta on karsittu sanat, joita Scrabblessa ei voi pelata: erisnimet, lyhenteet, yhdysosat, väliviivalliset sanat ja sanaliitot sekä yli 15-kirjaimiset sanat. Pois jäävät myös sanat, joissa on muita kirjaimia kuin A–Z, Å, Ä ja Ö. Jäljelle jää noin 92 500 sanaa.

## Moottorin käyttö koodista

```python
from finnish_scrabble import Game, Lexicon, Placement, Player
from finnish_scrabble.ai import best_move, take_turn

game = Game([Player("Anna"), Player("Kone", level="vaikea")], Lexicon.load())
best = best_move(game)  # eniten pisteitä antava siirto, tai None
if best:
    print(best.score)
    game.play(best.placements)
```

| Tiedosto | Sisältö |
| --- | --- |
| `game.py` | säännöt, pisteet, vuorot ja haastaminen |
| `ai.py` | kaikkien sallittujen siirtojen haku ja vastustajan tasot |
| `lexicon.py` | sanalistan lukeminen ja karsinta |
| `tiles.py` | laatat ja laudan erikoisruudut |
| `server.py`, `static/` | paikallinen palvelin ja käyttöliittymä |

## Testit

```
python -m unittest
```

## Lisenssi

Koodi on julkaistu [MIT-lisenssillä](LICENSE). Se ei koske Kotuksen sanalistaa, jolla on oma lisenssinsä (katso Lähteet).

## Lähteet

Nykysuomen sanalista. Kotimaisten kielten keskus. Päivitetty 30.4.2024 [viitattu 2.1.2027]. Saatavissa <https://kaino.kotus.fi/lataa/nykysuomensanalista2024.txt>. Lisenssi: [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/deed.fi). Tiedosto on repossa muuttamattomana, ja karsinta tehdään pelin käynnistyessä.

Scrabble on rekisteröity tavaramerkki. Tämä harrasteprojekti ei liity merkin omistajiin.
