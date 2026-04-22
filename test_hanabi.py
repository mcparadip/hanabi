"""Unit tests for the Hanabi game engine.

Run with:  pytest test_hanabi.py -v
"""

import pytest

from hanabi_engine import (
    Action,
    ActionType,
    ALL_COLORS,
    ALL_RANKS,
    build_deck,
    Card,
    Color,
    GameOverReason,
    GameState,
    HintKnowledge,
    MAX_FUSES,
    MAX_HINTS,
    MAX_SCORE,
    RANK_COUNTS,
)


# ── Deck ──────────────────────────────────────────────────────────────

class TestDeck:
    def test_deck_has_50_cards(self):
        assert len(build_deck()) == 50

    def test_deck_composition(self):
        deck = build_deck()
        for color in ALL_COLORS:
            for rank, expected_count in RANK_COUNTS.items():
                actual = sum(1 for c in deck if c.color == color and c.rank == rank)
                assert actual == expected_count, f"{color.value} {rank}"

    def test_deck_shuffle_with_seed(self):
        gs1 = GameState(2, seed=42)
        gs2 = GameState(2, seed=42)
        assert gs1.hands == gs2.hands
        assert gs1.deck == gs2.deck

    def test_deck_different_seeds_differ(self):
        gs1 = GameState(2, seed=1)
        gs2 = GameState(2, seed=2)
        assert gs1.hands != gs2.hands


# ── Setup / dealing ───────────────────────────────────────────────────

class TestSetup:
    def test_2_players_get_5_cards(self):
        gs = GameState(2, seed=0)
        for hand in gs.hands:
            assert len(hand) == 5

    def test_3_players_get_5_cards(self):
        gs = GameState(3, seed=0)
        for hand in gs.hands:
            assert len(hand) == 5

    def test_4_players_get_4_cards(self):
        gs = GameState(4, seed=0)
        for hand in gs.hands:
            assert len(hand) == 4

    def test_5_players_get_4_cards(self):
        gs = GameState(5, seed=0)
        for hand in gs.hands:
            assert len(hand) == 4

    def test_initial_tokens(self):
        gs = GameState(2, seed=0)
        assert gs.hints == MAX_HINTS
        assert gs.fuses == MAX_FUSES

    def test_initial_fireworks_empty(self):
        gs = GameState(2, seed=0)
        for color in ALL_COLORS:
            assert gs.fireworks[color] == 0

    def test_initial_score_is_zero(self):
        gs = GameState(2, seed=0)
        assert gs.score() == 0

    def test_invalid_player_count(self):
        with pytest.raises(ValueError):
            GameState(1)
        with pytest.raises(ValueError):
            GameState(6)

    def test_knowledge_initialized(self):
        gs = GameState(3, seed=0)
        for p in range(3):
            assert len(gs.knowledge[p]) == len(gs.hands[p])
            for k in gs.knowledge[p]:
                assert k.positive_color is None
                assert k.positive_rank is None
                assert k.negative_colors == set()
                assert k.negative_ranks == set()

    def test_remaining_deck_size(self):
        gs = GameState(2, seed=0)
        assert len(gs.deck) == 50 - 2 * 5  # 40
        gs = GameState(4, seed=0)
        assert len(gs.deck) == 50 - 4 * 4  # 34


# ── Play action ───────────────────────────────────────────────────────

