"""
Flask web application for Avirta game.

This module provides a web interface for the Avirta game, allowing users to
access and play the game through a web browser.
"""

from flask import Flask, render_template, request, redirect, url_for, session, flash, make_response, send_file, jsonify, current_app
from flask.sessions import SecureCookieSessionInterface
import os
import sys
import tempfile
import uuid
import random
import json
import time
import secrets
from datetime import datetime

# Add the current directory to the Python path
current_dir = os.path.dirname(os.path.abspath(__file__))
if current_dir not in sys.path:
    sys.path.insert(0, current_dir)

# Import modules
from contents.admin_controls.admin_setup import AdminSetup
from contents.game_room.timing import clock_start, seconds_left, starts_in
from questionmanagement.categories_questions.category_manager import CategoryManager
from questionmanagement.categories_questions.question_uploader import QuestionUploader
from contents.game_room.game_room import GameRoom
from contents.game_room.game_status_manager import GameStatusManager, add_game_event, set_game_status_manager, set_stats_sink
from questionmanagement.question_manager import QuestionManager
from questionmanagement.bulk_upload.bulk_import import BulkImport
from questionmanagement.reported_questions.reported_question_manager import ReportedQuestionManager
from contents.thehive.thehive import register_hive_routes
from contents.fastest.fastest import register_fastest_routes
from contents.survival.survival import register_survival_routes
from contents.ladder.ladder import register_ladder_routes
from questionmanagement.question_bank import QuestionBank, increment_use_count, set_question_bank_instance
from questionmanagement.question_import_export import export_template
from questionmanagement.ai_engine.batches import get_batch, get_batch_metadata, get_all_batches
from contents.admin_controls.ai_routes import register_ai_routes

# Create Flask application
app = Flask(__name__, static_url_path='/static', template_folder="templates")

# Secret key for signing session cookies.
# Resolution order: SECRET_KEY env var / Google Secret Manager (via get_secret),
# then an ephemeral random key as a last resort.
# Never commit a real key to source. In production, set a "SECRET_KEY" secret
# (see cloudbuild.yaml --set-secrets) so sessions survive restarts.
try:
    from contents.admin_controls.secret_loader import get_secret as _get_secret
    _resolved_secret_key = _get_secret('SECRET_KEY')
except Exception:
    _resolved_secret_key = None

if not _resolved_secret_key:
    _resolved_secret_key = secrets.token_hex(32)
    print(
        "WARNING: No SECRET_KEY configured; using an ephemeral random key. "
        "Sessions will reset on restart and will not be shared across instances. "
        "Set a SECRET_KEY secret/env var for production."
    )

app.secret_key = _resolved_secret_key

# Harden session cookies.
# Only mark the session cookie "Secure" when we're actually served over HTTPS
# (i.e. running on Cloud Run, which sets K_SERVICE). A Secure cookie is dropped
# by browsers over plain HTTP, which silently breaks sessions — and therefore
# CSRF validation — during local development on http://localhost. Basing this on
# the real environment (rather than FLASK_DEBUG) means local dev works without
# any extra env vars, while production stays secure. Force-disable with
# SESSION_COOKIE_INSECURE=1 or when FLASK_DEBUG=1.
_on_cloud_run = bool(os.environ.get('K_SERVICE'))
_force_insecure = (
    os.environ.get('SESSION_COOKIE_INSECURE', '0') == '1'
    or os.environ.get('FLASK_DEBUG', '0') == '1'
)
app.config.update(
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE='Lax',
    SESSION_COOKIE_SECURE=_on_cloud_run and not _force_insecure,
)


class _SessionCookies(SecureCookieSessionInterface):
    """Renew a signed-in visitor's cookie on page loads only.

    The game screens check the server every second. Flask would send the session
    cookie back with each of those replies, and a late one would undo what an
    answer had just saved in the session."""

    def should_set_cookie(self, app, session):
        if session.modified:
            return True
        return super().should_set_cookie(app, session) and request.headers.get('Sec-Fetch-Dest') == 'document'


app.session_interface = _SessionCookies()


@app.after_request
def set_security_headers(response):
    """Add baseline security headers to every response (dependency-free)."""
    response.headers.setdefault('X-Content-Type-Options', 'nosniff')
    response.headers.setdefault('X-Frame-Options', 'SAMEORIGIN')
    response.headers.setdefault('Referrer-Policy', 'strict-origin-when-cross-origin')
    # HSTS is safe here because the public Cloud Run URL is always HTTPS.
    response.headers.setdefault(
        'Strict-Transport-Security', 'max-age=31536000; includeSubDomains'
    )
    return response


# --- CSRF protection (dependency-free, session-based) ---
import hmac

_CSRF_SESSION_KEY = '_csrf_token'
_CSRF_SAFE_METHODS = {'GET', 'HEAD', 'OPTIONS', 'TRACE'}


def _get_or_create_csrf_token():
    """Return the session CSRF token, creating one if needed."""
    token = session.get(_CSRF_SESSION_KEY)
    if not token:
        token = secrets.token_hex(32)
        session[_CSRF_SESSION_KEY] = token
    return token


def csrf_exempt(view):
    """Decorator to exempt a specific view function from CSRF checks."""
    view._csrf_exempt = True
    return view


@app.context_processor
def _inject_csrf_token():
    # Exposes {{ csrf_token }} to every template and ensures the token exists.
    return {'csrf_token': _get_or_create_csrf_token()}


def _extract_submitted_csrf_token():
    # Accept the token from a form field or from common request headers
    # (used by fetch/XHR requests that send JSON or FormData bodies).
    token = request.form.get('csrf_token')
    if not token:
        token = (
            request.headers.get('X-CSRFToken')
            or request.headers.get('X-CSRF-Token')
            or request.headers.get('X-Csrf-Token')
        )
    return token


@app.before_request
def _csrf_protect():
    """Reject state-changing requests that lack a valid CSRF token."""
    if request.method in _CSRF_SAFE_METHODS:
        return None
    view = app.view_functions.get(request.endpoint)
    if view is not None and getattr(view, '_csrf_exempt', False):
        return None
    expected = session.get(_CSRF_SESSION_KEY)
    submitted = _extract_submitted_csrf_token()
    if (
        not expected
        or not submitted
        or not hmac.compare_digest(str(expected), str(submitted))
    ):
        return jsonify({'error': 'Invalid or missing CSRF token'}), 400
    return None


# Add template filter to detect Arabic text
@app.template_filter('is_arabic')
def is_arabic(text):
    """
    Check if text contains Arabic characters.

    Args:
        text (str): The text to check

    Returns:
        bool: True if the text contains Arabic characters, False otherwise
    """
    if not text:
        return False

    # Arabic Unicode range (simplified)
    arabic_range = range(0x0600, 0x06FF)

    # Check if any character in the text is in the Arabic range
    for char in text:
        if ord(char) in arabic_range:
            return True

    return False

# Add enumerate function to Jinja2 environment
app.jinja_env.globals.update(enumerate=enumerate)

# QR codes for the game boards' pull-out join tab (templates/_qr_tab.html).
from markupsafe import Markup
from contents.qr import qr_svg as _qr_svg
app.jinja_env.globals['qr_svg'] = lambda text: Markup(_qr_svg(text))

# Initialize game components
# Private admin data (reports, AI batches, presets) is kept in Google Cloud:
# bring it back to disk before anything below reads it (private_store.py).
from contents.admin_controls import private_store as _private_store  # noqa: E402
_private_ok, _private_message = _private_store.startup(at_boot=True)
admin_setup = AdminSetup()
if _private_store.enabled():
    admin_setup.log_event(f"Private store: {_private_message}",
                          level='SUCCESS' if _private_ok else 'ERROR', category='SYSTEM')


def _record_sync_event(level, message, detail):
    """Record GitHub sync results in the admin log and stats."""
    if level == 'ERROR':
        admin_setup.record_stat('github_push_failures')
        admin_setup.log_event(message, level='ERROR', category='GITHUB', reasons=detail)
    elif level == 'SUCCESS':
        admin_setup.record_stat('github_auto_pushes')
        admin_setup.log_event(message, level='SUCCESS', category='GITHUB', reasons=detail)


from contents.admin_controls import github_sync as _github_sync  # noqa: E402
_github_sync.set_event_hook(_record_sync_event)
# Remember the data files as deployed, so a sync only pushes files this
# instance changes and never rolls back newer copies written by other revisions.
_github_sync.capture_baseline()


def _request_github_sync(reason):
    """Queue a save of the changed app data and watch it from this browser.

    Private data goes to Google Cloud; GitHub is contacted only when a
    question, tag or photo card file changed (see github_sync.sync_once)."""
    try:
        session['sync_watch'] = time.time()
    except RuntimeError:
        pass  # outside a request
    try:
        return _github_sync.request_sync(reason)
    except Exception as exc:  # never break the calling request
        admin_setup.log_event(f"Could not start GitHub sync: {exc}", level='ERROR', category='GITHUB')
        return False, f"Could not start GitHub sync: {exc}"
category_manager = CategoryManager()
questions_dir = os.path.join(os.path.dirname(__file__), "contents", "questions")
question_uploader = QuestionUploader(questions_dir)
bulk_import = BulkImport(question_uploader, category_manager)
question_bank = QuestionBank(questions_dir)
# Update the singleton instance to use the custom instance with the correct path
set_question_bank_instance(question_bank)
reported_questions_dir = os.path.join(os.path.dirname(__file__), "questionmanagement", "reported_questions")
reported_question_manager = ReportedQuestionManager(reported_questions_dir)

# ANSI escape codes for red text (assuming '.error' means red styling)
ERROR_STYLE = "\033[91m"  # Red color
RESET_STYLE = "\033[0m"   # Reset to default

# Categories are now dynamically derived from questions in the database
# as per PRJ-003 rule, so we don't add default categories here

# Load existing questions
question_uploader.load_questions()

# Remove any duplicate questions
num_duplicates = question_uploader.remove_duplicate_questions()
if num_duplicates > 0:
    print(f"Removed {num_duplicates} duplicate questions")

# Load question_bank with the latest data after removing duplicates
question_bank.load_questions()

# Add an admin user
admin_setup.add_admin("admin", "ADMIN")

# Active game rooms. Behaves like a dict; on Cloud Run (ROOM_STORE=firestore)
# every room a request changes is saved to Firestore and reloaded after a
# restart or redeploy, so live games survive deploys.
from contents.game_room.room_store import PersistentRooms, backend_from_env
from contents.accounts import host_settings, session as account_session, usage as account_usage  # noqa: E402

_GAME_NAMES = {
    'GameRoom': 'Knowledge Columns', 'FastestGameRoom': 'Who is the fastest', 'HexGameRoom': 'The Hive',
    'SurvivalGameRoom': 'Survival', 'LadderGameRoom': 'The Ladder', 'PhotoWallRoom': 'Photo Wall',
}


def _count_hosted_game(room):
    """A new room was stored: count it on its host's account."""
    name = type(room).__name__
    account_session.record_game_hosted(getattr(room, 'owner_account_id', None), _GAME_NAMES.get(name, name))


game_rooms = PersistentRooms(backend_from_env(), on_new_room=_count_hosted_game)


@app.before_request
def _rooms_begin_request():
    game_rooms.begin_request()


