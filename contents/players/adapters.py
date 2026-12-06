"""
What each game shows a player on their phone, and what it lets them do.

One small adapter per game turns its room into the same "view" (a plain dict
the phone page draws, see ``blank_view``) and runs a player's action on it.
Adding a game means adding an adapter here; the join flow, the routes and the
phone page do not change.

An adapter never trusts the phone: every action is checked against the room
(whose turn it is, what is open) before anything happens, and a view never
carries an answer that is not revealed yet. A Photo Wall photo is sent only
once its tile is open, zoomed as on the host's screen.
"""
from __future__ import annotations

from urllib.parse import quote

from contents.fastest.fastest_game_room import FastestGameRoom
from contents.game_room.game_room import GameRoom
from contents.game_tools import GameTools
from contents.quiz_stage.quiz_room import QuizStageRoom, bi_value, display_category
from contents.quiz_stage.quiz_routes import record_events, snapshot
from contents.thehive.hex_game_room import HexGameRoom

TRUE_FALSE = [{'value': 'true', 'label': 'True | صحيح'}, {'value': 'false', 'label': 'False | خطأ'}]
SAY_IT = 'Say your answer out loud: the host judges it | قل إجابتك بصوت عالٍ والمضيف يحكم'


def button(action_id, label, kind='primary', value=None, disabled=False, used=False):
    """A button on the phone. disabled: shown but not for pressing now; used: a tool already spent."""
    return {'id': action_id, 'label': label, 'kind': kind, 'value': value, 'disabled': disabled or used, 'used': used}




def phone_photo(photo):
    """Photo Wall: the open photo for a phone, zoomed as on the host's screen."""
    if not photo:
        return None
    src = '/photowall/photo/' + quote(str(photo['card']), safe='')
    if photo.get('version'):
        src += '?v=' + quote(str(photo['version']), safe='')
    return {'src': src, 'card': photo['card'], 'width': photo.get('width'), 'height': photo.get('height'),
            'scale': photo.get('scale', 1.0), 'focus': photo.get('focus') or [0.5, 0.5]}


def turn_line(turn, seat):
    if turn == seat:
        return 'Your turn | دورك'
    return bi_value('Turn', turn, 'الدور', ar_first=False)


def blank_view(room, seat, game, title):
    """The view every adapter fills in. Anything left as it is here is not drawn."""
    return {
        'game': game,                 # short id, used as a CSS hook
        'title': title,               # "English | Arabic"
        'room_name': getattr(room, 'name', ''),
        'seat': seat,                 # the player (or team) this phone controls
        'turn': None,                 # whose turn it is, when the game has turns
        'my_turn': False,
        'status': '',                 # one line: what is happening now
        'info': [],                   # [{"label": "English | Arabic", "value"}] small facts
        'board': None,                # {"kind": "tiles"|"hex", "can_pick", ...}
        'question': None,             # {"text", "choices", "answer_action", "typed", "answer", ...}
        'timer': None,                # {"limit", "left", "paused"}
        'actions': [],                # buttons this player may press now (their tools)
        'buzz': None,                 # {"state": "open"|"mine"|"other"|"locked", "by"}
        'out': False,                 # out of the game: watching only
        'flash': None,                # {"key", "tone", "title", "lines"}: shown once per key
        'scores': {'columns': [], 'rows': []},
        'over': False,
        'winners': [],
        'winner_note': None,
        'winner_score': None,
    }