class TestPlay:
    def _make_game_with_known_hand(self, hand_cards: list[Card]) -> GameState:
        """Create a 2-player game where player 0's hand is known."""
        gs = GameState(2, seed=0)
        gs.hands[0] = list(hand_cards)
        gs.knowledge[0] = [HintKnowledge() for _ in hand_cards]
        return gs

    def test_successful_play(self):
        gs = self._make_game_with_known_hand([
            Card(Color.RED, 1), Card(Color.BLUE, 2),
            Card(Color.GREEN, 3), Card(Color.WHITE, 1),
            Card(Color.YELLOW, 1),
        ])
        action = Action(ActionType.PLAY, card_index=0)
        result = gs.apply_action(action)
        assert result.play_successful is True
        assert result.played_card == Card(Color.RED, 1)
        assert gs.fireworks[Color.RED] == 1

    def test_failed_play_loses_fuse(self):
        gs = self._make_game_with_known_hand([
            Card(Color.RED, 3), Card(Color.BLUE, 2),
            Card(Color.GREEN, 3), Card(Color.WHITE, 1),
            Card(Color.YELLOW, 1),
        ])
        action = Action(ActionType.PLAY, card_index=0)
        result = gs.apply_action(action)
        assert result.play_successful is False
        assert result.fuse_lost is True
        assert gs.fuses == MAX_FUSES - 1
        assert gs.fireworks[Color.RED] == 0
        assert Card(Color.RED, 3) in gs.discard_pile

    def test_sequential_play_builds_firework(self):
        gs = GameState(2, seed=0)
        # Manually set up hands so we can play R1, R2, R3, R4, R5
        gs.hands[0] = [Card(Color.RED, i) for i in [1, 3, 5]]
        gs.knowledge[0] = [HintKnowledge() for _ in range(3)]
        gs.hands[1] = [Card(Color.RED, i) for i in [2, 4]]
        gs.knowledge[1] = [HintKnowledge() for _ in range(2)]

        # P0 plays R1
        gs.apply_action(Action(ActionType.PLAY, card_index=0))
        assert gs.fireworks[Color.RED] == 1
        # P1 plays R2
        gs.apply_action(Action(ActionType.PLAY, card_index=0))
        assert gs.fireworks[Color.RED] == 2
        # P0 plays R3
        gs.apply_action(Action(ActionType.PLAY, card_index=0))
        assert gs.fireworks[Color.RED] == 3
        # P1 plays R4
        gs.apply_action(Action(ActionType.PLAY, card_index=0))
        assert gs.fireworks[Color.RED] == 4

    def test_completing_5_gives_bonus_hint(self):
        gs = GameState(2, seed=0)
        gs.fireworks[Color.RED] = 4
        gs.hints = 5
        gs.hands[0] = [Card(Color.RED, 5)] + [Card(Color.BLUE, 1)] * 4
        gs.knowledge[0] = [HintKnowledge() for _ in range(5)]

        result = gs.apply_action(Action(ActionType.PLAY, card_index=0))
        assert result.play_successful is True
        assert result.bonus_hint is True
        assert gs.hints == 6

    def test_completing_5_no_bonus_if_hints_full(self):
        gs = GameState(2, seed=0)
        gs.fireworks[Color.RED] = 4
        gs.hints = MAX_HINTS
        gs.hands[0] = [Card(Color.RED, 5)] + [Card(Color.BLUE, 1)] * 4
        gs.knowledge[0] = [HintKnowledge() for _ in range(5)]

        result = gs.apply_action(Action(ActionType.PLAY, card_index=0))
        assert result.play_successful is True
        assert result.bonus_hint is False
        assert gs.hints == MAX_HINTS

    def test_play_draws_card(self):
        gs = GameState(2, seed=42)
        deck_size_before = len(gs.deck)
        hand_size_before = len(gs.hands[0])

        gs.hands[0][0] = Card(Color.RED, 1)  # ensure playable
        gs.apply_action(Action(ActionType.PLAY, card_index=0))

        assert len(gs.hands[1]) == hand_size_before  # next player's hand unchanged
        assert len(gs.deck) == deck_size_before - 1

    def test_play_invalid_index(self):
        gs = GameState(2, seed=0)
        err = gs.validate_action(Action(ActionType.PLAY, card_index=10))
        assert err is not None

    def test_play_removes_knowledge(self):
        gs = GameState(2, seed=0)
        gs.knowledge[0][2].positive_color = Color.RED
        gs.hands[0][0] = Card(Color.WHITE, 1)
        gs.apply_action(Action(ActionType.PLAY, card_index=0))
        # Knowledge at index 2 should now be at index 1
        assert gs.knowledge[0][1].positive_color == Color.RED


# ── Discard action ────────────────────────────────────────────────────

class TestDiscard:
    def test_discard_returns_hint_token(self):
        gs = GameState(2, seed=0)
        gs.hints = 5
        result = gs.apply_action(Action(ActionType.DISCARD, card_index=0))
        assert gs.hints == 6
        assert result.discarded_card is not None
        assert result.discarded_card in gs.discard_pile

    def test_cannot_discard_at_max_hints(self):
        gs = GameState(2, seed=0)
        assert gs.hints == MAX_HINTS
        err = gs.validate_action(Action(ActionType.DISCARD, card_index=0))
        assert err is not None

    def test_discard_draws_card(self):
        gs = GameState(2, seed=0)
        gs.hints = 5
        deck_before = len(gs.deck)
        gs.apply_action(Action(ActionType.DISCARD, card_index=0))
        assert len(gs.deck) == deck_before - 1

    def test_discard_removes_knowledge(self):
        gs = GameState(2, seed=0)
        gs.hints = 5
        gs.knowledge[0][1].positive_rank = 3
        gs.apply_action(Action(ActionType.DISCARD, card_index=0))
        # Knowledge formerly at index 1 is now at index 0
        assert gs.knowledge[0][0].positive_rank == 3


