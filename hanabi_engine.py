"""Hanabi game engine — pure logic, no I/O.

Provides Card, HintKnowledge, GameState and all rules enforcement so
the engine is fully testable without a terminal.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field
from enum import Enum
from typing import Optional


# ── Domain types ──────────────────────────────────────────────────────

class Color(Enum):
    WHITE = "White"
    YELLOW = "Yellow"
    GREEN = "Green"
    BLUE = "Blue"
    RED = "Red"

ALL_COLORS = list(Color)
ALL_RANKS = [1, 2, 3, 4, 5]

# How many copies of each rank exist per color
RANK_COUNTS = {1: 3, 2: 2, 3: 2, 4: 2, 5: 1}

MAX_HINTS = 8
MAX_FUSES = 3
MAX_SCORE = 25


@dataclass
class Card:
    color: Color
    rank: int

    def __repr__(self) -> str:
        return f"{self.color.value[0]}{self.rank}"


@dataclass
class HintKnowledge:
    """Tracks what a player knows about one card in their hand.

    positive_color / positive_rank:  "this card IS <X>"  (at most one each)
    negative_colors / negative_ranks: "this card is NOT <X>"
    """
    positive_color: Optional[Color] = None
    positive_rank: Optional[int] = None
    negative_colors: set[Color] = field(default_factory=set)
    negative_ranks: set[int] = field(default_factory=set)


class ActionType(Enum):
    HINT_COLOR = "hint_color"
    HINT_RANK = "hint_rank"
    PLAY = "play"
    DISCARD = "discard"


@dataclass
class Action:
    action_type: ActionType
    # For PLAY / DISCARD: index in the acting player's hand (0-based)
    card_index: Optional[int] = None
    # For HINT_*: target player index
    target_player: Optional[int] = None
    # For HINT_COLOR
    color: Optional[Color] = None
    # For HINT_RANK
    rank: Optional[int] = None


class GameOverReason(Enum):
    FUSE_OUT = "fuse_out"
    DECK_EXHAUSTED = "deck_exhausted"
    PERFECT_SCORE = "perfect_score"


@dataclass
class ActionResult:
    """Returned by GameState.apply_action with information the UI can display."""
    action: Action
    played_card: Optional[Card] = None
    play_successful: Optional[bool] = None
    discarded_card: Optional[Card] = None
    hint_cards_touched: Optional[list[int]] = None  # indices in target's hand
    fuse_lost: bool = False
    bonus_hint: bool = False  # completing a 5 returns a hint token
    game_over: bool = False
    game_over_reason: Optional[GameOverReason] = None


# ── Deck builder ──────────────────────────────────────────────────────

def build_deck() -> list[Card]:
    """Return a full 50-card Hanabi deck (unshuffled)."""
    deck: list[Card] = []
    for color in ALL_COLORS:
        for rank, count in RANK_COUNTS.items():
            deck.extend(Card(color, rank) for _ in range(count))
    return deck


# ── Game state ────────────────────────────────────────────────────────

class GameState:
    """Complete, mutable state of one Hanabi game.

    All mutation goes through *apply_action*.  Everything else is a
    query or a validation helper.
    """

    def __init__(self, num_players: int, *, seed: Optional[int] = None) -> None:
        if not 2 <= num_players <= 5:
            raise ValueError("Hanabi supports 2-5 players")

        self.num_players = num_players
        self.hand_size = 5 if num_players <= 3 else 4

        # Tokens
        self.hints = MAX_HINTS
        self.fuses = MAX_FUSES

        # Firework piles: color -> top rank played (0 means empty)
        self.fireworks: dict[Color, int] = {c: 0 for c in ALL_COLORS}

        # Discard pile (public)
        self.discard_pile: list[Card] = []

        # Deck
        rng = random.Random(seed)
        self.deck = build_deck()
        rng.shuffle(self.deck)

        # Deal hands
        self.hands: list[list[Card]] = [[] for _ in range(num_players)]
        self.knowledge: list[list[HintKnowledge]] = [[] for _ in range(num_players)]
        for _ in range(self.hand_size):
            for p in range(num_players):
                card = self.deck.pop()
                self.hands[p].append(card)
                self.knowledge[p].append(HintKnowledge())

        # Turn tracking
        self.current_player = 0
        self.turns_played = 0

        # End-game countdown: once deck empties each player gets one more turn
        self.final_turns_remaining: Optional[int] = None

        self.game_over = False
        self.game_over_reason: Optional[GameOverReason] = None

    # ── Queries ───────────────────────────────────────────────────────

    def score(self) -> int:
        return sum(self.fireworks.values())

    def is_playable(self, card: Card) -> bool:
        return self.fireworks[card.color] == card.rank - 1

    def is_discardable(self, card: Card) -> bool:
        """True if the card is already played (rank <= firework top)."""
        return card.rank <= self.fireworks[card.color]

    def can_give_hint(self) -> bool:
        return self.hints > 0

    def can_discard(self) -> bool:
        return self.hints < MAX_HINTS

    # ── Validation ────────────────────────────────────────────────────

    def validate_action(self, action: Action) -> Optional[str]:
        """Return an error string, or None if the action is legal."""
        p = self.current_player

        if action.action_type in (ActionType.HINT_COLOR, ActionType.HINT_RANK):
            if not self.can_give_hint():
                return "No hint tokens available."
            if action.target_player is None:
                return "Must specify a target player for a hint."
            if action.target_player == p:
                return "You cannot give a hint to yourself."
            if not (0 <= action.target_player < self.num_players):
                return "Invalid target player."
            target_hand = self.hands[action.target_player]
            if action.action_type == ActionType.HINT_COLOR:
                if action.color is None:
                    return "Must specify a color."
                if not any(c.color == action.color for c in target_hand):
                    return f"That player has no {action.color.value} cards."
            else:
                if action.rank is None:
                    return "Must specify a rank."
                if action.rank not in ALL_RANKS:
                    return f"Invalid rank {action.rank}."
                if not any(c.rank == action.rank for c in target_hand):
                    return f"That player has no {action.rank}s."

        elif action.action_type == ActionType.PLAY:
            if action.card_index is None:
                return "Must specify a card index."
            if not (0 <= action.card_index < len(self.hands[p])):
                return "Card index out of range."

        elif action.action_type == ActionType.DISCARD:
            if not self.can_discard():
                return "All hint tokens are available; you cannot discard."
            if action.card_index is None:
                return "Must specify a card index."
            if not (0 <= action.card_index < len(self.hands[p])):
                return "Card index out of range."

        return None

    # ── Mutation ──────────────────────────────────────────────────────

    def apply_action(self, action: Action) -> ActionResult:
        """Apply a validated action and advance the turn.

        Raises ValueError if the action is invalid.
        """
        err = self.validate_action(action)
        if err:
            raise ValueError(err)

        result = ActionResult(action=action)
        p = self.current_player

        if action.action_type in (ActionType.HINT_COLOR, ActionType.HINT_RANK):
            self._apply_hint(action, result)

        elif action.action_type == ActionType.PLAY:
            self._apply_play(action, result, p)

        elif action.action_type == ActionType.DISCARD:
            self._apply_discard(action, result, p)

        # Check for perfect score
        if self.score() == MAX_SCORE:
            self.game_over = True
            self.game_over_reason = GameOverReason.PERFECT_SCORE
            result.game_over = True
            result.game_over_reason = GameOverReason.PERFECT_SCORE

        # Advance turn
        if not self.game_over:
            self._advance_turn()

        return result

    def _apply_hint(self, action: Action, result: ActionResult) -> None:
        self.hints -= 1
        tp = action.target_player
        assert tp is not None
        touched: list[int] = []
        for i, card in enumerate(self.hands[tp]):
            if action.action_type == ActionType.HINT_COLOR:
                assert action.color is not None
                if card.color == action.color:
                    self.knowledge[tp][i].positive_color = action.color
                    touched.append(i)
                else:
                    self.knowledge[tp][i].negative_colors.add(action.color)
            else:
                assert action.rank is not None
                if card.rank == action.rank:
                    self.knowledge[tp][i].positive_rank = action.rank
                    touched.append(i)
                else:
                    self.knowledge[tp][i].negative_ranks.add(action.rank)
        result.hint_cards_touched = touched

    def _apply_play(self, action: Action, result: ActionResult, player: int) -> None:
        idx = action.card_index
        assert idx is not None
        card = self.hands[player].pop(idx)
        self.knowledge[player].pop(idx)
        result.played_card = card

        if self.is_playable(card):
            self.fireworks[card.color] = card.rank
            result.play_successful = True
            # Completing a 5 earns a hint token back
            if card.rank == 5 and self.hints < MAX_HINTS:
                self.hints += 1
                result.bonus_hint = True
        else:
            # Misplay: card goes to discard, lose a fuse
            self.discard_pile.append(card)
            self.fuses -= 1
            result.play_successful = False
            result.fuse_lost = True
            if self.fuses == 0:
                self.game_over = True
                self.game_over_reason = GameOverReason.FUSE_OUT
                result.game_over = True
                result.game_over_reason = GameOverReason.FUSE_OUT

        self._draw_card(player)

    def _apply_discard(self, action: Action, result: ActionResult, player: int) -> None:
        idx = action.card_index
        assert idx is not None
        card = self.hands[player].pop(idx)
        self.knowledge[player].pop(idx)
        self.discard_pile.append(card)
        self.hints += 1
        result.discarded_card = card

        self._draw_card(player)

    def _draw_card(self, player: int) -> None:
        if self.deck:
            self.hands[player].append(self.deck.pop())
            self.knowledge[player].append(HintKnowledge())
            # If deck is now empty, start the final countdown
            if not self.deck and self.final_turns_remaining is None:
                self.final_turns_remaining = self.num_players
        # (if deck was already empty, hand just shrinks by one)

    def _advance_turn(self) -> None:
        self.turns_played += 1
        self.current_player = (self.current_player + 1) % self.num_players

        if self.final_turns_remaining is not None:
            self.final_turns_remaining -= 1
            if self.final_turns_remaining == 0:
                self.game_over = True
                self.game_over_reason = GameOverReason.DECK_EXHAUSTED