@app.teardown_request
def _rooms_end_request(_exc=None):
    game_rooms.end_request()

# Create a centralized game status manager for real-time updates with persistence
events_dir = os.path.join(os.path.dirname(__file__), 'contents', 'game_events')
game_status_manager = GameStatusManager(max_events_per_room=100, persistence_dir=events_dir)

# Set the global GameStatusManager instance
set_game_status_manager(game_status_manager)

# Feed gameplay events into the admin stats dashboard (in-memory counters/logs)
set_stats_sink(admin_setup)

# Register The Hive routes in a separate module to keep app.py clean
register_hive_routes(app, game_rooms, game_status_manager, question_uploader, add_game_event, admin_setup)

# Register Fastest game routes in a separate module to keep app.py clean
register_fastest_routes(app, game_rooms, game_status_manager, question_uploader, add_game_event, admin_setup)

# Register the turn-based quiz games (Survival, The Ladder), each in its own module
register_survival_routes(app, game_rooms, game_status_manager, question_uploader, add_game_event, admin_setup)
register_ladder_routes(app, game_rooms, game_status_manager, question_uploader, add_game_event, admin_setup)

# Photo Wall: the photo-based game. It plays from the photo card store, not the question bank.
from contents.photowall.photowall import register_photowall_routes  # noqa: E402
register_photowall_routes(app, game_rooms, game_status_manager, add_game_event, admin_setup)
# Admin page that creates photo cards with the built-in AI (free photos, encyclopedia text).
from contents.admin_controls.photo_routes import register_photo_card_routes  # noqa: E402
register_photo_card_routes(app, admin_setup=admin_setup, request_sync=_request_github_sync)
# Google sign-in, the account page and the "hosts sign in" rule.
from contents.accounts.routes import register_account_routes  # noqa: E402
register_account_routes(app, admin_setup, question_bank, category_manager, reported_question_manager,
                        request_sync=_request_github_sync)

@app.route('/')
def index():
    """Render the home page."""
    return render_template('index.html')

@app.route('/ping')
def ping():
    """Simple endpoint to check if the server is running."""
    response = make_response("pong")
    # Add CORS headers to allow access from any origin
    response.headers.add('Access-Control-Allow-Origin', '*')
    response.headers.add('Access-Control-Allow-Methods', 'GET')
    response.headers.add('Access-Control-Allow-Headers', 'Content-Type')
    return response


@app.route('/api/game_updates/<room_id>')
def game_updates(room_id):
    """
    Get the latest game updates for a room.

    As per PRJ-006, this endpoint serves as the centralized source of game state information,
    providing consistent updates to all connected clients.

    Returns:
        JSON with the current game state, recent events, and game statistics
    """
    # Check if the room exists in memory
    if room_id not in game_rooms:
        # Try to load it from persistence
        game_room = game_status_manager.load_game_room(room_id)
        if game_room:
            # Add it to the in-memory dictionary
            game_rooms[room_id] = game_room
        else:
            return jsonify({'error': 'Game room not found'}), 404

    # Check if the player is in the session
    if 'player_name' not in session:
        return jsonify({'error': 'Player not in session'}), 401

    # Get the game room and player name
    game_room = game_rooms[room_id]
    player_name = session['player_name']

    # Check if the player is in the room
    if player_name not in game_room.players:
        return jsonify({'error': 'Player not in room'}), 403

    # Get the current player (whose turn it is)
    current_player = game_room.current_player

    # Get the player tools - always get tools for the requesting player
    # This ensures each player has their own unique set of tools
    player_tools = game_room.get_player_tools(player_name)

    # If the player is the host, also include the current player's tools for reference
    # but keep them separate from the host's own tools
    current_player_tools = None
    if game_room.is_host(player_name) and current_player != player_name:
        current_player_tools = game_room.get_player_tools(current_player)

    # Get the leaderboard
    leaderboard = []
    if hasattr(game_room, 'question_manager'):
        leaderboard = game_room.question_manager.get_leaderboard(all_players=game_room.players)

    # Get the recent events for this room from the centralized game status manager
    events = game_status_manager.get_events(room_id)

    # Get player-specific events if requested
    player_events = None
    if request.args.get('include_player_events') == 'true':
        player_events = game_status_manager.get_events_by_player(room_id, player_name)

    # Get room statistics
    room_stats = None
    if request.args.get('include_stats') == 'true' or game_room.is_host(player_name):
        room_stats = game_status_manager.get_room_statistics(room_id)

    # Get the latest events by type for key game state information
    latest_events = {}
    for event_type in ['game_started', 'turn_switch', 'question_selected', 'game_ended']:
        latest_event = game_status_manager.get_latest_event_by_type(room_id, event_type)
        if latest_event:
            latest_events[event_type] = latest_event

    # Get the current question if available
    current_question = None
    if 'current_question' in session:
        current_question = session['current_question']

    # Check if a question is currently active
    host_on_question_page = game_room.question_active

    # Get available questions for the game board (only for host)
    available_questions = None
    if game_room.is_host(player_name):
        available_questions = game_room.get_available_questions()

    # Return the game state and events
    response_data = {
        'current_player': current_player,
        'is_current_player_turn': (player_name == current_player),
        'is_host': game_room.is_host(player_name),
        'player_tools': player_tools,
        'players': game_room.players,
        'leaderboard': leaderboard,
        'events': events,
        'current_question': current_question,
        'host_on_question_page': host_on_question_page,
        'available_questions': available_questions,
        'latest_events': latest_events
    }

    # Include current player's tools if the player is the host
    if current_player_tools is not None:
        response_data['current_player_tools'] = current_player_tools

    # Knowledge Columns: the question on the table and the state of the board, so
    # the host's screen follows what a player does from their phone.
    response_data['open_question'] = open_question_signature(game_room)
    response_data['board_signature'] = board_signature(game_room)

    # Turn-based quiz games (Survival, The Ladder) publish their whole stage here
    if hasattr(game_room, 'get_state'):
        response_data['game_state'] = game_room.get_state(game_room.is_host(player_name), viewer=player_name)

    # Add optional data if requested
    if player_events is not None:
        response_data['player_events'] = player_events

    if room_stats is not None:
        response_data['room_stats'] = room_stats

    return jsonify(response_data)

@app.route('/create_room', methods=['GET', 'POST'])
def create_room():
    """Create a new game room."""
    if request.method == 'POST':
        room_name = request.form.get('room_name')
        host_name = request.form.get('host_name')
        selected_categories = request.form.getlist('categories')
        additional_players = request.form.getlist('additional_players')
        selected_question_types = request.form.getlist('question_types')

        if not room_name or not host_name or not selected_question_types:
            session['error_modal'] = 'Please fill in all fields and select at least one question type.'
            return redirect(url_for('create_room'))

        # If no categories selected, default to all available categories
        if not selected_categories:
            categories_dict = get_categories_with_questions()
            selected_categories = list(categories_dict.keys())

        # Limit to max_categories_per_room (default is 7)
        max_categories = host_settings.get('max_categories_per_room', account_session.current_account_id())
        selected_categories = selected_categories[:max_categories]

        # Create a unique room ID
        room_id = f"room_{uuid.uuid4().hex[:8]}"

        # Create the game room with question types
        game_room = GameRoom(room_id, room_name, host_name, selected_categories, question_types=selected_question_types)

        # Get the maximum number of players per room from admin settings
        max_players = host_settings.get('max_players_per_room', account_session.current_account_id())

        # Add additional players to the room, limited by max_players
        player_count = 1  # Start with 1 for the host
        for player_name in additional_players:
            if player_name and player_name.strip():  # Only add non-empty player names
                if player_count < max_players:  # Check if we've reached the maximum
                    game_room.add_player(player_name.strip())
                    player_count += 1
                else:
                    session['error_modal'] = f'Maximum number of players ({max_players}) reached. Some players were not added.'
                    break

        # Reload questions from disk to ensure we have the latest data
        question_uploader.load_questions()

        # Remove any duplicate questions
        question_uploader.remove_duplicate_questions()

        # Create the game board with configurable number of questions per category
        questions_per_category = host_settings.get('questions_per_category', account_session.current_account_id())
        success, enough_questions, error_details = game_room.create_board(question_uploader, questions_per_category)

        # Check if there were enough questions that matched the criteria
        if not enough_questions:
            # Use detailed error message from the sophisticated algorithm
            detailed_message = error_details.get('overall_message', 'Couldn\'t find enough questions of the selected criteria.')
            # Convert newlines to HTML breaks for proper display in modal
            detailed_message_html = detailed_message.replace('\n', '<br>')
            session['error_modal'] = detailed_message_html
            return redirect(url_for('create_room'))

        # Store the game room
        game_rooms[room_id] = game_room

        # Persist the game room to disk
        game_status_manager.persist_game_room(room_id, game_room)

        # Store the room ID in the session
        session['room_id'] = room_id
        session['player_name'] = host_name

        # Add a game event for the game starting
        add_game_event(room_id, 'game_started', {
            'player_name': host_name,
            'message': f'Game started by {host_name}',
            'categories': selected_categories,
            'question_types': selected_question_types,
            'players': game_room.players
        })

        return redirect(url_for('game_room', room_id=room_id))

    # GET request
    categories = get_categories_with_questions()
    # Get the maximum number of players per room from admin settings
    max_players = host_settings.get('max_players_per_room', account_session.current_account_id())
    # Get the maximum number of categories per room from admin settings
    max_categories = host_settings.get('max_categories_per_room', account_session.current_account_id())
    # "Play again" links pre-fill the same players: ?host=Name&players=A,B,C
    prefill_host = (request.args.get('host') or '').strip()
    prefill_players = [p.strip() for p in (request.args.get('players') or '').split(',') if p.strip()]
    # Filter tags for the category picker (contents/category_tags.json).
    from questionmanagement.category_tags import category_tag_filters
    tag_groups, category_tags = category_tag_filters(list(categories))
    return render_template('Columns/create_room.html', categories=categories, max_players=max_players,
                           max_categories=max_categories, prefill_host=prefill_host,
                           prefill_players=prefill_players,
                           tag_groups=tag_groups, category_tags=category_tags)



# Joining from a phone (the home button or a QR code), taking a player over and
# the phone page live in contents/players. Knowledge Columns keeps its question
# helpers here with its routes, so they are handed over.
from types import SimpleNamespace  # noqa: E402
from contents.players import register_player_routes  # noqa: E402
from contents.players.seats import registry as seat_registry  # noqa: E402
register_player_routes(
    app, game_rooms, game_status_manager, lambda *a, **k: add_game_event(*a, **k), admin_setup, question_uploader,
    columns=SimpleNamespace(
        open=lambda room, question: set_open_question(room, question),
        settle=lambda *a, **k: settle_answer(*a, **k),
        seconds_left=lambda room: question_seconds_left(room)))


