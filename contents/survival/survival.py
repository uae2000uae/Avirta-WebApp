"""
Survival game routes and entry point module.

Keeps everything specific to Survival out of app.py: it registers the game's
routes on the Flask app using the shared quiz stage routes.
"""
from __future__ import annotations

from contents.quiz_stage.quiz_routes import register_quiz_game_routes
from contents.survival.survival_game_room import SurvivalGameRoom

# Settings the host chooses on the create form (passed to SurvivalGameRoom by name).
OPTIONS = [
    {'name': 'lives', 'label': 'Lives per player | عدد الأرواح لكل لاعب', 'min': 1, 'max': 5, 'default': 3},
]


def register_survival_routes(app, game_rooms, game_status_manager, question_uploader, add_game_event, admin_setup):
    """Register the Survival game routes on the given Flask app.

    Args:
        app (Flask): The Flask application instance.
        game_rooms (dict): Shared dict of room_id -> game room instance.
        game_status_manager: Persistence and events manager with load/persist APIs.
        question_uploader: QuestionUploader instance for fetching questions.
        add_game_event (callable): Function to append a game event.
        admin_setup: AdminSetup instance to read game settings.
    """
    return register_quiz_game_routes(app, SurvivalGameRoom, game_rooms, game_status_manager,
                                     question_uploader, add_game_event, admin_setup, OPTIONS)
