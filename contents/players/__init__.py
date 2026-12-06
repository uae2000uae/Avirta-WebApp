"""Players on their own phones: joining a room, taking a seat, and the phone page.

    seats.py     who controls which seat, and who is waiting for the host to let them in
    adapters.py  what each game shows a player and lets them do (one small class per game)
    routes.py    the join page, the phone page and their JSON addresses
"""
from contents.players.routes import register_player_routes  # noqa: F401
