"""
Seats: which phone controls which player, and who is waiting to be let in.

A seat is a player of the room (a team in The Hive). A phone takes a seat by
claiming it; the claim is a random key kept in that phone's session cookie and
here, in memory. Nothing about seats is stored on the room, so it never reaches
the saved room files (which are synced to GitHub) and polling never changes the
room. If the server restarts, a phone simply takes its seat again on its next
poll, as long as nobody else has it.

A phone that stops polling (closed tab, lost signal) frees its seat after
``LIVE_SECONDS``, so someone else can take the player over.
"""
from __future__ import annotations

import secrets
import threading
import time

LIVE_SECONDS = 15          # a seat with no poll for this long is free again
REQUEST_SECONDS = 60       # a join request nobody is waiting on any more is dropped
NOTICE_SECONDS = 5         # a move is news for this long; later it is not shown
MAX_NAME = 24


class SeatRegistry:
    def __init__(self, clock=time.time):
        self._clock = clock
        self._lock = threading.RLock()
        self._claims = {}      # room_id -> {seat: {"key", "seen"}}
        self._requests = {}    # room_id -> {request_id: {"name", "status", "seen"}}
        self._notices = {}     # room_id -> {"seq", "actor", "text"}: the last thing a phone did

    # -- seats ---------------------------------------------------------------
    def _live(self, room_id, seat):
        claim = self._claims.get(room_id, {}).get(seat)
        if claim and self._clock() - claim['seen'] <= LIVE_SECONDS:
            return claim
        return None

    def is_taken(self, room_id, seat):
        with self._lock:
            return self._live(room_id, seat) is not None

    def claim(self, room_id, seat, key=None):
        """Take a free seat. Returns the claim key, or None when someone else holds it."""
        with self._lock:
            held = self._live(room_id, seat)
            if held and held['key'] != key:
                return None
            key = key or secrets.token_urlsafe(16)
            self._claims.setdefault(room_id, {})[seat] = {'key': key, 'seen': self._clock()}
            return key

    def holds(self, room_id, seat, key):
        """True when ``key`` controls the seat; also counts as that phone's heartbeat.
        A seat nobody holds any more goes back to the phone that had it."""
        if not key:
            return False
        return self.claim(room_id, seat, key) == key

    def release(self, room_id, seat, key=None):
        with self._lock:
            claim = self._claims.get(room_id, {}).get(seat)
            if claim and (key is None or claim['key'] == key):
                del self._claims[room_id][seat]

    def forget_room(self, room_id):
        with self._lock:
            self._claims.pop(room_id, None)
            self._requests.pop(room_id, None)
            self._notices.pop(room_id, None)

    # -- what a joined player just did, for the other screens -------------------
    def announce(self, room_id, actor, text):
        """Remember the move a player made from their phone. The host's screen and
        the other phones show it once, as a short pop-up."""
        with self._lock:
            seq = self._notices.get(room_id, {}).get('seq', 0) + 1
            self._notices[room_id] = {'seq': seq, 'actor': actor, 'text': text, 'at': self._clock()}

    def notice(self, room_id, viewer=None):
        """The last move announced in the room, or None. A player never gets their own."""
        with self._lock:
            item = self._notices.get(room_id)
            if not item or self._clock() - item['at'] > NOTICE_SECONDS or (viewer is not None and item['actor'] == viewer):
                return None
            return {'seq': item['seq'], 'text': item['text']}

    # -- requests to join as a new player -------------------------------------
    def _prune(self, room_id):
        requests = self._requests.get(room_id, {})
        now = self._clock()
        for request_id in [r for r, item in requests.items() if now - item['seen'] > REQUEST_SECONDS]:
            del requests[request_id]
        return requests

    def request(self, room_id, name):
        with self._lock:
            request_id = secrets.token_urlsafe(8)
            self._prune(room_id)
            self._requests.setdefault(room_id, {})[request_id] = {
                'name': name, 'status': 'waiting', 'seen': self._clock()}
            return request_id

    def request_status(self, room_id, request_id):
        """The request as the waiting phone sees it (and its heartbeat), or None."""
        with self._lock:
            item = self._prune(room_id).get(request_id)
            if item:
                item['seen'] = self._clock()
            return dict(item) if item else None

    def waiting(self, room_id):
        """Requests the host still has to answer: [{"id", "name"}]."""
        with self._lock:
            return [{'id': request_id, 'name': item['name']}
                    for request_id, item in self._prune(room_id).items() if item['status'] == 'waiting']

    def waiting_names(self, room_id):
        return {item['name'] for item in self.waiting(room_id)}

    def answer(self, room_id, request_id, admitted):
        """The host's answer. Returns the request (with its name) or None."""
        with self._lock:
            item = self._prune(room_id).get(request_id)
            if not item or item['status'] != 'waiting':
                return None
            item['status'] = 'admitted' if admitted else 'rejected'
            return dict(item)

    def drop_request(self, room_id, request_id):
        with self._lock:
            self._requests.get(room_id, {}).pop(request_id, None)


def clean_name(value):
    """A player name as typed: trimmed, single spaces, at most MAX_NAME characters."""
    return ' '.join(str(value or '').split())[:MAX_NAME]


# The app's one registry (the app runs as a single instance: see cloudbuild.yaml).
registry = SeatRegistry()
