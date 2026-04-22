"""Web UI server for Hanabi."""

from __future__ import annotations

import argparse
import json
import mimetypes
from dataclasses import dataclass
from http import HTTPStatus
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import TypeAlias
from urllib.parse import urlparse
from uuid import uuid4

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
from hanabi_ui import score_tier


JsonValue: TypeAlias = None | bool | int | float | str | list["JsonValue"] | dict[str, "JsonValue"]

ROOT = Path(__file__).resolve().parent
STATIC_ROOT = ROOT / "static"


@dataclass
class WebGame:
    state: GameState
    player_names: list[str]
    last_result: dict[str, JsonValue] | None = None


GAMES: dict[str, WebGame] = {}


def serialize_card(card: Card) -> dict[str, JsonValue]:
    return {
        "color": card.color.value,
        "colorKey": card.color.name.lower(),
        "short": f"{card.color.value[0]}{card.rank}",
        "rank": card.rank,
    }


def serialize_knowledge(knowledge: HintKnowledge) -> dict[str, JsonValue]:
    return {
        "positiveColor": knowledge.positive_color.value if knowledge.positive_color else None,
        "positiveRank": knowledge.positive_rank,
        "negativeColors": sorted(color.value for color in knowledge.negative_colors),
        "negativeRanks": sorted(knowledge.negative_ranks),
    }


def serialize_player(game: WebGame, player_index: int) -> dict[str, JsonValue]:
    gs = game.state
    is_current_player = player_index == gs.current_player
    hand = []
    for card_index, card in enumerate(gs.hands[player_index]):
        hand.append(
            {
                "index": card_index,
                "card": serialize_card(card) if not is_current_player else None,
                "knowledge": serialize_knowledge(gs.knowledge[player_index][card_index]),
            }
        )

    return {
        "index": player_index,
        "name": game.player_names[player_index],
        "isCurrent": is_current_player,
        "hand": hand,
    }


def serialize_discards(cards: list[Card]) -> dict[str, list[int]]:
    grouped = {color.value: [] for color in ALL_COLORS}
    for card in cards:
        grouped[card.color.value].append(card.rank)
    return {color: sorted(ranks) for color, ranks in grouped.items()}


def serialize_valid_hints(gs: GameState) -> dict[str, dict[str, list[str | int]]]:
    hints: dict[str, dict[str, list[str | int]]] = {}
    for player_index, hand in enumerate(gs.hands):
        if player_index == gs.current_player:
            continue
        colors = sorted({card.color.value for card in hand})
        ranks = sorted({card.rank for card in hand})
        hints[str(player_index)] = {"colors": colors, "ranks": ranks}
    return hints


def serialize_game(game_id: str, game: WebGame) -> dict[str, JsonValue]:
    gs = game.state
    score = 0 if gs.game_over_reason == GameOverReason.FUSE_OUT else gs.score()
    return {
        "id": game_id,
        "players": [serialize_player(game, player_index) for player_index in range(gs.num_players)],
        "currentPlayer": gs.current_player,
        "currentPlayerName": game.player_names[gs.current_player],
        "turn": gs.turns_played + 1,
        "hints": gs.hints,
        "maxHints": MAX_HINTS,
        "fuses": gs.fuses,
        "maxFuses": MAX_FUSES,
        "deckCount": len(gs.deck),
        "finalTurnsRemaining": gs.final_turns_remaining,
        "fireworks": {color.value: gs.fireworks[color] for color in ALL_COLORS},
        "discardPile": [serialize_card(card) for card in gs.discard_pile],
        "discardGroups": serialize_discards(gs.discard_pile),
        "score": score,
        "scoreMessage": score_tier(score),
        "gameOver": gs.game_over,
        "gameOverReason": gs.game_over_reason.value if gs.game_over_reason else None,
        "canGiveHint": gs.can_give_hint() and not gs.game_over,
        "canDiscard": gs.can_discard() and not gs.game_over,
        "validHints": serialize_valid_hints(gs),
        "colors": [color.value for color in ALL_COLORS],
        "ranks": ALL_RANKS,
        "lastResult": game.last_result,
    }


def serialize_result(result: ActionResult, actor_index: int, actor_name: str, game: WebGame) -> dict[str, JsonValue]:
    action = result.action
    payload: dict[str, JsonValue] = {
        "actorIndex": actor_index,
        "actorName": actor_name,
        "type": action.action_type.value,
        "gameOver": result.game_over,
        "gameOverReason": result.game_over_reason.value if result.game_over_reason else None,
    }

    if action.action_type in (ActionType.HINT_COLOR, ActionType.HINT_RANK):
        assert action.target_player is not None
        touched = result.hint_cards_touched or []
        payload.update(
            {
                "targetPlayer": action.target_player,
                "targetName": game.player_names[action.target_player],
                "hintCardsTouched": touched,
                "hintValue": action.color.value if action.color else action.rank,
            }
        )
    elif action.action_type == ActionType.PLAY:
        assert result.played_card is not None
        payload.update(
            {
                "playedCard": serialize_card(result.played_card),
                "playSuccessful": result.play_successful,
                "fuseLost": result.fuse_lost,
                "bonusHint": result.bonus_hint,
            }
        )
    elif action.action_type == ActionType.DISCARD:
        assert result.discarded_card is not None
        payload.update({"discardedCard": serialize_card(result.discarded_card)})

    return payload