@app.route('/joined_room/<room_id>')
def joined_room(room_id):
    """View a joined game room without the questions grid."""
    # Check if the room exists
    if room_id not in game_rooms:
        flash('Game room not found.', 'error')
        return redirect(url_for('index'))

    # Check if the player is in the session
    if 'player_name' not in session:
        flash('Please join the game first.', 'error')
        return redirect(url_for('join_room'))

    # Get the game room and player name
    game_room = game_rooms[room_id]
    player_name = session['player_name']

    # Check if the player is in the room
    if player_name not in game_room.players:
        flash('You are not in this game room.', 'error')
        return redirect(url_for('join_room'))

    # A phone that controls a player plays from the players' page.
    if session.get('seat_room') == room_id:
        return redirect(url_for('player_page', room_id=room_id))

    # Games with their own play page (Survival, The Ladder) show it to joined players too
    if getattr(game_room, 'PLAY_ENDPOINT', ''):
        return redirect(url_for(game_room.PLAY_ENDPOINT, room_id=room_id))

    # Get the current player (whose turn it is)
    current_player = game_room.current_player

    # Get the player tools - if host, get tools for current player
    if game_room.is_host(player_name):
        player_tools = game_room.get_player_tools(current_player)
    else:
        player_tools = game_room.get_player_tools(player_name)

    # Check if it's the current player's turn
    is_current_player_turn = (player_name == current_player)

    # Check if the player is the host
    is_host = game_room.is_host(player_name)

    # Get the leaderboard
    leaderboard = []
    if hasattr(game_room, 'question_manager'):
        leaderboard = game_room.question_manager.get_leaderboard(all_players=game_room.players)

    # Clear any acting_player from the session when viewing the joined room
    session.pop('acting_player', None)

    return render_template(
        'Columns/joined_room.html',
        room=game_room,
        player_name=player_name,
        player_tools=player_tools,
        current_player=current_player,
        is_current_player_turn=is_current_player_turn,
        is_host=is_host,
        leaderboard=leaderboard
    )

@app.route('/end_game/<room_id>', methods=['POST'])
def end_game(room_id):
    """End a game and return to the home page.

    POST only: ending wipes the board for everyone, so it must come from a
    confirmed form submit, never a link (or a browser prefetching one).
    """
    # Check if the room exists
    if room_id not in game_rooms:
        flash('Game room not found.', 'error')
        return redirect(url_for('index'))

    # Check if the player is in the session
    if 'player_name' not in session:
        flash('Please join the game first.', 'error')
        return redirect(url_for('index'))

    # Get the game room and player name
    game_room = game_rooms[room_id]
    player_name = session['player_name']

    # Determine participants list generically (supports modes without .players)
    participants = []
    try:
        participants = list(getattr(game_room, 'players')) if hasattr(game_room, 'players') else []
    except Exception:
        participants = []
    if not participants:
        # Fallback to teams (Hive)
        participants = list(getattr(game_room, 'teams', []))

    # If we have a participants list, validate membership
    if participants and player_name not in participants:
        flash('You are not in this game room.', 'error')
        return redirect(url_for('index'))

    # Determine host permission in a mode-agnostic way
    is_host_ok = False
    if hasattr(game_room, 'is_host'):
        try:
            is_host_ok = bool(game_room.is_host(player_name))
        except Exception:
            is_host_ok = False
    elif hasattr(game_room, 'host'):
        is_host_ok = (player_name == getattr(game_room, 'host', None))
    else:
        # Hive: allow only team_a (creator) to end the game
        team_a = getattr(game_room, 'team_a', None)
        is_host_ok = (team_a is None) or (player_name == team_a)

    if not is_host_ok:
        flash('Only the host can end the game.', 'error')
        return redirect(url_for('index'))


    # End the game
    game_room.end_game()

    # Add a game event for the game ending
    add_game_event(room_id, 'game_ended', {
        'player_name': player_name,
        'message': f'The game has been ended by the host ({player_name})'
    })

    # Save this game's logs to Google Cloud. GitHub is contacted only if a
    # question, tag or photo card file changed and is still unsent (normally
    # none: play counts live in the account store). Must run before
    # cleanup_room_data(): the request captures this game's log files, which
    # are deleted just below.
    _request_github_sync(f"game ended ({room_id})")

    # Clean up room data (remove room and event files)
    game_status_manager.cleanup_room_data(room_id)
    seat_registry.forget_room(room_id)

    # Remove the room from memory
    if room_id in game_rooms:
        del game_rooms[room_id]

    # Clear the room_id and player_name from the session
    session.pop('room_id', None)
    session.pop('player_name', None)

    return redirect(url_for('index'))

@app.route('/leave_game/<room_id>')
def leave_game(room_id):
    """Leave a game room."""
    # Check if the room exists
    if room_id not in game_rooms:
        flash('Game room not found.', 'error')
        return redirect(url_for('index'))

    # Check if the player is in the session
    if 'player_name' not in session:
        flash('Please join the game first.', 'error')
        return redirect(url_for('join_room'))

    # Get the game room and player name
    game_room = game_rooms[room_id]
    player_name = session['player_name']

    # Check if the player is in the room
    if player_name not in game_room.players:
        flash('You are not in this game room.', 'error')
        return redirect(url_for('join_room'))

    # Check if it's the player's turn
    is_current_player_turn = (player_name == game_room.current_player)

    # Remove the player from the room
    success = game_room.remove_player(player_name)

    if not success:
        flash('Could not leave the game room.', 'error')
        return redirect(url_for('joined_room', room_id=room_id))

    # If it was the player's turn, advance to the next player
    if is_current_player_turn:
        game_room.advance_turn()

    # Add a game event for the player leaving
    add_game_event(room_id, 'player_left', {
        'player_name': player_name,
        'message': f'{player_name} left the room'
    })

    # Clear the room_id and player_name from the session
    session.pop('room_id', None)
    session.pop('player_name', None)

    flash('You have left the game room.', 'success')
    return redirect(url_for('index'))

def current_open_question(game_room):
    """The question on the table. It lives on the room, so the host's screen and the
    players' phones all see the same one; a room that never opened a question this
    way falls back to the host's own session."""
    tracked = getattr(game_room, 'open_question', False)
    return session.get('current_question') if tracked is False else tracked


def set_open_question(game_room, question):
    """Put a question on the table and start its clock."""
    game_room.open_question = question
    game_room.open_started_at = clock_start()    # a second after the question shows
    game_room.open_extra = 0
    game_room.open_revealed_left = None
    game_room.question_active = True


def open_question_signature(game_room):
    """What identifies the open question to a page: it reloads when this changes."""
    question = getattr(game_room, 'open_question', False)
    if not question:
        return None
    return {'id': question.get('id'), 'pulled_by': question.get('pulled_by') or '',
            'extra': getattr(game_room, 'open_extra', 0)}


def board_signature(game_room):
    """Changes whenever the Knowledge Columns board should be drawn again."""
    tools = (getattr(game_room, 'player_tools', None) or {}).get(game_room.current_player, {})
    doubled = bool(tools.get('double_points', {}).get('active'))
    return f"{game_room.current_player}|{len(getattr(game_room, 'answered_questions', ()))}|{int(doubled)}"


def columns_game_over(game_room):
    """Every question is played and the last answer is in. Picking a question already
    marks its tile as played, so the last one must also be off the table."""
    return (bool(game_room.board) and game_room.is_board_completed()
            and not getattr(game_room, 'open_question', None))


def player_scores(game_room):
    """The players in turn order with their live scores, for the Knowledge Columns
    board. The badge (P1, P2, ...) also marks the tiles each player has won."""
    manager = getattr(game_room, 'question_manager', None)
    scores = manager.scores if manager else {}
    return [{'name': name, 'badge': f'P{number}', 'score': scores.get(name, 0),
             'is_turn': name == game_room.current_player}
            for number, name in enumerate(game_room.players, 1)]


def tile_marks(game_room):
    """{tile id: {'player', 'is_correct', 'badge'}} for the tiles already played.
    A player who has left keeps the win, without a badge."""
    badges = {name: f'P{number}' for number, name in enumerate(game_room.players, 1)}
    return {tile: {**result, 'badge': badges.get(result['player'], '')}
            for tile, result in (getattr(game_room, 'tile_results', None) or {}).items()}


def question_seconds_left(game_room):
    """Seconds left on the open question (the admin's time setting plus any Extend Time)."""
    limit = host_settings.for_room('default_time_limit', game_room)
    started = getattr(game_room, 'open_started_at', 0)
    if not started or not getattr(game_room, 'open_question', False):
        return limit
    frozen = getattr(game_room, 'open_revealed_left', None)
    if frozen is not None:                  # the answer is out: the clock stands still
        return frozen
    return seconds_left(limit + getattr(game_room, 'open_extra', 0), started)


def question_time_max(game_room):
    """The open question's whole time (the admin's setting plus any Extend Time):
    the timer bar is measured against it, so a reload shows it as far down as the clock."""
    limit = host_settings.for_room('default_time_limit', game_room)
    return limit + getattr(game_room, 'open_extra', 0)


def answering_player(game_room, question, player_name, acting_player=None):
    """Who an answer is credited to: the player who pulled the question, else the
    player whose turn it is when the host records it, else the player answering."""
    if question.get('pulled_by') in game_room.players:
        return question['pulled_by']
    if game_room.is_host(player_name):
        return acting_player if acting_player in game_room.players else game_room.current_player
    return player_name


def settle_answer(room_id, game_room, question, player, answer=None, is_correct=None, evaluator=None):
    """Score the open question for ``player``, close it and pass the turn on.

    Give ``answer`` to have it checked (multiple choice, true/false), or
    ``is_correct`` when the host judged a spoken answer. Returns True when right.
    Used by the host's pages and by the players' phones (contents/players).
    """
    if 'question_manager' not in game_room.__dict__:
        game_room.question_manager = QuestionManager()
    manager = game_room.question_manager
    if not manager.questions or manager.questions[-1].get('id') != question.get('id'):
        manager.questions.append(question)
        manager.current_question_index = len(manager.questions) - 1

    category_id = question.get('category_id', 'Unknown')
    points = question.get('points', 0)
    if is_correct is None:
        is_correct = manager.check_answer(player, answer)
        add_game_event(room_id, 'answer_submitted', {
            'player_name': player, 'category': category_id, 'points': points, 'is_correct': is_correct,
            'message': f'{player} answered {"correct" if is_correct else "incorrect"} and earned {points if is_correct else 0} points'
        })
    else:
        is_correct = bool(is_correct)
        if is_correct:
            manager.award_points(player, points)
        add_game_event(room_id, 'answer_evaluated', {
            'player_name': player, 'evaluator': evaluator, 'category': category_id, 'points': points,
            'is_correct': is_correct,
            'message': f"The Host evaluated {player}'s answer as {'correct' if is_correct else 'incorrect'} and earned {points if is_correct else 0} points"
        })

    if question.get('id'):
        increment_use_count(question['id'], getattr(game_room, 'owner_account_id', None))

    game_room.open_question = None
    game_room.question_active = False
    tile = game_room.record_tile_result(player, is_correct, question.get('id'))
    game_room.last_answer = {'seq': (getattr(game_room, 'last_answer', None) or {}).get('seq', 0) + 1,
                             'is_correct': is_correct, 'player': player,
                             'points': points if is_correct else 0, 'tile': tile}

    previous_player = game_room.current_player
    game_room.advance_turn()
    add_game_event(room_id, 'turn_switch', {
        'previous_player': previous_player,
        'new_player': game_room.current_player,
        'message': f'Turn switched from {previous_player} to {game_room.current_player}'
    })
    return is_correct