# What the other screens are told when a player does something from their phone:
# (English, Arabic), shown with the player's name between them. A game can word
# a move its own way in its adapter's ``notes``.
ACTION_NOTES = {
    'pick': ('picked a question', 'اختار سؤالاً'),
    'show_question': ('showed the question', 'أظهر السؤال'),
    'choose': ('answered', 'أجاب'),
    'answer': ('answered', 'أجاب'),
    'double': ('turned on Double points', 'فعّل ضعف النقاط'),
    'change': ('changed the question', 'غيّر السؤال'),
    'extend': ('added 15 seconds', 'أضاف 15 ثانية'),
    'pull': ('pulled the question', 'سحب السؤال'),
    'buzz': ('clicked first', 'ضغط أولاً'),
    'bank': ('banked the points', 'حفظ النقاط'),
    'climb': ('climbs for more', 'يواصل الصعود'),
    'zoom_out': ('zoomed the photo out', 'صغّر الصورة'),
    'hint': ('took a hint', 'أخذ تلميحاً'),
}


class Adapter:
    """Defaults for a game whose seats are its players."""

    notes = {}                    # this game's own wording for ACTION_NOTES

    def note(self, seat, action):
        """The line the other screens show after ``seat`` did ``action``, or None."""
        words = self.notes.get(action) or ACTION_NOTES.get(action)
        return bi_value(words[0], seat, words[1]) if words else None

    host_endpoint = 'index'
    title = ''                    # "English | Arabic"
    teams = False                 # True when a seat is a team (The Hive)

    def host(self, room):
        return room.host

    def seats(self, room):
        """Players a phone can take control of (never the host's own seat)."""
        return [p for p in room.players if p != room.host]

    def members(self, room):
        return list(room.players)

    def accepts_new_players(self, room):
        return True

    def add_player(self, room, name):
        return room.add_player(name)

    def view(self, room, seat, ctx):
        raise NotImplementedError

    def act(self, room, room_id, seat, action, value, ctx):
        raise NotImplementedError


# ---------------------------------------------------------------------------
# Survival, The Ladder, Photo Wall (and any other quiz stage game)
# ---------------------------------------------------------------------------
class QuizStageAdapter(Adapter):
    notes = {'pick': ('picked a photo', 'اختار صورة')}      # only Photo Wall has tiles

    def accepts_new_players(self, room):
        return room.phase != 'over'

    def view(self, room, seat, ctx):
        state = room.get_state(False, viewer=seat)
        view = blank_view(room, seat, state['game'], game_title(room))
        phase = state['phase']
        view['turn'] = state['current_player']
        view['my_turn'] = phase != 'over' and state['current_player'] == seat
        view['out'] = room.is_out(seat)
        # The top bar says whose turn it is; what just happened shows as its own pop-up.
        view['status'] = turn_line(state['current_player'], seat)
        view['info'] = ([{'label': 'Question | السؤال', 'value': state['progress']}]
                        if state['progress'] else [])
        view['info'] += [{'label': f"{chip['label']} | {chip['ar']}", 'value': chip['value']}
                         for chip in state['chips']]

        question = state['question']
        # Category and difficulty, as on the host's card: of the question on
        # stage, or while getting ready, of the one that comes next.
        shown = question or state.get('upcoming')
        if shown:
            view['info'][0:0] = [
                {'label': 'Category | الفئة', 'value': shown['category']},
                {'label': 'Difficulty | الصعوبة', 'value': None, 'level': shown['level'],
                 'points': shown['points'] if state['scoring'] else None,
                 'every': state['game'] == 'ladder'},           # every lit rung shows its points
            ]
        if question:
            answer_action = state.get('answer_action')          # Photo Wall, phones mode: 'answer'
            if answer_action != 'answer':
                answer_action = 'choose' if (phase == 'question' and question['choices']
                                             and room.allows(seat, 'choose')) else None
            view['question'] = {
                'text': question['text'],
                'choices': question['choices'],
                'answer_action': answer_action,
                'typed': bool(question.get('typed')),
                'answer': question.get('answer'),
                'explanation': question.get('explanation'),
                'chosen': question.get('chosen') or state.get('my_answer'),
                'result': state['result'] if phase == 'answer' else None,
                'hint': state.get('hint'),
                'note': SAY_IT if (view['my_turn'] and phase == 'question' and not question['choices']
                                   and not answer_action) else None,
                'photo': phone_photo(state.get('photo')),
            }
        if phase == 'question':
            view['timer'] = {'limit': state['time_limit'], 'left': state['time_left'],
                             'paused': bool(state.get('timer_waiting'))}

        view['actions'] = [button(item['id'], item['label'], item['kind'])
                           for item in room._actions() if room.allows(seat, item['id'])]
        if 'wall' in state:               # Photo Wall: the tiles
            view['board'] = {
                'kind': 'tiles', 'can_pick': bool(state['can_pick']) and seat == state['current_player'],
                'columns': [{'title': column['category'],
                             'tiles': [{'id': tile['id'], 'label': tile['number'], 'sub': tile['points'],
                                        'level': tile['level'], 'done': tile['done']}
                                       for tile in column['tiles']]}
                            for column in state['wall']],
            }
        view['scores'] = {'columns': state['columns'], 'rows': state['players']}
        if phase == 'over':
            view['over'] = True
            view['status'] = 'Game over | انتهت اللعبة'
            view['winners'] = state['winners']
            view['winner_note'] = state['winner_note']
            if state['scoring'] and state['winners']:
                view['winner_score'] = room.scores.get(state['winners'][0], 0)
        return view

    def act(self, room, room_id, seat, action, value, ctx):
        if not room.allows(seat, action):
            return False
        before = snapshot(room)
        done = room.perform(action, value, actor=seat)
        if done:
            record_events(room_id, room, before, ctx.add_event, action)
        return bool(done)


