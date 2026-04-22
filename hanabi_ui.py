"""Terminal UI for Hanabi — all I/O lives here.

Separated from hanabi_engine so the engine is testable without any
terminal interaction.
"""

from __future__ import annotations

import os
import sys
from typing import Optional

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
    MAX_HINTS,
    MAX_FUSES,
)

# ── Helpers ───────────────────────────────────────────────────────────

COLOR_SHORT = {c: c.value[0] for c in Color}
COLOR_LONG = {c: c.value for c in Color}
COLOR_BY_INITIAL = {c.value[0].lower(): c for c in Color}

SCORE_TIERS = [
    (0,  "Oh dear... the crowd boos."),
    (6,  "Mediocre — a few sparklers at best."),
    (11, "Honorable — a decent show!"),
    (16, "Excellent — the crowd cheers!"),
    (21, "Amazing — a spectacular display!"),
    (24, "Extraordinary — standing ovation!"),
    (25, "Legendary! A perfect fireworks show!"),
]


def clear_screen() -> None:
    os.system("cls" if os.name == "nt" else "clear")


def wait_for_keypress(prompt: str = "Press Enter to continue...") -> None:
    input(prompt)


def format_card(card: Card) -> str:
    return f"{COLOR_SHORT[card.color]}{card.rank}"


def format_knowledge(k: HintKnowledge) -> str:
    """Format what a player knows about a single hidden card."""
    parts: list[str] = []

    # Color info
    if k.positive_color:
        parts.append(f"IS {COLOR_LONG[k.positive_color]}")
    elif k.negative_colors:
        negs = ", ".join(sorted(COLOR_LONG[c] for c in k.negative_colors))
        parts.append(f"NOT {negs}")

    # Rank info
    if k.positive_rank:
        parts.append(f"IS {k.positive_rank}")
    elif k.negative_ranks:
        negs = ", ".join(str(r) for r in sorted(k.negative_ranks))
        parts.append(f"NOT {negs}")

    if parts:
        return "[" + " | ".join(parts) + "]"
    return "[???]"


def score_tier(score: int) -> str:
    result = SCORE_TIERS[0][1]
    for threshold, msg in SCORE_TIERS:
        if score >= threshold:
            result = msg
    return result


# ── Display functions ─────────────────────────────────────────────────

def show_game_header(gs: GameState, player_names: list[str]) -> None:
    width = 60
    print("=" * width)
    print(f"  HANABI — Turn {gs.turns_played + 1}")
    print(f"  Current player: {player_names[gs.current_player]} (Player {gs.current_player + 1})")
    print("=" * width)


def show_tokens(gs: GameState) -> None:
    hint_display = f"{'*' * gs.hints}{'.' * (MAX_HINTS - gs.hints)}"
    fuse_display = f"{'*' * gs.fuses}{'.' * (MAX_FUSES - gs.fuses)}"
    print(f"  Hint tokens:  [{hint_display}] {gs.hints}/{MAX_HINTS}")
    print(f"  Fuse tokens:  [{fuse_display}] {gs.fuses}/{MAX_FUSES}")
    print(f"  Cards in deck: {len(gs.deck)}")
    if gs.final_turns_remaining is not None:
        print(f"  *** FINAL ROUND — {gs.final_turns_remaining} turn(s) left ***")
    print()


def show_fireworks(gs: GameState) -> None:
    print("  Fireworks:")
    for color in ALL_COLORS:
        top = gs.fireworks[color]
        bar = " ".join(str(i) for i in range(1, top + 1)) if top else "-"
        print(f"    {COLOR_LONG[color]:>6}: {bar}")
    print()


def show_discard_pile(gs: GameState) -> None:
    if not gs.discard_pile:
        print("  Discard pile: (empty)")
    else:
        grouped: dict[Color, list[int]] = {c: [] for c in ALL_COLORS}
        for card in gs.discard_pile:
            grouped[card.color].append(card.rank)
        parts: list[str] = []
        for color in ALL_COLORS:
            ranks = grouped[color]
            if ranks:
                ranks_str = "".join(str(r) for r in sorted(ranks))
                parts.append(f"{COLOR_SHORT[color]}{ranks_str}")
        print(f"  Discard pile: {', '.join(parts)}")
    print()