def finish_answer(room_id):
    """After an answer: send this screen back to the board, where it shows the
    result in a popup (once)."""
    session.pop('current_question', None)
    session.pop('acting_player', None)
    return redirect(url_for('game_room', room_id=room_id))


def pop_answer_result(room_id, game_room):
    """The result popup's content, or None. Shown once per screen: a reload won't
    repeat it. The verdict is always the one the score was counted from, kept in the
    room, whether the answer came from this screen or a player's phone. It is never
    kept in the session, where an older cookie could bring back another answer's."""
    session.pop('answer_result', None)          # left by an earlier version
    last = getattr(game_room, 'last_answer', None)
    if not last or session.get('answer_seen') == [room_id, last['seq']]:
        return None
    session['answer_seen'] = [room_id, last['seq']]
    qm = getattr(game_room, 'question_manager', None)
    question = None
    if qm and qm.questions and qm.current_question_index >= 0:
        question = qm.questions[qm.current_question_index]
    question = question or {}
    return {
        'is_correct': last.get('is_correct', False),
        'player': last.get('player', ''),
        # What the board plays once the popup closes: the tile turning over, the points won.
        'points': last.get('points', 0),
        'tile': last.get('tile') or '',
        'question_id': question.get('id', ''),
        'question': question.get('question', ''),
        'answer': question.get('correct_answer', ''),
        'explanation': question.get('explanation', ''),
    }


@app.route('/game_room/<room_id>')
def game_room(room_id):
    """View a game room."""
    # Check if the room exists (in memory, or saved on disk before a restart)
    if room_id not in game_rooms:
        restored = game_status_manager.load_game_room(room_id)
        if not restored:
            flash('Game room not found.', 'error')
            return redirect(url_for('index'))
        game_rooms[room_id] = restored

    # Check if the player is in the session
    if 'player_name' not in session:
        flash('Please join the game first.', 'error')
        return redirect(url_for('join_room'))

    # Get the game room and player name
    game_room = game_rooms[room_id]
    player_name = session['player_name']

    # Check if the player is in the room
    if player_name not in game_room.players:
        flash('You are not in this game room.', 'error')
        return redirect(url_for('join_room'))

    # Get the available questions
    available_questions = game_room.get_available_questions()

    # Get the current player (whose turn it is)
    current_player = game_room.current_player

    # Get the player tools - if host, get tools for current player
    if game_room.is_host(player_name):
        player_tools = game_room.get_player_tools(current_player)
    else:
        player_tools = game_room.get_player_tools(player_name)

    # Check if it's the current player's turn
    is_current_player_turn = (player_name == current_player)

    # Check if the player is the host
    is_host = game_room.is_host(player_name)

    # Clear any acting_player from the session when viewing the game room
    session.pop('acting_player', None)

    # Determine which template to use based on the room_id
    template = 'Columns/game_room.html'

    return render_template(
        template,
        room=game_room,
        player_name=player_name,
        available_questions=available_questions,
        player_tools=player_tools,
        current_player=current_player,
        is_current_player_turn=is_current_player_turn,
        is_host=is_host,
        answer_result=pop_answer_result(room_id, game_room),
        player_scores=player_scores(game_room),
        tile_marks=tile_marks(game_room),
        game_over=columns_game_over(game_room),
        board_signature=board_signature(game_room)
    )

@app.route('/select_question', methods=['POST'])
def select_question():
    """Select a question from the game board."""
    room_id = session.get('room_id')
    player_name = session.get('player_name')

    if not room_id or not player_name:
        flash('Please join a game first.', 'error')
        return redirect(url_for('index'))

    if room_id not in game_rooms:
        flash('Game room not found.', 'error')
        return redirect(url_for('index'))

    game_room = game_rooms[room_id]

    category_id = request.form.get('category_id')
    # Safely parse points to avoid server errors when missing/invalid
    points_raw = request.form.get('points')
    try:
        points = int(points_raw)
    except (TypeError, ValueError):
        flash('Invalid point value selected.', 'error')
        return redirect(url_for('game_room', room_id=room_id))

    # Check if the host is acting on behalf of another player
    acting_player = request.form.get('acting_player')

    # If acting_player is provided, store it in the session
    if acting_player:
        session['acting_player'] = acting_player

    # Select the question
    question_id = (request.form.get('question_id') or '').strip() or None
    question = game_room.select_question(category_id, points, player_name, acting_player, question_id)

    if not question:
        flash('Question not available.', 'error')
        return redirect(url_for('game_room', room_id=room_id))

    # The question goes on the table for every screen; the session keeps a copy
    # for the tools on this screen.
    session['current_question'] = question
    set_open_question(game_room, question)

    # Add a game event for the question selection
    points = question.get('points', 0)
    event_player = acting_player if acting_player else player_name
    add_game_event(room_id, 'question_selected', {
        'player_name': event_player,
        'category': category_id,
        'points': points,
        'message': f'{event_player} selected a {points}-point question from {category_id}'
    })

    return redirect(url_for('question', room_id=room_id))

@app.route('/question/<room_id>')
def question(room_id):
    """View a question."""
    if room_id not in game_rooms:
        flash('Game room not found.', 'error')
        return redirect(url_for('index'))

    question = current_open_question(game_rooms[room_id])
    if not question:
        session.pop('current_question', None)
        flash('No question selected.', 'error')
        return redirect(url_for('game_room', room_id=room_id))

    session['current_question'] = question      # the tools on this screen read it here
    player_name = session.get('player_name')
    acting_player = session.get('acting_player')

    # Shuffle options for multiple-choice questions
    if question.get('type') == 'multiple_choice' and 'options' in question:
        # Create a copy of the options list and shuffle it
        shuffled_options = question['options'].copy()
        random.shuffle(shuffled_options)
        question['options'] = shuffled_options

    # Get the game room to check if the player is the host
    game_room = game_rooms[room_id]
    is_host = game_room.is_host(player_name)

    # Get the current player (whose turn it is)
    current_player = game_room.current_player

    # Get the player tools - if host, get tools for current player
    if game_room.is_host(player_name):
        player_tools = game_room.get_player_tools(current_player)
    else:
        # Only show tools if it's the player's turn
        if player_name == current_player:
            player_tools = game_room.get_player_tools(player_name)
        else:
            # If it's not the player's turn, don't show any tools
            player_tools = {}

    # Ensure player_tools has the expected structure for the template
    # The template expects player_tools.change_question to be a boolean
    if not player_tools:
        player_tools = {"change_question": False, "double_points": False, "extend_time": False}

    # Pull the Question: one button per other player, from the question screen
    # (the host's, or the current player's). Each player can pull once per game.
    pulled_by = question.get('pulled_by')
    pull_players = []
    if is_host or player_name == current_player:
        pull_players = [
            {'name': p, 'available': game_room.get_player_tools(p).get('pull_question', False)}
            for p in game_room.players if p != current_player
        ]

    # The countdown: what is left of the question's time (a reload does not restart it).
    default_time_limit = max(1, question_seconds_left(game_room))

    # Create response with template
    response = make_response(render_template(
        'Columns/question.html',
        room_id=room_id,
        question=question,
        player_name=player_name,
        acting_player=acting_player,
        is_host=is_host,
        player_tools=player_tools,
        current_player=current_player,
        pulled_by=pulled_by,
        pull_players=pull_players,
        open_signature=open_question_signature(game_room),
        # The clock as it stands, as Survival draws it: time left of the whole time,
        # and how long until it starts (a reload does not restart it).
        time_left=default_time_limit,
        time_max=max(default_time_limit, question_time_max(game_room)),
        time_starts_in=starts_in(getattr(game_room, 'open_started_at', 0)),
    ))

    # Set cookie with default time limit
    response.set_cookie('default_time_limit', str(default_time_limit))

    return response

@app.route('/answer_question', methods=['POST'])
def answer_question():
    """Submit an answer to a question."""
    room_id = session.get('room_id')
    player_name = session.get('player_name')
    acting_player = session.get('acting_player')

    if not room_id or not player_name:
        flash('Please join a game first.', 'error')
        return redirect(url_for('index'))

    if room_id not in game_rooms:
        flash('Game room not found.', 'error')
        return redirect(url_for('index'))

    game_room = game_rooms[room_id]
    question = current_open_question(game_room)
    if not question:
        session.pop('current_question', None)
        flash('No question selected.', 'error')
        return redirect(url_for('game_room', room_id=room_id))

    effective_player = answering_player(game_room, question, player_name, acting_player)
    settle_answer(room_id, game_room, question, effective_player, answer=request.form.get('answer'))

    # Back to the board, which shows the result in a popup.
    return finish_answer(room_id)

@app.route('/reveal_open_answer', methods=['POST'])
def reveal_open_answer():
    """The host pressed Show Answer: stop the clock and show the answer on every
    player's phone too. The host still judges the spoken answer afterwards."""
    room_id = session.get('room_id')
    game_room = game_rooms.get(room_id) if room_id else None
    if not game_room or not game_room.is_host(session.get('player_name')) or session.get('seat_room') == room_id:
        return jsonify({'success': False}), 403
    question = getattr(game_room, 'open_question', False)
    if not question:
        return jsonify({'success': False}), 409
    if getattr(game_room, 'open_revealed_left', None) is None:
        game_room.open_revealed_left = question_seconds_left(game_room)
        add_game_event(room_id, 'answer_revealed', {
            'player_name': session.get('player_name'),
            'message': 'The answer was revealed'})
        game_status_manager.persist_game_room(room_id, game_room)
    return jsonify({'success': True})


@app.route('/evaluate_answer', methods=['POST'])
def evaluate_answer():
    """Evaluate an answer based on moderator's judgment."""
    room_id = session.get('room_id')
    player_name = session.get('player_name')
    acting_player = session.get('acting_player')

    if not room_id or not player_name:
        flash('Please join a game first.', 'error')
        return redirect(url_for('index'))

    if room_id not in game_rooms:
        flash('Game room not found.', 'error')
        return redirect(url_for('index'))

    game_room = game_rooms[room_id]
    question = current_open_question(game_room)
    if not question:
        session.pop('current_question', None)
        flash('No question selected.', 'error')
        return redirect(url_for('game_room', room_id=room_id))

    effective_player = answering_player(game_room, question, player_name, acting_player)
    settle_answer(room_id, game_room, question, effective_player,
                  is_correct=request.form.get('evaluation') == 'correct', evaluator=player_name)

    # Back to the board, which shows the result in a popup.
    return finish_answer(room_id)

@app.route('/result/<room_id>')
def result(room_id):
    """Old result page: results now show as a popup on the board."""
    if room_id not in game_rooms:
        flash('Game room not found.', 'error')
        return redirect(url_for('index'))
    return redirect(url_for('game_room', room_id=room_id))


