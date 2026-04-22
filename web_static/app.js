const setup = document.querySelector("#setup");
const game = document.querySelector("#game");
const board = document.querySelector("#board");
const handoff = document.querySelector("#handoff");
const newGameForm = document.querySelector("#new-game-form");
const numPlayersSelect = document.querySelector("#num-players");
const playerNames = document.querySelector("#player-names");
const seedInput = document.querySelector("#seed");
const actionError = document.querySelector("#action-error");
const hintForm = document.querySelector("#hint-form");
const hintType = document.querySelector("#hint-type");
const hintColorLabel = document.querySelector("#hint-color-label");
const hintRankLabel = document.querySelector("#hint-rank-label");

let state = null;
let revealedPlayer = null;

function tokenString(count, max, filled, empty) {
  return Array.from({ length: max }, (_, index) => index < count ? filled : empty).join("");
}

function renderNameInputs() {
  const count = Number(numPlayersSelect.value);
  playerNames.replaceChildren();
  for (let index = 0; index < count; index += 1) {
    const label = document.createElement("label");
    label.textContent = `Player ${index + 1}`;
    const input = document.createElement("input");
    input.name = "player-name";
    input.required = true;
    input.value = `Player ${index + 1}`;
    label.append(input);
    playerNames.append(label);
  }
}

function cardElement(card) {
  const cardNode = document.createElement("span");
  cardNode.className = `card color-${card.color_key}`;
  cardNode.textContent = card.short;
  cardNode.title = `${card.color} ${card.rank}`;
  return cardNode;
}

function showError(message) {
  actionError.textContent = message;
  actionError.classList.toggle("hidden", !message);
}

async function postJson(url, payload) {
  const response = await fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  const data = await response.json();
  if (!response.ok) {
    if (data.state) {
      state = data.state;
      render();
    }
    throw new Error(data.error || "Request failed.");
  }
  return data;
}

async function loadState() {
  const response = await fetch("/api/state");
  state = await response.json();
  render();
}

async function submitAction(payload) {
  showError("");
  try {
    const data = await postJson("/api/action", payload);
    state = data.state;
    revealedPlayer = null;
    render();
  } catch (error) {
    showError(error.message);
  }
}

function renderSetup() {
  setup.classList.toggle("hidden", state && state.started);
  game.classList.toggle("hidden", !state || !state.started);
}

function renderHandoff() {
  const needsHandoff = state && state.started && revealedPlayer !== state.current_player && !state.game_over;
  handoff.classList.toggle("hidden", !needsHandoff);
  board.classList.toggle("hidden", Boolean(needsHandoff));
  if (needsHandoff) {
    document.querySelector("#handoff-player").textContent = state.current_player_name;
  }
}

function renderStatus() {
  document.querySelector("#turn-number").textContent = state.turn;
  document.querySelector("#current-player").textContent = `${state.current_player_name}'s turn`;
  document.querySelector("#score").textContent = state.score;
  document.querySelector("#hints").textContent = tokenString(state.hints, state.max_hints, "★", "☆");
  document.querySelector("#fuses").textContent = tokenString(state.fuses, state.max_fuses, "●", "○");
  document.querySelector("#deck-count").textContent = state.deck_count;

  const finalRound = document.querySelector("#final-round");
  const showFinalRound = state.final_turns_remaining !== null;
  finalRound.classList.toggle("hidden", !showFinalRound);
  if (showFinalRound) {
    finalRound.textContent = `${state.final_turns_remaining} final turn(s) left`;
  }

  const gameOver = document.querySelector("#game-over");
  gameOver.classList.toggle("hidden", !state.game_over);
  if (state.game_over) {
    gameOver.innerHTML = `
      <p class="eyebrow">Game over</p>
      <h2>Final score: ${state.score}/25</h2>
      <p>${state.score_tier}</p>
    `;
  }
}

function renderFireworks() {
  const fireworks = document.querySelector("#fireworks");
  fireworks.replaceChildren();
  for (const firework of state.fireworks) {
    const section = document.createElement("article");
    section.className = "firework";
    section.innerHTML = `<h3>${firework.color}<span>${firework.rank}/5</span></h3>`;
    const slots = document.createElement("div");
    slots.className = "slots";
    for (const slot of firework.slots) {
      const slotNode = document.createElement("span");
      slotNode.className = `slot ${slot.played ? `played color-${firework.color_key}` : ""}`;
      slotNode.textContent = slot.rank;
      slots.append(slotNode);
    }
    section.append(slots);
    fireworks.append(section);
  }
}

function renderHands() {
  const hands = document.querySelector("#hands");
  hands.replaceChildren();
  for (const hand of state.hands) {
    const section = document.createElement("article");
    section.className = `player-card ${hand.is_current ? "current-player-card" : ""}`;
    section.innerHTML = `<h3>${hand.name}<span>P${hand.player_index + 1}</span></h3>`;

    if (hand.is_current) {
      const list = document.createElement("ul");
      list.className = "knowledge-list";
      hand.knowledge.forEach((knowledge, index) => {
        const item = document.createElement("li");
        item.innerHTML = `<strong>Card ${index + 1}</strong><br><span class="muted">${knowledge.summary}</span>`;
        list.append(item);
      });
      section.append(list);
    } else {
      const cards = document.createElement("div");
      cards.className = "cards";
      for (const card of hand.cards) {
        cards.append(cardElement(card));
      }
      section.append(cards);
    }
    hands.append(section);
  }
}