# ---------------------------------------------------------------------------
# Knowledge Columns
# ---------------------------------------------------------------------------
class ColumnsAdapter(Adapter):
    host_endpoint = 'game_room'
    title = 'Knowledge Columns | أعمدة المعرفة'

    @staticmethod
    def _open(room):
        return getattr(room, 'open_question', None) or None

    @staticmethod
    def _scores(room):
        manager = room.__dict__.get('question_manager')
        scores = dict(manager.scores) if manager else {}
        return sorted(((p, scores.get(p, 0)) for p in room.players), key=lambda row: -row[1])

    def accepts_new_players(self, room):
        return not room.is_board_completed()

    def view(self, room, seat, ctx):
        view = blank_view(room, seat, 'columns', self.title)
        question = self._open(room)
        completed = room.is_board_completed() and not question
        turn = room.current_player
        tools = room.get_player_tools(seat)
        view['turn'] = turn
        view['my_turn'] = turn == seat and not completed
        view['status'] = turn_line(turn, seat)

        board = room.get_available_questions()
        view['board'] = {
            'kind': 'tiles', 'can_pick': view['my_turn'] and not question,
            'columns': [{'title': display_category(category),
                         'tiles': [{'id': info['id'], 'label': f"{info['points']}{'!' if info.get('doubled') else ''}",
                                    'done': bool(info.get('answered')),
                                    'open': bool(question) and info['id'] == question.get('id'),
                                    'doubled': bool(info.get('doubled')) and view['my_turn']}
                                   for infos in points.values() for info in infos]}
                        for category, points in board.items() if points],
        }

        if question:
            pulled_by = question.get('pulled_by')
            answerer = pulled_by or turn
            choices = []
            if question.get('type') == 'multiple_choice':
                choices = [{'value': option, 'label': option} for option in question.get('options') or []]
            elif question.get('type') == 'true_false':
                choices = TRUE_FALSE
            mine = answerer == seat
            view['status'] = (bi_value('pulled the question', pulled_by, 'سحب السؤال') if pulled_by
                              else turn_line(turn, seat))
            view['info'] = [
                {'label': 'Player | اللاعب', 'value': answerer},
                {'label': 'Category | الفئة', 'value': display_category(question.get('category_id'))},
                {'label': 'Points | النقاط', 'value': f"{question.get('points')}{' ×2' if question.get('doubled') else ''}"},
            ]
            revealed = getattr(room, 'open_revealed_left', None) is not None      # the host showed the answer
            view['question'] = {
                'text': question.get('question', ''), 'choices': choices,
                'answer_action': 'answer' if mine and choices and not revealed else None,
                'typed': False, 'chosen': None, 'result': None, 'hint': None,
                'answer': str(question.get('correct_answer', '')) if revealed else None,
                'explanation': (question.get('explanation') or None) if revealed else None,
                'note': SAY_IT if mine and not choices and not revealed else None,
            }
            view['timer'] = {'limit': ctx.time_limit(room), 'left': ctx.columns.seconds_left(room), 'paused': revealed}
            # The tools for this player's part in the question: the turn player
            # changes it or adds time, the others may pull it. A spent tool stays,
            # crossed out; none can be pressed once the answer is out or it was pulled.
            live = not revealed and not pulled_by
            if turn == seat:
                view['actions'] += [
                    button('change', 'Change question | غيّر السؤال', 'secondary',
                           disabled=not live, used=not tools.get('change_question')),
                    button('extend', '+15 seconds | وقت إضافي', 'secondary',
                           disabled=not live, used=not tools.get('extend_time')),
                ]
            else:
                view['actions'].append(button('pull', 'Pull the question | اسحب السؤال', 'success',
                                              disabled=not live, used=not tools.get('pull_question')))
        elif view['my_turn']:
            view['status'] = 'Your turn: pick a question | دورك: اختر سؤالاً'
            double = room.player_tools.get(seat, {}).get('double_points', {})
            if double.get('active'):
                view['info'].append({'label': 'Double points | ضعف النقاط', 'value': 'On | مفعّل'})
            view['actions'].append(button('double', 'Double points | ضعف النقاط', 'secondary',
                                          disabled=bool(double.get('active')),
                                          used=not tools.get('double_points') and not double.get('active')))

        last = getattr(room, 'last_answer', None)
        manager = room.__dict__.get('question_manager')
        if last and manager and manager.questions:
            asked = manager.questions[-1]
            right = last['is_correct']
            view['flash'] = {
                'key': f"answer-{last['seq']}", 'tone': 'good' if right else 'bad',
                'title': (bi_value('answered correctly', last['player'], 'جاوب صح') if right
                          else bi_value('answered incorrectly', last['player'], 'جاوب خطأ')),
                'lines': [asked.get('question', ''), str(asked.get('correct_answer', '')),
                          asked.get('explanation') or ''],
            }

        rows = self._scores(room)
        view['scores'] = {'columns': [{'key': 'name', 'label': 'Player | اللاعب'},
                                      {'key': 'score', 'label': 'Score | النتيجة'}],
                          'rows': [{'name': name, 'score': score} for name, score in rows]}
        if completed:
            view['over'] = True
            view['status'] = 'Game over | انتهت اللعبة'
            top = rows[0][1] if rows else 0
            view['winners'] = [name for name, score in rows if score == top] if top > 0 else []
            view['winner_score'] = top
        return view

    def act(self, room, room_id, seat, action, value, ctx):
        question = self._open(room)
        turn = room.current_player

        if action == 'pick':
            if question or turn != seat:
                return False
            for category, points in room.board.items():
                for point_value, questions in points.items():
                    if any(q['id'] == value for q in questions):
                        picked = room.select_question(category, int(point_value), seat, None, value)
                        if not picked:
                            return False
                        ctx.columns.open(room, picked)
                        ctx.add_event(room_id, 'question_selected', {
                            'player_name': seat, 'category': category, 'points': picked.get('points', 0),
                            'message': f"{seat} selected a {picked.get('points', 0)}-point question from {category}"})
                        return True
            return False

        if action == 'double':
            if question or turn != seat or not room.use_double_points(seat):
                return False
            self._tool_event(ctx, room_id, seat, 'double_points', f'{seat} activated Double Points')
            return True

        if not question or getattr(room, 'open_revealed_left', None) is not None:
            return False                      # nothing open, or the answer is already out
        pulled_by = question.get('pulled_by')

        if action == 'answer':
            if (pulled_by or turn) != seat or question.get('type') not in ('multiple_choice', 'true_false'):
                return False
            ctx.columns.settle(room_id, room, question, seat, answer=value)
            return True

        if action == 'change':
            if turn != seat or pulled_by:
                return False
            changed = room.use_change_question(seat, question.get('category_id'), question.get('points'),
                                               ctx.question_uploader)
            if not changed or (isinstance(changed, dict) and changed.get('success') is False):
                return False
            ctx.columns.open(room, changed)
            self._tool_event(ctx, room_id, seat, 'change_question', f'{seat} used Change Question to get a new question')
            return True

        if action == 'extend':
            if turn != seat or pulled_by:
                return False
            result = room.use_extend_time(seat)
            if not result.get('success'):
                return False
            room.open_extra = getattr(room, 'open_extra', 0) + result['seconds']
            self._tool_event(ctx, room_id, seat, 'extend_time', f"{seat} used Extend Time (+{result['seconds']}s)")
            return True

        if action == 'pull':
            result = GameTools.use_pull_question(room.player_tools, seat, turn, room.players,
                                                 room.question_active, pulled_by)
            if not result.get('success'):
                return False
            ctx.columns.open(room, dict(question, pulled_by=seat))
            self._tool_event(ctx, room_id, seat, 'pull_question', f'{seat} pulled the question from {turn}')
            return True
        return False

    @staticmethod
    def _tool_event(ctx, room_id, seat, tool, message):
        ctx.add_event(room_id, 'tool_used', {'player_name': seat, 'tool_name': tool, 'message': message})