def make_action(data: dict[str, JsonValue]) -> Action:
    raw_action_type = data.get("type")
    if not isinstance(raw_action_type, str):
        raise ValueError("Action type is required.")
    action_type = ActionType(raw_action_type)
    if action_type == ActionType.PLAY:
        return Action(action_type=action_type, card_index=read_int(data, "cardIndex"))
    if action_type == ActionType.DISCARD:
        return Action(action_type=action_type, card_index=read_int(data, "cardIndex"))
    if action_type == ActionType.HINT_COLOR:
        raw_color = data.get("color")
        if not isinstance(raw_color, str):
            raise ValueError("Color is required.")
        color = Color(raw_color)
        return Action(action_type=action_type, target_player=read_int(data, "targetPlayer"), color=color)
    if action_type == ActionType.HINT_RANK:
        return Action(action_type=action_type, target_player=read_int(data, "targetPlayer"), rank=read_int(data, "rank"))
    raise ValueError("Unknown action type.")


def read_int(data: dict[str, JsonValue], key: str) -> int:
    value = data.get(key)
    if isinstance(value, bool) or not isinstance(value, (int, str)):
        raise ValueError(f"{key} must be a number.")
    return int(value)


def read_string(data: dict[str, JsonValue], key: str) -> str:
    value = data.get(key)
    if not isinstance(value, str):
        raise ValueError(f"{key} must be a string.")
    return value


def read_action(data: dict[str, JsonValue]) -> dict[str, JsonValue]:
    value = data.get("action")
    if not isinstance(value, dict):
        raise ValueError("Action is required.")
    return value


def read_player_names(data: dict[str, JsonValue]) -> list[str]:
    value = data.get("playerNames")
    if not isinstance(value, list):
        raise ValueError("Player names are required.")
    return [str(name).strip() for name in value if str(name).strip()]


def read_seed(data: dict[str, JsonValue]) -> int | None:
    seed = data.get("seed")
    if seed in (None, ""):
        return None
    if isinstance(seed, bool) or not isinstance(seed, (int, str)):
        raise ValueError("Seed must be a number.")
    return int(seed)


class HanabiRequestHandler(SimpleHTTPRequestHandler):
    def translate_path(self, path: str) -> str:
        parsed_path = urlparse(path).path
        if parsed_path == "/":
            return str(STATIC_ROOT / "index.html")
        return str(STATIC_ROOT / parsed_path.lstrip("/"))

    def do_GET(self) -> None:
        parsed_path = urlparse(self.path).path
        if parsed_path.startswith("/api/"):
            self.send_error(HTTPStatus.NOT_FOUND, "Unknown API endpoint.")
            return

        requested_path = Path(self.translate_path(self.path)).resolve()
        if not requested_path.is_relative_to(STATIC_ROOT):
            self.send_error(HTTPStatus.FORBIDDEN)
            return
        if not requested_path.exists() or requested_path.is_dir():
            self.send_error(HTTPStatus.NOT_FOUND)
            return

        content_type = mimetypes.guess_type(requested_path)[0] or "application/octet-stream"
        body = requested_path.read_bytes()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self) -> None:
        parsed_path = urlparse(self.path).path
        try:
            if parsed_path == "/api/games":
                self.handle_create_game()
                return
            if parsed_path == "/api/action":
                self.handle_action()
                return
            self.write_json({"error": "Unknown API endpoint."}, HTTPStatus.NOT_FOUND)
        except (KeyError, TypeError, ValueError) as exc:
            self.write_json({"error": str(exc)}, HTTPStatus.BAD_REQUEST)

    def handle_create_game(self) -> None:
        data = self.read_json()
        names = read_player_names(data)
        if not 2 <= len(names) <= 5:
            raise ValueError("Enter 2-5 player names.")

        game_id = uuid4().hex
        state = GameState(len(names), seed=read_seed(data))
        game = WebGame(state=state, player_names=names)
        GAMES[game_id] = game
        self.write_json({"game": serialize_game(game_id, game)})

    def handle_action(self) -> None:
        data = self.read_json()
        game_id = read_string(data, "gameId")
        game = GAMES.get(game_id)
        if game is None:
            raise ValueError("Game not found. Start a new game.")
        if game.state.game_over:
            raise ValueError("The game is already over.")

        actor_index = game.state.current_player
        actor_name = game.player_names[actor_index]
        action = make_action(read_action(data))
        result = game.state.apply_action(action)
        game.last_result = serialize_result(result, actor_index, actor_name, game)
        self.write_json({"game": serialize_game(game_id, game)})

    def read_json(self) -> dict[str, JsonValue]:
        content_length = int(self.headers.get("Content-Length", "0"))
        body = self.rfile.read(content_length)
        if not body:
            return {}
        parsed = json.loads(body)
        if not isinstance(parsed, dict):
            raise ValueError("Request body must be a JSON object.")
        return parsed

    def write_json(self, payload: dict[str, JsonValue], status: HTTPStatus = HTTPStatus.OK) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the Hanabi web app.")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", default=8000, type=int)
    args = parser.parse_args()

    server = ThreadingHTTPServer((args.host, args.port), HanabiRequestHandler)
    print(f"Hanabi web app running at http://{args.host}:{args.port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print()
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