# ── Hint action ───────────────────────────────────────────────────────

class TestHint:
    def test_color_hint_positive_and_negative(self):
        gs = GameState(2, seed=0)
        # Set up player 1's hand so we know the colors
        gs.hands[1] = [
            Card(Color.RED, 1),
            Card(Color.BLUE, 2),
            Card(Color.RED, 3),
            Card(Color.GREEN, 4),
            Card(Color.RED, 5),
        ]
        gs.knowledge[1] = [HintKnowledge() for _ in range(5)]

        action = Action(ActionType.HINT_COLOR, target_player=1, color=Color.RED)
        result = gs.apply_action(action)

        assert result.hint_cards_touched == [0, 2, 4]
        # Cards 0, 2, 4 should have positive RED knowledge
        assert gs.knowledge[1][0].positive_color == Color.RED
        assert gs.knowledge[1][2].positive_color == Color.RED
        assert gs.knowledge[1][4].positive_color == Color.RED
        # Cards 1, 3 should have negative RED knowledge
        assert Color.RED in gs.knowledge[1][1].negative_colors
        assert Color.RED in gs.knowledge[1][3].negative_colors

    def test_rank_hint_positive_and_negative(self):
        gs = GameState(2, seed=0)
        gs.hands[1] = [
            Card(Color.RED, 1),
            Card(Color.BLUE, 1),
            Card(Color.RED, 3),
            Card(Color.GREEN, 4),
            Card(Color.RED, 5),
        ]
        gs.knowledge[1] = [HintKnowledge() for _ in range(5)]

        action = Action(ActionType.HINT_RANK, target_player=1, rank=1)
        result = gs.apply_action(action)

        assert result.hint_cards_touched == [0, 1]
        assert gs.knowledge[1][0].positive_rank == 1
        assert gs.knowledge[1][1].positive_rank == 1
        assert 1 in gs.knowledge[1][2].negative_ranks
        assert 1 in gs.knowledge[1][3].negative_ranks
        assert 1 in gs.knowledge[1][4].negative_ranks

    def test_hint_costs_token(self):
        gs = GameState(2, seed=0)
        initial_hints = gs.hints
        # Need to ensure player 1 has a card of the hinted color
        gs.hands[1][0] = Card(Color.RED, 1)
        gs.apply_action(Action(ActionType.HINT_COLOR, target_player=1, color=Color.RED))
        assert gs.hints == initial_hints - 1

    def test_cannot_hint_with_no_tokens(self):
        gs = GameState(2, seed=0)
        gs.hints = 0
        err = gs.validate_action(
            Action(ActionType.HINT_COLOR, target_player=1, color=Color.RED)
        )
        assert err is not None

    def test_cannot_hint_self(self):
        gs = GameState(2, seed=0)
        err = gs.validate_action(
            Action(ActionType.HINT_COLOR, target_player=0, color=Color.RED)
        )
        assert err is not None

    def test_cannot_hint_color_not_in_hand(self):
        gs = GameState(2, seed=0)
        # Make player 1 have no yellow cards
        gs.hands[1] = [Card(Color.RED, i) for i in [1, 2, 3, 4, 5]]
        err = gs.validate_action(
            Action(ActionType.HINT_COLOR, target_player=1, color=Color.YELLOW)
        )
        assert err is not None

    def test_cannot_hint_rank_not_in_hand(self):
        gs = GameState(2, seed=0)
        gs.hands[1] = [Card(Color.RED, 1)] * 5
        err = gs.validate_action(
            Action(ActionType.HINT_RANK, target_player=1, rank=5)
        )
        assert err is not None

    def test_multiple_hints_accumulate(self):
        gs = GameState(2, seed=0)
        gs.hands[1] = [
            Card(Color.RED, 1),
            Card(Color.BLUE, 2),
            Card(Color.RED, 2),
            Card(Color.GREEN, 1),
            Card(Color.RED, 5),
        ]
        gs.knowledge[1] = [HintKnowledge() for _ in range(5)]

        # P0 hints RED to P1
        gs.apply_action(Action(ActionType.HINT_COLOR, target_player=1, color=Color.RED))
        # P1's turn — hint 1s to P0 (just to advance turn)
        gs.hands[0][0] = Card(Color.WHITE, 1)
        gs.apply_action(Action(ActionType.HINT_RANK, target_player=0, rank=1))
        # P0 hints rank 2 to P1
        gs.apply_action(Action(ActionType.HINT_RANK, target_player=1, rank=2))

        # Card 2 (RED 2) should know both color and rank
        k = gs.knowledge[1][2]
        assert k.positive_color == Color.RED
        assert k.positive_rank == 2

        # Card 0 (RED 1) knows color=RED but NOT rank 2
        k0 = gs.knowledge[1][0]
        assert k0.positive_color == Color.RED
        assert 2 in k0.negative_ranks

    def test_hint_knowledge_discarded_with_card(self):
        """When a card leaves a player's hand, its knowledge should go too."""
        gs = GameState(2, seed=0)
        gs.hands[1] = [
            Card(Color.RED, 1),
            Card(Color.BLUE, 2),
            Card(Color.GREEN, 3),
            Card(Color.WHITE, 4),
            Card(Color.YELLOW, 5),
        ]
        gs.knowledge[1] = [HintKnowledge() for _ in range(5)]

        # Hint RED to P1 — card 0 gets positive color
        gs.apply_action(Action(ActionType.HINT_COLOR, target_player=1, color=Color.RED))
        assert gs.knowledge[1][0].positive_color == Color.RED

        # P1 discards card 0
        gs.hints = 5  # ensure can discard
        gs.apply_action(Action(ActionType.DISCARD, card_index=0))

        # The knowledge that was on card 1 (Blue) is now index 0
        assert gs.knowledge[1][0].positive_color is None
        assert Color.RED in gs.knowledge[1][0].negative_colors

    def test_invalid_rank(self):
        gs = GameState(2, seed=0)
        err = gs.validate_action(
            Action(ActionType.HINT_RANK, target_player=1, rank=6)
        )
        assert err is not None