@app.route('/report_question', methods=['POST'])
def report_question():
    """Report a question for review.

    Behaviors:
    - Standard form POST: flashes a message and redirects to result page (legacy behavior)
    - AJAX/JSON POST (X-Requested-With=XMLHttpRequest or Accept includes application/json):
      returns JSON and does not redirect, so the client can keep the user on the same page.
    """
    question_id = request.form.get('question_id')
    room_id = request.form.get('room_id')
    player_name = session.get('player_name')
    is_correct = request.form.get('is_correct', 'False')

    wants_json = (
        request.headers.get('X-Requested-With') == 'XMLHttpRequest'
        or 'application/json' in (request.headers.get('Accept') or '')
    )

    if not question_id or not room_id:
        if wants_json:
            return jsonify({'success': False, 'message': 'Invalid request: missing question or room id.'}), 400
        flash('Invalid request.', 'error')
        return redirect(url_for('index'))

    # Get the question data from the question_uploader
    question_data = question_uploader.get_question(question_id)
    if not question_data:
        # Photo cards (ids P#######) live in their own store.
        from questionmanagement.photo_cards import get_store as _photo_store
        question_data = _photo_store().get_card(question_id)

    if not question_data:
        if wants_json:
            return jsonify({'success': False, 'message': 'Question not found.'}), 404
        flash('Question not found.', 'error')
        return redirect(url_for('result', room_id=room_id, is_correct=is_correct))

    # Flag the question as reported in the original database
    if 'reported' not in question_data:
        question_data['reported'] = True
        try:
            question_uploader.update_question(question_id, {'reported': True})
        except Exception:
            # Non-fatal for reporting flow
            pass

    # Report the question
    success, report_id = reported_question_manager.report_question(question_data, reporter=player_name)

    if success:
        # Keep the report on the account it came from: the signed-in reporter,
        # otherwise the host of the game it was reported in.
        _report_room = game_rooms.peek(room_id) if hasattr(game_rooms, 'peek') else None
        account_session.record_report(
            account_session.current_account_id() or getattr(_report_room, 'owner_account_id', None),
            report_id, question_id, reporter=player_name or '')
        admin_setup.record_stat('questions_reported')
        admin_setup.log_event(
            f"Question reported by {player_name or 'a player'} (report {report_id})",
            level='WARNING', category='CONTENT')

    # Best-effort: push the new report record (and the 'reported' flag on the
    # question) to GitHub. Fire-and-forget; never blocks the report flow.
    if success:
        try:
            from contents.admin_controls.github_integration import push_reports_async
            push_reports_async(detach=True)
        except Exception as e:
            try:
                current_app.logger.warning(f"GitHub auto-push after report skipped: {e}")
            except Exception:
                pass

    message = 'Question reported successfully. Thank you for your feedback!' if success else 'Failed to report question. Please try again.'

    if wants_json:
        status = 200 if success else 500
        return jsonify({'success': success, 'message': message, 'report_id': report_id if success else None}), status

    # Legacy behavior: flash + redirect to result page
    if success:
        flash(message)
    else:
        flash(message, 'error')

    return redirect(url_for('result', room_id=room_id, is_correct=is_correct))

@app.route('/leaderboard/<room_id>')
def leaderboard(room_id):
    """View the leaderboard for a game room."""
    if room_id not in game_rooms:
        flash('Game room not found.', 'error')
        return redirect(url_for('index'))

    game_room = game_rooms[room_id]

    # The scores only ever show as a pop-up over the board (ui.js fetches
    # this page with ?popup=1). A plain visit goes to the board, which
    # opens the pop-up itself.
    if request.args.get('popup') != '1':
        return redirect(url_for('game_room', room_id=room_id, scores=1))

    # Get the leaderboard
    leaderboard = []
    if hasattr(game_room, 'question_manager'):
        leaderboard = game_room.question_manager.get_leaderboard(all_players=game_room.players)

    # Determine which template to use based on the room_id
    template = 'Columns/leaderboard.html'

    return render_template(
        template,
        room_id=room_id,
        leaderboard=leaderboard,
        room=game_room,
        is_host=bool(session.get('player_name')) and game_room.is_host(session.get('player_name'))
    )

class _ReportedContent:
    """Looks a reported id up in the question bank, then in the photo cards (ids P#######)."""

    @staticmethod
    def get_question(question_id):
        found = question_uploader.get_question(question_id)
        if not found:
            from questionmanagement.photo_cards import get_store as _photo_store
            found = _photo_store().get_card(question_id)
        return found


@app.route('/reported_questions')
def reported_questions():
    """View and manage reported questions."""
    # Check if the user is authenticated as an admin
    is_authenticated = session.get('admin_authenticated', False)
    if not is_authenticated:
        return render_template('reported_questions.html', is_authenticated=False)

    # Get the status filter (default to 'pending' only when parameter is missing)
    status = request.args.get('status')
    if status is None:
        status = 'pending'

    # Load reports
    reported_question_manager.load_reports()

    # Get reports, filtered by status if provided, and include question data from the original database
    reports = reported_question_manager.get_all_reports(status, _ReportedContent())

    return render_template(
        'reported_questions.html',
        is_authenticated=True,
        reports=reports,
        status=status
    )

@app.route('/update_report_status', methods=['POST'])
def update_report_status():
    """Update the status of a reported question."""
    # Check if the user is authenticated as an admin
    is_authenticated = session.get('admin_authenticated', False)
    if not is_authenticated:
        flash('You must be logged in as an admin to perform this action.', 'error')
        return redirect(url_for('reported_questions'))

    report_id = request.form.get('report_id')
    status = request.form.get('status')

    if not report_id or not status:
        flash('Invalid request.', 'error')
        return redirect(url_for('reported_questions'))

    success = reported_question_manager.update_report_status(report_id, status)

    if success:
        flash(f'Report status updated to {status}.')
    else:
        flash('Failed to update report status.', 'error')

    return redirect(url_for('reported_questions'))

@app.route('/edit_reported_question/<report_id>', methods=['GET', 'POST'])
def edit_reported_question(report_id):
    """Edit a reported question using the add question template."""
    # Check if the user is authenticated as an admin
    is_authenticated = session.get('admin_authenticated', False)
    if not is_authenticated:
        flash('You must be logged in as an admin to perform this action.', 'error')
        return redirect(url_for('reported_questions'))

    # Get the report with question data from the original database
    report = reported_question_manager.get_report(report_id, question_uploader)

    if not report:
        flash('Report not found.', 'error')
        return redirect(url_for('reported_questions'))

    # Get the question data from the report
    if 'question_data' not in report:
        flash('Question data not found in the original database.', 'error')
        return redirect(url_for('reported_questions'))

    question = report['question_data']

    if request.method == 'POST':
        question_text = request.form.get('question')
        question_type = request.form.get('type')
        category_id = request.form.get('category_id')
        points = request.form.get('points')
        explanation = request.form.get('explanation')
        action = request.form.get('action', 'save_close')  # Default to save_close if not specified

        # Create question data based on type
        question_data = {
            'type': question_type,
            'question': question_text,
        }

        if question_type == 'multiple_choice':
            options = []
            for i in range(1, 5):
                option = request.form.get(f'option_{i}')
                if option:
                    options.append(option)

            correct_answer = request.form.get('correct_answer')
            question_data['options'] = options
            question_data['correct_answer'] = correct_answer

        elif question_type == 'true_false':
            correct_answer = request.form.get('correct_answer_tf')
            question_data['correct_answer'] = correct_answer

        elif question_type == 'text':
            correct_answer = request.form.get('correct_answer_text')
            question_data['correct_answer'] = correct_answer

        # Preserve the ID and other metadata
        question_data['id'] = question['id']
        question_data['created_at'] = question.get('created_at')
        question_data['updated_at'] = datetime.now().isoformat()
        question_data['category_id'] = category_id
        # Convert points to integer, with error handling
        try:
            question_data['points'] = int(points)
        except (ValueError, TypeError):
            # If conversion fails, keep the original value or set a default
            question_data['points'] = question.get('points', 0)
        question_data['explanation'] = explanation

        # Update the question in the question uploader
        success, message = question_uploader.update_question(question_data['id'], question_data)

        if success:
            # Update the report status
            reported_question_manager.update_report_status(report_id, 'reviewed')

            # Reload question_bank to get the updated questions
            question_bank.load_questions()

            flash('Question updated successfully.', 'success')

            # Handle different actions
            if action == 'save_next':
                # Get all reports
                reports = reported_question_manager.get_all_reports()
                if reports:
                    # Find the current report index
                    current_index = -1
                    for i, r in enumerate(reports):
                        if r.get('report_id') == report_id:
                            current_index = i
                            break

                    # Get the next report
                    if current_index >= 0 and current_index < len(reports) - 1:
                        next_report = reports[current_index + 1]
                        return redirect(url_for('edit_reported_question', report_id=next_report.get('report_id')))

            # Default action: save_close
            return redirect(url_for('reported_questions'))
        else:
            flash(f'Failed to update question: {message}','error')

    # Get categories for the template
    categories = get_categories_with_questions()

    # Modify the form action to point to the edit_reported_question route
    form_action = url_for('edit_reported_question', report_id=report_id)

    # Create a response with the template
    response = make_response(render_template(
        'add_question.html',
        categories=categories,
        question=question,
        editing=True,
        form_action=form_action
    ))

    # Add a script to modify the page after it loads
    script = f"""
    <script>
        document.addEventListener('DOMContentLoaded', function() {{
            // Change the form action - ensure this happens even if the page structure changes
            var forms = document.querySelectorAll('form');
            forms.forEach(function(form) {{
                if (form.classList.contains('form-group-xx')) {{
                    form.action = '{form_action}';
                }}
            }});

            // Find the back button
            var backButton = document.querySelector('.actions a.button');
            if (backButton) {{
                // Change the back button to point to the reported questions page
                backButton.href = '{url_for('reported_questions')}';
                backButton.textContent = 'Back to Reported Questions';
            }}

            // Add report information if available
            var actionsDiv = document.querySelector('.actions');
            if (actionsDiv) {{
                var reportInfo = document.createElement('div');
                reportInfo.className = 'text-clear';
                reportInfo.innerHTML = `
                    <h3>Report Information</h3>
                    <small><strong>Report ID:</strong> {report['report_id']}</small>
                    <small><strong>Question ID:</strong> {report['question_id']}</small>
                    <small><strong>Reported By:</strong> {report['reporter'] or 'Anonymous'}</small>
                    <small><strong>Reported At:</strong> {report['reported_at']}</small>
                    <p><strong>Status:</strong> <span class="status-badge status-{report['status']}">{report['status']}</span></p>
                `;
                actionsDiv.parentNode.insertBefore(reportInfo, actionsDiv.nextSibling);

                // Add styles for the report info
                var style = document.createElement('style');
                style.textContent = `
                    .report-info {{
                        margin-bottom: 20px;
                        padding: 15px;
                        background-color: #f8f9fa;
                        border-radius: 5px;
                        border-left: 4px solid #007bff;
                    }}

                    .report-info p {{
                        margin: 5px 0;
                    }}

                    .status-badge {{
                        padding: 5px 10px;
                        border-radius: 20px;
                        font-size: 0.8em;
                        font-weight: bold;
                    }}

                    .status-pending {{
                        background-color: #ffc107;
                        color: #000;
                    }}

                    .status-reviewed {{
                        background-color: #28a745;
                        color: #fff;
                    }}

                    .status-rejected {{
                        background-color: #dc3545;
                        color: #fff;
                    }}
                `;
                document.head.appendChild(style);
            }}
        }});
    </script>
    """

    # Inject the script at the end of the body
    response_html = response.get_data(as_text=True)
    response_html = response_html.replace('</body>', script + '</body>')
    response.set_data(response_html)

    return response

