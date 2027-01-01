"use strict";

const $ = (id) => document.getElementById(id);
const BLANK = "*";
const LETTERS = "ABCDEFGHIJKLMNOPQRSTUVWXYZÅÄÖ";
const SQUARES = {
  3: ["3S", "kolminkertainen sana"], 2: ["2S", "kaksinkertainen sana"],
  t: ["3K", "kolminkertainen kirjain"], d: ["2K", "kaksinkertainen kirjain"],
};
const LEVELS = { helppo: "helppo", keskitaso: "keskitaso", vaikea: "vaikea", paras: "paras siirto" };
const AI_DELAY = 700;
const BOTS_ONLY_DELAY = 3000; // kun botit pelaavat keskenään, siirtoja ehtii seurata

let gameId = null;
let state = null;
let hand = []; // telineen laatat: {id, tile, letter, row, col}; row on null telineessä
let selected = null;
let exchanging = null; // vaihtoon valittujen laattojen id:t
let busy = false;
let revealedTurn = null; // siirtolaskuri, jolla vuorossa oleva on nähnyt laattansa
let message = null;
let previewCount = 0;

// --- Palvelin ---

async function api(path, body) {
  const response = await fetch(path, body === undefined ? {} : {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  const data = await response.json();
  if (!response.ok) throw new Error(data.error);
  return data;
}

function errorText(error) {
  return error instanceof TypeError ? "Peli ei saa yhteyttä palvelimeen. Onko se käynnissä?" : error.message;
}

async function act(action, body = {}) {
  if (busy) return;
  busy = true;
  render();
  try {
    await receive(await api(`/api/games/${gameId}/${action}`, body));
  } catch (error) {
    message = { text: errorText(error), error: true };
  } finally {
    busy = false;
    render();
  }
}

async function receive(next) {
  setState(next);
  while (!state.finished && state.players[state.turn].level) {
    render();
    const id = gameId;
    await new Promise((resolve) => setTimeout(resolve, botsOnly() ? BOTS_ONLY_DELAY : AI_DELAY));
    if (id !== gameId) return;
    const after = await api(`/api/games/${id}/ai`, {});
    if (id !== gameId) return;
    setState(after);
  }
}

function setState(next) {
  const samePlayer = state && state.viewer === next.viewer;
  const order = samePlayer ? hand.map((t) => t.tile) : [];
  state = next;
  message = null;
  selected = null;
  exchanging = null;
  // Säilytetään pelaajan oma järjestys, uudet laatat loppuun.
  const rest = [...next.rack];
  const sorted = order.filter((tile) => {
    const index = rest.indexOf(tile);
    if (index >= 0) rest.splice(index, 1);
    return index >= 0;
  });
  hand = [...sorted, ...rest].map((tile, id) => ({ id, tile, letter: tile, row: null, col: null }));
}

// --- Laattojen siirtely ---

const botsOnly = () => state.players.every((p) => p.level);
const myTurn = () => !busy && !state.finished && state.viewer === state.turn && !curtainNeeded();
const pending = () => hand.filter((t) => t.row !== null);
const placements = () => pending().map((t) => ({
  row: t.row, col: t.col, letter: t.letter, blank: t.tile === BLANK,
}));

async function place(tile, row, col) {
  if (!myTurn() || exchanging || state.board[row][col]) return;
  if (hand.some((t) => t !== tile && t.row === row && t.col === col)) return;
  if (tile.tile === BLANK && tile.letter === BLANK) {
    const letter = await askLetter();
    if (!letter) return;
    tile.letter = letter;
  }
  Object.assign(tile, { row, col });
  selected = null;
  changed();
}

function recall(tile) {
  Object.assign(tile, { row: null, col: null, letter: tile.tile });
  selected = null;
  changed();
}

async function changed() {
  message = null;
  const count = ++previewCount;
  render();
  if (!pending().length) return;
  try {
    const result = await api(`/api/games/${gameId}/preview`, { placements: placements() });
    if (count !== previewCount || !pending().length) return;
    const words = (result.words || []).map(([word, points]) => `${word} ${points}`).join(", ");
    message = { text: result.ok ? `${words}. Yhteensä ${result.score} pistettä.` : result.message };
  } catch (error) {
    message = { text: errorText(error), error: true };
  }
  render();
}

/** Asettaa eniten pisteitä antavan siirron laudalle, mutta ei pelaa sitä. */
async function showBest() {
  if (!myTurn()) return;
  busy = true;
  render();
  let best;
  try {
    best = (await api(`/api/games/${gameId}/best`, {})).placements;
  } catch (error) {
    message = { text: errorText(error), error: true };
  } finally {
    busy = false;
    render();
  }
  if (!best) return;
  recallAll();
  for (const { row, col, letter, blank } of best) {
    const tile = hand.find((t) => t.row === null && t.tile === (blank ? BLANK : letter));
    Object.assign(tile, { row, col, letter });
  }
  selected = null;
  changed();
  if (!best.length) {
    message = { text: "Näillä laatoilla ei voi pelata mitään sanaa. Vaihda laattoja tai ohita vuoro." };
    render();
  }
}

function recallAll() {
  for (const tile of pending()) Object.assign(tile, { row: null, col: null, letter: tile.tile });
}

function askLetter() {
  const dialog = $("blank-dialog");
  dialog.returnValue = "";
  dialog.showModal();
  return new Promise((resolve) => {
    dialog.addEventListener("close", () => resolve(dialog.returnValue), { once: true });
  });
}

function confirmAction(title, yes) {
  const dialog = $("confirm-dialog");
  $("confirm-title").textContent = title;
  $("confirm-yes").textContent = yes;
  dialog.returnValue = "";
  dialog.showModal();
  return new Promise((resolve) => {
    dialog.addEventListener("close", () => resolve(dialog.returnValue === "yes"), { once: true });
  });
}

// --- Piirtäminen ---

function element(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

function tileElement(letter, blank, tag = "div") {
  const node = element(tag, blank ? "tile blank" : "tile", letter === BLANK ? "" : letter);
  const points = blank ? 0 : state.points[letter] || 0;
  if (points) node.append(element("small", "", points));
  node.setAttribute("aria-label", letter === BLANK ? "tyhjä laatta" : `${letter}, ${points} p`);
  return node;
}

function draggable(node, tile) {
  node.draggable = true;
  node.addEventListener("dragstart", (event) => {
    selected = tile.id;
    event.dataTransfer.setData("text/plain", String(tile.id));
    event.dataTransfer.effectAllowed = "move";
  });
}

function dropZone(node, onDrop) {
  node.addEventListener("dragover", (event) => { event.preventDefault(); node.classList.add("over"); });
  node.addEventListener("dragleave", () => node.classList.remove("over"));
  node.addEventListener("drop", (event) => {
    event.preventDefault();
    node.classList.remove("over");
    const tile = hand.find((t) => String(t.id) === event.dataTransfer.getData("text/plain"));
    if (tile && myTurn()) onDrop(tile);
  });
}

function latestCells() {
  const last = state.history.findLast((h) => h.type === "play" || h.type === "retracted");
  return new Set((last?.cells || []).map(String));
}

function renderBoard() {
  const board = $("board");
  const focused = document.activeElement?.dataset?.cell;
  const latest = latestCells();
  board.replaceChildren();
  for (let row = 0; row < 15; row++) {
    for (let col = 0; col < 15; col++) {
      const kind = state.layout[row][col];
      const [label, title] = SQUARES[kind] || ["", "tavallinen ruutu"];
      const square = element("button", `square s${kind === "." ? "" : kind}`);
      square.dataset.cell = `${row},${col}`;
      const where = `rivi ${row + 1}, sarake ${col + 1}`;
      const cell = state.board[row][col];
      const mine = hand.find((t) => t.row === row && t.col === col);
      if (cell) {
        const tile = tileElement(...cell);
        if (latest.has(`${row},${col}`)) tile.classList.add("latest");
        square.append(tile);
        square.setAttribute("aria-label", `${where}: ${cell[0]}`);
        square.tabIndex = -1;
      } else if (mine) {
        const tile = tileElement(mine.letter, mine.tile === BLANK);
        tile.classList.add("pending");
        draggable(tile, mine);
        square.append(tile);
        square.setAttribute("aria-label", `${where}: ${mine.letter}, palauta telineeseen`);
        square.onclick = () => myTurn() && recall(mine);
      } else {
        square.textContent = row === 7 && col === 7 ? "★" : label;
        square.title = title;
        square.setAttribute("aria-label", `${where}, ${title}`);
        if (selected !== null) square.classList.add("target");
        square.onclick = () => {
          const tile = hand.find((t) => t.id === selected);
          if (tile) place(tile, row, col);
        };
        dropZone(square, (tile) => place(tile, row, col));
      }
      board.append(square);
    }
  }
  if (focused) board.querySelector(`[data-cell="${focused}"]`)?.focus();
}

function renderRack() {
  const rack = $("rack");
  rack.replaceChildren();
  if (curtainNeeded()) return;
  for (const tile of hand.filter((t) => t.row === null)) {
    const node = tileElement(tile.tile, tile.tile === BLANK, "button");
    const chosen = exchanging ? exchanging.has(tile.id) : selected === tile.id;
    node.classList.toggle("selected", chosen);
    node.setAttribute("aria-pressed", chosen);
    node.disabled = !myTurn();
    node.onclick = () => {
      if (exchanging) {
        if (!exchanging.delete(tile.id)) exchanging.add(tile.id);
      } else {
        selected = chosen ? null : tile.id;
      }
      render();
    };
    if (!exchanging && myTurn()) draggable(node, tile);
    rack.append(node);
  }
}

function statusMessage() {
  if (message) return message;
  const names = state.players.map((p) => p.name);
  if (state.finished) {
    const winners = state.winners.map((i) => names[i]).join(" ja ");
    return { text: state.winners.length > 1 ? `Peli päättyi tasan: ${winners}.` : `Peli päättyi. Voittaja on ${winners}!` };
  }
  if (state.players[state.turn].level) return { text: `${names[state.turn]} miettii...` };
  if (exchanging) return { text: "Valitse telineestä laatat, jotka haluat vaihtaa." };
  const last = state.history.at(-1);
  if (last.type.startsWith("challenge")) return { text: `${describe(last)} Vuorossa ${names[state.turn]}.` };
  return { text: `Vuorossa ${names[state.turn]}. Valitse laatta ja sitten ruutu, tai raahaa.` };
}

function describe(entry) {
  const name = state.players[entry.player]?.name;
  const words = (entry.words || []).map((w) => (Array.isArray(w) ? w[0] : w)).join(", ");
  switch (entry.type) {
    case "start": {
      const draws = entry.draws.map((tile, i) => `${state.players[i].name} ${tile === BLANK ? "tyhjä" : tile}`);
      return `Aloitusnosto: ${draws.join(", ")}. ${name} aloittaa.`;
    }
    case "play": return `${name}: ${words}, ${entry.score} p${entry.bingo ? " (sis. 50 p lisää seitsemästä laatasta)" : ""}`;
    case "exchange": return `${name} vaihtoi laattoja: ${entry.count}.`;
    case "pass": return `${name} ohitti vuoron.`;
    case "retracted": return `${name}: ${words}, peruttu.`;
    case "challenge_won": return `${name} haasti onnistuneesti. Ei sanalistalla: ${words}.`;
    case "challenge_failed": return `${name} haasti, mutta sanat ovat sanalistalla.`;
    case "end": return "Loppupisteet: " + entry.adjustments
      .map((n, i) => `${state.players[i].name} ${n > 0 ? "+" : n < 0 ? "−" : ""}${Math.abs(n)}`).join(", ") + ".";
  }
  return "";
}

function canChallenge() {
  if (!state.challengeable || busy) return false;
  const mover = state.history.findLast((h) => h.type === "play").player;
  if (state.finished) return state.players.some((p, i) => !p.level && i !== mover);
  return !state.players[state.turn].level && !curtainNeeded();
}

function render() {
  if (!state) return;
  renderBoard();
  renderRack();

  const status = statusMessage();
  $("status").textContent = status.text;
  $("status").classList.toggle("error", Boolean(status.error));

  const active = myTurn();
  $("rack").hidden = botsOnly();
  $("actions").hidden = botsOnly() || Boolean(exchanging) || state.finished && !canChallenge();
  $("exchange-actions").hidden = !exchanging;
  $("play").disabled = !active || !pending().length;
  $("recall").disabled = !active || !pending().length;
  $("best").disabled = !active;
  $("shuffle").disabled = !active;
  $("exchange").disabled = !active || !state.canExchange;
  $("exchange").title = state.canExchange ? "" : "Pussissa pitää olla vähintään 7 laattaa";
  $("pass").disabled = !active;
  $("challenge").hidden = !state.challengeMode;
  $("challenge").disabled = !canChallenge();
  $("exchange-confirm").disabled = !exchanging?.size;

  $("scores").replaceChildren(...state.players.map((player, i) => {
    const active = state.finished ? state.winners.includes(i) : i === state.turn;
    const row = element("div", active ? "player active" : "player");
    const left = state.finished && player.rack.length
      ? `jäi: ${player.rack.map((t) => (t === BLANK ? "tyhjä" : t)).join(" ")}`
      : `laattoja ${player.tiles}`;
    row.append(
      element("span", "name", player.name),
      element("span", "score", player.score),
      element("span", "info", player.level ? `tietokone, ${LEVELS[player.level]}; ${left}` : left),
    );
    return row;
  }));
  $("bag").textContent = `Pussissa laattoja: ${state.bag}`;
  $("log").replaceChildren(...state.history.map((entry) => element("li", "", describe(entry))).reverse());
  showCurtain();
}

// --- Vuoron vaihto samalla koneella ---

function curtainNeeded() {
  const humans = state.players.filter((p) => !p.level).length;
  return humans > 1 && !state.finished && state.viewer === state.turn
    && revealedTurn !== `${gameId}:${state.turn}:${state.history.length}`;
}

function showCurtain() {
  const curtain = $("curtain");
  if (curtainNeeded() && !busy) {
    $("curtain-title").textContent = `Vuorossa ${state.players[state.turn].name}`;
    if (!curtain.open) curtain.showModal();
  } else if (curtain.open) {
    curtain.close();
  }
}

// --- Aloitus ---

function addPlayerRow(name, level = "") {
  const row = element("div", "player-row");
  const input = element("input");
  input.value = name;
  input.maxLength = 20;
  input.required = true;
  input.setAttribute("aria-label", "Pelaajan nimi");
  const select = element("select");
  select.setAttribute("aria-label", "Pelaajan tyyppi");
  select.append(new Option("Ihminen", ""));
  for (const key of Object.keys(LEVELS)) select.append(new Option(`Tietokone, ${LEVELS[key]}`, key));
  select.value = level;
  const remove = element("button", "quiet", "×");
  remove.type = "button";
  remove.setAttribute("aria-label", "Poista pelaaja");
  remove.onclick = () => { row.remove(); updateRows(); };
  row.append(input, select, remove);
  $("player-rows").append(row);
  updateRows();
}

function updateRows() {
  const rows = [...$("player-rows").children];
  $("add-player").hidden = rows.length >= 4;
  for (const row of rows) row.lastChild.disabled = rows.length <= 2;
}

function showSetup() {
  gameId = null;
  state = null;
  localStorage.removeItem("scrabble-game");
  $("game").hidden = true;
  $("setup").hidden = false;
}

async function openGame(data) {
  gameId = data.id;
  state = null;
  hand = [];
  localStorage.setItem("scrabble-game", gameId);
  $("setup").hidden = true;
  $("game").hidden = false;
  busy = true;
  try {
    await receive(data);
  } catch (error) {
    message = { text: errorText(error), error: true };
  } finally {
    busy = false;
    render();
  }
}

$("setup-form").onsubmit = async (event) => {
  event.preventDefault();
  $("setup-error").textContent = "";
  const players = [...$("player-rows").children].map((row) => ({
    name: row.children[0].value, level: row.children[1].value || null,
  }));
  const challenge = new FormData(event.target).get("mode") === "challenge";
  let data;
  try {
    data = await api("/api/games", { players, challenge });
  } catch (error) {
    $("setup-error").textContent = errorText(error);
    return;
  }
  openGame(data);
};

$("add-player").onclick = () => addPlayerRow(`Pelaaja ${$("player-rows").children.length + 1}`);
$("play").onclick = () => act("play", { placements: placements() });
$("recall").onclick = () => { recallAll(); changed(); };
$("best").onclick = showBest;
$("shuffle").onclick = () => {
  for (let i = hand.length - 1; i > 0; i--) {
    const j = Math.floor(Math.random() * (i + 1));
    [hand[i], hand[j]] = [hand[j], hand[i]];
  }
  render();
};
$("exchange").onclick = () => {
  $("recall").onclick();
  selected = null;
  exchanging = new Set();
  render();
};
$("exchange-cancel").onclick = () => { exchanging = null; render(); };
$("exchange-confirm").onclick = () => act("exchange", {
  tiles: hand.filter((t) => exchanging.has(t.id)).map((t) => t.tile),
});
$("pass").onclick = async () => {
  if (await confirmAction("Ohitetaanko vuoro?", "Ohita vuoro")) act("pass");
};
$("challenge").onclick = () => act("challenge");
$("new-game").onclick = async () => {
  if (state.finished || await confirmAction("Lopetetaanko tämä peli?", "Aloita uusi")) showSetup();
};
$("curtain").oncancel = (event) => event.preventDefault();
$("curtain-ready").onclick = () => {
  revealedTurn = `${gameId}:${state.turn}:${state.history.length}`;
  render();
};
$("confirm-yes").onclick = () => $("confirm-dialog").close("yes");
$("confirm-no").onclick = () => $("confirm-dialog").close("");
for (const letter of LETTERS) {
  const button = element("button", "", letter);
  button.onclick = () => $("blank-dialog").close(letter);
  $("blank-letters").append(button);
}
dropZone($("rack"), (tile) => recall(tile));

// --- Teema: tumma on oletus, valinta muistetaan ---

const root = document.documentElement;

function labelTheme() {
  const label = root.dataset.theme === "light" ? "Vaihda tummaan teemaan" : "Vaihda vaaleaan teemaan";
  $("theme").title = label;
  $("theme").setAttribute("aria-label", label);
}

$("theme").onclick = () => {
  root.dataset.theme = root.dataset.theme === "light" ? "dark" : "light";
  localStorage.setItem("theme", root.dataset.theme);
  labelTheme();
};
labelTheme();
$("theme").hidden = false;

addPlayerRow("Pelaaja 1");
addPlayerRow("Tietokone", "keskitaso");
(async () => {
  const saved = localStorage.getItem("scrabble-game");
  if (saved) {
    try {
      return openGame(await api(`/api/games/${saved}`));
    } catch { /* peliä ei enää ole */ }
  }
  showSetup();
})();
