"""
Photo sources for photo cards: free encyclopedias and free photo libraries.

A *source* turns subject names into candidates: the encyclopedia article text
the questions are written from, plus one freely licensed photo of the subject
with its author and licence. Today there is one source, Wikipedia (Arabic or
English) with photos from Wikimedia Commons; another encyclopedia or photo
library is added by writing one more function with the same return shape and
listing it in ``SOURCES``.

A candidate:
    {"subject", "asked", "extract", "article_url",
     "photo": {"download_url", "mime", "width", "height",
               "author", "license", "license_url", "source_url"}}

Everything here is best-effort: a failed request returns fewer (or no)
candidates and never raises. Wikimedia limits how many requests a client may send
a minute (see ``_user_agent``): a "come back later" answer is waited out and
tried again (``_fetch``), so a lookup can take a minute or two. Only licences that allow reuse are accepted
(public domain, CC0, CC BY, CC BY-SA); the author and licence travel with the
card so the game can show the credit.
"""
from __future__ import annotations

import html
import os
import re
import time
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
# The one kind of drawing accepted, and only when the admin asks for flags.
_A_FLAG = re.compile(r'^(civil |state |national )?flag[ _]of[ _]', re.I)


MAX_WAIT = 60          # the longest one "come back later" answer is waited for, in seconds
RETRIES = 2            # how many times a rate-limited request is tried again


def has_contact() -> bool:
    """True when the app names a contact address to the encyclopedia (see ``_user_agent``)."""
    return bool(os.environ.get('PHOTO_SOURCE_USER_AGENT') or os.environ.get('PHOTO_SOURCE_CONTACT', '').strip())


def _user_agent() -> Dict[str, str]:
    """The User-Agent sent to Wikimedia. Its rate limits (new in 2026,
    https://www.mediawiki.org/wiki/Wikimedia_APIs/Rate_limits) allow 200 requests a
    minute to a client whose User-Agent holds a contact (a URL or an email) and only
    10 a minute, counted per IP address, to one that does not. PHOTO_SOURCE_CONTACT
    is that contact; PHOTO_SOURCE_USER_AGENT replaces the whole value."""
    contact = os.environ.get('PHOTO_SOURCE_CONTACT', '').strip() or 'trivia photo cards'
    return {'User-Agent': os.environ.get('PHOTO_SOURCE_USER_AGENT')
            or f'AvirtaTrivia/2.0 ({contact}) python-requests/{requests.__version__}'}


def _fetch(url: str, retries: int = RETRIES, **kwargs) -> Optional[requests.Response]:
    """One GET that respects the rate limit: a 429 or 503 answer is waited out (its
    Retry-After, at least 5 seconds, at most MAX_WAIT) and tried again, ``retries`` times.
    Returns the last response, or None when the request itself failed. Every refusal is
    printed, so the server log shows why a lookup came back empty."""
    host = urlparse(url).hostname
    for attempt in range(retries + 1):
        try:
            resp = requests.get(url, headers=_user_agent(), timeout=TIMEOUT, **kwargs)
        except Exception as exc:
            print(f'[photo_sources] {host}: {type(exc).__name__}', flush=True)
            return None
        if resp.status_code not in (429, 503) or attempt == retries:
            if resp.status_code != 200:
                print(f'[photo_sources] {host} answered HTTP {resp.status_code}', flush=True)
            return resp
        try:
            wait = float(resp.headers.get('Retry-After') or 5)
        except ValueError:
            wait = 5.0
        wait = min(MAX_WAIT, max(5.0, wait)) + 1
        print(f'[photo_sources] {host} answered HTTP {resp.status_code}; waiting {wait:.0f}s', flush=True)
        time.sleep(wait)
    return None


def _get_json(url: str, params: Dict[str, Any], retries: int = RETRIES) -> Dict[str, Any]:
    """One encyclopedia request as JSON; {} when it fails."""
    resp = _fetch(url, retries, params=params)
    if resp is None or resp.status_code != 200:
        return {}
    try:
        return resp.json()
    except ValueError:
        return {}


def reachable() -> bool:
    """True when the encyclopedia answers this server right now (asked, without waiting,
    when a lookup found nothing: was it the subjects, or a refused request?)."""
    data = _get_json('https://en.wikipedia.org/w/api.php', {'action': 'query', 'format': 'json', 'meta': 'siteinfo'},
                     retries=0)
    return bool(data.get('query'))


def _plain(value: Any) -> str:
    """Text of an HTML snippet (Commons stores authors as HTML)."""
    text = re.sub(r'<[^>]+>', ' ', str(value or ''))
    return re.sub(r'\s+', ' ', html.unescape(text)).strip()


def license_is_free(short_name: str) -> bool:
    name = str(short_name or '').strip()
    return bool(name) and bool(_FREE_LICENSE.match(name)) and not _NOT_FREE.search(name)


def looks_like_a_photo(file_name: str, mime: str, width: int, flags: bool = False) -> bool:
    """``flags``: also accept the picture of a flag ("Flag of Japan")."""
    name = str(file_name or '')
    return (mime in MIME_EXTENSIONS and int(width or 0) >= MIN_PHOTO_WIDTH
            and (not _NOT_A_PHOTO.search(name) or (flags and bool(_A_FLAG.match(name)))))


