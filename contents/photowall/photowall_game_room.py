"""
Photo Wall Game Room Module for Avirta

A wall of face-down photo tiles, grouped by category. On their turn a player
picks a tile; it turns over to show a photo, zoomed in, with a question about
it. Zooming out or taking the text hint makes the photo easier but lowers
what the question is worth. A card can carry a bonus question, asked after the
main one. When every tile is turned, the most points wins.

Two ways to answer, chosen when the room is created:
    host    the host runs the stage and records the current player's answer
            (as in Survival and The Ladder); only that player scores.
    phones  every player answers on their own device; everyone who is right
            scores. The turn only decides who picks the next tile.

The photos and their questions are photo cards (questionmanagement/photo_cards);
the board itself comes from the central board creator (PRJ-012).
"""

import os
import random
import time

from contents.game_board_creator import organize_board
from contents.game_room.timing import clock_start
from contents.quiz_stage.quiz_room import (
    QuizStageRoom, PHASE_ANSWER, PHASE_OVER, PHASE_QUESTION, PHASE_READY, action, display_category, bi_value
)
from questionmanagement.ai_engine.textnorm import answers_match
from questionmanagement.photo_cards import card_texts, has_language, language_code, record_use

ZOOM_START = 3                    # zoom steps: 3 = closest, 1 = the whole photo
ZOOM_SCALE = {3: 3.0, 2: 1.8, 1: 1.0}
HELP_COST = 0.25                  # each zoom-out or hint takes this share of the points
LOWEST_SHARE = 0.25               # a question is never worth less than this share


class _CardsFor:
    """A view of the card store with only the cards that have the game's
    language. With ``shuffled`` every card looks unplayed, so the board creator
    picks at random instead of least-played first."""

    def __init__(self, store, language, shuffled=False):
        self.store = store
        self.language = language
        self.shuffled = shuffled

    def get_questions_by_category(self, category_id):
        cards = [card for card in self.store.get_questions_by_category(category_id)
                 if has_language(card, self.language)]
        return [dict(card, use_count=0) for card in cards] if self.shuffled else cards


