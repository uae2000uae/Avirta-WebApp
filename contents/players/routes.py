"""
Joining a game from a phone, and playing it there.

    /join_room                       type the Room ID (the home button; a QR code skips it)
    /join/<room_id>                  take over a player nobody controls, or ask to join as a new one
    /player/<room_id>                the phone page: board, question, timer, status, tools, scores
    /api/join/<room_id>              (JSON) free seats and the answer to this phone's join request
    /api/player/<room_id>            (JSON) what this player sees now
    /api/player/<room_id>/action     (JSON, POST) something this player does
    /api/join_requests               (JSON) the host's screen: who is asking to join; POST answers one

Taking a player over is immediate. A new player waits until the host admits
them from the host's screen (static/js/joinrequests.js, loaded on every game page).
"""
from __future__ import annotations

from types import SimpleNamespace

from flask import jsonify, redirect, render_template, request, session, url_for

from contents.accounts import host_settings
from contents.players.adapters import adapter_for, game_title, host_endpoint
from contents.players.seats import clean_name, registry

EVENTS_SHOWN = 6


def register_player_routes(app, game_rooms, game_status_manager, add_game_event, admin_setup,
                           question_uploader, columns):
    """Register the join and phone routes.

    Args:
        columns: Knowledge Columns helpers that live with its routes in app.py:
            ``open(room, question)``, ``settle(room_id, room, question, player, answer=...)``
            and ``seconds_left(room)``.
    """
    ctx = SimpleNamespace(
        add_event=lambda *args, **kwargs: add_game_event(*args, **kwargs),
        question_uploader=question_uploader,
        columns=columns,
        time_limit=lambda room=None: host_settings.for_room('default_time_limit', room),
    )

    # -- rooms and sessions ----------------------------------------------------
    def find_room(room_id, touch=True):
        """The room and its adapter. ``touch=False`` reads it without marking it
        changed, so the phones' polling never rewrites the stored room."""
        if not room_id:
            return None, None
        room = None
        if not touch and hasattr(game_rooms, 'peek'):
            room = game_rooms.peek(room_id)
        if room is None:
            if room_id not in game_rooms:
                loaded = game_status_manager.load_game_room(room_id)
                if not loaded:
                    return None, None
                game_rooms[room_id] = loaded
            room = game_rooms[room_id]
        adapter = adapter_for(room)
        return (room, adapter) if adapter else (None, None)

    def is_host(room_id, room, adapter):
        return (session.get('room_id') == room_id and session.get('seat_room') != room_id
                and session.get('player_name') == adapter.host(room))

    def my_seat(room_id, room, adapter):
        """The seat this phone controls, or None. Also this phone's heartbeat."""
        if session.get('seat_room') != room_id:
            return None
        seat = session.get('player_name')
        if seat in adapter.seats(room) and registry.holds(room_id, seat, session.get('seat_key')):
            return seat
        return None

    def sit_down(room_id, seat, key):
        for stale in ('current_question', 'acting_player', 'answer_result', 'join_request'):
            session.pop(stale, None)
        session['room_id'] = room_id
        session['player_name'] = seat
        session['seat_room'] = room_id
        session['seat_key'] = key

    def stand_up(room_id):
        if session.get('seat_room') == room_id:
            registry.release(room_id, session.get('player_name'), session.get('seat_key'))
            for key in ('room_id', 'player_name', 'seat_room', 'seat_key'):
                session.pop(key, None)

    def my_request(room_id):
        pending = session.get('join_request') or {}
        return pending.get('id') if pending.get('room_id') == room_id else None

    def max_players(room=None):
        return host_settings.for_room('max_players_per_room', room)

    def room_for_new_player(room_id, room, adapter):
        """None when a new player can ask to join, else the reason (English, Arabic)."""
        if not adapter.accepts_new_players(room):
            return ('This game takes no new players.', 'هذه اللعبة لا تقبل لاعبين جدداً.')
        if len(adapter.members(room)) + len(registry.waiting(room_id)) >= max_players(room):
            return (f'This game is full ({max_players(room)} players).', 'هذه اللعبة ممتلئة.')
        return None

    def join_state(room_id, room, adapter):
        """What the join page shows: every player in the game (the free ones can be
        taken), and where this phone's request stands."""
        free = [seat for seat in adapter.seats(room) if not registry.is_taken(room_id, seat)]
        state = {
            'seats': free,
            'players': [{'name': name, 'free': name in free} for name in adapter.members(room)],
            'can_request': room_for_new_player(room_id, room, adapter) is None,
            'request': None,
        }
        request_id = my_request(room_id)
        if request_id:
            item = registry.request_status(room_id, request_id)
            if not item:
                session.pop('join_request', None)
            elif item['status'] == 'admitted':
                key = registry.claim(room_id, item['name'])
                registry.drop_request(room_id, request_id)
                if key:
                    sit_down(room_id, item['name'], key)
                    state['go'] = url_for('player_page', room_id=room_id)
                else:
                    session.pop('join_request', None)
            elif item['status'] == 'rejected':
                registry.drop_request(room_id, request_id)
                session.pop('join_request', None)
                state['request'] = {'status': 'rejected', 'name': item['name']}
            else:
                state['request'] = {'status': 'waiting', 'name': item['name']}
        return state

    # -- joining -----------------------------------------------------------------
    def join_room():
        """Step one: the Room ID. An invite link or QR code (/join_room?room=<id>) skips it."""
        room_id = (request.values.get('room_id') or request.args.get('room') or '').strip()
        if request.method == 'POST' or room_id:
            if not room_id:
                error = ('Enter the Room ID from the host.', 'أدخل رقم الغرفة من المضيف.')
            elif find_room(room_id)[0] is None:
                error = ('No game has this Room ID. Check it with the host.',
                         'لا توجد لعبة بهذا الرقم. تحقق منه مع المضيف.')
            else:
                return redirect(url_for('join_seats', room_id=room_id))
            return render_template('Player/join_room.html', room_id=room_id, error=error)
        return render_template('Player/join_room.html', room_id='', error=None)

    def join_seats(room_id):
        """Step two: pick a player nobody controls, or ask the host to join as a new one."""
        room, adapter = find_room(room_id)
        if not room:
            return render_template('Player/join_room.html', room_id=room_id, error=(
                'No game has this Room ID. Check it with the host.', 'لا توجد لعبة بهذا الرقم. تحقق منه مع المضيف.'))
        if is_host(room_id, room, adapter):
            return redirect(url_for(host_endpoint(room), room_id=room_id))
        if my_seat(room_id, room, adapter):
            return redirect(url_for('player_page', room_id=room_id))
        state = join_state(room_id, room, adapter)
        if state.get('go'):
            return redirect(state['go'])
        error = session.pop('join_error', None)
        return render_template('Player/join.html', room=room, room_id=room_id, state=state, error=error,
                               title=game_title(room), teams=adapter.teams)

    def join_claim(room_id):
        room, adapter = find_room(room_id)
        if not room:
            return redirect(url_for('join_room'))
        if is_host(room_id, room, adapter):
            return redirect(url_for(host_endpoint(room), room_id=room_id))
        seat = request.form.get('seat') or ''
        key = registry.claim(room_id, seat) if seat in adapter.seats(room) else None
        if not key:
            session['join_error'] = ['Someone just took that player. Pick another one.',
                                     'أخذ شخص آخر هذا اللاعب للتو. اختر لاعباً آخر.']
            return redirect(url_for('join_seats', room_id=room_id))
        request_id = my_request(room_id)
        if request_id:
            registry.drop_request(room_id, request_id)
        sit_down(room_id, seat, key)
        add_game_event(room_id, 'player_joined', {
            'player_name': seat, 'message': f'{seat} is now playing from their own phone'})
        return redirect(url_for('player_page', room_id=room_id))

    def join_request(room_id):
        room, adapter = find_room(room_id)
        if not room:
            return redirect(url_for('join_room'))
        if is_host(room_id, room, adapter):
            return redirect(url_for(host_endpoint(room), room_id=room_id))
        name = clean_name(request.form.get('player_name'))
        taken = {n.casefold() for n in adapter.members(room)} | {n.casefold() for n in registry.waiting_names(room_id)}
        error = None
        if not name:
            error = ['Enter your name.', 'أدخل اسمك.']
        elif name.casefold() in taken:
            error = ['That name is already in this game. Pick it from the list, or use another name.',
                     'هذا الاسم موجود في اللعبة. اختره من القائمة أو استخدم اسماً آخر.']
        else:
            reason = room_for_new_player(room_id, room, adapter)
            error = list(reason) if reason else None
        if error:
            session['join_error'] = error
        else:
            old = my_request(room_id)
            if old:
                registry.drop_request(room_id, old)
            session['join_request'] = {'room_id': room_id, 'id': registry.request(room_id, name)}
        return redirect(url_for('join_seats', room_id=room_id))

    def join_cancel(room_id):
        request_id = my_request(room_id)
        if request_id:
            registry.drop_request(room_id, request_id)
        session.pop('join_request', None)
        return redirect(url_for('join_seats', room_id=room_id))

    def api_join(room_id):
        room, adapter = find_room(room_id, touch=False)
        if not room:
            return jsonify({'ended': True}), 404
        return jsonify(join_state(room_id, room, adapter))

    # -- the host's side: admit or reject ----------------------------------------
    def api_join_requests():
        room_id = session.get('room_id')
        room, adapter = find_room(room_id, touch=False)
        if not room or not is_host(room_id, room, adapter):
            return jsonify({'host': False, 'requests': []})
        return jsonify({'host': True, 'requests': registry.waiting(room_id), 'notice': registry.notice(room_id)})

    def api_join_answer(request_id):
        room_id = session.get('room_id')
        room, adapter = find_room(room_id)
        if not room or not is_host(room_id, room, adapter):
            return jsonify({'success': False, 'message': 'Only the host can let players in.'}), 403
        admit = request.form.get('answer') == 'admit'
        waiting = {item['id']: item['name'] for item in registry.waiting(room_id)}
        name = waiting.get(request_id)
        if name is None:
            return jsonify({'success': False, 'message': 'That request is no longer waiting.'}), 404
        message = ''
        if admit:
            full = len(adapter.members(room)) >= max_players(room)
            if full or not adapter.accepts_new_players(room) or not adapter.add_player(room, name):
                admit = False
                message = f'{name} could not be added: the game is full or the name is taken.'
            else:
                game_status_manager.persist_game_room(room_id, room)
                add_game_event(room_id, 'player_joined', {
                    'player_name': name, 'message': f'{name} joined the game'})
        registry.answer(room_id, request_id, admit)
        return jsonify({'success': True, 'admitted': admit, 'message': message,
                        'requests': registry.waiting(room_id)})

    # -- the phone page ------------------------------------------------------------
    def player_page(room_id):
        room, adapter = find_room(room_id)
        if not room:
            session['error_modal'] = 'Game room not found.'
            return redirect(url_for('index'))
        if is_host(room_id, room, adapter):
            return redirect(url_for(host_endpoint(room), room_id=room_id))
        seat = my_seat(room_id, room, adapter)
        if not seat:
            return redirect(url_for('join_seats', room_id=room_id))
        return render_template('Player/play.html', room_id=room_id, seat=seat,
                               view=player_view(room_id, room, adapter, seat))

    def player_view(room_id, room, adapter, seat):
        view = adapter.view(room, seat, ctx)
        events = game_status_manager.get_events(room_id) or []
        view['events'] = [{'at': event.get('timestamp'), 'text': (event.get('data') or {}).get('message', '')}
                          for event in events[-EVENTS_SHOWN:] if (event.get('data') or {}).get('message')]
        view['notice'] = registry.notice(room_id, viewer=seat)       # another player's last move
        # Who is in the game (team games: the teams a phone plays for). When it
        # grows the phone plays the join sound, as the host's screen does.
        view['joined'] = ([team for team in adapter.seats(room) if registry.is_taken(room_id, team)]
                          if adapter.teams else list(adapter.members(room)))
        return view

    def api_player(room_id):
        room, adapter = find_room(room_id, touch=False)
        if not room:
            return jsonify({'ended': True}), 404
        seat = my_seat(room_id, room, adapter)
        if not seat:
            return jsonify({'lost': True, 'join_url': url_for('join_seats', room_id=room_id)}), 409
        return jsonify(player_view(room_id, room, adapter, seat))

    def api_player_action(room_id):
        room, adapter = find_room(room_id)
        if not room:
            return jsonify({'ended': True}), 404
        seat = my_seat(room_id, room, adapter)
        if not seat:
            return jsonify({'lost': True, 'join_url': url_for('join_seats', room_id=room_id)}), 409
        done = adapter.act(room, room_id, seat, request.form.get('action'), request.form.get('value'), ctx)
        if done:
            game_status_manager.persist_game_room(room_id, room)
            note = adapter.note(seat, request.form.get('action'))
            if note:
                registry.announce(room_id, seat, note)      # the host and the other phones pop it up
        view = player_view(room_id, room, adapter, seat)
        view['done'] = bool(done)
        return jsonify(view)

    def player_leave(room_id):
        """Let go of the player: they stay in the game for someone else (or the host) to play."""
        seat = session.get('player_name') if session.get('seat_room') == room_id else None
        stand_up(room_id)
        if seat and find_room(room_id, touch=False)[0]:
            add_game_event(room_id, 'player_left', {
                'player_name': seat, 'message': f'{seat} is no longer played from a phone'})
        return redirect(url_for('index'))

    app.add_url_rule('/join_room', 'join_room', join_room, methods=['GET', 'POST'])
    app.add_url_rule('/join/<room_id>', 'join_seats', join_seats)
    app.add_url_rule('/join/<room_id>/claim', 'join_claim', join_claim, methods=['POST'])
    app.add_url_rule('/join/<room_id>/request', 'join_request', join_request, methods=['POST'])
    app.add_url_rule('/join/<room_id>/cancel', 'join_cancel', join_cancel, methods=['POST'])
    app.add_url_rule('/api/join/<room_id>', 'api_join', api_join)
    app.add_url_rule('/api/join_requests', 'api_join_requests', api_join_requests)
    app.add_url_rule('/api/join_requests/<request_id>', 'api_join_answer', api_join_answer, methods=['POST'])
    app.add_url_rule('/player/<room_id>', 'player_page', player_page)
    app.add_url_rule('/player/<room_id>/leave', 'player_leave', player_leave, methods=['POST'])
    app.add_url_rule('/api/player/<room_id>', 'api_player', api_player)
    app.add_url_rule('/api/player/<room_id>/action', 'api_player_action', api_player_action, methods=['POST'])
    return app
