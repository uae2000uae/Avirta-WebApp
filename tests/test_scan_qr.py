"""Scanning the join QR code with the phone's camera (static/js/scanqr.js).

The page side is checked through Flask. What a scanned text may lead to is
decided in the script (roomFromScan), so those checks run it in Node and are
skipped where Node is not installed."""
import json
import os
import shutil
import subprocess

import pytest

from contents import qr

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCAN_JS = os.path.join(ROOT, "static", "js", "scanqr.js")
JSQR_JS = os.path.join(ROOT, "static", "js", "vendor", "jsQR.js")
NODE = shutil.which("node")
needs_node = pytest.mark.skipif(NODE is None, reason="Node is not installed")


def node(script, *args):
    done = subprocess.run([NODE, "-e", script, *args], capture_output=True, text=True, timeout=60, cwd=ROOT)
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout)


# -- the page ------------------------------------------------------------------
def test_join_page_offers_the_scan_button(client):
    page = client.get("/join_room").get_data(as_text=True)
    assert "data-scan-qr" in page and 'data-target="room_id"' in page
    assert 'data-join-url="/join_room"' in page
    assert "js/vendor/jsQR.js" in page and "js/scanqr.js" in page
    assert "Scan QR" in page and "امسح الرمز" in page
    # Hidden until the script finds a camera: without scripts, typing is the way in.
    button = page[page.index("<button", page.index("scan-field")):page.index("</button>", page.index("data-scan-qr"))]
    assert " hidden" in button


def test_join_page_needs_no_sign_in(client):
    assert client.get("/join_room").status_code == 200


def test_a_scanned_address_for_an_unknown_room_is_answered_on_the_join_page(client):
    """Where a scan sends the phone: the same address the host's QR code holds."""
    page = client.get("/join_room?room=room_00000000")
    assert page.status_code == 200
    assert "No game has this Room ID" in page.get_data(as_text=True)


def test_the_reader_is_self_hosted_with_its_licence(client):
    served = client.get("/static/js/vendor/jsQR.js")
    assert served.status_code == 200
    head = served.get_data(as_text=True)[:400]
    assert "jsQR 1.4.0" in head and "Apache License, Version 2.0" in head
    licence = client.get("/static/js/vendor/jsQR.LICENSE.txt")
    assert licence.status_code == 200 and "Apache License" in licence.get_data(as_text=True)
    with open(SCAN_JS, encoding="utf-8") as f:
        assert "http://" not in f.read().replace("http://www.apache.org", "")     # nothing fetched from another host


# -- what a scanned text may lead to ---------------------------------------------
HOST = "avirta.example.test"
ACCEPTED = {
    f"https://{HOST}/join_room?room=fastest_35749d0a": "fastest_35749d0a",
    f"http://{HOST}/join_room?room=room_92042118": "room_92042118",          # the scheme is rebuilt, not followed
    f"https://{HOST}/join_room?room=survival_p1&x=1": "survival_p1",
    f"https://{HOST}/join/photowall_4cdea46a": "photowall_4cdea46a",
    f"https://{HOST}/join/82264b9f/": "82264b9f",
    "82264b9f": "82264b9f",                                                   # The Hive: a bare code
    "  ladder_84e74ddc\n": "ladder_84e74ddc",
}
REFUSED = [
    "",
    "hello",
    "Room 82264b9f",
    "82264B9F",
    "82264b9",
    "https://example.test/join_room?room=fastest_35749d0a",                   # another site
    f"https://{HOST}.example.test/join_room?room=fastest_35749d0a",
    f"https://{HOST}@example.test/join_room?room=fastest_35749d0a",           # this site only as a user name
    f"https://user@{HOST}/join_room?room=fastest_35749d0a",
    f"https://{HOST}:8443/join_room?room=fastest_35749d0a",                   # another port
    f"https://{HOST}/admin_controls?room=fastest_35749d0a",                   # this site, not the join page
    f"https://{HOST}/join/fastest_35749d0a/claim",
    f"https://{HOST}/join_room",
    f"https://{HOST}/join_room?room=<script>alert(1)</script>",
    f"https://{HOST}/join_room?room=../admin",
    f"https://{HOST}/join/%2e%2e%2fadmin",
    f"javascript:alert(1)//{HOST}/join_room?room=82264b9f",
    f"ftp://{HOST}/join_room?room=82264b9f",
    f"//{HOST}/join_room?room=82264b9f",
    "WIFI:S:cafe;T:WPA;P:secret;;",
    f"https://{HOST}/join_room?room=" + "a" * 400,
]


@needs_node
def test_only_this_sites_join_address_or_a_bare_room_id_is_accepted():
    texts = list(ACCEPTED) + REFUSED
    script = ("const s = require(process.argv[1]); const t = JSON.parse(process.argv[3]);"
              "console.log(JSON.stringify(t.map(x => s.roomFromScan(x, process.argv[2]))));")
    got = dict(zip(texts, node(script, SCAN_JS, HOST, json.dumps(texts))))
    for text, room in ACCEPTED.items():
        assert got[text] == room, text
    for text in REFUSED:
        assert got[text] == "", text


@needs_node
def test_the_hosts_own_qr_code_is_read_by_the_self_hosted_reader():
    """contents/qr.py draws it, jsQR reads it, roomFromScan accepts it."""
    address = f"https://{HOST}/join_room?room=photowall_4cdea46a"
    grid = ["".join("1" if cell else "0" for cell in row) for row in qr.encode(address)]
    script = """
      const jsQR = require(process.argv[1]), scan = require(process.argv[2]);
      const grid = JSON.parse(process.argv[4]), cell = 6, quiet = 4;
      const size = (grid.length + 2 * quiet) * cell, data = new Uint8ClampedArray(size * size * 4).fill(255);
      grid.forEach((row, y) => [...row].forEach((bit, x) => {
        if (bit !== '1') return;
        for (let dy = 0; dy < cell; dy++) for (let dx = 0; dx < cell; dx++) {
          const i = (((y + quiet) * cell + dy) * size + (x + quiet) * cell + dx) * 4;
          data[i] = data[i + 1] = data[i + 2] = 0;
        }
      }));
      const found = jsQR(data, size, size, { inversionAttempts: 'dontInvert' });
      const text = found ? found.data : '';
      console.log(JSON.stringify({ text, room: scan.roomFromScan(text, process.argv[3]) }));
    """
    assert node(script, JSQR_JS, SCAN_JS, HOST, json.dumps(grid)) == {"text": address, "room": "photowall_4cdea46a"}
