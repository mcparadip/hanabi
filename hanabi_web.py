"""Browser-based Hanabi UI using the standard library only."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Optional
from urllib.parse import urlparse

from hanabi_engine import (
    Action,
    ActionResult,
    ActionType,
    ALL_COLORS,
    ALL_RANKS,
    Card,
    Color,
    GameOverReason,
    GameState,
    HintKnowledge,
    MAX_FUSES,
    MAX_HINTS,
)


ROOT = Path(__file__).parent
STATIC_DIR = ROOT / "web_static"
DEFAULT_PORT = 8000


@dataclass
class WebGame:
    state: GameState
    player_names: list[str]
    log: list[str] = field(default_factory=list)


current_game: Optional[WebGame] = None


def format_card(card: Card) -> dict[str, object]:
    return {
        "color": card.color.value,
        "color_key": card.color.name.lower(),
        "rank": card.rank,
        "short": f"{card.color.value[0]}{card.rank}",
    }


def format_knowledge(knowledge: HintKnowledge) -> dict[str, object]:
    positive_color = knowledge.positive_color.value if knowledge.positive_color else None
    positive_rank = knowledge.positive_rank
    negative_colors = sorted(color.value for color in knowledge.negative_colors)
    negative_ranks = sorted(knowledge.negative_ranks)

    parts: list[str] = []
    if positive_color:
        parts.append(f"IS {positive_color}")
    elif negative_colors:
        parts.append("NOT " + ", ".join(negative_colors))

    if positive_rank:
        parts.append(f"IS {positive_rank}")
    elif negative_ranks:
        parts.append("NOT " + ", ".join(str(rank) for rank in negative_ranks))

    return {
        "positive_color": positive_color,
        "positive_rank": positive_rank,
        "negative_colors": negative_colors,
        "negative_ranks": negative_ranks,
        "summary": " | ".join(parts) if parts else "???",
    }


def score_tier(score: int) -> str:
    tiers = [
        (0, "Oh dear... the crowd boos."),
        (6, "Mediocre — a few sparklers at best."),
        (11, "Honorable — a decent show!"),
        (16, "Excellent — the crowd cheers!"),
        (21, "Amazing — a spectacular display!"),
        (24, "Extraordinary — standing ovation!"),
        (25, "Legendary! A perfect fireworks show!"),
    ]
    result = tiers[0][1]
    for threshold, message in tiers:
        if score >= threshold:
            result = message
    return result


def serialize_game(game: WebGame) -> dict[str, object]:
    gs = game.state
    current_player = gs.current_player
    public_hands: list[dict[str, object]] = []
    for player_index, hand in enumerate(gs.hands):
        is_current = player_index == current_player
        public_hands.append(
            {
                "player_index": player_index,
                "name": game.player_names[player_index],
                "is_current": is_current,
                "cards": [format_card(card) for card in hand] if not is_current else [],
                "knowledge": [format_knowledge(knowledge) for knowledge in gs.knowledge[player_index]],
                "hand_size": len(hand),
            }
        )

    fireworks = [
        {
            "color": color.value,
            "color_key": color.name.lower(),
            "rank": gs.fireworks[color],
            "slots": [
                {"rank": rank, "played": rank <= gs.fireworks[color]}
                for rank in ALL_RANKS
            ],
        }
        for color in ALL_COLORS
    ]

    discard_groups = [
        {
            "color": color.value,
            "color_key": color.name.lower(),
            "cards": [
                format_card(card)
                for card in sorted(
                    (card for card in gs.discard_pile if card.color == color),
                    key=lambda discard: discard.rank,
                )
            ],
        }
        for color in ALL_COLORS
    ]

    effective_score = 0 if gs.game_over_reason == GameOverReason.FUSE_OUT else gs.score()
    return {
        "started": True,
        "turn": gs.turns_played + 1,
        "current_player": current_player,
        "current_player_name": game.player_names[current_player],
        "player_names": game.player_names,
        "num_players": gs.num_players,
        "hints": gs.hints,
        "max_hints": MAX_HINTS,
        "fuses": gs.fuses,
        "max_fuses": MAX_FUSES,
        "deck_count": len(gs.deck),
        "score": effective_score,
        "raw_score": gs.score(),
        "score_tier": score_tier(effective_score),
        "fireworks": fireworks,
        "discard_groups": discard_groups,
        "hands": public_hands,
        "final_turns_remaining": gs.final_turns_remaining,
        "game_over": gs.game_over,
        "game_over_reason": gs.game_over_reason.value if gs.game_over_reason else None,
        "can_discard": gs.can_discard() and not gs.game_over,
        "can_give_hint": gs.can_give_hint() and not gs.game_over,
        "log": game.log[-20:],
    }


def serialize_empty_state() -> dict[str, object]:
    return {"started": False}


def require_int(payload: dict[str, object], key: str) -> int:
    value = payload.get(key)
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"'{key}' must be an integer.")
    return value


def require_str(payload: dict[str, object], key: str) -> str:
    value = payload.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"'{key}' must be a non-empty string.")
    return value.strip()


def build_action(payload: dict[str, object]) -> Action:
    action_type = require_str(payload, "action_type")
    if action_type == "play":
        return Action(ActionType.PLAY, card_index=require_int(payload, "card_index"))
    if action_type == "discard":
        return Action(ActionType.DISCARD, card_index=require_int(payload, "card_index"))
    if action_type == "hint_color":
        color_value = require_str(payload, "color")
        try:
            color = Color(color_value)
        except ValueError as exc:
            raise ValueError("Unknown hint color.") from exc
        return Action(
            ActionType.HINT_COLOR,
            target_player=require_int(payload, "target_player"),
            color=color,
        )
    if action_type == "hint_rank":
        return Action(
            ActionType.HINT_RANK,
            target_player=require_int(payload, "target_player"),
            rank=require_int(payload, "rank"),
        )
    raise ValueError("Unknown action type.")


def summarize_result(result: ActionResult, actor_name: str, target_name: Optional[str]) -> str:
    action = result.action
    if action.action_type == ActionType.PLAY:
        assert result.played_card is not None
        card = f"{result.played_card.color.value[0]}{result.played_card.rank}"
        if result.play_successful:
            suffix = " and recovered a hint token" if result.bonus_hint else ""
            return f"{actor_name} played {card} successfully{suffix}."
        return f"{actor_name} misplayed {card} and lost a fuse."

    if action.action_type == ActionType.DISCARD:
        assert result.discarded_card is not None
        card = f"{result.discarded_card.color.value[0]}{result.discarded_card.rank}"
        return f"{actor_name} discarded {card} and recovered a hint token."

    touched = ", ".join(str(index + 1) for index in (result.hint_cards_touched or []))
    positions = touched if touched else "no cards"
    target = target_name or "another player"
    if action.action_type == ActionType.HINT_COLOR:
        assert action.color is not None
        return f'{actor_name} told {target} about "{action.color.value}" cards: {positions}.'

    assert action.rank is not None
    return f'{actor_name} told {target} about "{action.rank}" cards: {positions}.'


def start_game(payload: dict[str, object]) -> WebGame:
    num_players = require_int(payload, "num_players")
    names_value = payload.get("player_names")
    if not isinstance(names_value, list):
        raise ValueError("'player_names' must be a list.")

    player_names: list[str] = []
    for index, name_value in enumerate(names_value):
        if not isinstance(name_value, str) or not name_value.strip():
            raise ValueError(f"Player {index + 1} needs a name.")
        player_names.append(name_value.strip())

    if len(player_names) != num_players:
        raise ValueError("Player count does not match the names list.")

    seed_value = payload.get("seed")
    if seed_value is None or seed_value == "":
        seed = None
    elif isinstance(seed_value, bool) or not isinstance(seed_value, int):
        raise ValueError("'seed' must be an integer when provided.")
    else:
        seed = seed_value

    game = WebGame(GameState(num_players, seed=seed), player_names)
    game.log.append(
        f"New {num_players}-player game started. {player_names[0]} takes the first turn."
    )
    return game


class HanabiRequestHandler(BaseHTTPRequestHandler):
    server_version = "HanabiWeb/1.0"

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path == "/api/state":
            self.send_json(serialize_empty_state() if current_game is None else serialize_game(current_game))
            return

        path = "index.html" if parsed.path in ("", "/") else parsed.path.lstrip("/")
        self.send_static_file(path)

    def do_POST(self) -> None:
        parsed = urlparse(self.path)
        try:
            payload = self.read_json_payload()
            if parsed.path == "/api/new":
                self.handle_new_game(payload)
                return
            if parsed.path == "/api/action":
                self.handle_action(payload)
                return
            self.send_error(HTTPStatus.NOT_FOUND, "Unknown endpoint.")
        except ValueError as exc:
            self.send_json({"error": str(exc), "state": self.current_serialized_state()}, HTTPStatus.BAD_REQUEST)

    def handle_new_game(self, payload: dict[str, object]) -> None:
        global current_game
        current_game = start_game(payload)
        self.send_json({"state": serialize_game(current_game)})

    def handle_action(self, payload: dict[str, object]) -> None:
        if current_game is None:
            raise ValueError("Start a game first.")

        gs = current_game.state
        if gs.game_over:
            raise ValueError("The game is already over.")

        actor_index = gs.current_player
        actor_name = current_game.player_names[actor_index]
        action = build_action(payload)
        target_name = (
            current_game.player_names[action.target_player]
            if action.target_player is not None and 0 <= action.target_player < len(current_game.player_names)
            else None
        )
        result = gs.apply_action(action)
        current_game.log.append(summarize_result(result, actor_name, target_name))
        if gs.game_over:
            final_score = 0 if gs.game_over_reason == GameOverReason.FUSE_OUT else gs.score()
            current_game.log.append(f"Game over: {score_tier(final_score)}")
        else:
            current_game.log.append(f"It is now {current_game.player_names[gs.current_player]}'s turn.")
        self.send_json({"state": serialize_game(current_game)})

    def read_json_payload(self) -> dict[str, object]:
        length_header = self.headers.get("Content-Length")
        if length_header is None:
            raise ValueError("Missing request body.")
        try:
            length = int(length_header)
        except ValueError as exc:
            raise ValueError("Invalid Content-Length header.") from exc
        raw = self.rfile.read(length)
        try:
            value = json.loads(raw.decode("utf-8"))
        except json.JSONDecodeError as exc:
            raise ValueError("Request body must be valid JSON.") from exc
        if not isinstance(value, dict):
            raise ValueError("Request body must be a JSON object.")
        return value

    def current_serialized_state(self) -> dict[str, object]:
        return serialize_empty_state() if current_game is None else serialize_game(current_game)

    def send_json(self, payload: dict[str, object], status: HTTPStatus = HTTPStatus.OK) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def send_static_file(self, relative_path: str) -> None:
        safe_path = Path(relative_path)
        if safe_path.is_absolute() or ".." in safe_path.parts:
            self.send_error(HTTPStatus.NOT_FOUND, "Not found.")
            return
        file_path = STATIC_DIR / safe_path
        if not file_path.is_file():
            self.send_error(HTTPStatus.NOT_FOUND, "Not found.")
            return

        content_type = "text/plain; charset=utf-8"
        if file_path.suffix == ".html":
            content_type = "text/html; charset=utf-8"
        elif file_path.suffix == ".css":
            content_type = "text/css; charset=utf-8"
        elif file_path.suffix == ".js":
            content_type = "text/javascript; charset=utf-8"

        body = file_path.read_bytes()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def run(port: int = DEFAULT_PORT) -> None:
    server = ThreadingHTTPServer(("", port), HanabiRequestHandler)
    print(f"Hanabi web app running at http://localhost:{port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down Hanabi web app.")
    finally:
        server.server_close()


if __name__ == "__main__":
    run()