# ---------------------------------------------------------------------------
# Who is the fastest
# ---------------------------------------------------------------------------
class FastestAdapter(Adapter):
    host_endpoint = 'fastest_play'
    title = 'Who is the fastest | من الأسرع'

    def accepts_new_players(self, room):
        return not room.is_over()

    def view(self, room, seat, ctx):
        view = blank_view(room, seat, 'fastest', self.title)
        question = room.current_question
        view['info'] = [{'label': 'Question | السؤال',
                         'value': f'{room.current_question_number} / {room.total_questions}'}]
        view['status'] = 'Get ready: the host shows the next question | استعد للسؤال التالي'

        if question and room.question_revealed:
            view['info'] += [
                {'label': 'Category | الفئة', 'value': display_category(question.get('category_id'))},
                {'label': 'Points | النقاط', 'value': question.get('points')},
            ]
            choices = [{'value': option, 'label': option} for option in question.get('options') or []]
            view['question'] = {
                'text': question.get('question', ''), 'choices': choices, 'answer_action': None, 'typed': False,
                'answer': question.get('correct_answer') if room.answer_revealed else None,
                'explanation': question.get('explanation') if room.answer_revealed else None,
                'chosen': None, 'result': None, 'hint': None, 'note': None,
            }
            winner = room.buzz_winner
            if not room.answer_revealed:
                limit = ctx.time_limit(room)
                view['timer'] = {'limit': limit, 'left': room.seconds_left(limit), 'paused': bool(winner)}
                if winner == seat:
                    view['buzz'] = {'state': 'mine', 'by': seat}
                    view['status'] = 'You were first: say your answer! | أنت الأول: قل إجابتك'
                elif winner:
                    view['buzz'] = {'state': 'other', 'by': winner}
                    view['status'] = bi_value('clicked first', winner, 'ضغط أولاً')
                elif seat in room.buzz_locked:
                    view['buzz'] = {'state': 'locked', 'by': None}
                    view['status'] = 'Wrong answer: you sit this one out | إجابة خاطئة: انتظر السؤال التالي'
                else:
                    view['buzz'] = {'state': 'open', 'by': None}
                    view['status'] = 'Press the button to answer first | اضغط الزر لتجيب أولاً'
            else:
                awarded = getattr(room, 'awarded_to', None)
                view['status'] = (bi_value('got the points', awarded, 'حصل على النقاط') if awarded
                                  else 'The answer is out | ظهرت الإجابة')

        rows = sorted(((p, room.player_scores.get(p, 0)) for p in room.players), key=lambda row: -row[1])
        view['scores'] = {'columns': [{'key': 'name', 'label': 'Player | اللاعب'},
                                      {'key': 'score', 'label': 'Score | النتيجة'}],
                          'rows': [{'name': name, 'score': score} for name, score in rows]}
        if room.is_over():
            view['over'] = True
            view['status'] = 'Game over | انتهت اللعبة'
            top = rows[0][1] if rows else 0
            view['winners'] = [name for name, score in rows if score == top] if top > 0 else []
            view['winner_score'] = top
        return view

    def act(self, room, room_id, seat, action, value, ctx):
        if action != 'buzz' or not room.buzz(seat):
            return False
        ctx.add_event(room_id, 'tool_used', {'player_name': seat, 'tool_name': 'buzzer',
                                             'message': f'{seat} clicked first'})
        return True


