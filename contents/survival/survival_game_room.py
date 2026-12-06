"""
Survival Game Room Module for Avirta

Every player starts with the same number of lives. Players take turns
answering; a wrong answer costs a life, and a player with no lives left is
out. There are no points: only lives count. Questions start easy and get
harder. The last player standing wins; if the questions run out first, the
player with the most lives left wins.
"""

from contents.quiz_stage.quiz_room import QuizStageRoom


class SurvivalGameRoom(QuizStageRoom):
    """
    A Survival game room.

    Attributes (in addition to QuizStageRoom):
        starting_lives (int): Lives each player starts with
        lives (dict): player -> lives left
    """

    GAME_KEY = 'survival'
    GAME_TITLE = 'Survival | البقاء'
    PLAY_ENDPOINT = 'survival_play'
    SCORING = False

    def __init__(self, room_id, name, host, categories=None, max_players=10,
                 question_types=None, time_limit=30, lives=3):
        self.starting_lives = max(1, int(lives or 3))
        self.lives = {}
        super().__init__(room_id, name, host, categories, max_players, question_types, time_limit)

    def _init_player(self, player_name):
        super()._init_player(player_name)
        self.lives.setdefault(player_name, self.starting_lives)

    def is_out(self, player_name):
        return self.lives.get(player_name, 0) <= 0

    def alive_players(self):
        return [p for p in self.players if self.lives.get(p, 0) > 0]

    def _apply_result(self, is_correct):
        player = self.current_player
        if is_correct:
            self.notice = f'{player} answered correctly and stays in the game'
            return
        self.lives[player] = max(0, self.lives.get(player, 0) - 1)
        left = self.lives[player]
        if left:
            self.notice = f"{player} answered incorrectly and lost a life ({left} left)"
        else:
            self.notice = f'{player} answered incorrectly and is out of the game'

    def _game_ending(self):
        alive = self.alive_players()
        last_one_standing = len(self.players) > 1 and len(alive) <= 1
        return not alive or last_one_standing or not self.unanswered_questions()

    def next_turn(self):
        if self._game_ending():
            self.finish()
            return
        self.advance_turn()
        self._reset_turn()

    def advance_turn(self):
        """Move to the next player in seating order who still has lives."""
        start = self.players.index(self.current_player) if self.current_player in self.players else -1
        for step in range(1, len(self.players) + 1):
            candidate = self.players[(start + step) % len(self.players)]
            if self.lives.get(candidate, 0) > 0:
                self.current_player = candidate
                break
        return self.current_player

    def winners(self):
        """The last player standing, or the survivor(s) with the most lives left."""
        alive = self.alive_players()
        if not alive:
            return []
        most = max(self.lives[p] for p in alive)
        return [p for p in alive if self.lives[p] == most]

    def winner_note(self):
        if len(self.alive_players()) == 1:
            return 'Last player standing | آخر لاعب صامد'
        return 'Most lives left | أكثر الأرواح المتبقية'

    def _columns(self):
        return [{'key': 'name', 'label': 'Player | اللاعب'},
                {'key': 'lives', 'label': 'Lives | الأرواح'}]

    def _player_rows(self):
        """Players still in first, in seating order, then eliminated players."""
        ranked = sorted(self.players, key=lambda p: self.lives.get(p, 0) <= 0)
        return [{'name': p,
                 'score': self.scores.get(p, 0),
                 'lives': self.lives.get(p, 0),
                 'max_lives': self.starting_lives,
                 'out': self.lives.get(p, 0) <= 0} for p in ranked]

    def _chips(self):
        return []      # the player table says how many are still in (its caption)