@app.route('/reset_game', methods=['POST'])
def reset_game():
    """Redirect to the create-room page to start a new game."""
    room_id = request.form.get('room_id')
    player_name = session.get('player_name')

    if not room_id or not player_name:
        flash('Please join a game first.', 'error')
        return redirect(url_for('index'))

    if room_id not in game_rooms:
        flash('Game room not found.', 'error')
        return redirect(url_for('index'))

    game_room = game_rooms[room_id]

    # Check if the player is the host
    if not game_room.is_host(player_name):
        flash('Only the host can start a new game.', 'error')
        return redirect(url_for('game_room', room_id=room_id))

    # End the current game if one exists
    if game_room.current_game:
        game_room.end_game()

        # Add a game event for the game ending
        add_game_event(room_id, 'game_ended', {
            'player_name': player_name,
            'message': f'The game has been ended by the host ({player_name}) to start a new game'
        })

        # Save the game's logs to Google Cloud; GitHub only if a data file changed (see end_game).
        _request_github_sync(f"game reset ({room_id})")

    # Redirect to the create-room page
    flash('Starting a new game...')
    return redirect(url_for('create_room'))

@app.route('/notify_game_room', methods=['GET', 'POST'])
def notify_game_room():
    """Endpoint the game pages poll every second (and ping after using a tool).

    Board changes reach the pages through /api/game_updates, so no forced
    reload is ever needed; answering here stops the per-second 404s.
    """
    return jsonify({'refresh': False})


@app.route('/use_tool', methods=['POST'])
def use_tool():
    """Use a player tool."""
    room_id = session.get('room_id')
    player_name = session.get('player_name')

    # Check if request is AJAX (fetch)
    is_ajax = request.headers.get('X-Requested-With') == 'XMLHttpRequest' or request.headers.get('Accept') == 'application/json'

    if not room_id or not player_name:
        if is_ajax:
            return jsonify({'success': False, 'message': 'Please join a game first.'})
        flash('Please join a game first.', 'error')
        return redirect(url_for('index'))

    if room_id not in game_rooms:
        if is_ajax:
            return jsonify({'success': False, 'message': 'Game room not found.'})
        flash('Game room not found.', 'error')
        return redirect(url_for('index'))

    game_room = game_rooms[room_id]

    tool_name = request.form.get('tool_name')

    # Use the utility function to process the tool request
    from contents.game_tools.gametoolsutil import process_tool_request
    from contents.game_tools import GameTools
    open_now = current_open_question(game_room)
    if open_now:
        session['current_question'] = open_now
    could_extend = game_room.get_player_tools(game_room.current_player).get('extend_time', False)
    response = process_tool_request(tool_name, session, game_room, is_ajax, room_id, player_name, question_uploader)
    # What the tool did goes onto the room, so the players' phones follow it.
    changed = session.get('current_question')
    if tool_name in ('change_question', 'pull_question') and changed and changed is not open_now and changed != open_now:
        set_open_question(game_room, changed)
    elif tool_name == 'extend_time' and could_extend \
            and not game_room.get_player_tools(game_room.current_player).get('extend_time', False):
        game_room.open_extra = getattr(game_room, 'open_extra', 0) + GameTools.EXTEND_TIME_SECONDS
    return response

def get_categories_with_questions():
    """
    Get all categories that have at least one question.

    As per PRJ-003 rule, categories are dynamically derived from questions in the database.
    No categories are stored in the system with no questions.
    """
    # Get categories directly from question_bank
    categories_with_questions = {}

    # Ensure question_bank has the latest data
    question_bank.load_questions()

    # Iterate through categories in question_bank
    for category_id, question_ids in question_bank.categories.items():
        if question_ids:  # Only include categories with at least one question
            # Check if category exists in category_manager
            category = category_manager.get_category(category_id)

            # If category doesn't exist in category_manager, create it
            if not category:
                # Create a default name from the category_id
                name = category_id.replace('_', ' ').title()
                category_manager.add_category(category_id, name)
                category = category_manager.get_category(category_id)

            # Update question count
            category['question_count'] = len(question_ids)
            categories_with_questions[category_id] = category

    return categories_with_questions

@app.route('/question_bank')
def question_bank_page():
    """View and manage the question bank."""
    # Reload questions from disk to ensure we have the latest data
    question_bank.load_questions()

    # Remove any duplicate questions
    question_uploader.load_questions()
    question_uploader.remove_duplicate_questions()

    # Get categories with questions
    categories = get_categories_with_questions()

    # Calculate statistics about the question database
    stats = {
        'total_questions': len(question_bank.questions),
        'total_categories': len(categories),
        'points_distribution': {},
        'question_types': {},
        'active_questions': 0,
        'total_uses': 0  # Initialize total uses count
    }

    # Initialize category use counts
    category_use_counts = {}
    for category_id in categories:
        category_use_counts[category_id] = 0

    # Play counts belong to accounts: this page shows the viewer's own.
    use_counts = account_usage.counts(account_session.current_account_id())

    # Calculate points distribution and question types
    for question_id, question in question_bank.questions.items():
        # Count active questions
        if question.get('active', True):
            stats['active_questions'] += 1

        # Count points distribution
        points = question.get('points', 0)
        # Ensure points is an integer
        if isinstance(points, str):
            try:
                points = int(points)
            except ValueError:
                points = 0
        if points not in stats['points_distribution']:
            stats['points_distribution'][points] = 0
        stats['points_distribution'][points] += 1

        # Count question types
        q_type = question.get('type', 'unknown')
        if q_type not in stats['question_types']:
            stats['question_types'][q_type] = 0
        stats['question_types'][q_type] += 1

        # Add to total uses count
        use_count = use_counts.get(question_id, 0)
        stats['total_uses'] += use_count

        # Add to category use count
        category_id = question.get('category_id')
        if category_id in category_use_counts:
            category_use_counts[category_id] += use_count

    # Calculate usage percentage for each category
    for category_id, category in categories.items():
        if stats['total_uses'] > 0:
            usage_percentage = (category_use_counts[category_id] / stats['total_uses']) * 100
            category['usage_percentage'] = round(usage_percentage, 1)
        else:
            category['usage_percentage'] = 0

    # Sort the points distribution
    stats['points_distribution'] = dict(sorted(stats['points_distribution'].items()))

    from questionmanagement import category_tags as ctags
    tag_defs = {t['id']: t for t in ctags.all_tags()}
    category_tags = ctags.category_tag_map()
    tag_usage = {tid: sum(1 for c in categories if tid in category_tags.get(c, [])) for tid in tag_defs}

    # Dashboard figures and charts (questionmanagement/bank_stats.py).
    from questionmanagement.bank_stats import bank_dashboard
    dash = bank_dashboard(question_bank.questions.values(), categories, category_tags, tag_defs,
                          per_game=host_settings.get('questions_per_category', account_session.current_account_id()),
                          use_counts=use_counts)
    return render_template('question_bank.html', categories=categories, stats=stats, dash=dash,
                           tag_groups=ctags.tags_by_group(), tag_defs=tag_defs,
                           category_tags=category_tags, tag_usage=tag_usage)


@app.route('/question_bank/tags', methods=['POST'])
def manage_category_tags():
    """Add, rename or delete a filter tag (Question Bank > Category tags)."""
    if not session.get('admin_authenticated', False):
        flash('You must be logged in as an admin to access this page.', 'error')
        return redirect(url_for('admin_controls'))
    from questionmanagement import category_tags as ctags
    action = request.form.get('action')
    tag_id = (request.form.get('tag_id') or '').strip() or None
    if action == 'delete' and tag_id:
        hit = ctags.delete_tag(tag_id)
        flash(f'Tag deleted. It was removed from {hit} categor{"y" if hit == 1 else "ies"}.', 'success')
    elif action in ('add', 'update'):
        ok, msg, _ = ctags.save_tag(request.form.get('en'), request.form.get('ar'),
                                    request.form.get('group'), tag_id if action == 'update' else None)
        flash(msg, 'success' if ok else 'error')
        if not ok:
            return redirect(url_for('question_bank_page') + '#category-tags')
    else:
        flash('Unknown tag action.', 'error')
        return redirect(url_for('question_bank_page') + '#category-tags')
    _request_github_sync('category tags updated')
    return redirect(url_for('question_bank_page') + '#category-tags')

@app.route('/edit_category/<category_id>', methods=['GET', 'POST'])
def edit_category(category_id):
    """Edit a category."""
    # Check if user is authenticated as admin
    if not session.get('admin_authenticated', False):
        flash('You must be logged in as an admin to access this page.', 'error')
        return redirect(url_for('admin_controls'))
    if request.method == 'POST':
        name = request.form.get('name')
        description = request.form.get('description')
        new_category_id = request.form.get('category_id')
        from questionmanagement import category_tags as ctags
        chosen_tags = request.form.getlist('tags')

        # Update the category
        update_data = {
            'name': name,
            'description': description
        }

        # Handle category ID change
        if new_category_id != category_id:
            # Create a new category with the new ID
            category = category_manager.get_category(category_id)
            if category:
                # Copy all properties to the new category
                success = category_manager.add_category(
                    new_category_id, 
                    name, 
                    parent_id=category.get('parent_id'),
                    description=description,
                    icon=category.get('icon')
                )

                if success:

                    # Update category_id in all questions that belong to the old category
                    # First load all questions to ensure we have the latest data
                    question_uploader.load_questions()
                    questions = question_uploader.get_questions_by_category(category_id)
                    for question in questions:
                        # Update the category_id in the question
                        question_uploader.update_question(question['id'], {'category_id': new_category_id})

                    # Delete the old category
                    category_manager.delete_category(category_id)

                    # Filter tags follow the category to its new id.
                    ctags.rename_category(category_id, new_category_id)
                    ctags.set_category_tags(new_category_id, chosen_tags)

                    # Remove any duplicate questions that might have been created
                    question_uploader.remove_duplicate_questions()

                    # Best-effort auto-push
                    try:
                        from contents.admin_controls.github_integration import push_all_amended_questions_async
                        push_all_amended_questions_async(detach=True)
                    except Exception:
                        pass

                    flash('Category updated successfully with new ID!', 'success')
                    return redirect(url_for('question_bank_page'))
                else:
                    flash('Failed to update category ID. ID may already be in use.', 'error')
            else:
                flash('Category not found.', 'error')
                return redirect(url_for('question_bank_page'))
        else:
            # Just update the existing category
            success = category_manager.update_category(category_id, **update_data)
            ctags.set_category_tags(category_id, chosen_tags)

            if success:
                flash('Category updated successfully!', 'success')
                # Best-effort auto-push
                try:
                    from contents.admin_controls.github_integration import push_all_amended_questions_async
                    push_all_amended_questions_async(detach=True)
                except Exception:
                    pass
            else:
                flash('Failed to update category.', 'error')

        return redirect(url_for('question_bank_page'))

    # GET request
    category = category_manager.get_category(category_id)
    if not category:
        flash('Category not found.', 'error')
        return redirect(url_for('question_bank_page'))

    from questionmanagement import category_tags as ctags
    return render_template('edit_category.html', category_id=category_id, category=category,
                           tag_groups=ctags.tags_by_group(),
                           selected_tags=ctags.category_tag_map().get(category_id, []))

