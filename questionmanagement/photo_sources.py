"""
Photo sources for photo cards: free encyclopedias and free photo libraries.

A *source* turns subject names into candidates: the encyclopedia article text
the questions are written from, plus one freely licensed photo of the subject
with its author and licence. Today there is one source, Wikipedia (Arabic or
English) with photos from Wikimedia Commons; another encyclopedia or photo
library is added by writing one more function with the same return shape and
listing it in ``SOURCES``.

A candidate:
    {"subject", "extract", "article_url",
     "photo": {"download_url", "mime", "width", "height",
               "author", "license", "license_url", "source_url"}}

Everything here is best-effort: a failed request returns fewer (or no)
candidates and never raises. Only licences that allow reuse are accepted
(public domain, CC0, CC BY, CC BY-SA); the author and licence travel with the
card so the game can show the credit.
"""
from __future__ import annotations

import html
import os
import re
from typing import Any, Callable, Dict, List, Optional, Tuple
from urllib.parse import urlparse

import requests

TIMEOUT = 20
PHOTO_WIDTH = 960                       # a standard Wikimedia thumbnail width
MAX_PHOTO_BYTES = 4 * 1024 * 1024
MIN_PHOTO_WIDTH = 480
DOWNLOAD_HOSTS = {'upload.wikimedia.org', 'thumb.wikimedia.org'}
MIME_EXTENSIONS = {'image/jpeg': '.jpg', 'image/png': '.png', 'image/webp': '.webp'}

# Licences that allow reuse with credit. Non-commercial (NC), no-derivatives (ND)
# and fair-use files are refused.
_FREE_LICENSE = re.compile(r'^(public domain|pd\b|cc0|cc[ -]by(-sa)?([ -]\d|$)|no restrictions)', re.I)
_NOT_FREE = re.compile(r'\b(nc|nd|fair use|non-free)\b', re.I)
# Lead images that are not a photo of the subject.
_NOT_A_PHOTO = re.compile(r'(map|flag|logo|coat[ _]of[ _]arms|locator|icon|diagram|seal|emblem|signature|chart|'
                          r'location|blank|symbol|wordmark|banner)', re.I)


def _user_agent() -> Dict[str, str]:
    return {'User-Agent': os.environ.get('PHOTO_SOURCE_USER_AGENT') or 'AvirtaTrivia/2.0 (trivia photo cards)'}


def _get_json(url: str, params: Dict[str, Any]) -> Dict[str, Any]:
    try:
        resp = requests.get(url, params=params, headers=_user_agent(), timeout=TIMEOUT)
        return resp.json() if resp.status_code == 200 else {}
    except Exception:
        return {}


def _plain(value: Any) -> str:
    """Text of an HTML snippet (Commons stores authors as HTML)."""
    text = re.sub(r'<[^>]+>', ' ', str(value or ''))
    return re.sub(r'\s+', ' ', html.unescape(text)).strip()


def license_is_free(short_name: str) -> bool:
    name = str(short_name or '').strip()
    return bool(name) and bool(_FREE_LICENSE.match(name)) and not _NOT_FREE.search(name)


def looks_like_a_photo(file_name: str, mime: str, width: int) -> bool:
    return (mime in MIME_EXTENSIONS and int(width or 0) >= MIN_PHOTO_WIDTH
            and not _NOT_A_PHOTO.search(str(file_name or '')))