# ---------------------------------------------------------------------------
# The Hive: a seat is a team, with one captain's phone each
# ---------------------------------------------------------------------------
class HiveAdapter(Adapter):
    host_endpoint = 'hex_play'
    title = 'The Hive | الخلية'
    teams = True
    notes = {'pick': ('picked a cell', 'اختار خلية')}

    def host(self, room):
        return room.team_a            # the browser that made the room; its session carries team A's name

    def seats(self, room):
        return list(room.teams)

    def members(self, room):
        return list(room.teams)

    def accepts_new_players(self, room):
        return False                  # always two teams

    def add_player(self, room, name):
        return False

    def view(self, room, seat, ctx):
        view = blank_view(room, seat, 'hive', self.title)
        winner = room.find_winner()
        turn = room.current_team_turn
        open_index = room.current_cell_index
        view['turn'] = turn
        view['my_turn'] = turn == seat and not winner
        view['status'] = turn_line(turn, seat)
        view['board'] = {
            'kind': 'hex', 'can_pick': view['my_turn'] and open_index is None,
            'cells': [{'id': cell['id'], 'label': cell['points'],
                       'color': room.team_colors.get(cell.get('state')),
                       'open': cell['id'] == open_index} for cell in room.grid],
            'teams': [{'name': room.team_a, 'color': room.team_colors[room.team_a],
                       'goal': 'top to bottom | من الأعلى إلى الأسفل'},
                      {'name': room.team_b, 'color': room.team_colors[room.team_b],
                       'goal': 'left to right | من اليسار إلى اليمين'}],
        }
        if open_index is not None and room.grid[open_index].get('question'):
            question = room.grid[open_index]['question']
            view['info'] = [{'label': 'Points | النقاط', 'value': room.grid[open_index]['points']}]
            view['question'] = {
                'text': question.get('question', ''),
                'choices': [{'value': option, 'label': option} for option in question.get('options') or []],
                'answer_action': 'answer' if view['my_turn'] else None,
                'typed': False, 'answer': None, 'explanation': None, 'chosen': None, 'result': None,
                'hint': None, 'note': None,
            }
            limit = ctx.time_limit(room)
            view['timer'] = {'limit': limit, 'left': room.seconds_left(limit), 'paused': False}
        elif view['my_turn']:
            view['status'] = 'Your turn: pick a cell | دورك: اختر خلية'

        last = room.last_result
        if last:
            timed_out = not last.get('answer')
            view['flash'] = {
                'key': f"hive-{last['seq']}", 'tone': 'good' if last['correct'] else 'bad',
                'title': (bi_value('correct', last['team'], 'جاوب صح') if last['correct']
                          else bi_value("time's up", last['team'], 'انتهى الوقت') if timed_out
                          else bi_value('incorrect', last['team'], 'جاوب خطأ')),
                'lines': [last.get('question') or '', str(last.get('correct_answer') or ''), ''],
            }

        teams = []
        for team in room.teams:
            owned = [cell for cell in room.grid if cell.get('state') == team]
            teams.append({'name': team, 'cells': len(owned), 'score': sum(c.get('points', 0) for c in owned)})
        teams.sort(key=lambda row: (-(winner is not None and row['name'] == winner['team']), -row['score'], -row['cells']))
        view['scores'] = {'columns': [{'key': 'name', 'label': 'Team | الفريق'},
                                      {'key': 'cells', 'label': 'Cells | الخلايا'},
                                      {'key': 'score', 'label': 'Points | النقاط'}],
                          'rows': teams}
        if winner:
            view['over'] = True
            view['status'] = 'Game over | انتهت اللعبة'
            view['winners'] = [winner['team']]
            view['winner_note'] = ('Connected top to bottom | ربط الأعلى بالأسفل' if winner['edges'] == 'top-bottom'
                                   else 'Connected left to right | ربط اليسار باليمين')
        return view

    def act(self, room, room_id, seat, action, value, ctx):
        if room.current_team_turn != seat or room.find_winner():
            return False
        if action == 'pick':
            if room.current_cell_index is not None:
                return False
            try:
                index = int(value)
            except (TypeError, ValueError):
                return False
            result = room.select_cell(index, ctx.question_uploader)
            if result.get('success'):
                hive_pick_event(ctx.add_event, room_id, seat, result)
            return bool(result.get('success'))
        if action == 'answer':
            if room.current_cell_index is None or value in (None, ''):
                return False
            result = room.submit_answer(seat, value)
            if result.get('success'):
                hive_answer_event(ctx.add_event, room_id, seat, result)
            return bool(result.get('success'))
        return False


