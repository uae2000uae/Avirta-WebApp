"""
The Hive (Hex) game routes and entry point module.

This module encapsulates all Flask route handlers and logic solely related to
The Hive game so that app.py stays lean. It defines a function to register
routes on a given Flask app instance using shared state provided by app.py.
"""
from __future__ import annotations

from flask import render_template, request, redirect, url_for, session, flash, jsonify

# Import game room class local to the Hive game
from contents.thehive.hex_game_room import HexGameRoom, hive_question_fits
from contents.players.seats import registry
from questionmanagement.category_tags import category_tag_filters, categories_matching_tags

BOARD_CELLS = 25


def register_hive_routes(app, game_rooms, game_status_manager, question_uploader, add_game_event,
                         admin_setup=None):
    """Register The Hive (Hex) game routes on the given Flask app.

    Args:
        app (Flask): The Flask application instance.
        game_rooms (dict): Shared dict of room_id -> game room instance.
        game_status_manager: Persistence and events manager with load/persist APIs.
        question_uploader: QuestionUploader instance for fetching questions.
        add_game_event (callable): Function to append a game event.
        admin_setup: kept for symmetry with the other games; optional.
    """

    def category_ids():
        try:
            question_uploader.load_questions()
        except Exception:
            pass
        return sorted({q.get('category_id', 'general') for q in getattr(question_uploader, 'questions', {}).values()})

    def pool_size(points, categories):
        n = 0
        for q in getattr(question_uploader, 'questions', {}).values():
            if not hive_question_fits(q, categories):
                continue
            try:
                if int(q.get('points') or 0) in points:
                    n += 1
            except (TypeError, ValueError):
                pass
        return n

    def may_play(hex_room, room_id):
        """Who may pick a cell or answer: the host's screen (the browser that made the
        room), or the phone that controls the team whose turn it is."""
        if session.get('room_id') != room_id:
            return False
        if session.get('seat_room') != room_id:
            return session.get('player_name') == hex_room.team_a
        from contents.players.seats import registry
        team = session.get('player_name')
        return team == hex_room.current_team_turn and registry.holds(room_id, team, session.get('seat_key'))

    def render_form():
        tag_groups, _ = category_tag_filters(category_ids())
        return render_template('thehive/create_room.html', default_points=[100, 200, 300, 400, 500],
                               tag_groups=tag_groups, board_cells=BOARD_CELLS)

    @app.route('/hex/create_room', methods=['GET', 'POST'])
    def hex_create_room():
        if request.method == 'POST':
            # Extract form data
            room_id = request.form.get('room_id', '').strip() or None
            room_name = request.form.get('room_name', '').strip()
            team_a = request.form.get('team_a', 'Team A').strip() or 'Team A'
            team_b = request.form.get('team_b', 'Team B').strip() or 'Team B'

            # Point values: from multi-select checkboxes or comma-separated input
            point_values = []
            pv_list = request.form.getlist('point_values')
            if pv_list:
                try:
                    point_values = [int(x) for x in pv_list if str(x).strip()]
                except Exception:
                    point_values = []
            else:
                # Fallback to a single text field with comma/space separated values
                point_values_raw = request.form.get('point_values', '')
                if point_values_raw:
                    try:
                        cleaned = point_values_raw.replace(' ', ',')
                        point_values = [int(x) for x in cleaned.split(',') if x.strip()]
                    except Exception:
                        point_values = []

            # Questions come from every category the chosen tags allow
            # (no tags = every category); always multiple choice.
            tags = request.form.getlist('tags')
            categories = categories_matching_tags(category_ids(), tags) if tags else []
            if not point_values:
                session['error_modal'] = 'Choose at least one point value.'
                return redirect(url_for('hex_create_room'))
            if tags and not categories:
                session['error_modal'] = 'No category has all the chosen tags. Choose different tags.'
                return redirect(url_for('hex_create_room'))

            # Create a new room id if not supplied
            import uuid
            if not room_id:
                room_id = str(uuid.uuid4())[:8]

            # Determine room display name
            display_name = room_name or f"{team_a} vs {team_b}"

            # Create the Hex game room (expects team_b and no unsupported kwargs)
            hex_room = HexGameRoom(room_id, display_name, team_a, team_b, point_values=point_values,
                                   categories=categories, tags=tags)

            # Create the board; if not enough questions, show details
            try:
                question_uploader.load_questions()
            except Exception:
                pass
            success, enough_questions, error_details = hex_room.create_board(question_uploader)
            if not success:
                session['error_modal'] = (
                    (error_details or {}).get('overall_message', 'Not enough questions for these settings.')
                    + ' Choose more tags or point values and try again.')
                return redirect(url_for('hex_create_room'))

            # Store in-memory and persist
            game_rooms[room_id] = hex_room
            try:
                game_status_manager.persist_game_room(room_id, hex_room)
            except Exception:
                pass

            # Default session context: host is team_a
            session['room_id'] = room_id
            session['player_name'] = team_a

            add_game_event(room_id, 'game_started', {
                'message': f'The Hive game started: {team_a} vs {team_b}',
                'teams': [team_a, team_b],
                'point_values': point_values,
                'tags': tags,
                'categories': categories,
            })

            return redirect(url_for('hex_play', room_id=room_id))

        return render_form()

    @app.route('/api/hex/pool')
    def hex_pool():
        """How many questions the chosen points and tags give the board
        (it needs 25), and how many categories that covers."""
        try:
            points = {int(x) for x in request.args.get('point_values', '').split(',') if x.strip()}
        except ValueError:
            points = set()
        tags = [t for t in request.args.get('tags', '').split(',') if t]
        all_ids = category_ids()
        categories = categories_matching_tags(all_ids, tags) if tags else all_ids
        count = pool_size(points, set(categories)) if categories else 0
        return jsonify({'count': count, 'board_cells': BOARD_CELLS,
                        'categories': len(categories), 'enough': count >= BOARD_CELLS})

    @app.route('/hex/play/<room_id>')
    def hex_play(room_id):
        if room_id not in game_rooms:
            loaded = game_status_manager.load_game_room(room_id)
            if not loaded:
                flash('Room not found', 'error')
                return redirect(url_for('index'))
            game_rooms[room_id] = loaded
        hex_room = game_rooms[room_id]
        # A phone that controls a team plays from the players' page.
        if session.get('seat_room') == room_id:
            return redirect(url_for('player_page', room_id=room_id))
        # Seconds to answer: the admin's time setting, as in the other games.
        seconds = int((admin_setup.game_settings.get('default_time_limit', 30) if admin_setup else 30) or 30)
        is_host = session.get('room_id') == room_id and session.get('player_name') == hex_room.team_a
        return render_template('thehive/play.html', room=hex_room.to_dict(), hive_seconds=seconds, is_host=is_host)

    @app.route('/hex/select_cell', methods=['POST'])
    def hex_select_cell():
        room_id = request.form.get('room_id')
        cell_index = int(request.form.get('cell_index', -1))
        if room_id not in game_rooms:
            return jsonify({'success': False, 'message': 'Room not found'}), 404
        hex_room = game_rooms[room_id]
        if not may_play(hex_room, room_id):
            return jsonify({'success': False, 'message': 'Only the host or the team whose turn it is can play.'}), 403
        if hex_room.current_cell_index is not None and hex_room.current_cell_index != cell_index:
            return jsonify({'success': False, 'message': 'A question is already open.'})
        result = hex_room.select_cell(cell_index, question_uploader)
        if result.get('success'):
            from contents.players.adapters import hive_pick_event
            hive_pick_event(add_game_event, room_id, hex_room.current_team_turn, result)
            result['cell'] = hex_room.public_cell(result['cell'])    # the answer stays on the server
        game_status_manager.persist_game_room(room_id, hex_room)
        return jsonify(result)

    @app.route('/hex/answer', methods=['POST'])
    def hex_answer():
        room_id = request.form.get('room_id')
        team_name = request.form.get('team_name')
        answer = request.form.get('answer')
        if room_id not in game_rooms:
            return jsonify({'success': False, 'message': 'Room not found'}), 404
        hex_room = game_rooms[room_id]
        if not may_play(hex_room, room_id):
            return jsonify({'success': False, 'message': 'Only the host or the team whose turn it is can play.'}), 403
        team_name = hex_room.current_team_turn        # the answer always counts for the team whose turn it is
        res = hex_room.submit_answer(team_name, answer)
        if res.get('success'):
            res['result_seq'] = (hex_room.last_result or {}).get('seq')
            from contents.players.adapters import hive_answer_event
            hive_answer_event(add_game_event, room_id, team_name, res,
                              timed_out=request.form.get('timed_out') == '1')
        game_status_manager.persist_game_room(room_id, hex_room)
        return jsonify(res)

    @app.route('/hex/scores/<room_id>')
    def hex_scores(room_id):
        """The Hive scoreboard: cells and points each team has claimed. Shown
        only as a pop-up over the board (ui.js fetches it with ?popup=1); a
        plain visit goes to the board, which opens the pop-up itself."""
        if room_id not in game_rooms:
            loaded = game_status_manager.load_game_room(room_id)
            if not loaded:
                flash('Room not found', 'error')
                return redirect(url_for('index'))
            game_rooms[room_id] = loaded
        if request.args.get('popup') != '1':
            return redirect(url_for('hex_play', room_id=room_id, scores=1))
        hex_room = game_rooms[room_id]
        winner = hex_room.find_winner()
        teams = []
        for team in (hex_room.team_a, hex_room.team_b):
            owned = [c for c in hex_room.grid if c.get('state') == team]
            teams.append({'name': team, 'color': hex_room.team_colors.get(team),
                          'cells': len(owned), 'points': sum(c.get('points', 0) for c in owned)})
        # The linked team wins; until then, the team ahead on points leads.
        if winner:
            teams.sort(key=lambda t: t['name'] != winner['team'])
        else:
            teams.sort(key=lambda t: (-t['points'], -t['cells']))
        return render_template('thehive/scores.html', room=hex_room, teams=teams, winner=winner)

    @app.route('/hex/game_updates/<room_id>')
    def hex_game_updates(room_id):
        if room_id not in game_rooms:
            loaded = game_status_manager.load_game_room(room_id)
            if not loaded:
                return jsonify({'error': 'Room not found'}), 404
            game_rooms[room_id] = loaded
        hex_room = game_rooms[room_id]
        events = game_status_manager.get_events(room_id)
        data = hex_room.get_board_state()
        seconds = int((admin_setup.game_settings.get('default_time_limit', 30) if admin_setup else 30) or 30)
        data['seconds_left'] = hex_room.seconds_left(seconds)
        data['starts_in'] = hex_room.starts_in()          # the clock starts a second after the question shows
        data['events'] = events
        # The teams a phone plays for: their box shows it, and a new one gets the join sound.
        data['phones'] = [team for team in hex_room.teams if registry.is_taken(room_id, team)]
        return jsonify(data)

    # Return app for convenience/chaining
    return app