def show_other_hands(gs: GameState, player_names: list[str]) -> None:
    me = gs.current_player
    print("  Other players' hands (visible to you):")
    for p in range(gs.num_players):
        if p == me:
            continue
        cards_str = "  ".join(format_card(c) for c in gs.hands[p])
        print(f"    {player_names[p]} (P{p + 1}): {cards_str}")
    print()


def show_own_hand(gs: GameState) -> None:
    me = gs.current_player
    print("  Your hand (hidden — showing what you know):")
    for i, k in enumerate(gs.knowledge[me]):
        print(f"    Card {i + 1}: {format_knowledge(k)}")
    print()


def show_full_state(gs: GameState, player_names: list[str]) -> None:
    """Display the complete game state for the current player's turn."""
    show_game_header(gs, player_names)
    show_tokens(gs)
    show_fireworks(gs)
    show_discard_pile(gs)
    show_other_hands(gs, player_names)
    show_own_hand(gs)


def show_handoff(player_name: str) -> None:
    """Hand-off screen between players."""
    clear_screen()
    print()
    print("=" * 50)
    print()
    print(f"  Pass the terminal to: {player_name}")
    print()
    print(f"  {player_name}, when you're ready,")
    print("  press Enter to see your turn.")
    print()
    print("=" * 50)
    print()
    wait_for_keypress()


def show_action_result(result: ActionResult, gs: GameState, player_names: list[str]) -> None:
    """Show what just happened."""
    a = result.action
    actor = player_names[gs.current_player]  # already advanced, so use previous
    print()
    print("-" * 50)

    if a.action_type in (ActionType.HINT_COLOR, ActionType.HINT_RANK):
        assert a.target_player is not None
        target = player_names[a.target_player]
        touched = result.hint_cards_touched or []
        positions = ", ".join(f"card {i + 1}" for i in touched)
        if a.action_type == ActionType.HINT_COLOR:
            assert a.color is not None
            print(f"  Hint given to {target}: \"{a.color.value}\" — touches {positions}")
        else:
            assert a.rank is not None
            print(f"  Hint given to {target}: \"{a.rank}\" — touches {positions}")

    elif a.action_type == ActionType.PLAY:
        assert result.played_card is not None
        card_str = format_card(result.played_card)
        if result.play_successful:
            msg = f"  Played {card_str} — Success!"
            if result.bonus_hint:
                msg += " (+1 hint token for completing a 5)"
            print(msg)
        else:
            print(f"  Played {card_str} — MISPLAY! Lost a fuse token.")

    elif a.action_type == ActionType.DISCARD:
        assert result.discarded_card is not None
        card_str = format_card(result.discarded_card)
        print(f"  Discarded {card_str} (+1 hint token)")

    if result.game_over:
        if result.game_over_reason == GameOverReason.FUSE_OUT:
            print("  *** BOOM! All fuse tokens lost — game over! ***")
        elif result.game_over_reason == GameOverReason.PERFECT_SCORE:
            print("  *** PERFECT SCORE! ***")

    print("-" * 50)
    print()


def show_game_over(gs: GameState, player_names: list[str]) -> None:
    s = gs.score()
    clear_screen()
    print()
    print("=" * 50)
    print("  GAME OVER")
    print("=" * 50)
    print()

    if gs.game_over_reason == GameOverReason.FUSE_OUT:
        print("  The fireworks exploded! All fuse tokens lost.")
        print(f"  Final score: 0 (all fireworks ruined)")
        s = 0  # thematic: explosion = 0
    else:
        print(f"  Final score: {s} / 25")

    print()
    print(f"  Rating: {score_tier(s)}")
    print()

    # Show final fireworks
    show_fireworks(gs)
    print()


# ── Input functions ───────────────────────────────────────────────────

def get_num_players() -> int:
    while True:
        raw = input("How many players? (2-5): ").strip()
        try:
            n = int(raw)
            if 2 <= n <= 5:
                return n
        except ValueError:
            pass
        print("Please enter a number between 2 and 5.")


def get_player_names(n: int) -> list[str]:
    names: list[str] = []
    for i in range(n):
        while True:
            name = input(f"  Player {i + 1} name: ").strip()
            if name:
                names.append(name)
                break
            print("  Name cannot be empty.")
    return names