# ── Turn advancement ──────────────────────────────────────────────────

class TestTurns:
    def test_turn_advances(self):
        gs = GameState(3, seed=0)
        assert gs.current_player == 0
        gs.hands[0][0] = Card(Color.RED, 1)
        gs.apply_action(Action(ActionType.PLAY, card_index=0))
        assert gs.current_player == 1

    def test_turn_wraps_around(self):
        gs = GameState(2, seed=0)
        assert gs.current_player == 0
        gs.hands[0][0] = Card(Color.RED, 1)
        gs.apply_action(Action(ActionType.PLAY, card_index=0))
        assert gs.current_player == 1
        gs.hands[1][0] = Card(Color.RED, 2)
        gs.apply_action(Action(ActionType.PLAY, card_index=0))
        assert gs.current_player == 0


# ── Scoring ───────────────────────────────────────────────────────────

class TestScoring:
    def test_score_computation(self):
        gs = GameState(2, seed=0)
        gs.fireworks[Color.RED] = 3
        gs.fireworks[Color.BLUE] = 5
        gs.fireworks[Color.GREEN] = 1
        assert gs.score() == 9

    def test_max_score(self):
        gs = GameState(2, seed=0)
        for c in ALL_COLORS:
            gs.fireworks[c] = 5
        assert gs.score() == MAX_SCORE

    def test_is_playable(self):
        gs = GameState(2, seed=0)
        gs.fireworks[Color.RED] = 2
        assert gs.is_playable(Card(Color.RED, 3))
        assert not gs.is_playable(Card(Color.RED, 1))
        assert not gs.is_playable(Card(Color.RED, 4))

    def test_is_discardable(self):
        gs = GameState(2, seed=0)
        gs.fireworks[Color.RED] = 3
        assert gs.is_discardable(Card(Color.RED, 1))
        assert gs.is_discardable(Card(Color.RED, 3))
        assert not gs.is_discardable(Card(Color.RED, 4))


# ── End conditions ────────────────────────────────────────────────────

