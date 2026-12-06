"""
Quiz Stage Room Module for Avirta

Base room for turn-based trivia games run by the host on one stage: one player
at a time gets a question, the host records the answer, and the game decides
what happens next. Survival and The Ladder extend it.

A turn moves through three phases:
    ready    -> the host shows the next question to the current player
    question -> the question is open and the timer runs
    answer   -> the answer is shown; the host judges it, then moves on
and the game finishes in the phase ``over``.

A game only has to say how it picks questions, what a right or wrong answer
does, which buttons the host gets, and how a turn ends (see the hooks below).
The board itself always comes from game_board_creator (PRJ-012).
"""

import random
import time

from contents.game_room.game_room import GameRoom
from contents.game_room.timing import clock_start, seconds_left, starts_in
from questionmanagement.question_bank import increment_use_count

PHASE_READY = 'ready'
PHASE_QUESTION = 'question'
PHASE_ANSWER = 'answer'
PHASE_OVER = 'over'


def display_category(category_id):
    """Category name for display: spaces instead of underscores (PRJ-005)."""
    return str(category_id or '').replace('_', ' ').title()


def bi_value(en, value, ar, ar_first=True):
    """A short title with a name or number in it: the value in the middle, Arabic
    at the left and English at the right (the user's choice for what a player
    did). ar_first=False keeps English at the left, as the turn line does
    (static/js/bitext.js). Every other text is "English | Arabic"."""
    text = {'en': en, 'value': value, 'ar': ar}
    if ar_first:
        text['ar_first'] = True
    return text


def action(action_id, label, kind='primary'):
    """One host button on the stage. kind: primary | success | danger."""
    return {'id': action_id, 'label': label, 'kind': kind}