def get_action(gs: GameState, player_names: list[str]) -> Action:
    """Prompt the current player for an action. Loops until valid."""
    while True:
        print("  Choose an action:")
        print("    [P] Play a card")
        if gs.can_discard():
            print("    [D] Discard a card")
        if gs.can_give_hint():
            print(f"    [H] Give a hint ({gs.hints} token{'s' if gs.hints != 1 else ''} left)")
        print()

        choice = input("  Action (P/D/H): ").strip().upper()

        if choice == "P":
            action = _get_play_action(gs)
            if action:
                return action

        elif choice == "D":
            if not gs.can_discard():
                print("  Cannot discard — all hint tokens are available.")
                continue
            action = _get_discard_action(gs)
            if action:
                return action

        elif choice == "H":
            if not gs.can_give_hint():
                print("  No hint tokens available.")
                continue
            action = _get_hint_action(gs, player_names)
            if action:
                return action

        else:
            print("  Invalid choice. Enter P, D, or H.")


def _get_card_index(gs: GameState, prompt: str) -> Optional[int]:
    hand_size = len(gs.hands[gs.current_player])
    raw = input(f"  {prompt} (1-{hand_size}, or 'b' to go back): ").strip()
    if raw.lower() == "b":
        return None
    try:
        idx = int(raw) - 1
        if 0 <= idx < hand_size:
            return idx
    except ValueError:
        pass
    print(f"  Please enter a number 1-{hand_size}.")
    return None


def _get_play_action(gs: GameState) -> Optional[Action]:
    idx = _get_card_index(gs, "Which card to play?")
    if idx is None:
        return None
    return Action(action_type=ActionType.PLAY, card_index=idx)


def _get_discard_action(gs: GameState) -> Optional[Action]:
    idx = _get_card_index(gs, "Which card to discard?")
    if idx is None:
        return None
    return Action(action_type=ActionType.DISCARD, card_index=idx)


def _get_hint_action(gs: GameState, player_names: list[str]) -> Optional[Action]:
    me = gs.current_player
    # Choose target player
    print("  Give a hint to which player?")
    other_players = [(p, player_names[p]) for p in range(gs.num_players) if p != me]
    for p, name in other_players:
        cards_str = "  ".join(format_card(c) for c in gs.hands[p])
        print(f"    [{p + 1}] {name}: {cards_str}")

    raw = input("  Player number (or 'b' to go back): ").strip()
    if raw.lower() == "b":
        return None
    try:
        tp = int(raw) - 1
    except ValueError:
        print("  Invalid input.")
        return None

    if tp == me or not (0 <= tp < gs.num_players):
        print("  Invalid player.")
        return None

    # Choose hint type
    print("  Hint type:")
    print("    [C] Color")
    print("    [R] Rank (number)")
    hint_type = input("  Choice (C/R, or 'b' to go back): ").strip().upper()

    if hint_type == "B":
        return None

    if hint_type == "C":
        print("  Which color?")
        available = "  ".join(f"[{COLOR_SHORT[c]}] {COLOR_LONG[c]}" for c in ALL_COLORS)
        print(f"    {available}")
        color_input = input("  Color (W/Y/G/B/R, or 'b'): ").strip().lower()
        if color_input == "b":
            return None
        color = COLOR_BY_INITIAL.get(color_input)
        if color is None:
            print("  Invalid color.")
            return None
        action = Action(action_type=ActionType.HINT_COLOR, target_player=tp, color=color)
        err = gs.validate_action(action)
        if err:
            print(f"  {err}")
            return None
        return action

    elif hint_type == "R":
        raw_rank = input("  Which rank? (1-5, or 'b'): ").strip()
        if raw_rank.lower() == "b":
            return None
        try:
            rank = int(raw_rank)
        except ValueError:
            print("  Invalid rank.")
            return None
        if rank not in ALL_RANKS:
            print("  Rank must be 1-5.")
            return None
        action = Action(action_type=ActionType.HINT_RANK, target_player=tp, rank=rank)
        err = gs.validate_action(action)
        if err:
            print(f"  {err}")
            return None
        return action

    else:
        print("  Invalid choice.")
        return None


def ask_play_again() -> bool:
    while True:
        raw = input("Play again? (y/n): ").strip().lower()
        if raw in ("y", "yes"):
            return True
        if raw in ("n", "no"):
            return False
        print("Please enter y or n.")