def commons_photos(file_names: List[str], flags: bool = False) -> Dict[str, Dict[str, Any]]:
    """Licence, author and a download address for Wikimedia Commons files: {file name: photo}.
    ``flags``: flags are wanted too; they are SVG drawings, used as the PNG Commons makes of them."""
    photos: Dict[str, Dict[str, Any]] = {}
    names = [n for n in dict.fromkeys(file_names) if n]
    for start in range(0, len(names), 40):
        chunk = names[start:start + 40]
        data = _get_json('https://commons.wikimedia.org/w/api.php', {
            'action': 'query', 'format': 'json', 'formatversion': 2,
            'titles': '|'.join(f'File:{n}' for n in chunk),
            'prop': 'imageinfo', 'iiprop': 'extmetadata|url|size|mime' + ('|thumbmime' if flags else ''), 'iiurlwidth': PHOTO_WIDTH,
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
            mime = info.get('mime')
            if flags and _A_FLAG.match(name):
                mime = info.get('thumbmime') or mime
            if not looks_like_a_photo(name, mime, width, flags):
                continue
            photos[name.replace('_', ' ')] = {
                'download_url': info.get('thumburl') or info.get('url'),
                'mime': mime,
                'width': int(width), 'height': int(info.get('thumbheight') or info.get('height') or 0),
                'author': _plain((meta.get('Artist') or {}).get('value'))[:120] or 'Unknown',
                'license': license_name,
                'license_url': _plain((meta.get('LicenseUrl') or {}).get('value')),
                'source_url': info.get('descriptionurl') or '',
            }
    return photos


def wikipedia_candidates(subjects: List[str], language: str = 'english', flags: bool = False) -> List[Dict[str, Any]]:
    """Article text and a free lead photo (or, with ``flags``, a flag) for each subject that has both.
    A candidate's "asked" is the subject as it was given (its article may have another title)."""
    lang = 'ar' if str(language).lower().startswith('ar') else 'en'
    titles = [s.strip() for s in dict.fromkeys(subjects) if s and s.strip()]
    pages: List[Dict[str, Any]] = []
    asked: Dict[str, str] = {}                       # article title -> the subject as given
    for start in range(0, len(titles), 20):
        chunk = titles[start:start + 20]
        data = _get_json(f'https://{lang}.wikipedia.org/w/api.php', {
            'action': 'query', 'format': 'json', 'formatversion': 2, 'redirects': 1,
            'titles': '|'.join(chunk),
            'prop': 'pageimages|extracts|info', 'piprop': 'name', 'pilicense': 'free',
            'exintro': 1, 'explaintext': 1, 'exlimit': 20, 'inprop': 'url',
        })
        query = data.get('query') or {}
        pages.extend(query.get('pages') or [])
        moved = {step.get('from'): step.get('to') for key in ('normalized', 'redirects')
                 for step in query.get(key) or []}
        for title in chunk:
            final = title
            for _ in range(4):                       # spelling fix, then redirects
                if final not in moved:
                    break
                final = moved[final]
            asked.setdefault(final, title)
    wanted = [p for p in pages if not p.get('missing') and p.get('pageimage') and p.get('extract')]
    photos = commons_photos([p['pageimage'] for p in wanted], flags)
    candidates = []
    for page in wanted:
        photo = photos.get(page['pageimage'].replace('_', ' '))
        if not photo:
            continue
        candidates.append({
            'subject': page.get('title', ''),
            'asked': asked.get(page.get('title', ''), page.get('title', '')),
            'extract': page['extract'][:1800],
            'article_url': page.get('fullurl', ''),
            'photo': photo,
        })
    return candidates


_ARABIC = re.compile(r'[\u0600-\u06FF]')


def suggest_titles(names: List[str]) -> Dict[str, str]:
    """English article titles for subjects typed loosely: {name as typed: article title}.

    A name that is not an exact article title ("eiffel tower paris", a misspelling, or
    a name written in Arabic) is searched for and the best match is taken; a name
    with no match is left out. Arabic names go through the Arabic encyclopedia's
    link to the English article.
    """
    found: Dict[str, str] = {}
    for name in dict.fromkeys(n.strip() for n in names if n and n.strip()):
        if _ARABIC.search(name):
            data = _get_json('https://ar.wikipedia.org/w/api.php', {
                'action': 'query', 'format': 'json', 'formatversion': 2, 'generator': 'search',
                'gsrsearch': name, 'gsrlimit': 1, 'gsrnamespace': 0, 'prop': 'langlinks', 'lllang': 'en'})
            links = [link.get('title') for page in (data.get('query') or {}).get('pages') or []
                     for link in page.get('langlinks') or []]
        else:
            data = _get_json('https://en.wikipedia.org/w/api.php', {
                'action': 'query', 'format': 'json', 'formatversion': 2, 'list': 'search',
                'srsearch': name, 'srlimit': 1, 'srnamespace': 0})
            links = [hit.get('title') for hit in (data.get('query') or {}).get('search') or []]
        if links and links[0]:
            found[name] = links[0]
    return found


# Sources in the order they are tried. Each: (subjects, language, flags) -> candidates.
SOURCES: Dict[str, Callable[[List[str], str, bool], List[Dict[str, Any]]]] = {
    'wikipedia': wikipedia_candidates,
}


def find_candidates(subjects: List[str], language: str = 'english', flags: bool = False) -> List[Dict[str, Any]]:
    """Candidates for the subjects from every source; the first source to cover a subject wins.
    ``flags``: pictures of flags count as photos (the admin asked for them)."""
    found: Dict[str, Dict[str, Any]] = {}
    for source in SOURCES.values():
        for candidate in source(subjects, language, flags):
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
        resp = _fetch(url, stream=True)
        if resp is None or resp.status_code != 200:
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