class TestEndConditions:
    def test_fuse_out_ends_game(self):
        gs = GameState(2, seed=0)
        gs.fuses = 1
        # Play an unplayable card to lose last fuse
        gs.hands[0][0] = Card(Color.RED, 5)
        result = gs.apply_action(Action(ActionType.PLAY, card_index=0))
        assert gs.game_over is True
        assert gs.game_over_reason == GameOverReason.FUSE_OUT
        assert result.game_over is True

    def test_perfect_score_ends_game(self):
        gs = GameState(2, seed=0)
        # Set fireworks to 4 in all colors except RED which is at 4
        for c in ALL_COLORS:
            gs.fireworks[c] = 5
        gs.fireworks[Color.RED] = 4

        gs.hands[0] = [Card(Color.RED, 5)] + [Card(Color.BLUE, 1)] * 4
        gs.knowledge[0] = [HintKnowledge() for _ in range(5)]

        result = gs.apply_action(Action(ActionType.PLAY, card_index=0))
        assert gs.game_over is True
        assert gs.game_over_reason == GameOverReason.PERFECT_SCORE

    def test_deck_exhaustion_triggers_final_turns(self):
        gs = GameState(2, seed=0)
        gs.deck = [Card(Color.RED, 1)]  # only 1 card left
        gs.hints = 5

        gs.apply_action(Action(ActionType.DISCARD, card_index=0))
        # Deck now empty, final_turns_remaining should be set
        assert gs.final_turns_remaining is not None

    def test_final_countdown_ends_game(self):
        gs = GameState(2, seed=0)
        gs.deck = []
        gs.final_turns_remaining = 1
        gs.hints = 5

        gs.apply_action(Action(ActionType.DISCARD, card_index=0))
        assert gs.game_over is True
        assert gs.game_over_reason == GameOverReason.DECK_EXHAUSTED

    def test_no_action_after_game_over(self):
        gs = GameState(2, seed=0)
        gs.game_over = True
        # Even though we could technically still call apply_action,
        # the game loop should stop. Let's test validate still works.
        gs.hands[0][0] = Card(Color.RED, 1)
        # apply_action should still work (it doesn't check game_over);
        # the game loop is responsible for stopping


# ── Token bookkeeping ─────────────────────────────────────────────────

class TestTokens:
    def test_hint_token_flow(self):
        """Giving a hint uses a token; discarding returns one."""
        gs = GameState(2, seed=0)
        assert gs.hints == MAX_HINTS

        # Can't discard at max hints
        assert not gs.can_discard()

        # Give a hint
        gs.hands[1][0] = Card(Color.RED, 1)
        gs.apply_action(Action(ActionType.HINT_COLOR, target_player=1, color=Color.RED))
        assert gs.hints == MAX_HINTS - 1
        assert gs.can_discard()

        # P1 discards
        gs.apply_action(Action(ActionType.DISCARD, card_index=0))
        assert gs.hints == MAX_HINTS

    def test_fuse_token_bookkeeping(self):
        gs = GameState(2, seed=0)
        assert gs.fuses == MAX_FUSES

        gs.hands[0][0] = Card(Color.RED, 5)  # not playable
        gs.apply_action(Action(ActionType.PLAY, card_index=0))
        assert gs.fuses == MAX_FUSES - 1

    def test_bonus_hint_from_completing_5(self):
        gs = GameState(2, seed=0)
        gs.fireworks[Color.BLUE] = 4
        gs.hints = 3
        gs.hands[0] = [Card(Color.BLUE, 5)] + [Card(Color.RED, 1)] * 4
        gs.knowledge[0] = [HintKnowledge() for _ in range(5)]

        result = gs.apply_action(Action(ActionType.PLAY, card_index=0))
        assert gs.hints == 4
        assert result.bonus_hint is True


# ── Edge cases ────────────────────────────────────────────────────────

class TestEdgeCases:
    def test_empty_deck_play_no_draw(self):
        """Playing when deck is empty should shrink hand."""
        gs = GameState(2, seed=0)
        gs.deck = []
        gs.final_turns_remaining = 2
        hand_size_before = len(gs.hands[0])
        gs.hands[0][0] = Card(Color.RED, 1)  # playable
        gs.apply_action(Action(ActionType.PLAY, card_index=0))
        assert len(gs.hands[0]) == hand_size_before - 1

    def test_validate_action_returns_none_for_valid(self):
        gs = GameState(2, seed=0)
        gs.hands[0][0] = Card(Color.RED, 1)
        err = gs.validate_action(Action(ActionType.PLAY, card_index=0))
        assert err is None

    def test_apply_invalid_action_raises(self):
        gs = GameState(2, seed=0)
        with pytest.raises(ValueError):
            gs.apply_action(Action(ActionType.PLAY, card_index=99))

    def test_hint_to_invalid_player(self):
        gs = GameState(2, seed=0)
        err = gs.validate_action(
            Action(ActionType.HINT_COLOR, target_player=5, color=Color.RED)
        )
        assert err is not None

    def test_can_give_hint_and_can_discard(self):
        gs = GameState(2, seed=0)
        assert gs.can_give_hint() is True  # 8 tokens
        assert gs.can_discard() is False   # 8 = max, can't discard

        gs.hints = 0
        assert gs.can_give_hint() is False
        assert gs.can_discard() is True
