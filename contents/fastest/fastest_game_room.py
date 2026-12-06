"""
Fastest Game Room Module for Avirta

This module extends the GameRoom class to implement the "Who is the fastest" game mode,
which allows players to compete to answer questions the fastest.
"""

import random
import time

from contents.game_room.game_room import GameRoom
from contents.game_room.timing import clock_start, seconds_left, starts_in
from contents.game_board_creator import (
    create_board as create_game_board,
    get_available_questions as get_board_available_questions
)
from questionmanagement.question_bank import increment_use_count

class FastestGameRoom(GameRoom):
    """
    A class to represent a "Who is the fastest" game room for Avirta games.

    This class extends the GameRoom class to add functionality specific to the "Who is the fastest" game mode,
    particularly the ability to track which player answers questions the fastest.

    Attributes:
        room_id (str): Unique identifier for the room
        name (str): Name of the game room
        host (str): Username of the room host
        players (list): List of players in the room
        max_players (int): Maximum number of players allowed
        current_game (object): Reference to the current game session
        is_active (bool): Whether the room is currently active
        categories (list): List of selected categories for the game
        board (dict): Game board with questions organized by category and point value
        answered_questions (set): Set of question IDs that have been answered
        point_values (list): List of point values to use for questions
        current_question (dict): The currently active question
        timer_active (bool): Whether the timer is currently active
        question_revealed (bool): Whether the current question has been revealed
        answer_revealed (bool): Whether the answer to the current question has been revealed
    """

    # The buzzer (class defaults, so rooms saved before it existed still load):
    buzz_winner = None          # the player who pressed first and is answering now
    buzz_locked = ()            # players who answered this question wrong: they sit it out
    question_started_at = 0     # when the question was revealed (the clock the phones show)
    buzz_paused_at = 0          # the clock stands still while a player answers
    buzz_judged_right = False   # the host pressed Correct for the player who pressed first
    finished = False            # the host closed the last question
    awarded_to = None           # who got the current question's points

    def __init__(self, room_id, name, host, categories=None, max_players=10, point_values=None, question_types=None):
        """
        Initialize a new Fastest game room.

        Args:
            room_id (str): Unique identifier for the room
            name (str): Name of the game room
            host (str): Username of the room host
            categories (list, optional): List of selected categories for the game
            max_players (int, optional): Maximum number of players allowed
            point_values (list, optional): List of point values to use for questions
            question_types (list, optional): List of question types to include (e.g., ["multiple_choice", "true_false"]).
                                           If None, includes all question types. Defaults to None.
        """
        super().__init__(room_id, name, host, categories, max_players)
        # Use provided point values or default to standard values
        self.point_values = point_values if point_values else [500, 400, 300, 200, 100]
        # Store question types
        self.question_types = question_types

        # Initialize additional attributes for the fastest game mode
        self.current_question = None
        self.timer_active = False
        self.question_revealed = False
        self.answer_revealed = False
        self.points_awarded = False     # the current question's points were given
        self.current_question_number = 0
        self.total_questions = 0
        self.player_scores = {player: 0 for player in self.players}

    def create_board(self, question_uploader, questions_per_category=10):
        """
        Create a game board with the exact number of questions per category.
        This implementation prioritizes getting the full number of questions
        that match the selected point values and question types.
        Implements sophisticated question selection algorithm as per issue requirements.

        Returns:
            tuple: (success, enough_questions, error_details) where:
                - success (bool): True if the board was created successfully, False otherwise
                - enough_questions (bool): True if enough questions were found that match the criteria
                - error_details (dict): Detailed information about lacking categories and criteria
        """
        # Use the imported create_game_board function with the point_values and question_types parameters
        self.board, self.answered_questions, enough_questions, error_details = create_game_board(
            self.categories, 
            question_uploader, 
            questions_per_category, 
            self.point_values,
            self.question_types,
            account_id=self.owner_account_id
        )

        # Calculate total number of questions
        self.total_questions = sum(len(questions) for category in self.board.values() for questions in category.values())

        return bool(self.board), enough_questions, error_details

    def add_player(self, player_name):
        """
        Add a player to the game room and initialize their score to 0.
        This method overrides the parent class method to ensure that new players
        have their scores initialized in the player_scores dictionary.

        Args:
            player_name (str): Name of the player to add

        Returns:
            bool: True if the player was added successfully, False otherwise
        """
        # Call the parent class method to add the player
        result = super().add_player(player_name)

        # If the player was added successfully, initialize their score to 0
        if result:
            self.player_scores[player_name] = 0

        return result

    def get_available_questions(self):
        """
        Get all questions on the board, marking answered ones.
        This method overrides the parent class method to ensure that only questions
        with point values that match the selected point values are returned.

        Returns:
            dict: Dictionary of questions organized by category and point value,
                 with answered questions marked as {"points": points, "answered": True}
        """
        # Use the imported get_board_available_questions function with use_custom_points=True
        return get_board_available_questions(
            self.board, 
            self.answered_questions, 
            self.current_player, 
            self.player_tools,
            use_custom_points=True
        )

    def get_next_question(self):
        """
        Get the next unanswered question from the board, prioritizing least used questions.

        Returns:
            dict: A question with the lowest use_count or None if all questions have been answered
        """
        # Check if all questions have been answered
        if len(self.answered_questions) >= self.total_questions:
            return None

        # Collect all unanswered questions
        unanswered_questions = []
        for category_id, points_dict in self.board.items():
            for points, questions_list in points_dict.items():
                for question in questions_list:
                    if question['id'] not in self.answered_questions:
                        # Add category_id and points to the question for later use
                        question_with_metadata = question.copy()
                        question_with_metadata['category_id'] = category_id
                        question_with_metadata['points'] = points
                        unanswered_questions.append(question_with_metadata)

        # If there are no unanswered questions, return None
        if not unanswered_questions:
            return None

        # Prioritize the questions the host's account has played least (unplayed = 0)
        from contents.accounts import usage
        use_counts = usage.counts(self.owner_account_id)
        min_use_count = min(use_counts.get(q['id'], 0) for q in unanswered_questions)
        least_used_questions = [q for q in unanswered_questions if use_counts.get(q['id'], 0) == min_use_count]

        # Randomly select a question from the least used questions
        selected_question = random.choice(least_used_questions)

        # Mark question as answered
        self.answered_questions.add(selected_question['id'])

        # Note: use_count is updated when a player answers (awarded points), not on selection
        # to reflect actual usage and avoid overcounting.

        # Update current question number
        self.current_question_number += 1

        # Set as current question
        self.current_question = selected_question

        # Reset question state
        self.question_revealed = False
        self.answer_revealed = False
        self.points_awarded = False
        self.timer_active = False
        self.awarded_to = None
        self._reset_buzzer()

        return self.current_question

    # -- the buzzer ------------------------------------------------------------
    def _reset_buzzer(self):
        self.buzz_winner = None
        self.buzz_locked = []
        self.buzz_paused_at = 0
        self.buzz_judged_right = False

    def buzz_open(self):
        """True while the question is showing and nobody is answering."""
        return bool(self.current_question and self.question_revealed
                    and not self.answer_revealed and not self.buzz_winner)

    def buzz(self, player_name):
        """A player pressed the button. The first press wins the right to answer."""
        if not self.buzz_open() or player_name not in self.players or player_name in self.buzz_locked:
            return False
        self.buzz_winner = player_name
        self.buzz_paused_at = time.time()
        return True

    def buzz_wrong(self):
        """The player who pressed first was wrong: they sit this question out and
        the button opens again for the others."""
        if not self.buzz_winner or self.answer_revealed:
            return False
        self.buzz_locked = list(self.buzz_locked) + [self.buzz_winner]
        self.buzz_winner = None
        self._resume_clock()
        return True

    def buzz_right(self):
        """The player who pressed first was right: show the answer. They stay the
        buzz winner, so the host's page can give them the points the usual way."""
        player = self.buzz_winner
        if not player or self.answer_revealed:
            return None
        self.reveal_answer()
        self.buzz_judged_right = True
        return player

    def everyone_locked(self):
        """True when every player answered this question wrong. The host's own
        player counts too: they answer by the host pressing their name, so while
        they are in, the clock runs on for them until the time is up."""
        return bool(self.players) and all(p in self.buzz_locked for p in self.players)

    def buzz_correct(self):
        """The player who pressed first was right: show the answer and give them the points."""
        player = self.buzz_winner
        if not player or self.answer_revealed:
            return None
        self.reveal_answer()
        self.award_points_to_player(player)
        return player

    def _resume_clock(self):
        if self.buzz_paused_at:
            self.question_started_at += time.time() - self.buzz_paused_at
            self.buzz_paused_at = 0

    def seconds_left(self, time_limit):
        """Seconds left on the question's clock, which stands still while a player answers."""
        if not self.question_revealed or self.answer_revealed or not self.question_started_at:
            return 0
        now = self.buzz_paused_at or time.time()
        return seconds_left(time_limit, self.question_started_at, now)

    def starts_in(self):
        """Seconds until the revealed question's clock starts."""
        if not self.question_revealed or self.answer_revealed:
            return 0.0
        return starts_in(self.question_started_at, self.buzz_paused_at or None)

    def is_over(self):
        """True once the last question is closed."""
        if self.total_questions and len(self.answered_questions) >= self.total_questions:
            return bool(self.answer_revealed and (self.points_awarded or self.finished))
        return False

    def reveal_question(self):
        """
        Reveal the current question and start the timer.

        Returns:
            bool: True if the question was revealed, False otherwise
        """
        if not self.current_question or self.question_revealed:
            return False

        # Randomize the order of options for multiple-choice questions at reveal time
        try:
            q = self.current_question
            if isinstance(q, dict) and (q.get('type') == 'multiple_choice' or ('options' in q and q.get('correct_answer'))):
                opts = list(q.get('options') or [])
                if len(opts) > 1:
                    random.shuffle(opts)
                    # Assign shuffled options back for display without altering source ordering globally
                    q['options'] = opts
        except Exception:
            # Fail-safe: do not block reveal if shuffling fails
            pass

        self.question_revealed = True
        self.timer_active = True
        self._reset_buzzer()
        self.question_started_at = clock_start()    # a second after the question shows
        return True

    def reveal_answer(self):
        """
        Reveal the answer to the current question and stop the timer.

        Also ensures use_count is incremented when the answer is revealed
        and no correct answer was awarded (i.e., no points). This keeps
        counting consistent: increment on answering regardless of correctness.

        Returns:
            bool: True if the answer was revealed, False otherwise
        """
        if not self.current_question or not self.question_revealed or self.answer_revealed:
            return False

        self.answer_revealed = True
        self.timer_active = False

        # Ensure use_count increments when the question is answered/revealed
        # in scenarios where no player was awarded points (incorrect/timeout).
        try:
            qid = self.current_question.get('id') if isinstance(self.current_question, dict) else None
            if qid and not self.current_question.get('_use_count_updated'):
                increment_use_count(qid, self.owner_account_id)
                # Mark as updated to avoid double counting if points later get awarded unexpectedly
                self.current_question['_use_count_updated'] = True
        except Exception:
            # Do not interrupt gameplay if persistence fails
            pass

        return True

    def award_points_to_player(self, player_name):
        """
        Award points to the player who answered the question correctly.

        Also increments the question's use_count exactly once when it is answered,
        not when it is merely selected or revealed.

        Args:
            player_name (str): Name of the player who answered correctly

        Returns:
            bool: True if points were awarded, False otherwise
        """
        if not self.current_question or player_name not in self.players:
            return False
        if getattr(self, 'points_awarded', False):    # one award per question
            return False

        # Award points to the player
        points = self.current_question.get('points', 0)
        self.player_scores[player_name] = self.player_scores.get(player_name, 0) + points

        # Increment use_count once per answered question
        try:
            qid = self.current_question.get('id') if isinstance(self.current_question, dict) else None
            if qid and not self.current_question.get('_use_count_updated'):
                increment_use_count(qid, self.owner_account_id)
                # Mark as updated to prevent double counting
                self.current_question['_use_count_updated'] = True
        except Exception:
            # Avoid breaking gameplay if increment fails
            pass

        self.points_awarded = True
        self.awarded_to = player_name
        return True

    def get_leaderboard(self):
        """
        Get the current leaderboard sorted by score in descending order.
        Ensures all players have entries in the leaderboard, even if they haven't
        answered any questions yet.

        Returns:
            list: List of (player_name, score) tuples sorted by score
        """
        # Ensure all players have entries in player_scores
        for player in self.players:
            if player not in self.player_scores:
                self.player_scores[player] = 0

        return sorted(self.player_scores.items(), key=lambda x: x[1], reverse=True)

    def get_game_stats(self):
        """
        Get statistics about the current game.

        Returns:
            dict: Dictionary containing game statistics
        """
        return {
            'current_question_number': self.current_question_number,
            'total_questions': self.total_questions,
            'question_revealed': self.question_revealed,
            'answer_revealed': self.answer_revealed,
            'timer_active': self.timer_active,
            'current_question': self.current_question
        }