function renderButtons() {
  const currentHand = state.hands.find((hand) => hand.is_current);
  const playButtons = document.querySelector("#play-buttons");
  const discardButtons = document.querySelector("#discard-buttons");
  playButtons.replaceChildren();
  discardButtons.replaceChildren();

  for (let index = 0; index < currentHand.hand_size; index += 1) {
    const playButton = document.createElement("button");
    playButton.type = "button";
    playButton.textContent = `Play card ${index + 1}`;
    playButton.disabled = state.game_over;
    playButton.addEventListener("click", () => submitAction({ action_type: "play", card_index: index }));
    playButtons.append(playButton);

    const discardButton = document.createElement("button");
    discardButton.type = "button";
    discardButton.textContent = `Discard card ${index + 1}`;
    discardButton.disabled = state.game_over || !state.can_discard;
    discardButton.addEventListener("click", () => submitAction({ action_type: "discard", card_index: index }));
    discardButtons.append(discardButton);
  }
}

function renderHints() {
  const target = document.querySelector("#hint-target");
  const color = document.querySelector("#hint-color");
  const rank = document.querySelector("#hint-rank");
  const selectedTarget = target.value;
  target.replaceChildren();

  for (const hand of state.hands.filter((hand) => !hand.is_current)) {
    const option = document.createElement("option");
    option.value = hand.player_index;
    option.textContent = hand.name;
    target.append(option);
  }
  if (selectedTarget && Array.from(target.options).some((option) => option.value === selectedTarget)) {
    target.value = selectedTarget;
  }

  renderHintValues();
  hintForm.querySelectorAll("select, button").forEach((element) => {
    element.disabled = state.game_over || !state.can_give_hint;
  });
}

function renderHintValues() {
  const target = document.querySelector("#hint-target");
  const color = document.querySelector("#hint-color");
  const rank = document.querySelector("#hint-rank");
  color.replaceChildren();
  rank.replaceChildren();

  const targetHand = state.hands.find((hand) => hand.player_index === Number(target.value));
  const colors = new Set();
  const ranks = new Set();
  for (const card of targetHand ? targetHand.cards : []) {
    colors.add(card.color);
    ranks.add(card.rank);
  }

  for (const colorName of Array.from(colors).sort()) {
    const option = document.createElement("option");
    option.value = colorName;
    option.textContent = colorName;
    color.append(option);
  }

  for (const rankValue of Array.from(ranks).sort()) {
    const option = document.createElement("option");
    option.value = rankValue;
    option.textContent = rankValue;
    rank.append(option);
  }
}

function renderDiscardPile() {
  const discardPile = document.querySelector("#discard-pile");
  discardPile.replaceChildren();
  let hasCards = false;
  for (const group of state.discard_groups) {
    if (group.cards.length === 0) {
      continue;
    }
    hasCards = true;
    const row = document.createElement("div");
    row.className = "discard-row";
    row.append(`${group.color}: `);
    for (const card of group.cards) {
      row.append(cardElement(card));
    }
    discardPile.append(row);
  }
  if (!hasCards) {
    discardPile.innerHTML = '<p class="muted">No discarded cards yet.</p>';
  }
}

function renderLog() {
  const log = document.querySelector("#log");
  log.replaceChildren();
  for (const entry of state.log.slice().reverse()) {
    const item = document.createElement("li");
    item.textContent = entry;
    log.append(item);
  }
}

function render() {
  renderSetup();
  if (!state || !state.started) {
    return;
  }
  renderHandoff();
  renderStatus();
  renderFireworks();
  renderHands();
  renderButtons();
  renderHints();
  renderDiscardPile();
  renderLog();
}

numPlayersSelect.addEventListener("change", renderNameInputs);

newGameForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  const names = Array.from(document.querySelectorAll("input[name='player-name']")).map((input) => input.value);
  const seed = seedInput.value === "" ? null : Number(seedInput.value);
  try {
    const data = await postJson("/api/new", {
      num_players: Number(numPlayersSelect.value),
      player_names: names,
      seed,
    });
    state = data.state;
    revealedPlayer = null;
    render();
  } catch (error) {
    alert(error.message);
  }
});

document.querySelector("#new-game-button").addEventListener("click", () => {
  revealedPlayer = null;
  state = { started: false };
  render();
});

document.querySelector("#reveal-turn").addEventListener("click", () => {
  revealedPlayer = state.current_player;
  render();
});

hintType.addEventListener("change", () => {
  const isColor = hintType.value === "hint_color";
  hintColorLabel.classList.toggle("hidden", !isColor);
  hintRankLabel.classList.toggle("hidden", isColor);
});

document.querySelector("#hint-target").addEventListener("change", renderHintValues);

hintForm.addEventListener("submit", (event) => {
  event.preventDefault();
  const actionType = hintType.value;
  const payload = {
    action_type: actionType,
    target_player: Number(document.querySelector("#hint-target").value),
  };
  if (actionType === "hint_color") {
    payload.color = document.querySelector("#hint-color").value;
  } else {
    payload.rank = Number(document.querySelector("#hint-rank").value);
  }
  submitAction(payload);
});

renderNameInputs();
loadState();
