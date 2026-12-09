"""
Quiz stage routes: create, play and host actions for a turn-based trivia game.

Each game module (Survival, The Ladder) calls ``register_quiz_game_routes``
with its own room class, so the games share one set of well-tested routes
while app.py stays lean. For a game whose ``GAME_KEY`` is ``survival`` this
registers:

    /survival/create_room   (GET, POST)  endpoint survival_create_room
    /survival/play/<room_id>             endpoint survival_play
    /survival/action        (POST, JSON) endpoint survival_action

Live updates come from the central /api/game_updates/<room_id> endpoint
(PRJ-010), which carries the room's ``get_state()`` as ``game_state``.
"""
from __future__ import annotations

import uuid

from flask import jsonify, redirect, render_template, request, session, url_for

from contents.quiz_stage.quiz_room import PHASE_OVER, PHASE_QUESTION, display_category


def categories_with_questions(question_uploader):
    """Categories derived live from the question database (PRJ-003): {id: {"name"}}."""
    try:
        question_uploader.load_questions()
    except Exception:
        pass
    # A store with its own category names (photo cards: categories.json) names them itself.
    name_of = getattr(question_uploader, 'category_name', None) or display_category
    categories = {}
    for question in getattr(question_uploader, 'questions', {}).values():
        category_id = question.get('category_id', 'general')
        if category_id not in categories:
            categories[category_id] = {'name': name_of(category_id)}
    return categories


def read_number(form, option):
    """A whole number from the form, kept inside the option's min..max."""
    try:
        value = int(form.get(option['name'], option['default']))
    except (TypeError, ValueError):
        value = option['default']
    return max(option['min'], min(option['max'], value))


def read_option(form, option):
    """One game setting from the create form, by its type: number (default), select (a
    small number menu, min..max), choice or hidden."""
    kind = option.get('type', 'number')
    if kind == 'choice':
        value = form.get(option['name'], option['default'])
        return value if value in [choice[0] for choice in option['choices']] else option['default']
    if kind == 'hidden':
        return (form.get(option['name']) or '').strip()[:2000]
    return read_number(form, option)


def snapshot(room):
    """The parts of a room that game events are derived from."""
    return {
        'seq': room.question_seq,
        'result': room.result,
        'scores': dict(room.scores),
        'current_player': room.current_player,
        'phase': room.phase,
    }


# A move that the changes below do not already describe: its own line in the
# game status, so every action is logged. {player} is the player whose turn it is.
STAGE_ACTION_LINES = {
    'reveal_answer': 'The answer was revealed',
    'hint': '{player} took a hint',
    'zoom_out': '{player} zoomed the photo out',
    'bonus': '{player} went for the bonus question',
    'climb': '{player} climbs for more points',
    'bank': '{player} banked the points',
}


def record_events(room_id, room, before, add_game_event, action_id=None):
    """Log what one action changed through the central event system (PRJ-006).
    Every action leaves at least one line in the game status."""
    player = before['current_player']
    judged = before['result'] is None and room.result is not None

    line = STAGE_ACTION_LINES.get(action_id)
    if line:
        add_game_event(room_id, 'action', {'player_name': player, 'action': action_id,
                                           'message': line.format(player=player)})

    if room.question_seq != before['seq'] and room.phase == PHASE_QUESTION:
        question = room.current_question
        category = display_category(question.get('category_id'))
        add_game_event(room_id, 'question_selected', {
            'player_name': player,
            'category': category,
            'points': question.get('points'),
            'message': f"{player} got a {question.get('points')}-point question from {category}",
        })
    if judged:
        outcome = 'correctly' if room.result else 'incorrectly'
        add_game_event(room_id, 'answer_evaluated', {
            'player_name': player,
            'is_correct': room.result,
            'message': room.notice or f'{player} answered {outcome}',
        })
    for name, new_score in room.scores.items():
        old_score = before['scores'].get(name, 0)
        if new_score != old_score:
            add_game_event(room_id, 'score_changed', {
                'player_name': name,
                'old_score': old_score,
                'new_score': new_score,
                'message': (room.notice if not judged and room.notice else f'{name} now has {new_score} points'),
            })
    if room.current_player != player:
        add_game_event(room_id, 'turn_switch', {
            'previous_player': player,
            'new_player': room.current_player,
            'message': f'Turn switched from {player} to {room.current_player}',
        })
    if room.phase == PHASE_OVER and before.get('phase') != PHASE_OVER:
        add_game_event(room_id, 'game_over', {'message': 'Game over: final results'})