@app.route('/question_bank/view/<category_id>')
def view_questions(category_id):
    """View questions in a specific category."""
    # Check if user is authenticated as admin
    if not session.get('admin_authenticated', False):
        flash('You must be logged in as an admin to access this page.', 'error')
        return redirect(url_for('admin_controls'))
    # Reload questions from disk to ensure we have the latest data
    question_bank.load_questions()

    # Remove any duplicate questions
    question_uploader.load_questions()
    question_uploader.remove_duplicate_questions()

    # Reload question_bank to get the updated questions
    question_bank.load_questions()

    category = category_manager.get_category(category_id)
    questions = question_bank.get_questions_by_category(category_id)
    use_counts = account_usage.counts(account_session.current_account_id())

    # Calculate category statistics
    stats = {
        'total_questions': len(questions),
        'total_usage': sum(use_counts.get(q.get('id'), 0) for q in questions),
        'by_type': {},
        'by_points': {}
    }

    # Count questions by type and points
    for question in questions:
        q_type = question.get('type', 'unknown')
        points = question.get('points', 0)

        # Count by type
        if q_type not in stats['by_type']:
            stats['by_type'][q_type] = 0
        stats['by_type'][q_type] += 1

        # Count by points
        if points not in stats['by_points']:
            stats['by_points'][points] = 0
        stats['by_points'][points] += 1

    # Sort the points for display
    stats['points_sorted'] = sorted(stats['by_points'].keys())

    return render_template('view_questions.html', category=category, questions=questions, stats=stats,
                           use_counts=use_counts)

@app.route('/question_bank/edit/<question_id>')
def edit_question(question_id):
    """Edit a question."""
    # Check if user is authenticated as admin
    if not session.get('admin_authenticated', False):
        flash('You must be logged in as an admin to access this page.', 'error')
        return redirect(url_for('admin_controls'))
    # Get the question
    question = question_uploader.get_question(question_id)
    if not question:
        flash('Question not found.', 'error')
        return redirect(url_for('admin_controls'))

    # Redirect to the add_question_page with the question_id as a parameter
    return redirect(url_for('add_question_page', question_id=question_id))

@app.route('/question_bank/delete/<question_id>')
def delete_question(question_id):
    """Delete a question."""
    # Check if user is authenticated as admin
    if not session.get('admin_authenticated', False):
        flash('You must be logged in as an admin to access this page.', 'error')
        return redirect(url_for('admin_controls'))
    # Get the question to determine its category
    question = question_uploader.get_question(question_id)
    if not question:
        flash('Question not found.', 'error')
        return redirect(url_for('admin_controls'))

    category_id = question.get('category_id', 'general')

    # Delete the question
    success = question_uploader.delete_question(question_id)

    if success:
        # Reload question_bank to reflect the changes
        question_bank.load_questions()
        flash('Question deleted successfully.', 'success')
        # Best-effort auto-push
        try:
            from contents.admin_controls.github_integration import push_all_amended_questions_async
            push_all_amended_questions_async(detach=True)
        except Exception:
            pass
    else:
        flash('Failed to delete question.', 'error')

    # Redirect back to the view_questions page for the category
    return redirect(url_for('view_questions', category_id=category_id))

@app.route('/question_bank/delete_category_questions/<category_id>')
def delete_category_questions(category_id):
    """Delete all questions in a category."""
    # Check if user is authenticated as admin
    if not session.get('admin_authenticated', False):
        flash('You must be logged in as an admin to access this page.', 'error')
        return redirect(url_for('admin_controls'))

    # Delete all questions in the category
    success, count = question_uploader.delete_questions_by_category(category_id)

    if success:
        # Reload question_bank to reflect the changes
        question_bank.load_questions()
        from questionmanagement.category_tags import remove_category as _untag
        _untag(category_id)
        flash(f'Successfully deleted {count} questions from the category.', 'success')
        # Best-effort auto-push
        try:
            from contents.admin_controls.github_integration import push_all_amended_questions_async
            push_all_amended_questions_async(detach=True)
        except Exception:
            pass
    else:
        flash('No questions found in this category or deletion failed.', 'error')

    # Redirect back to the question bank page
    return redirect(url_for('question_bank_page'))

@app.route('/question_bank/add', methods=['GET', 'POST'])
def add_question_page():
    """Add or edit a question in the question bank."""
    # Check if user is authenticated as admin
    if not session.get('admin_authenticated', False):
        flash('You must be logged in as an admin to access this page.', 'error')
        return redirect(url_for('admin_controls'))
    # Check if we're editing an existing question
    question_id = request.args.get('question_id')
    editing = question_id is not None
    question = None

    if editing:
        # Load the question to edit
        question = question_uploader.get_question(question_id)
        if not question:
            flash('Question not found.', 'error')
            return redirect(url_for('admin_controls'))

    if request.method == 'POST':
        question_text = request.form.get('question')
        question_type = request.form.get('type')
        category_id = request.form.get('category_id')
        points = request.form.get('points')
        # Convert points to integer if it's a string
        if points and isinstance(points, str):
            try:
                points = int(points)
            except ValueError:
                # If conversion fails, keep the original value
                pass
        explanation = request.form.get('explanation')
        action = request.form.get('action', 'save_close')  # Default to save_close if not specified

        # Create question data based on type
        question_data = {
            'type': question_type,
            'question': question_text,
            'explanation': explanation,
        }

        if question_type == 'multiple_choice':
            options = []
            for i in range(1, 5):
                option = request.form.get(f'option_{i}')
                if option:
                    options.append(option)

            correct_answer = request.form.get('correct_answer')
            question_data['options'] = options
            question_data['correct_answer'] = correct_answer

        elif question_type == 'true_false':
            correct_answer = request.form.get('correct_answer_tf')
            question_data['correct_answer'] = correct_answer

        elif question_type == 'text':
            correct_answer = request.form.get('correct_answer_text')
            question_data['correct_answer'] = correct_answer

        if editing:
            # Update the existing question
            # Preserve the ID and other metadata
            question_data['id'] = question_id
            question_data['created_at'] = question.get('created_at')
            question_data['updated_at'] = datetime.now().isoformat()
            question_data['category_id'] = category_id
            question_data['points'] = points

            # Update the question in the question uploader
            question_uploader.update_question(question_id, question_data)

            # Reload question_bank to get the updated questions
            question_bank.load_questions()

            flash('Question updated successfully!', 'success')
        else:
            # Add a new question
            # Add the question to the question bank
            question_bank.add_question(question_data, category_id, points)

            # Also add the question to the question uploader to ensure consistency
            question_uploader.add_question(question_data, category_id)

            # Remove any duplicate questions that might have been created
            question_uploader.remove_duplicate_questions()

            # Reload question_bank to get the updated questions
            question_bank.load_questions()

            flash('Question added successfully!', 'success')

        # Best-effort auto-push for both add and edit
        try:
            from contents.admin_controls.github_integration import push_all_amended_questions_async
            push_all_amended_questions_async(detach=True)
        except Exception:
            pass

        # Handle different actions
        if action == 'save_next':
            # Get the next question in the category
            questions = question_uploader.get_questions_by_category(category_id)
            if questions:
                # Find the current question index
                current_index = -1
                for i, q in enumerate(questions):
                    if q.get('id') == question_id:
                        current_index = i
                        break

                # Get the next question
                if current_index >= 0 and current_index < len(questions) - 1:
                    next_question = questions[current_index + 1]
                    return redirect(url_for('edit_question', question_id=next_question.get('id')))

        # Default action: save_close
        return redirect(url_for('admin_controls'))

    categories = get_categories_with_questions()
    return render_template('add_question.html', categories=categories, question=question, editing=editing)

@app.route('/bulk_import', methods=['GET', 'POST'])
def bulk_import_page():
    """Import questions in bulk."""
    # Check if user is authenticated as admin
    if not session.get('admin_authenticated', False):
        flash('You must be logged in as an admin to access this page.', 'error')
        return redirect(url_for('admin_controls'))
    if request.method == 'POST':
        if 'file' not in request.files:
            flash('No file part', 'error')
            return redirect(request.url)

        file = request.files['file']
        if file.filename == '':
            flash('No selected file', 'error')
            return redirect(request.url)

        if file:
            # Save the uploaded file to a temporary location
            temp_dir = tempfile.gettempdir()
            file_path = os.path.join(temp_dir, file.filename)
            file.save(file_path)

            # Get form data
            default_category = request.form.get('default_category', 'general')
            # Always create categories if they don't exist, regardless of checkbox
            create_categories = True

            try:
                # Categories that exist before the import; any others are new.
                question_bank.load_questions()
                before = set(question_bank.categories)

                # Import the questions
                import_stats = bulk_import.import_from_file(file_path, default_category, create_categories)

                admin_setup.record_stat('bulk_imports')
                admin_setup.record_stat('questions_saved', import_stats.get('successful', 0))
                admin_setup.log_event(
                    f"Bulk import: {import_stats.get('successful', 0)} added, "
                    f"{import_stats.get('failed', 0)} failed",
                    level='SUCCESS' if import_stats.get('successful', 0) else 'WARNING',
                    category='CONTENT')

                # Remove any duplicate questions that might have been created
                num_duplicates = question_uploader.remove_duplicate_questions()
                if num_duplicates > 0:
                    print(f"Removed {num_duplicates} duplicate questions after bulk import")

                # Reload question_bank to get the updated questions
                question_bank.load_questions()

                # Tag the categories this file created (chosen on the import form).
                new_tags = request.form.getlist('new_category_tags')
                new_categories = [c for c in question_bank.categories if c not in before]
                if new_categories:
                    from questionmanagement.category_tags import set_category_tags
                    for cid in new_categories:
                        set_category_tags(cid, new_tags)
                    if not new_tags:
                        flash(f'New categories have no tags yet: {", ".join(new_categories)}. '
                              'Add them under Question Bank so players can filter them.', 'warning')

                # Remove the temporary file
                os.remove(file_path)

                # Best-effort auto-push
                try:
                    from contents.admin_controls.github_integration import push_all_amended_questions_async
                    push_all_amended_questions_async(detach=True)
                except Exception:
                    pass

                flash(f'Successfully imported {import_stats["successful"]} questions. Failed: {import_stats["failed"]}', 'success')
                return redirect(url_for('admin_controls'))

            except Exception as e:
                flash(f'Error importing questions: {str(e)}', 'error')
                return redirect(request.url)

    categories = get_categories_with_questions()
    from questionmanagement.category_tags import tags_by_group
    return render_template('bulk_import.html', categories=categories, tag_groups=tags_by_group())

@app.route('/export_template/<format>')
def export_template_route(format):
    """Export a template for question import."""
    # Check if user is authenticated as admin
    if not session.get('admin_authenticated', False):
        flash('You must be logged in as an admin to access this page.', 'error')
        return redirect(url_for('admin_controls'))
    if format not in ['csv', 'xlsx']:
        flash('Invalid format. Please choose CSV or XLSX.', 'error')
        return redirect(url_for('bulk_import_page'))

    try:
        # Create a temporary file for the template
        temp_dir = tempfile.gettempdir()
        file_name = f'avirta_template.{format}'
        file_path = os.path.join(temp_dir, file_name)

        # Export the template
        success, message = export_template(file_path, format)

        if success:
            return send_file(file_path, as_attachment=True, download_name=file_name)
        else:
            flash(f'Error exporting template: {message}', 'error')
            return redirect(url_for('bulk_import_page'))

    except Exception as e:
        flash(f'Error exporting template: {str(e)}', 'error')
        return redirect(url_for('bulk_import_page'))

