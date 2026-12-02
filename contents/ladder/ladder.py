"""
The Ladder game routes and entry point module.

Keeps everything specific to The Ladder out of app.py: it registers the game's
routes on the Flask app using the shared quiz stage routes.
"""
from __future__ import annotations

from contents.ladder.ladder_game_room import LadderGameRoom
from contents.quiz_stage.quiz_routes import register_quiz_game_routes

# Settings the host chooses on the create form (passed to LadderGameRoom by name).
OPTIONS = [
    {'name': 'rounds', 'type': 'select', 'label': 'Rounds (turns per player)', 'min': 1, 'max': 5, 'default': 3},
]


def register_ladder_routes(app, game_rooms, game_status_manager, question_uploader, add_game_event, admin_setup):
    """Register The Ladder game routes on the given Flask app.

    Args:
        app (Flask): The Flask application instance.
        game_rooms (dict): Shared dict of room_id -> game room instance.
        game_status_manager: Persistence and events manager with load/persist APIs.
        question_uploader: QuestionUploader instance for fetching questions.
        add_game_event (callable): Function to append a game event.
        admin_setup: AdminSetup instance to read game settings.
    """
    return register_quiz_game_routes(app, LadderGameRoom, game_rooms, game_status_manager,
                                     question_uploader, add_game_event, admin_setup, OPTIONS)