class QuizStageRoom(GameRoom):
    """
    A turn-based trivia room.

    Attributes (in addition to GameRoom):
        time_limit (int): Seconds each question stays open
        scores (dict): player -> points
        phase (str): ready | question | answer | over
        current_question (dict): The question on stage, or None
        result (bool): True/False once the answer is judged, else None
        chosen_option (str): The option the player picked, if any
        question_seq (int): Number of questions shown so far
        total_questions (int): Number of questions on the board
        notice (str): One line describing the last thing that happened
    """

    GAME_KEY = 'quiz'            # short id used by the page and the routes
    SCORING = True               # False for games without points (Survival)
    GAME_TITLE = 'Quiz'          # name shown on the page
    PLAY_ENDPOINT = ''           # Flask endpoint of the play page
    # What the player whose turn it is may do from their own phone, next to the
    # host: only ever a button that is on the stage right now (see perform).
    PLAYER_ACTIONS = ('show_question', 'choose')
    # While "Get ready" shows, the next question is already chosen so its
    # category and difficulty can show above it. Photo Wall picks a tile instead.
    PEEK_NEXT = True
    SHOW_PROGRESS = True         # the "Question 3 / 15" row on the game card

    def __init__(self, room_id, name, host, categories=None, max_players=10,
                 question_types=None, time_limit=30):
        super().__init__(room_id, name, host, categories, max_players, question_types)
        self.time_limit = int(time_limit or 30)
        self.scores = {}
        self.phase = PHASE_READY
        self.current_question = None
        self.result = None
        self.chosen_option = None
        self.question_seq = 0
        self.question_started_at = 0
        self.total_questions = 0
        self.notice = ''
        self._init_player(host)

    # -- players -----------------------------------------------------------
    def _init_player(self, player_name):
        """Give a new player their starting state. Games extend this."""
        self.scores.setdefault(player_name, 0)

    def add_player(self, player_name):
        added = super().add_player(player_name)
        if added:
            self._init_player(player_name)
        return added

    def remove_player(self, player_name):
        was_current = player_name == self.current_player
        removed = super().remove_player(player_name)
        if removed and was_current and self.phase != PHASE_OVER:
            self._reset_turn()   # the turn left with the player; the caller advances the turn
        return removed

    def _reset_turn(self):
        """Clear the stage for a new turn. Games extend this with their own turn state."""
        self.current_question = None
        self.result = None
        self.chosen_option = None
        self.question_active = False
        self.phase = PHASE_READY

    # -- board ---------------------------------------------------------------
    def board_size(self, settings):
        """Questions per category on this room's board (the admin setting; games may choose their own)."""
        return settings.get('questions_per_category', 10)

    def play_again_args(self):
        """Extra values for the "Play again" link to the create form."""
        return {}

    def create_board(self, question_uploader, questions_per_category=10):
        result = super().create_board(question_uploader, questions_per_category)
        self.total_questions = sum(
            len(questions) for points in self.board.values() for questions in points.values())
        return result

    def unanswered_questions(self):
        """Every question still on the board, with its category and points."""
        remaining = []
        for category_id, points_dict in self.board.items():
            for points, questions in points_dict.items():
                for question in questions:
                    if question['id'] not in self.answered_questions:
                        item = question.copy()
                        item['category_id'] = category_id
                        item['points'] = int(question.get('points', points))
                        remaining.append(item)
        return remaining

    @staticmethod
    def lowest_points_question(questions):
        """A random question among those with the lowest points."""
        if not questions:
            return None
        lowest = min(q['points'] for q in questions)
        return random.choice([q for q in questions if q['points'] == lowest])

    # -- hooks each game fills in -------------------------------------------
    def _question_pool(self):
        """The questions the current player may get next."""
        return self.unanswered_questions()

    def _pick_question(self):
        """The next question for the current player, or None when none is left."""
        return self.lowest_points_question(self._question_pool())

    def upcoming_question(self):
        """The question Show Question will deal: picked once, kept while it is still a fair pick."""
        held = getattr(self, 'upcoming', None)
        if held:
            pool = self._question_pool()
            lowest = min((q['points'] for q in pool), default=None)
            if any(q['id'] == held['id'] and q['points'] == lowest for q in pool):
                return held
        self.upcoming = self._pick_question()
        return self.upcoming

    def _apply_result(self, is_correct):
        """Score a judged answer and set ``self.notice``."""
        raise NotImplementedError

    def _game_ending(self):
        """True when closing the current turn finishes the game."""
        return not self.unanswered_questions()

    def next_action(self):
        """The button that closes the turn."""
        if self._game_ending():
            return action('next', 'Final Results | النتائج النهائية')
        return action('next', 'Next Player | اللاعب التالي')

    def _judged_actions(self):
        """Host buttons once the answer is judged."""
        return [self.next_action()]

    def _run_action(self, action_id, value):
        """Handle a game-specific action. Return True when it was handled."""
        return False

    def next_turn(self):
        """Close the current turn: move to the next player or finish the game."""
        raise NotImplementedError

    def _player_rows(self):
        """Scoreboard rows, best first. Games add their own columns."""
        raise NotImplementedError

    def _columns(self):
        return [{'key': 'name', 'label': 'Player | اللاعب'}, {'key': 'score', 'label': 'Score | النتيجة'}]

    def _chips(self):
        return []

    def winner_note(self):
        """A line for the winner pop-up instead of the points, or None to show the points."""
        return None

    def winners(self):
        """Names of the winner(s); several names mean a shared win."""
        top = max(self.scores.values(), default=0)
        return [p for p in self.players if self.scores.get(p, 0) == top] if top > 0 else []

    # -- turn flow -----------------------------------------------------------
    def deal_question(self):
        """Show the next question to the current player and start the timer."""
        if self.phase != PHASE_READY:
            return False
        question = self.upcoming_question()
        self.upcoming = None
        if not question:
            self.finish()
            return True
        self.answered_questions.add(question['id'])
        if question.get('type') == 'multiple_choice' and len(question.get('options') or []) > 1:
            options = list(question['options'])
            random.shuffle(options)
            question['options'] = options
        self.current_question = question
        self.result = None
        self.chosen_option = None
        self.question_seq += 1
        self.question_started_at = clock_start()
        self.question_active = True
        self.phase = PHASE_QUESTION
        self.notice = ''
        return True

    def reveal_answer(self):
        """Show the answer and stop the timer. The question now counts as used."""
        if self.phase != PHASE_QUESTION:
            return False
        self.phase = PHASE_ANSWER
        self.question_active = False
        try:
            increment_use_count(self.current_question['id'], self.owner_account_id)
        except Exception:
            pass  # never interrupt a game over usage bookkeeping
        return True

    def choose_option(self, value):
        """The player picked an option: reveal the answer and judge it."""
        if self.phase != PHASE_QUESTION or not self.answer_choices():
            return False
        self.chosen_option = str(value)
        correct = str(self.current_question.get('correct_answer', '')).strip().lower()
        self.reveal_answer()
        return self.judge(self.chosen_option.strip().lower() == correct)

    def judge(self, is_correct):
        """Record whether the current player answered correctly."""
        if self.phase != PHASE_ANSWER or self.result is not None:
            return False
        self.result = bool(is_correct)
        self._apply_result(self.result)
        return True

    def finish(self):
        self.phase = PHASE_OVER
        self.current_question = None
        self.question_active = False

    def allows(self, player_name, action_id):
        """True when a player who is not the host may run this action now: the
        player whose turn it is has the PLAYER_ACTIONS; games may add their own."""
        return (player_name == self.current_player and self.phase != PHASE_OVER
                and action_id in self.PLAYER_ACTIONS)

    def is_out(self, player_name):
        """True when the player is out of the game and only watches (Survival)."""
        return False

    def perform(self, action_id, value=None, actor=None):
        """Run one action. Returns True when the action was valid.

        ``actor`` is the player doing it (None means the host); the routes only
        let a non-host through when ``allows`` says so.
        """
        if action_id == 'choose':
            return self.choose_option(value)
        # Only the buttons currently on the stage can be pressed.
        if action_id not in {item['id'] for item in self._actions()}:
            return False
        if action_id == 'show_question':
            return self.deal_question()
        if action_id == 'reveal_answer':
            return self.reveal_answer()
        if action_id in ('correct', 'wrong'):
            return self.judge(action_id == 'correct')
        if action_id == 'next':
            self.next_turn()
            return True
        return self._run_action(action_id, value)

    # -- state for the page ----------------------------------------------------
    def answer_choices(self):
        """Options the player can pick from (empty for written answers)."""
        question = self.current_question or {}
        if question.get('type') == 'true_false':
            return [{'value': 'True', 'label': 'True | صح'}, {'value': 'False', 'label': 'False | خطأ'}]
        return [{'value': o, 'label': o} for o in (question.get('options') or [])]

    @staticmethod
    def difficulty_level(points):
        """Difficulty 1 (easiest) to 5 (hardest): points and difficulty are the same thing (PRJ-002)."""
        try:
            return max(1, min(5, round(int(points) / 100)))
        except (TypeError, ValueError):
            return 1

    def starts_in(self):
        """Seconds until the open question's clock starts (it starts a second after the question shows)."""
        return starts_in(self.question_started_at) if self.phase == PHASE_QUESTION else 0.0

    def time_left(self):
        if self.phase != PHASE_QUESTION:
            return 0
        return seconds_left(self.time_limit, self.question_started_at)

    def _actions(self):
        if self.phase == PHASE_READY:
            return [action('show_question', 'Show Question | أظهر السؤال')]
        if self.phase == PHASE_QUESTION:
            return [action('reveal_answer', 'Reveal Answer | أظهر الجواب')]
        if self.phase == PHASE_ANSWER and self.result is None:
            return [action('correct', 'Correct | صحيح', 'success'),
                    action('wrong', 'Wrong | خطأ', 'danger')]
        if self.phase == PHASE_ANSWER:
            return self._judged_actions()
        return []

    def get_state(self, is_host=False, viewer=None):
        """Everything the play page shows. The answer is included only once revealed.

        ``viewer`` is the player looking at the page, for games that show each
        player their own answers.
        """
        question = None
        if self.current_question and self.phase in (PHASE_QUESTION, PHASE_ANSWER):
            q = self.current_question
            question = {
                'id': q.get('id'),
                'text': q.get('question', ''),
                'category': display_category(q.get('category_id')),
                'points': q.get('points'),
                'level': self.difficulty_level(q.get('points')),
                'choices': self.answer_choices(),
            }
            if self.phase == PHASE_ANSWER:
                question['answer'] = q.get('correct_answer', '')
                question['explanation'] = q.get('explanation', '')
                question['chosen'] = self.chosen_option
        coming = None
        if self.PEEK_NEXT and self.phase == PHASE_READY:
            nxt = self.upcoming_question()
            if nxt:
                coming = {'category': display_category(nxt.get('category_id')),
                          'points': nxt.get('points'),
                          'level': self.difficulty_level(nxt.get('points'))}
        return {
            'game': self.GAME_KEY,
            'scoring': self.SCORING,
            'phase': self.phase,
            'upcoming': coming,
            'current_player': self.current_player,
            'question': question,
            'question_seq': self.question_seq,
            'result': self.result,
            'time_limit': self.time_limit,
            'time_left': self.time_left(),
            'starts_in': self.starts_in(),
            'notice': self.notice,
            'progress': (f'{len(self.answered_questions)} / {self.total_questions}'
                         if self.SHOW_PROGRESS else None),
            'chips': self._chips(),
            'columns': self._columns(),
            'players': self._player_rows(),
            'winners': self.winners() if self.phase == PHASE_OVER else [],
            'winner_note': self.winner_note() if self.phase == PHASE_OVER else None,
            'actions': self._actions() if is_host else [],
        }