class PhotoWallRoom(QuizStageRoom):
    """
    A Photo Wall game room.

    Attributes (in addition to QuizStageRoom):
        tiles (int): Photo tiles per category
        answering (str): 'host' or 'phones' (see the module text)
        bonus (str): 'on' to ask bonus questions, 'off' to skip them
        cards (str): 'fresh' least-played cards first, 'random' any cards,
            'same' the cards listed in reuse_cards
        stage (str): 'main' or 'bonus': which question of the card is on stage
        photo_pending (bool): True from the pick until the host's screen has loaded the
            photo; the question timer only starts then
        zoom (int): Current zoom step of the photo (3 closest .. 1 whole photo)
        helps (int): Zoom-outs and hints taken on the open question; each lowers its worth
        hint_shown (bool): Whether the text hint is showing
        answers (dict): phones mode: player -> {"value", "correct"} for the open question
        last_results (dict): phones mode: player -> bool for the question just closed
        tile_numbers (dict): card id -> the number on its tile
        picked_by (dict): card id -> the player who turned that tile
        language (str): 'en' or 'ar': the language of every question in the game
        category_names (dict): category id -> its name in the game's language
    """
    PEEK_NEXT = False   # the player picks a tile; nothing is chosen ahead

    GAME_KEY = 'photowall'
    GAME_TITLE = 'Photo Wall | جدار الصور'
    PLAY_ENDPOINT = 'photowall_play'
    # On their turn a player picks the tile and takes the helps (zoom out, hint) themselves.
    PLAYER_ACTIONS = ('pick', 'choose', 'zoom_out', 'hint')
    # Defaults for rooms saved before these settings existed (restored after a deploy).
    language = 'en'
    category_names = {}

    def __init__(self, room_id, name, host, categories=None, max_players=10, question_types=None,
                 time_limit=30, tiles=5, answering='host', bonus='on', cards='fresh', reuse_cards='',
                 language='en'):
        self.language = language_code(language)
        self.category_names = {}
        self.tiles = max(1, int(tiles or 5))
        self.answering = 'phones' if answering == 'phones' else 'host'
        self.bonus = 'off' if bonus == 'off' else 'on'
        self.cards = cards if cards in ('fresh', 'random', 'same') else 'fresh'
        self.reuse_cards = [c for c in str(reuse_cards or '').split(',') if c]
        self.stage = 'main'
        self.zoom = 1
        self.hint_shown = False
        self.helps = 0                # zoom-outs and hints taken on the open question
        self.answers = {}
        self.last_results = {}
        self.tile_numbers = {}
        self.picked_by = {}
        self.card = None              # the whole card on stage (main question, bonus, photo)
        self.photo_pending = False    # True until the host's screen has loaded the photo
        super().__init__(room_id, name, host, categories, max_players, question_types, time_limit)

    # -- board ---------------------------------------------------------------
    def board_size(self, settings):
        return self.tiles

    def play_again_args(self):
        return {'reuse_cards': ','.join(self.tile_numbers)}

    def create_board(self, store, questions_per_category=None):
        """Build the wall: the same cards again, random cards, or the least-played ones."""
        reused = [store.get_card(card_id) for card_id in self.reuse_cards] if self.cards == 'same' else []
        reused = [card for card in reused
                  if card and store.image_path(card['id']) and has_language(card, self.language)]
        if reused:
            by_category = {}
            for card in reused:
                by_category.setdefault(card['category_id'], []).append((int(card.get('points', 300)), dict(card)))
            self.board = {category: organize_board(cards) for category, cards in by_category.items()}
            self.categories = list(self.board)
            self.answered_questions = set()
            self.total_questions = len(reused)
            result = (True, True, {})
        else:
            source = _CardsFor(store, self.language, shuffled=self.cards == 'random')
            result = super().create_board(source, self.tiles)
        if hasattr(store, 'category_name'):
            self.category_names = {category: store.category_name(category, self.language) for category in self.board}
        # Number the tiles: category by category, hardest first (PRJ-005).
        self.tile_numbers = {}
        for category in self.board:
            for points in sorted(self.board[category], reverse=True):
                for card in self.board[category][points]:
                    self.tile_numbers[card['id']] = len(self.tile_numbers) + 1
        return result

    def _texts(self, card):
        """The card's questions and hint in the game's language (the card's own if it lacks it)."""
        return card_texts(card, self.language) or card_texts(card, card.get('language'))

    def _category_label(self, category_id):
        return (self.category_names or {}).get(category_id) or display_category(category_id)

    def _find_card(self, card_id):
        for card in self.unanswered_questions():
            if card['id'] == card_id:
                return card
        return None

    # -- what a question is worth ---------------------------------------------
    def current_value(self):
        """Points the open question is worth, after any zoom-out or hint."""
        if not self.card:
            return 0
        if self.stage == 'bonus':
            return int((self.card.get('bonus') or {}).get('points', 100))
        return int(int(self.card.get('points', 0)) * max(LOWEST_SHARE, 1 - HELP_COST * self.helps))

    def _bonus_ready(self):
        """True when the card on stage has a bonus question that can be asked now."""
        if self.stage != 'main' or self.bonus != 'on' or not (self.card or {}).get('bonus'):
            return False
        if self.phase != PHASE_ANSWER or self.result is None:
            return False
        return self.answering == 'phones' or self.result is True

    # -- turn flow -------------------------------------------------------------
    def _put_on_stage(self, question, stage):
        question = dict(question)
        if question.get('type') == 'multiple_choice':
            options = list(question.get('options') or [])
            random.shuffle(options)
            question['options'] = options
        question.update(id=self.card['id'], category_id=self.card.get('category_id'))
        self.current_question = question
        self.stage = stage
        self.result = None
        self.chosen_option = None
        self.answers = {}
        self.last_results = {}
        self.question_seq += 1
        self.question_started_at = clock_start()
        self.question_active = True
        self.phase = PHASE_QUESTION
        self.notice = ''

    def pick_tile(self, card_id, actor=None):
        """Turn a tile over: its photo and main question go on stage."""
        if self.phase != PHASE_READY:
            return False
        card = self._find_card(card_id)
        if not card:
            return False
        self.answered_questions.add(card['id'])
        self.picked_by[card['id']] = self.current_player
        self.card = card
        self.zoom = ZOOM_START
        self.hint_shown = False
        self.helps = 0
        texts = self._texts(card)
        main = {key: texts[key] for key in ('question', 'options', 'correct_answer',
                                             'acceptable_answers', 'explanation')}
        self._put_on_stage(dict(card, **main), 'main')
        self.photo_pending = True     # the timer waits for the photo (see photo_ready)
        return True

    def photo_ready(self):
        """The host's screen has loaded the photo: the question timer starts now."""
        if not self.photo_pending or self.phase != PHASE_QUESTION:
            return False
        self.photo_pending = False
        self.question_started_at = clock_start()     # a second after the photo shows
        return True

    def time_left(self):
        if self.photo_pending and self.phase == PHASE_QUESTION:
            return self.time_limit
        return super().time_left()

    def start_bonus(self):
        if not self._bonus_ready():
            return False
        bonus = dict(self._texts(self.card)['bonus'] or self.card['bonus'])
        self.zoom = 1                 # the whole photo is known by now
        self.hint_shown = False
        self._put_on_stage(bonus, 'bonus')
        return True

    def reveal_answer(self):
        """Show the answer. In phones mode this also scores everybody's answer."""
        if self.phase != PHASE_QUESTION:
            return False
        value = self.current_value()
        self.photo_pending = False
        self.phase = PHASE_ANSWER
        self.question_active = False
        self.zoom = 1
        if self.stage == 'main':
            record_use(self.card['id'])
        if self.answering == 'phones':
            self.last_results = {p: bool(self.answers.get(p, {}).get('correct')) for p in self.players}
            right = [p for p, ok in self.last_results.items() if ok]
            for player in right:
                self.scores[player] = self.scores.get(player, 0) + value
            self.result = bool(right)
            self.notice = (f'{len(right)} of {len(self.players)} players answered correctly'
                           + (f' and earned {value} points' if right else ''))
        return True

    def _is_correct(self, value):
        question = self.current_question or {}
        if question.get('type') == 'text':
            return answers_match(str(value), str(question.get('correct_answer', '')),
                                 question.get('acceptable_answers') or [])
        return str(value).strip().lower() == str(question.get('correct_answer', '')).strip().lower()

    def player_answer(self, player, value):
        """Phones mode: record one player's answer; the question closes when everyone has answered."""
        if (self.answering != 'phones' or self.phase != PHASE_QUESTION or player not in self.players
                or player in self.answers or value in (None, '')):
            return False
        self.answers[player] = {'value': str(value)[:200], 'correct': self._is_correct(value)}
        if all(p in self.answers for p in self.players):
            self.reveal_answer()
        return True

    def _apply_result(self, is_correct):
        """Host mode: score the current player's answer."""
        player = self.current_player
        value = self.current_value()
        if is_correct:
            self.scores[player] = self.scores.get(player, 0) + value
            self.notice = f'{player} answered correctly and earned {value} points'
        else:
            self.notice = f'{player} answered incorrectly'

    def choose_option(self, value):
        if self.answering != 'host':
            return False
        return super().choose_option(value)

    def judge(self, is_correct):
        if self.answering != 'host':
            return False
        return super().judge(is_correct)

    def next_turn(self):
        if self._game_ending():
            self.finish()
            return
        self.advance_turn()
        self._reset_turn()

    def _reset_turn(self):
        super()._reset_turn()
        self.card = None
        self.stage = 'main'
        self.zoom = 1
        self.hint_shown = False
        self.helps = 0
        self.answers = {}
        self.last_results = {}

    def finish(self):
        super().finish()
        self.card = None

    def seat_can_be_claimed(self, player_name):
        """Phones mode: a player the host typed in when creating the room joins from
        their own device under that name. The host's own seat is never handed out."""
        return self.answering == 'phones' and player_name in self.players and player_name != self.host

    # -- actions -----------------------------------------------------------------
    def allows(self, player_name, action_id):
        """The player whose turn it is picks the tile and takes the helps. In phones
        mode every player also answers for themselves."""
        if action_id == 'answer':
            return (self.answering == 'phones' and self.phase == PHASE_QUESTION
                    and player_name not in self.answers)
        if action_id == 'pick':
            return self.phase == PHASE_READY and player_name == self.current_player
        if action_id == 'choose' and self.answering != 'host':
            return False
        return super().allows(player_name, action_id)

    def perform(self, action_id, value=None, actor=None):
        if action_id == 'pick':
            return self.pick_tile(value, actor)
        if action_id == 'answer':
            return self.player_answer(actor or self.host, value)
        if action_id == 'photo_ready':
            return self.photo_ready()
        return super().perform(action_id, value, actor)

    def _run_action(self, action_id, value):
        if action_id == 'zoom_out':
            self.zoom -= 1
            self.helps += 1
            return True
        if action_id == 'hint':
            self.hint_shown = True
            self.helps += 1
            return True
        if action_id == 'bonus':
            return self.start_bonus()
        return False

    def _actions(self):
        if self.phase == PHASE_READY:
            return []                 # the wall is the control: pick a tile
        if self.phase == PHASE_QUESTION:
            buttons = []
            if self.stage == 'main' and self.zoom > 1:
                buttons.append(action('zoom_out', 'Zoom Out | تبعيد', 'secondary'))
            if self.stage == 'main' and self._texts(self.card)['hint'] and not self.hint_shown:
                buttons.append(action('hint', 'Hint | تلميح', 'secondary'))
            return buttons + [action('reveal_answer', 'Reveal Answer | أظهر الجواب')]
        if self.phase == PHASE_ANSWER and self.result is None:
            return super()._actions()                     # host mode: Correct / Wrong
        if self.phase == PHASE_ANSWER:
            closing = [self.next_action()]
            if self._bonus_ready():
                points = int(self.card['bonus'].get('points', 100))
                return [action('bonus', bi_value('Bonus Question', f'+{points}', 'سؤال إضافي', ar_first=False), 'success')] + closing
            return closing
        return []

    # -- state for the page ----------------------------------------------------
    def _player_rows(self):
        ranked = sorted(self.players, key=lambda p: -self.scores.get(p, 0))
        waiting = self.answering == 'phones' and self.phase == PHASE_QUESTION
        return [{'name': p, 'score': self.scores.get(p, 0),
                 'answered': waiting and p in self.answers} for p in ranked]

    def _chips(self):
        chips = []
        if self.answering == 'phones' and self.phase == PHASE_QUESTION:
            chips.append({'label': 'Answered', 'ar': 'أجابوا', 'value': f'{len(self.answers)} / {len(self.players)}'})
        return chips

    def _wall(self):
        """The tiles by category, hardest first, for the page to draw."""
        wall = []
        for column, category in enumerate(self.board):
            tiles = []
            for points in sorted(self.board[category], reverse=True):
                for card in self.board[category][points]:
                    tiles.append({
                        'id': card['id'],
                        'points': int(card.get('points', points)),
                        'level': self.difficulty_level(card.get('points', points)),
                        'done': card['id'] in self.answered_questions,
                        'by': self.picked_by.get(card['id'], ''),
                    })
            # Tile codes: the column letter, then 1 for the easiest tile up
            # (A1 = first column, easiest). Tiles are listed hardest first.
            letter = chr(ord('A') + column)
            for index, tile in enumerate(tiles):
                tile['number'] = f'{letter}{len(tiles) - index}'
            wall.append({'category': self._category_label(category), 'tiles': tiles})
        return wall

    def get_state(self, is_host=False, viewer=None):
        state = super().get_state(is_host, viewer)
        phones = self.answering == 'phones'
        open_question = self.phase == PHASE_QUESTION
        state.update({
            'answering': self.answering,
            'stage': self.stage,
            'wall': self._wall(),
            'photo': None,
            'hint': self._texts(self.card)['hint'] if self.card and self.hint_shown and open_question else None,
            'language': self.language,
            # What a click on an answer does for this viewer: the host records the
            # current player's answer, or (phones mode) each player sends their own.
            'answer_action': None,
            'my_answer': None,
            'can_pick': self.phase == PHASE_READY and (is_host or viewer == self.current_player),
            'timer_waiting': self.photo_pending and open_question,
            'stage': self.stage,                 # 'bonus' while the bonus question is on (its own sound)
        })
        if state['question'] is not None:
            # The gauge shows what the question is worth now, after any zoom-out or hint.
            state['question']['points'] = self.current_value()
            state['question']['category'] = self._category_label((self.card or {}).get('category_id'))
        if self.card and self.phase in (PHASE_QUESTION, PHASE_ANSWER):
            photo = self.card.get('photo') or {}
            state['photo'] = {
                'card': self.card['id'], 'width': photo.get('width'), 'height': photo.get('height'),
                # The file's content hash: a replaced photo gets a new address, so no browser shows the old one.
                'version': os.path.splitext(str(photo.get('file') or ''))[0].rpartition('_')[2],
                'scale': ZOOM_SCALE.get(self.zoom, 1.0), 'focus': photo.get('focus') or [0.5, 0.5],
            }
            if self.phase == PHASE_ANSWER:      # the credit names the file, so it waits for the answer
                state['photo']['credit'] = {key: photo.get(key, '') for key in
                                            ('author', 'license', 'license_url', 'source_url')}
        if phones:
            mine = self.answers.get(viewer) if viewer else None
            state['my_answer'] = mine['value'] if mine else None
            if open_question and viewer in self.players and not mine:
                state['answer_action'] = 'answer'
            if self.phase == PHASE_ANSWER:
                # Each player sees their own result; the answer they gave is marked.
                state['result'] = self.last_results.get(viewer) if viewer else None
                if state['question'] is not None:
                    state['question']['chosen'] = (self.answers.get(viewer) or {}).get('value')
        elif open_question and is_host:
            state['answer_action'] = 'choose'
        if phones and open_question and state['question'] and state['question'].get('choices') == [] \
                and state['answer_action'] == 'answer':
            state['question']['typed'] = True       # a written answer: the page shows a text box
        return state