def hive_pick_event(add_event, room_id, team, result):
    """Log a Hive cell pick through the central event system (PRJ-006)."""
    points = (result.get('cell') or {}).get('points')
    add_event(room_id, 'question_selected', {
        'player_name': team, 'category': 'The Hive', 'points': points,
        'message': f'{team} picked a {points}-point cell' if points else f'{team} picked a cell'})


def hive_answer_event(add_event, room_id, team, result, timed_out=False):
    """Log a Hive answer (and a win) through the central event system (PRJ-006)."""
    if result.get('correct'):
        message = f'{team} answered correctly and claimed the cell'
    elif timed_out:
        message = f'{team} ran out of time'
    else:
        message = f'{team} answered incorrectly'
    add_event(room_id, 'answer_evaluated', {
        'player_name': team, 'is_correct': bool(result.get('correct')), 'message': message})
    if result.get('winner'):
        add_event(room_id, 'score_changed', {
            'player_name': result['winner']['team'], 'old_score': 0, 'new_score': 1,
            'message': f"{result['winner']['team']} connected their edges and won the game"})


_QUIZ, _COLUMNS, _FASTEST, _HIVE = QuizStageAdapter(), ColumnsAdapter(), FastestAdapter(), HiveAdapter()


def adapter_for(room):
    """The adapter for a room, or None for a room no phone can join."""
    if isinstance(room, HexGameRoom):
        return _HIVE
    if isinstance(room, QuizStageRoom):
        return _QUIZ
    if isinstance(room, FastestGameRoom):
        return _FASTEST
    if type(room) is GameRoom:
        return _COLUMNS
    return None


def game_title(room):
    """The game's name, "English | Arabic"."""
    adapter = adapter_for(room)
    return getattr(room, 'GAME_TITLE', '') or (adapter.title if adapter else '')


def host_endpoint(room):
    """The Flask endpoint of the host's page for this room."""
    adapter = adapter_for(room)
    if isinstance(adapter, QuizStageAdapter):
        return room.PLAY_ENDPOINT
    return adapter.host_endpoint if adapter else 'index'