@app.route('/export_questions/<category_id>')
@app.route('/export_questions/<category_id>/<format>')
def export_questions(category_id, format='csv'):
    """Export questions from a specific category."""
    # Check if user is authenticated as admin
    if not session.get('admin_authenticated', False):
        flash('You must be logged in as an admin to access this page.', 'error')
        return redirect(url_for('admin_controls'))

    # Validate format
    if format not in ['csv', 'xlsx', 'json']:
        flash('Invalid format. Please choose CSV, XLSX, or JSON.', 'error')
        return redirect(url_for('admin_controls'))

    try:
        # Create a temporary file for the export
        temp_dir = tempfile.gettempdir()
        file_name = f'avirta_questions_{category_id}.{format}'
        file_path = os.path.join(temp_dir, file_name)

        # Export the questions
        success, message = bulk_import.export_to_file(file_path, category_id)

        if not success:
            flash(f'Error exporting questions: {message}', 'error')
            return redirect(url_for('admin_controls'))

        return send_file(file_path, as_attachment=True, download_name=file_name)

    except Exception as e:
        flash(f'Error exporting questions: {str(e)}', 'error')
        return redirect(url_for('admin_controls'))

@app.route('/ai_question_history')
def ai_question_history():
    """View history of AI-generated questions."""
    # Check if user is authenticated as admin
    if not session.get('admin_authenticated', False):
        flash('You must be logged in as an admin to access this page.', 'error')
        return redirect(url_for('admin_controls'))

    # Get all batches
    batches = get_all_batches()

    return render_template(
        'ai_question_history.html',
        batches=batches,
        admin_setup=admin_setup
    )

@app.route('/ai_question_history/<batch_id>')
def ai_question_history_detail(batch_id):
    """View details of a specific AI-generated question batch."""
    # Check if user is authenticated as admin
    if not session.get('admin_authenticated', False):
        flash('You must be logged in as an admin to access this page.', 'error')
        return redirect(url_for('admin_controls'))

    # Get the batch metadata and questions
    metadata = get_batch_metadata(batch_id)
    if not metadata:
        flash('Batch metadata not found. The batch may have been deleted or corrupted.', 'error')
        return redirect(url_for('ai_question_history'))

    questions = get_batch(batch_id)
    if not questions:
        flash('Questions not found for this batch. The data may have been corrupted or deleted.', 'error')
        return redirect(url_for('ai_question_history'))

    # Get all batches for navigation
    all_batches = get_all_batches()
    batch_ids = [b['batch_id'] for b in all_batches]

    # Find current batch index
    try:
        current_index = batch_ids.index(batch_id)
        prev_batch = batch_ids[current_index + 1] if current_index < len(batch_ids) - 1 else None
        next_batch = batch_ids[current_index - 1] if current_index > 0 else None
    except ValueError:
        current_index = -1
        prev_batch = None
        next_batch = None

    return render_template(
        'ai_question_history_detail.html',
        batch_id=batch_id,
        metadata=metadata,
        questions=questions,
        prev_batch=prev_batch,
        next_batch=next_batch,
        current_index=current_index,
        total_batches=len(all_batches),
        admin_setup=admin_setup
    )

@app.route('/export_questions_xlsx/<category_id>')
def export_questions_xlsx(category_id):
    """Export questions from a specific category to an XLS file."""
    # Check if user is authenticated as admin
    if not session.get('admin_authenticated', False):
        flash('You must be logged in as an admin to access this page.', 'error')
        return redirect(url_for('admin_controls'))
    try:
        # Create a temporary file for the export
        temp_dir = tempfile.gettempdir()
        file_name = f'avirta_questions_{category_id}.xlsx'
        file_path = os.path.join(temp_dir, file_name)

        # Get questions from the category
        question_uploader.load_questions()
        questions = question_uploader.get_questions_by_category(category_id)

        # Check if openpyxl is available
        try:
            import openpyxl
            from openpyxl.styles import Font, PatternFill, Alignment
            from openpyxl.utils import get_column_letter
        except ImportError:
            flash('openpyxl library is required for Excel export. Please install it with: pip install openpyxl', 'error')
            return redirect(url_for('question_bank_page'))

        # Create a new workbook
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = f"Questions - {category_id}"

        # Determine all possible fields
        fields = set()
        for question in questions:
            fields.update(question.keys())

        # Ensure essential fields come first
        essential_fields = ["id", "question", "type", "category_id", "correct_answer"]
        fieldnames = essential_fields + [f for f in sorted(fields) if f not in essential_fields]

        # Add headers
        for col_num, header in enumerate(fieldnames, 1):
            cell = ws.cell(row=1, column=col_num)
            cell.value = header
            cell.font = Font(bold=True)
            cell.fill = PatternFill(start_color="DDDDDD", end_color="DDDDDD", fill_type="solid")
            cell.alignment = Alignment(horizontal="center", vertical="center")

            # Set column width based on header length
            ws.column_dimensions[get_column_letter(col_num)].width = max(15, len(header) + 5)

        # Add data
        for row_num, question in enumerate(questions, 2):
            for col_num, field in enumerate(fieldnames, 1):
                cell = ws.cell(row=row_num, column=col_num)
                value = question.get(field, "")

                # Handle lists (options)
                if isinstance(value, list):
                    value = ", ".join(value)

                cell.value = value

        # Save the workbook
        wb.save(file_path)

        return send_file(file_path, as_attachment=True, download_name=file_name)

    except Exception as e:
        flash(f'Error exporting questions to Excel: {str(e)}', 'error')
        return redirect(url_for('question_bank_page'))


@app.route('/download_exported_file', methods=['GET'])
def download_exported_file():
    """Download the exported file stored in the session."""
    file_path = session.get('download_file')
    file_name = session.get('download_filename')

    if not file_path or not file_name or not os.path.exists(file_path):
        flash('No file available for download or file has expired.', 'error')
        return redirect(url_for('admin_controls'))

    # Clear the session variables
    session.pop('download_file', None)
    session.pop('download_filename', None)

    return send_file(file_path, as_attachment=True, download_name=file_name)

@app.route('/admin', methods=['GET', 'POST'])
def admin_controls():
    """Admin controls page with authentication."""
    # Check if user is already authenticated
    is_authenticated = session.get('admin_authenticated', False)

    if request.method == 'POST':
        action = request.form.get('action')

        # Handle logout
        if action == 'logout':
            account_session.sign_out(session)
            flash('You have been signed out.', 'success')
            return redirect(url_for('index'))

        # Handle general settings update
        elif action == 'update_settings' and is_authenticated:
            for setting_name in admin_setup.game_settings.keys():
                if setting_name in request.form:
                    value = request.form.get(setting_name)

                    # Convert string values to appropriate types
                    if value.lower() == 'true':
                        value = True
                    elif value.lower() == 'false':
                        value = False
                    elif value.isdigit():
                        value = int(value)

                        # Validate max_categories_per_room is within range 3-7
                        if setting_name == 'max_categories_per_room':
                            value = max(3, min(7, value))  # Ensure value is between 3 and 7

                    admin_setup.update_game_setting(setting_name, value)

            flash('Game settings updated successfully.', 'success')

        # Admin access comes from signing in with the admin Google account
        # (contents/accounts); there is no password.
        elif not is_authenticated:
            return redirect(url_for('signin', next=url_for('admin_controls')))

    return render_template(
        'admin_controls.html',
        is_authenticated=is_authenticated,
        admin_setup=admin_setup,
        system_stats=admin_setup.get_stats(),
    )




@app.route('/admin/git_push', methods=['POST'])
def admin_git_push():
    """Admin "Sync to GitHub": send every changed data file in one commit."""
    is_ajax = request.headers.get('X-Requested-With') == 'XMLHttpRequest' or request.args.get('ajax') == '1' or request.is_json
    if not session.get('admin_authenticated', False):
        if is_ajax:
            return jsonify({"success": False, "message": "You must be logged in as an admin."}), 403
        flash('You must be logged in as an admin to perform this action.', 'error')
        return redirect(url_for('admin_controls'))
    ok, msg = _request_github_sync("manual sync")
    admin_setup.record_stat('github_question_pushes')
    if is_ajax:
        return jsonify({"success": ok, "message": msg})
    flash(msg)
    return redirect(url_for('admin_controls'))


@app.route('/admin/git_push_status', methods=['GET'])
def admin_git_push_status():
    """Get the current progress of the git push operation.
    
    Admin-only. Returns JSON containing progress details.
    """
    if not session.get('admin_authenticated', False):
        return jsonify({"error": "Unauthorized"}), 403
    
    from contents.admin_controls.github_integration import get_push_progress
    return jsonify(get_push_progress())


# --- GitHub sync failure pop-up (admins, and hosts who just ended a game) -----
_SYNC_WATCH_SECONDS = 15 * 60


def _sync_alert_audience():
    """True when this browser should be told about sync failures."""
    if session.get('admin_authenticated', False):
        return True
    watch = session.get('sync_watch')
    return bool(watch) and (time.time() - float(watch)) < _SYNC_WATCH_SECONDS


@app.context_processor
def _inject_sync_alert_flag():
    return {'show_sync_alerts': _sync_alert_audience()}


@app.context_processor
def _inject_current_year():
    # Footer copyright year, so it never goes stale.
    return {'current_year': datetime.now().year}


@app.route('/api/sync/alerts', methods=['GET'])
def sync_alerts():
    """Current GitHub sync state for the pop-up poller."""
    if not _sync_alert_audience():
        session.pop('sync_watch', None)
        return jsonify({"watch": False})
    from contents.admin_controls.github_sync import current_failure, get_status
    st = get_status()
    failure = current_failure()
    if failure and failure.get('id') == session.get('sync_ack'):
        failure = None
    busy = st['status'] == 'running' or bool(st['pending'])
    if not busy and not failure and not session.get('admin_authenticated') and st.get('last_success'):
        # A host's sync finished fine: stop watching.
        session.pop('sync_watch', None)
    return jsonify({
        "watch": True,
        "busy": busy,
        "failure": failure,
        "is_admin": bool(session.get('admin_authenticated')),
        "last_success": st.get('last_success'),
    })


@app.route('/api/sync/ack', methods=['POST'])
def sync_ack():
    data = request.get_json(silent=True) or {}
    session['sync_ack'] = str(data.get('id') or '')[:20]
    return jsonify({"ok": True})


@app.route('/api/sync/retry', methods=['POST'])
def sync_retry():
    if not session.get('admin_authenticated', False):
        return jsonify({"ok": False, "message": "Admins only."}), 403
    ok, msg = _request_github_sync("retry after failure")
    return jsonify({"ok": ok, "message": msg})


register_ai_routes(
    app,
    admin_setup=admin_setup,
    question_bank=question_bank,
    category_manager=category_manager,
    question_uploader=question_uploader,
    get_categories=get_categories_with_questions,
)

if __name__ == '__main__':
    import os
    port = int(os.environ.get('PORT', 8080))
    app.run(host='0.0.0.0', port=port, debug=False)