def register_quiz_game_routes(app, room_cls, game_rooms, game_status_manager, question_uploader,
                              add_game_event, admin_setup, options, availability_url=None):
    """Register the create / play / action routes of one quiz stage game.

    Args:
        app (Flask): The Flask application instance.
        room_cls: The game's room class (a QuizStageRoom subclass).
        game_rooms (dict): Shared dict of room_id -> game room instance.
        game_status_manager: Persistence and events manager.
        question_uploader: QuestionUploader instance for fetching questions.
        add_game_event (callable): Function to append a game event.
        admin_setup: AdminSetup instance to read game settings.
            A small number menu is {"type": "select", "name", "label", "min", "max", "default"}.
            For a game with its own content (Photo Wall) this is its store: anything
            with ``questions``, ``load_questions``, ``remove_duplicate_questions`` and
            ``get_questions_by_category``.
        options (list): Game settings on the create form, passed to room_cls by name. Each is
            a number {"name", "label", "min", "max", "default"}, a choice
            {"type": "choice", "name", "label", "default", "choices": [(value, label), ...]}
            or a hidden value {"type": "hidden", "name", "default"} filled from the page address.
        availability_url (str): Address the create form asks which categories have enough
            content. Default: the question bank's.
    """
    key = room_cls.GAME_KEY
    create_endpoint, play_endpoint, action_endpoint = f'{key}_create_room', f'{key}_play', f'{key}_action'

    def find_room(room_id):
        """The room from memory or persistence (PRJ-011); None if it is not this game's."""
        if not room_id:
            return None
        if room_id not in game_rooms:
            loaded = game_status_manager.load_game_room(room_id)
            if not loaded:
                return None
            game_rooms[room_id] = loaded
        room = game_rooms[room_id]
        return room if isinstance(room, room_cls) else None

    def create_room():
        settings = admin_setup.game_settings
        max_players = settings.get('max_players_per_room', 10)
        max_categories = settings.get('max_categories_per_room', 7)

        if request.method == 'POST':
            room_name = (request.form.get('room_name') or '').strip()
            host_name = (request.form.get('host_name') or '').strip()
            question_types = request.form.getlist('question_types')
            if not room_name or not host_name or not question_types:
                session['error_modal'] = 'Please fill in all fields and select at least one question type.'
                return redirect(url_for(create_endpoint))

            question_uploader.load_questions()
            question_uploader.remove_duplicate_questions()
            selected = request.form.getlist('categories') or list(categories_with_questions(question_uploader))
            selected = selected[:max_categories]

            room_id = f'{key}_{uuid.uuid4().hex[:8]}'
            room = room_cls(room_id, room_name, host_name, selected, max_players=max_players,
                            question_types=question_types,
                            time_limit=settings.get('default_time_limit', 30),
                            **{option['name']: read_option(request.form, option) for option in options})
            for name in request.form.getlist('additional_players'):
                if name.strip() and not room.add_player(name.strip()) and len(room.players) >= max_players:
                    session['error_modal'] = f'Maximum number of players ({max_players}) reached. Some players were not added.'
                    break

            _, enough_questions, error_details = room.create_board(question_uploader, room.board_size(settings))
            if not enough_questions:
                message = error_details.get('overall_message') or "Couldn't find enough questions of the selected criteria."
                session['error_modal'] = message.replace('\n', '<br>')
                return redirect(url_for(create_endpoint))

            game_rooms[room_id] = room
            game_status_manager.persist_game_room(room_id, room)
            session['room_id'] = room_id
            session['player_name'] = host_name
            add_game_event(room_id, 'game_started', {
                'player_name': host_name,
                'message': f'{room_cls.GAME_TITLE} game started by {host_name}',
                'categories': selected,
                'question_types': question_types,
                'players': room.players,
            })
            return redirect(url_for(play_endpoint, room_id=room_id))

        categories = categories_with_questions(question_uploader)
        # "Play again" links pre-fill the same players: ?host=Name&players=A,B,C
        prefill_players = [p.strip() for p in (request.args.get('players') or '').split(',') if p.strip()]
        # Filter tags for the category picker (contents/category_tags.json).
        from questionmanagement.category_tags import category_tag_filters
        # A content store with its own category tags (photo cards) passes them; the rest use the file's.
        own_tags = getattr(question_uploader, 'category_tag_map', None)
        tag_groups, category_tags = category_tag_filters(list(categories),
                                                         mapping=own_tags() if callable(own_tags) else None)
        return render_template('QuizStage/create_room.html', game_title=room_cls.GAME_TITLE,
                               create_endpoint=create_endpoint, options=options, categories=categories,
                               max_players=max_players, max_categories=max_categories,
                               availability_url=availability_url,
                               hidden_values={o['name']: read_option(request.args, o)
                                              for o in options if o.get('type') == 'hidden'},
                               prefill_host=(request.args.get('host') or '').strip(),
                               prefill_players=prefill_players,
                               tag_groups=tag_groups, category_tags=category_tags)

    def play(room_id):
        room = find_room(room_id)
        if not room:
            session['error_modal'] = 'Game room not found.'
            return redirect(url_for('index'))
        player_name = session.get('player_name')
        if not player_name or player_name not in room.players:
            session['error_modal'] = 'You are not a player in this room.'
            return redirect(url_for('index'))
        is_host = room.is_host(player_name)
        return render_template('QuizStage/play.html', room=room, player_name=player_name, is_host=is_host,
                               game_title=room_cls.GAME_TITLE, state=room.get_state(is_host, viewer=player_name),
                               action_url=url_for(action_endpoint),
                               play_again_url=url_for(
                                   create_endpoint, host=room.host,
                                   players=','.join(p for p in room.players if p != room.host),
                                   **room.play_again_args()))

    def run_action():
        room_id = request.form.get('room_id')
        room = find_room(room_id)
        if not room:
            return jsonify({'success': False, 'message': 'Game room not found.'}), 404
        actor = session.get('player_name')
        action_id = request.form.get('action')
        is_host = room.is_host(actor)
        # The host runs the game; a game may let its players do some things themselves.
        if not is_host and not (actor in room.players and room.allows(actor, action_id)):
            return jsonify({'success': False, 'message': 'Only the host can run the game.'}), 403

        before = snapshot(room)
        done = room.perform(action_id, request.form.get('value'), actor=actor)
        if done:
            record_events(room_id, room, before, add_game_event, action_id)
            game_status_manager.persist_game_room(room_id, room)
        return jsonify({'success': bool(done),
                        'message': '' if done else 'That move is not available right now.',
                        'game_state': room.get_state(is_host, viewer=actor)})

    app.add_url_rule(f'/{key}/create_room', create_endpoint, create_room, methods=['GET', 'POST'])
    app.add_url_rule(f'/{key}/play/<room_id>', play_endpoint, play)
    app.add_url_rule(f'/{key}/action', action_endpoint, run_action, methods=['POST'])
    return app