def commons_photos(file_names: List[str]) -> Dict[str, Dict[str, Any]]:
    """Licence, author and a download address for Wikimedia Commons files: {file name: photo}."""
    photos: Dict[str, Dict[str, Any]] = {}
    names = [n for n in dict.fromkeys(file_names) if n]
    for start in range(0, len(names), 40):
        chunk = names[start:start + 40]
        data = _get_json('https://commons.wikimedia.org/w/api.php', {
            'action': 'query', 'format': 'json', 'formatversion': 2,
            'titles': '|'.join(f'File:{n}' for n in chunk),
            'prop': 'imageinfo', 'iiprop': 'extmetadata|url|size|mime', 'iiurlwidth': PHOTO_WIDTH,
        })
        query = data.get('query') or {}
        renamed = {n.get('to'): n.get('from') for n in query.get('normalized') or []}
        for page in query.get('pages') or []:
            info = (page.get('imageinfo') or [{}])[0]
            meta = info.get('extmetadata') or {}
            license_name = _plain((meta.get('LicenseShortName') or {}).get('value'))
            title = page.get('title', '')
            name = (renamed.get(title) or title)[len('File:'):]
            width = info.get('thumbwidth') or info.get('width') or 0
            if not info or not license_is_free(license_name):
                continue
            if not looks_like_a_photo(name, info.get('thumbmime') or info.get('mime'), width):
                continue
            photos[name.replace('_', ' ')] = {
                'download_url': info.get('thumburl') or info.get('url'),
                'mime': info.get('thumbmime') or info.get('mime'),
                'width': int(width), 'height': int(info.get('thumbheight') or info.get('height') or 0),
                'author': _plain((meta.get('Artist') or {}).get('value'))[:120] or 'Unknown',
                'license': license_name,
                'license_url': _plain((meta.get('LicenseUrl') or {}).get('value')),
                'source_url': info.get('descriptionurl') or '',
            }
    return photos


def wikipedia_candidates(subjects: List[str], language: str = 'english') -> List[Dict[str, Any]]:
    """Article text and a free lead photo for each subject that has both."""
    lang = 'ar' if str(language).lower().startswith('ar') else 'en'
    titles = [s.strip() for s in dict.fromkeys(subjects) if s and s.strip()]
    pages: List[Dict[str, Any]] = []
    for start in range(0, len(titles), 20):
        data = _get_json(f'https://{lang}.wikipedia.org/w/api.php', {
            'action': 'query', 'format': 'json', 'formatversion': 2, 'redirects': 1,
            'titles': '|'.join(titles[start:start + 20]),
            'prop': 'pageimages|extracts|info', 'piprop': 'name', 'pilicense': 'free',
            'exintro': 1, 'explaintext': 1, 'exlimit': 20, 'inprop': 'url',
        })
        pages.extend((data.get('query') or {}).get('pages') or [])
    wanted = [p for p in pages if not p.get('missing') and p.get('pageimage') and p.get('extract')]
    photos = commons_photos([p['pageimage'] for p in wanted])
    candidates = []
    for page in wanted:
        photo = photos.get(page['pageimage'].replace('_', ' '))
        if not photo:
            continue
        candidates.append({
            'subject': page.get('title', ''),
            'extract': page['extract'][:1800],
            'article_url': page.get('fullurl', ''),
            'photo': photo,
        })
    return candidates


# Sources in the order they are tried. Each: (subjects, language) -> candidates.
SOURCES: Dict[str, Callable[[List[str], str], List[Dict[str, Any]]]] = {
    'wikipedia': wikipedia_candidates,
}


def find_candidates(subjects: List[str], language: str = 'english') -> List[Dict[str, Any]]:
    """Candidates for the subjects from every source; the first source to cover a subject wins."""
    found: Dict[str, Dict[str, Any]] = {}
    for source in SOURCES.values():
        for candidate in source(subjects, language):
            found.setdefault(candidate['subject'].lower(), candidate)
    return list(found.values())


def download_photo(photo: Dict[str, Any]) -> Optional[Tuple[bytes, str]]:
    """(bytes, file extension) of a candidate's photo, or None if it cannot be fetched safely.

    Only https addresses on the known photo hosts are fetched, only real image
    types are kept, and oversized files are refused.
    """
    url = str((photo or {}).get('download_url') or '')
    parsed = urlparse(url)
    if parsed.scheme != 'https' or parsed.hostname not in DOWNLOAD_HOSTS:
        return None
    try:
        resp = requests.get(url, headers=_user_agent(), timeout=TIMEOUT, stream=True)
        if resp.status_code != 200:
            return None
        extension = MIME_EXTENSIONS.get((resp.headers.get('Content-Type') or '').split(';')[0].strip().lower())
        if not extension:
            return None
        data = b''
        for chunk in resp.iter_content(64 * 1024):
            data += chunk
            if len(data) > MAX_PHOTO_BYTES:
                return None
        return (data, extension) if data else None
    except Exception:
        return None
