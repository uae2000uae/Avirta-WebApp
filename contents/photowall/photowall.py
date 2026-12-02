"""
Photo Wall game routes and entry point module.

Keeps everything specific to Photo Wall out of app.py. The create, play and
action routes are the shared quiz stage routes, working from the photo card
store instead of the question bank; this module adds the two addresses only a
photo game needs:

    /photowall/photo/<card_id>              the photo of a card
    /api/photowall/category_availability    which photo categories have enough cards
"""
from __future__ import annotations

from flask import abort, jsonify, request, send_file

from contents.photowall.photowall_game_room import PhotoWallRoom
from contents.quiz_stage.quiz_routes import register_quiz_game_routes
from questionmanagement.photo_cards import IMAGE_TYPES, get_store, has_language, language_code

import os

# Settings the host chooses on the create form (passed to PhotoWallRoom by name).
OPTIONS = [
    {'name': 'tiles', 'type': 'select', 'label': 'Photos per category', 'min': 3, 'max': 5, 'default': 5},
    {'name': 'language', 'type': 'choice', 'label': 'Language of the questions', 'default': 'en', 'choices': [
        ('en', 'English', None),
        ('ar', 'العربية', None)]},
    {'name': 'answering', 'type': 'choice', 'label': 'Who answers', 'default': 'host', 'choices': [
        ('host', 'The host records the answers', None),
        ('phones', 'Players answer on their phones', None)]},
    {'name': 'bonus', 'type': 'choice', 'label': 'Bonus questions', 'default': 'on', 'choices': [
        ('on', 'On', None), ('off', 'Off', None)]},
    {'name': 'cards', 'type': 'choice', 'label': 'Photo cards', 'default': 'fresh', 'choices': [
        ('fresh', 'Least played first', None),
        ('random', 'Shuffle all', None),
        ('same', 'Same photos as the last game', 'reuse_cards')]},
    {'name': 'reuse_cards', 'type': 'hidden', 'default': ''},
]


def register_photowall_routes(app, game_rooms, game_status_manager, add_game_event, admin_setup, store=None):
    """Register the Photo Wall game routes on the given Flask app.

    Args:
        app (Flask): The Flask application instance.
        game_rooms (dict): Shared dict of room_id -> game room instance.
        game_status_manager: Persistence and events manager with load/persist APIs.
        add_game_event (callable): Function to append a game event.
        admin_setup: AdminSetup instance to read game settings.
        store: The photo card store (default: the app's shared one).
    """
    store = store or get_store()

    @app.route('/photowall/photo/<card_id>', endpoint='photowall_photo')
    def photowall_photo(card_id):
        """The photo of a card. The address carries only the card id, never the subject's name."""
        path = store.image_path(card_id)
        if not path:
            abort(404)
        response = send_file(path, mimetype=IMAGE_TYPES[os.path.splitext(path)[1].lower()], max_age=86400)
        response.headers['X-Robots-Tag'] = 'noindex'
        return response

    @app.route('/api/photowall/category_availability', endpoint='photowall_category_availability')
    def photowall_category_availability():
        """Photo cards per category for the selected question types, in the shape the
        create form expects: {"required_per_category", "categories": {id: {"count", "enough"}}}."""
        types = {t.strip() for t in request.args.get('question_types', '').split(',') if t.strip()}
        language = language_code(request.args.get('language', 'en'))
        tiles = OPTIONS[0]
        try:
            required = max(tiles['min'], min(tiles['max'], int(request.args.get('per_category', tiles['default']))))
        except ValueError:
            required = tiles['default']
        store.load_questions()
        counts = {category_id: 0 for category_id in store.categories()}
        for category_id in counts:
            cards = store.get_questions_by_category(category_id)
            counts[category_id] = sum(1 for card in cards
                                      if (not types or card.get('type') in types) and has_language(card, language))
        return jsonify({
            'required_per_category': required,
            'categories': {cid: {'count': n, 'enough': n >= required} for cid, n in counts.items()},
        })

    return register_quiz_game_routes(app, PhotoWallRoom, game_rooms, game_status_manager, store,
                                     add_game_event, admin_setup, OPTIONS,
                                     availability_url='/api/photowall/category_availability')
