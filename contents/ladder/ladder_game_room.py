"""
The Ladder Game Room Module for Avirta

On their turn a player climbs a ladder of questions, each worth more than the
one before. Every right answer adds its points to the turn's pot. After a
right answer the player chooses: bank the pot and end the turn, or climb to a
harder question. A wrong answer loses the whole pot. Reaching the top of the
ladder banks the pot automatically. Most banked points after the agreed number
of rounds wins.
"""

from contents.quiz_stage.quiz_room import QuizStageRoom, PHASE_ANSWER, PHASE_READY, action, bi_value


class LadderGameRoom(QuizStageRoom):
    """
    A Ladder game room.

    Attributes (in addition to QuizStageRoom):
        rounds (int): Turns each player gets
        turns_taken (dict): player -> turns finished
        pot (int): Points at risk in the current turn
        last_points (int): Points of the last rung climbed this turn (0 at the bottom)
        climbed (list): Points of every question answered correctly this turn, in order
        turn_over (bool): True once the current turn is settled (banked or lost)
    """

    GAME_KEY = 'ladder'
    GAME_TITLE = 'The Ladder | السلّم'
    PLAY_ENDPOINT = 'ladder_play'
    PLAYER_ACTIONS = ('show_question', 'choose', 'bank', 'climb')
    SHOW_PROGRESS = False        # turns are counted by Round; no question count

    def __init__(self, room_id, name, host, categories=None, max_players=10,
                 question_types=None, time_limit=30, rounds=3):
        self.rounds = max(1, int(rounds or 3))
        self.turns_taken = {}
        self.pot = 0
        self.last_points = 0
        self.climbed = []
        self.turn_over = False
        super().__init__(room_id, name, host, categories, max_players, question_types, time_limit)

    def _init_player(self, player_name):
        super()._init_player(player_name)
        # A late joiner does not get more turns than the players already in.
        self.turns_taken.setdefault(player_name, min(self.turns_taken.values(), default=0))

    def higher_questions(self):
        """Unanswered questions worth more than the rung the player stands on."""
        return [q for q in self.unanswered_questions() if q['points'] > self.last_points]

    def _question_pool(self):
        return self.higher_questions()

    def _bank(self, reason):
        player = self.current_player
        self.scores[player] = self.scores.get(player, 0) + self.pot
        self.notice = f'{player} {reason} and banked {self.pot} points'
        self.pot = 0
        self.turn_over = True

    def _apply_result(self, is_correct):
        player = self.current_player
        points = int(self.current_question.get('points', 0))
        if not is_correct:
            lost = f' and lost {self.pot} unbanked points' if self.pot else ''
            self.notice = f'{player} answered incorrectly{lost}'
            self.pot = 0
            self.turn_over = True
            return
        self.pot += points
        self.last_points = points
        self.climbed = list(getattr(self, 'climbed', [])) + [points]   # rooms saved before `climbed` lack it
        if self.higher_questions():
            self.notice = f'{player} answered correctly: {self.pot} points at risk'
        else:
            self._bank('reached the top of the ladder')

    def _judged_actions(self):
        if self.turn_over:
            return [self.next_action()]
        return [action('bank', bi_value('Bank', self.pot, 'احفظ النقاط', ar_first=False), 'success'),
                action('climb', 'Climb | اصعد')]

    def _run_action(self, action_id, value):
        if self.phase != PHASE_ANSWER or self.result is not True or self.turn_over:
            return False
        if action_id == 'bank':
            self._bank('stopped climbing')
            return True
        if action_id == 'climb':
            self.phase = PHASE_READY
            return self.deal_question()
        return False

    def _game_ending(self):
        """The turn being closed counts as taken."""
        turns = dict(self.turns_taken)
        turns[self.current_player] = turns.get(self.current_player, 0) + 1
        rounds_done = all(turns.get(p, 0) >= self.rounds for p in self.players)
        return rounds_done or not self.unanswered_questions()

    def next_turn(self):
        ending = self._game_ending()
        player = self.current_player
        self.turns_taken[player] = self.turns_taken.get(player, 0) + 1
        if ending:
            self.finish()
            return
        self.advance_turn()
        self._reset_turn()

    def _reset_turn(self):
        super()._reset_turn()
        self.pot = 0
        self.last_points = 0
        self.climbed = []
        self.turn_over = False

    def get_state(self, is_host=False, viewer=None):
        state = super().get_state(is_host, viewer)
        # The difficulty bar shows the points of the rungs climbed this turn only.
        state['climbed'] = {self.difficulty_level(p): p for p in getattr(self, 'climbed', [])}
        return state

    def current_round(self):
        return min(self.rounds, min((self.turns_taken.get(p, 0) for p in self.players), default=0) + 1)

    def _columns(self):
        return [{'key': 'name', 'label': 'Player | اللاعب'},
                {'key': 'turns', 'label': 'Turns | الأدوار'},
                {'key': 'score', 'label': 'Banked | المحفوظ'}]

    def _player_rows(self):
        ranked = sorted(self.players, key=lambda p: -self.scores.get(p, 0))
        return [{'name': p,
                 'score': self.scores.get(p, 0),
                 'turns': f'{self.turns_taken.get(p, 0)} / {self.rounds}'} for p in ranked]

    def _chips(self):
        return [{'label': 'Round', 'ar': 'الجولة', 'value': f'{self.current_round()} / {self.rounds}'},
                {'label': 'At risk', 'ar': 'في خطر', 'value': self.pot}]
