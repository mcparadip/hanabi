const state = {
  game: null,
};

const colorClass = {
  White: "white",
  Yellow: "yellow",
  Green: "green",
  Blue: "blue",
  Red: "red",
};

const setup = document.querySelector("#setup");
const gameView = document.querySelector("#game");
const playerCount = document.querySelector("#player-count");
const playerNameFields = document.querySelector("#player-name-fields");
const setupError = document.querySelector("#setup-error");
const actionError = document.querySelector("#action-error");

function createNameFields() {
  const count = Number(playerCount.value);
  playerNameFields.replaceChildren();
  for (let index = 0; index < count; index += 1) {
    const label = document.createElement("label");
    label.textContent = `Player ${index + 1}`;
    const input = document.createElement("input");
    input.name = "playerName";
    input.required = true;
    input.value = `Player ${index + 1}`;
    label.append(input);
    playerNameFields.append(label);
  }
}

async function request(path, payload) {
  const response = await fetch(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  const data = await response.json();
  if (!response.ok) {
    throw new Error(data.error || "Something went wrong.");
  }
  return data;
}

function setGame(game) {
  state.game = game;
  setup.classList.add("hidden");
  gameView.classList.remove("hidden");
  render();
}

function cardElement(card, label) {
  const cardNode = document.createElement("span");
  cardNode.className = `card ${card ? colorClass[card.color] : "hidden-card"}`;
  cardNode.textContent = label;
  return cardNode;
}

function formatKnowledge(knowledge) {
  const facts = [];
  if (knowledge.positiveColor) {
    facts.push(`is ${knowledge.positiveColor}`);
  } else if (knowledge.negativeColors.length) {
    facts.push(`not ${knowledge.negativeColors.join(", ")}`);
  }
  if (knowledge.positiveRank) {
    facts.push(`is ${knowledge.positiveRank}`);
  } else if (knowledge.negativeRanks.length) {
    facts.push(`not ${knowledge.negativeRanks.join(", ")}`);
  }
  return facts.length ? facts.join(" · ") : "unknown";
}

function render() {
  const game = state.game;
  document.querySelector("#turn").textContent = game.turn;
  document.querySelector("#current-player-name").textContent = game.currentPlayerName;
  document.querySelector("#score").textContent = `${game.score}/25`;
  document.querySelector("#deck-count").textContent = game.deckCount;
  document.querySelector("#hints").textContent = `${game.hints}/${game.maxHints}`;
  document.querySelector("#fuses").textContent = `${game.fuses}/${game.maxFuses}`;

  const finalRound = document.querySelector("#final-round");
  finalRound.classList.toggle("hidden", game.finalTurnsRemaining === null);
  finalRound.textContent = `Final round: ${game.finalTurnsRemaining} turn(s) remaining.`;

  renderFireworks();
  renderDiscardPile();
  renderPlayers();
  renderActions();
  renderLastResult();
  renderGameOver();
}

function renderFireworks() {
  const fireworks = document.querySelector("#fireworks");
  fireworks.replaceChildren();
  for (const [color, topRank] of Object.entries(state.game.fireworks)) {
    const row = document.createElement("div");
    row.className = "firework-row";
    row.append(cardElement({ color }, color[0]));
    const ranks = document.createElement("div");
    ranks.className = "rank-track";
    for (let rank = 1; rank <= 5; rank += 1) {
      const rankNode = document.createElement("span");
      rankNode.className = rank <= topRank ? "rank filled" : "rank";
      rankNode.textContent = rank;
      ranks.append(rankNode);
    }
    row.append(ranks);
    fireworks.append(row);
  }
}

function renderDiscardPile() {
  const discardPile = document.querySelector("#discard-pile");
  discardPile.replaceChildren();
  if (!state.game.discardPile.length) {
    discardPile.textContent = "No discards yet.";
    return;
  }
  for (const card of state.game.discardPile) {
    discardPile.append(cardElement(card, card.short));
  }
}

function renderPlayers() {
  const players = document.querySelector("#players");
  players.replaceChildren();
  for (const player of state.game.players) {
    const panel = document.createElement("article");
    panel.className = player.isCurrent ? "player current" : "player";
    const heading = document.createElement("h4");
    heading.textContent = `${player.name}${player.isCurrent ? " — current turn" : ""}`;
    panel.append(heading);

    const hand = document.createElement("div");
    hand.className = "hand";
    for (const handCard of player.hand) {
      const wrapper = document.createElement("div");
      wrapper.className = "hand-card";
      wrapper.append(cardElement(handCard.card, handCard.card ? handCard.card.short : "?"));
      const meta = document.createElement("small");
      meta.textContent = `Card ${handCard.index + 1}: ${formatKnowledge(handCard.knowledge)}`;
      wrapper.append(meta);
      hand.append(wrapper);
    }
    panel.append(hand);
    players.append(panel);
  }
}

function renderActions() {
  const game = state.game;
  const currentPlayer = game.players[game.currentPlayer];
  fillCardSelect("#play-card", currentPlayer.hand);
  fillCardSelect("#discard-card", currentPlayer.hand);
  document.querySelector("#discard-form button").disabled = !game.canDiscard;
  document.querySelector("#hint-form button").disabled = !game.canGiveHint;

  const hintPlayer = document.querySelector("#hint-player");
  hintPlayer.replaceChildren();
  for (const player of game.players.filter((candidate) => !candidate.isCurrent)) {
    const option = document.createElement("option");
    option.value = player.index;
    option.textContent = player.name;
    hintPlayer.append(option);
  }
  fillHintValues();
}

function fillCardSelect(selector, hand) {
  const select = document.querySelector(selector);
  select.replaceChildren();
  for (const handCard of hand) {
    const option = document.createElement("option");
    option.value = handCard.index;
    option.textContent = `Card ${handCard.index + 1} (${formatKnowledge(handCard.knowledge)})`;
    select.append(option);
  }
}

function fillHintValues() {
  const hintPlayer = document.querySelector("#hint-player");
  const hintValue = document.querySelector("#hint-value");
  hintValue.replaceChildren();
  const hints = state.game.validHints[hintPlayer.value];
  if (!hints) {
    return;
  }
  for (const color of hints.colors) {
    const option = document.createElement("option");
    option.value = `hint_color:${color}`;
    option.textContent = `Color: ${color}`;
    hintValue.append(option);
  }
  for (const rank of hints.ranks) {
    const option = document.createElement("option");
    option.value = `hint_rank:${rank}`;
    option.textContent = `Rank: ${rank}`;
    hintValue.append(option);
  }
}

function renderLastResult() {
  const toast = document.querySelector("#last-result");
  const result = state.game.lastResult;
  toast.classList.toggle("hidden", !result);
  if (!result) {
    return;
  }

  let message = "";
  if (result.type === "play") {
    message = result.playSuccessful
      ? `${result.actorName} played ${result.playedCard.short} successfully.`
      : `${result.actorName} misplayed ${result.playedCard.short} and lost a fuse.`;
    if (result.bonusHint) {
      message += " A completed firework restored one hint.";
    }
  } else if (result.type === "discard") {
    message = `${result.actorName} discarded ${result.discardedCard.short} and restored one hint.`;
  } else {
    const cards = result.hintCardsTouched.map((index) => index + 1).join(", ");
    message = `${result.actorName} told ${result.targetName}: ${result.hintValue} touches card ${cards}.`;
  }
  toast.textContent = message;
}

function renderGameOver() {
  const gameOver = document.querySelector("#game-over");
  document.querySelector("#actions").classList.toggle("hidden", state.game.gameOver);
  gameOver.classList.toggle("hidden", !state.game.gameOver);
  if (!state.game.gameOver) {
    return;
  }
  const reason = state.game.gameOverReason === "fuse_out" ? "All fuses were lost." : "The show is complete.";
  document.querySelector("#game-over-title").textContent = `${state.game.score}/25`;
  document.querySelector("#game-over-message").textContent = `${reason} ${state.game.scoreMessage}`;
}

async function submitAction(action) {
  actionError.textContent = "";
  try {
    const data = await request("/api/action", { gameId: state.game.id, action });
    setGame(data.game);
  } catch (error) {
    actionError.textContent = error.message;
  }
}

document.querySelector("#new-game-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  setupError.textContent = "";
  const playerNames = [...document.querySelectorAll("input[name='playerName']")].map((input) => input.value);
  try {
    const data = await request("/api/games", {
      playerNames,
      seed: document.querySelector("#seed").value,
    });
    setGame(data.game);
  } catch (error) {
    setupError.textContent = error.message;
  }
});

document.querySelector("#play-form").addEventListener("submit", (event) => {
  event.preventDefault();
  submitAction({ type: "play", cardIndex: Number(document.querySelector("#play-card").value) });
});

document.querySelector("#discard-form").addEventListener("submit", (event) => {
  event.preventDefault();
  submitAction({ type: "discard", cardIndex: Number(document.querySelector("#discard-card").value) });
});

document.querySelector("#hint-form").addEventListener("submit", (event) => {
  event.preventDefault();
  const [type, value] = document.querySelector("#hint-value").value.split(":");
  const action = { type, targetPlayer: Number(document.querySelector("#hint-player").value) };
  if (type === "hint_color") {
    action.color = value;
  } else {
    action.rank = Number(value);
  }
  submitAction(action);
});

document.querySelector("#hint-player").addEventListener("change", fillHintValues);

document.querySelector("#new-game-button").addEventListener("click", () => {
  gameView.classList.add("hidden");
  setup.classList.remove("hidden");
});

document.querySelector("#play-again-button").addEventListener("click", () => {
  gameView.classList.add("hidden");
  setup.classList.remove("hidden");
});

playerCount.addEventListener("change", createNameFields);
createNameFields();
