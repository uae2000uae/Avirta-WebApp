"""
Photo Card Store for Avirta

A photo card is one photo with the questions asked about it: a main question,
an optional bonus question and an optional text hint. Cards are kept apart
from the question bank (contents/questions) because they only make sense with
their photo, so the other games never pick them up.

Storage (all under contents/photo_cards):
    cards/<category_id>.json           a list of cards, one file per category
    images/<card_id>_<hash>.<ext>      the photo of each card (named by the card's "photo.file")
    state.json                         {"last_id": N}: the highest card number ever given out

Adding content is just adding cards: drop a photo in images/ and a card in a
category file (or use the AI photo generator, which does both). Categories
are derived from the cards (PRJ-003): a category exists while it has a card.

A card:
    {
      "id": "P0000001",                 # P + 7 digits, never reused
      "category_id": "landmarks",
      "points": 200,                    # 100..500, also the difficulty (PRJ-002)
      "subject": "Eiffel Tower",        # what the photo shows (never sent to players)
      "type": "multiple_choice",        # multiple_choice | true_false | text
      "question": "...", "options": [...], "correct_answer": "...",
      "acceptable_answers": [...], "explanation": "...",
      "hint": "...",                    # optional text clue
      "bonus": {"type", "question", "options", "correct_answer", "explanation", "points"},
      "photo": {"file", "width", "height", "focus": [x, y],   # focus 0..1: where a zoomed view looks
                "author", "license", "license_url", "source_url",
                "edited": "emblem removed",        # only when the photo was changed: what was done
                "parts": [{"label": "A", "author", "license", "license_url", "source_url"}]},
                                                   # only for a picture made of several photos: each one's credit
      "source": {"title", "url"},       # the encyclopedia article the questions come from
      "language": "english", "active": true, "created_at": "..."
      "ar": {"question", "options", "correct_answer", "acceptable_answers", "explanation", "hint",
             "bonus": {"question", "options", "correct_answer", "acceptable_answers", "explanation"}}
    }

Languages: the texts at the top level are in the card's ``language``; a block
named after the other language ("ar" or "en") holds the same questions
translated. Type, points and the order of the options are shared, so the
correct option sits at the same place in both. A game is played in one
language (chosen when the room is created) and uses only cards that have it.

Category settings are in ``categories.json``, edited on the Photo Cards page:
    {category_id: {"en": "...", "ar": "...",      # the name in both languages
                   "ai_prompt": "...",            # extra guidance for the AI generator
                   "tags": ["places", ...],       # topic tags (defined in contents/category_tags.json);
                                                  # never English/Arabic: every card is in both
                   "zoom_out": true,              # the Zoom Out help is offered
                   "hint": true,                  # the Hint help is offered
                   "start": "in"}}                # with Zoom Out off: "in" zoomed in, "out" the whole photo
A category missing there is named from its id and keeps both helps
(``category_settings`` fills the defaults).

The store offers the same reading methods as the question uploader
(``questions``, ``load_questions``, ``get_questions_by_category``), so the
central board creator (PRJ-012) builds photo boards with no special code.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import threading
from datetime import datetime
from typing import Any, Dict, List, Optional

from questionmanagement.category_tags import language_tag_ids

ROOT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'contents', 'photo_cards')
ID_PATTERN = re.compile(r'^P\d{7}$')
IMAGE_TYPES = {'.jpg': 'image/jpeg', '.jpeg': 'image/jpeg', '.png': 'image/png', '.webp': 'image/webp'}
QUESTION_TYPES = ('multiple_choice', 'true_false', 'text')
POINT_VALUES = (100, 200, 300, 400, 500)


def category_id_of(name: str) -> str:
    """A file-safe category id from a display name: 'World Landmarks' -> 'world_landmarks'."""
    cleaned = re.sub(r'[\\/:*?"<>|\s]+', '_', str(name or '').strip().lower())
    return cleaned.strip('_.') or 'photos'


LANGUAGES = ('en', 'ar')
TEXT_FIELDS = ('question', 'options', 'correct_answer', 'acceptable_answers', 'explanation')


def display_name(category_id: str) -> str:
    return str(category_id or '').replace('_', ' ').title()


def language_code(value: Any) -> str:
    """'ar' for Arabic ('arabic', 'ar', ...), otherwise 'en'."""
    return 'ar' if str(value or '').strip().lower().startswith('ar') else 'en'


def card_texts(card: Dict[str, Any], lang: str) -> Optional[Dict[str, Any]]:
    """The card's main question, hint and bonus in one language, or None if the card lacks it.

    Returns {"question", "options", "correct_answer", "acceptable_answers",
    "explanation", "hint", "bonus"} where "bonus" is the bonus question in that
    language (with its type and points) or None.
    """
    lang = language_code(lang)
    if language_code(card.get('language')) == lang:
        texts = {key: card.get(key) for key in TEXT_FIELDS}
        texts['hint'] = card.get('hint') or ''
        texts['bonus'] = card.get('bonus') or None
        return texts
    block = card.get(lang)
    if not isinstance(block, dict) or not str(block.get('question') or '').strip():
        return None
    texts = {key: block.get(key) for key in TEXT_FIELDS}
    texts['hint'] = block.get('hint') or ''
    bonus = card.get('bonus') or None
    if bonus:
        translated = block.get('bonus') if isinstance(block.get('bonus'), dict) else None
        bonus = dict(bonus, **{key: translated.get(key) for key in TEXT_FIELDS}) if translated else None
    texts['bonus'] = bonus
    return texts


def has_language(card: Dict[str, Any], lang: str) -> bool:
    return card_texts(card, lang) is not None


def _same_answer(original: Dict[str, Any], translated: Dict[str, Any]) -> bool:
    """True when a translated question has the same right answer as the original:
    the same True/False, or the right option at the same place."""
    if original['type'] == 'true_false':
        return translated['correct_answer'] == original['correct_answer']
    if original['type'] == 'multiple_choice':
        return (translated['options'].index(translated['correct_answer'])
                == original['options'].index(original['correct_answer']))
    return True


def clean_translation(block: Any, card: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """A translation block that matches its (clean) card, or None.

    It must have the card's question type, the same right answer (see
    ``_same_answer``), and a bonus question exactly when the card has one.
    """
    if not isinstance(block, dict):
        return None
    main = clean_question(dict(block, type=card.get('type')))
    if not main or not _same_answer(card, main):
        return None
    out = {key: main[key] for key in TEXT_FIELDS}
    out['hint'] = str(block.get('hint') or '').strip()
    if card.get('bonus'):
        bonus = clean_question(dict(block.get('bonus') or {}, type=card['bonus'].get('type')))
        if not bonus or not _same_answer(card['bonus'], bonus):
            return None
        out['bonus'] = {key: bonus[key] for key in TEXT_FIELDS}
    return out


def clean_question(data: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """A well-formed question (main or bonus) from loose data, or None if it cannot be used."""
    if not isinstance(data, dict):
        return None
    qtype = data.get('type')
    question = str(data.get('question') or '').strip()
    answer = str(data.get('correct_answer') or '').strip()
    if qtype not in QUESTION_TYPES or not question or not answer:
        return None
    options = [str(o).strip() for o in (data.get('options') or []) if str(o).strip()]
    if qtype == 'multiple_choice':
        if len(options) != 4 or len(set(options)) != 4 or answer not in options:
            return None
    elif qtype == 'true_false':
        if answer not in ('True', 'False'):
            return None
        options = []
    else:
        options = []
    return {
        'type': qtype, 'question': question, 'options': options, 'correct_answer': answer,
        'acceptable_answers': [str(a).strip() for a in (data.get('acceptable_answers') or []) if str(a).strip()],
        'explanation': str(data.get('explanation') or '').strip(),
    }


MAX_PHOTO_SIDE = 1024


def prepare_photo(image: bytes) -> Optional[Dict[str, Any]]:
    """An uploaded photo made ready to store: at most MAX_PHOTO_SIDE px on the long
    side, saved as JPEG (PRJ-019 rule 12). Returns {"image", "extension", "width",
    "height"}, or None when the bytes are not a picture."""
    try:
        import io
        from PIL import Image, ImageOps
        with Image.open(io.BytesIO(image)) as picture:
            picture = ImageOps.exif_transpose(picture)
            picture.thumbnail((MAX_PHOTO_SIDE, MAX_PHOTO_SIDE))
            if picture.mode not in ('RGB', 'L'):
                background = Image.new('RGB', picture.size, (255, 255, 255))
                rgba = picture.convert('RGBA')
                background.paste(rgba, mask=rgba.split()[-1])
                picture = background
            out = io.BytesIO()
            picture.convert('RGB').save(out, 'JPEG', quality=82, optimize=True)
            return {'image': out.getvalue(), 'extension': '.jpg', 'width': picture.width, 'height': picture.height}
    except Exception:
        return None


def clean_focus(value: Any) -> List[float]:
    """A zoom focus point [x, y], each 0..1 (default the centre)."""
    try:
        x, y = (min(1.0, max(0.0, float(v))) for v in list(value)[:2])
        return [round(x, 3), round(y, 3)]
    except (TypeError, ValueError):
        return [0.5, 0.5]


NAME_KEYS = ('en', 'ar')
START_VIEWS = ('in', 'out')
MAX_AI_PROMPT = 4000   # long enough for a full category brief (scope, rules, question style)


def starts_zoomed_out(settings: Dict[str, Any]) -> bool:
    """True when a category shows the whole photo from the start (Zoom Out off, "Zoomed out by
    default"): its cards' zoom point is then never used."""
    return not settings.get('zoom_out', True) and settings.get('start') == 'out'


def topic_tags(tags: Any) -> List[str]:
    """A photo category's tags without the English/Arabic ones (every card is in both languages)."""
    tags = [t for t in (tags or []) if isinstance(t, str) and t]
    languages = language_tag_ids() if tags else set()
    return [t for t in tags if t not in languages]


def clean_category_settings(data: Any) -> Dict[str, Any]:
    """A category's settings with every field present (missing ones take today's defaults:
    both helps on, starting zoomed in)."""
    data = data if isinstance(data, dict) else {}
    start = str(data.get('start') or 'in')
    return {
        'en': str(data.get('en') or '').strip(),
        'ar': str(data.get('ar') or '').strip(),
        'ai_prompt': str(data.get('ai_prompt') or '').strip()[:MAX_AI_PROMPT],
        'tags': topic_tags(data.get('tags')),
        'zoom_out': data.get('zoom_out', True) is not False,
        'hint': data.get('hint', True) is not False,
        'start': start if start in START_VIEWS else 'in',
    }


def clean_points(value: Any, default: int = 300) -> int:
    try:
        points = int(value)
    except (TypeError, ValueError):
        return default
    return points if points in POINT_VALUES else default


class PhotoCardStore:
    """Reads and writes photo cards. Safe to share between requests."""

    def __init__(self, root: Optional[str] = None):
        self.root = root or ROOT
        self.cards_dir = os.path.join(self.root, 'cards')
        self.images_dir = os.path.join(self.root, 'images')
        self.questions: Dict[str, Dict[str, Any]] = {}   # card id -> card (name shared with the uploader)
        self._lock = threading.RLock()
        self.load_questions()

    # -- reading -------------------------------------------------------------
    def load_questions(self) -> int:
        """(Re)load every card from disk and add the plays recorded in the usage ledgers."""
        cards: Dict[str, Dict[str, Any]] = {}
        if os.path.isdir(self.cards_dir):
            for name in sorted(os.listdir(self.cards_dir)):
                if not name.endswith('.json'):
                    continue
                try:
                    with open(os.path.join(self.cards_dir, name), encoding='utf-8') as fh:
                        items = json.load(fh)
                except Exception:
                    continue
                for card in items if isinstance(items, list) else []:
                    if isinstance(card, dict) and ID_PATTERN.match(str(card.get('id', ''))):
                        card['category_id'] = name[:-5]
                        cards[card['id']] = card
        with self._lock:
            self.questions = cards
        return len(cards)

    def remove_duplicate_questions(self) -> int:
        return 0   # ids are unique by construction; kept for the uploader's interface

    def get_card(self, card_id: str) -> Optional[Dict[str, Any]]:
        return self.questions.get(card_id)

    def get_question(self, card_id: str) -> Optional[Dict[str, Any]]:
        return self.get_card(card_id)

    def get_questions_by_category(self, category_id: str) -> List[Dict[str, Any]]:
        """Playable cards of a category: active and with their photo on disk."""
        return [c for c in self.questions.values()
                if c.get('category_id') == category_id and c.get('active', True) and self.image_path(c['id'])]

    def categories(self) -> Dict[str, Dict[str, Any]]:
        """{category_id: {"name", "count"}} for categories that have playable cards."""
        found: Dict[str, Dict[str, Any]] = {}
        for card in self.questions.values():
            if not card.get('active', True) or not self.image_path(card['id']):
                continue
            entry = found.setdefault(card['category_id'], {'name': self.category_name(card['category_id']), 'count': 0})
            entry['count'] += 1
        return dict(sorted(found.items(), key=lambda item: item[1]['name']))

    def _category_file(self) -> Dict[str, Any]:
        """The whole categories.json ({category_id: settings}), {} when missing or broken."""
        try:
            with open(os.path.join(self.root, 'categories.json'), encoding='utf-8') as fh:
                data = json.load(fh)
        except Exception:
            return {}
        return data if isinstance(data, dict) else {}

    def category_name(self, category_id: str, lang: str = 'en') -> str:
        """A category's name in a language (categories.json), else one made from its id."""
        names = self._category_file().get(category_id)
        names = names if isinstance(names, dict) else {}
        return str(names.get(language_code(lang)) or names.get('en') or display_name(category_id))

    def category_settings(self, category_id: str) -> Dict[str, Any]:
        """A category's settings (see the module notes), defaults filled in."""
        settings = clean_category_settings(self._category_file().get(category_id))
        settings['en'] = settings['en'] or display_name(category_id)
        return settings

    def all_category_settings(self) -> Dict[str, Dict[str, Any]]:
        """{category_id: settings} for every category that has a card or an entry in categories.json."""
        ids = set(self._category_file()) | {c.get('category_id') for c in self.questions.values()}
        return {cid: self.category_settings(cid) for cid in sorted(i for i in ids if i)}

    def save_category_settings(self, category_id: str, changes: Dict[str, Any]) -> Optional[str]:
        """Change a category's name, AI prompt, tags and help tools. Returns None when saved,
        else the reason it was refused. Only the keys given change."""
        if not category_id:
            return 'Category not found.'
        with self._lock:
            data = self._category_file()
            settings = clean_category_settings(dict(self.category_settings(category_id), **(changes or {})))
            if not settings['en']:
                return 'Enter the English name.'
            for other_id, other in data.items():
                if other_id != category_id and isinstance(other, dict) and \
                        str(other.get('en') or '').strip().casefold() == settings['en'].casefold():
                    return f'Another category is already called "{settings["en"]}".'
            data[category_id] = settings
            os.makedirs(self.root, exist_ok=True)
            tmp = os.path.join(self.root, 'categories.json.tmp')
            with open(tmp, 'w', encoding='utf-8') as fh:
                json.dump(dict(sorted(data.items())), fh, ensure_ascii=False, indent=1)
                fh.write('\n')
            os.replace(tmp, os.path.join(self.root, 'categories.json'))
            return None

    def name_new_category(self, category_id: str, en: str, ar: str = '') -> bool:
        """Keep the names typed for a new category (its first cards were just saved), so
        "Movies & TV" is not shown as "Movies & Tv". A category that already has settings
        is left alone. True when the names were written."""
        if not category_id or category_id in self._category_file():
            return False
        return self.save_category_settings(category_id, {'en': str(en or '').strip(), 'ar': str(ar or '').strip()}) is None

    def category_tag_map(self) -> Dict[str, List[str]]:
        """{category_id: [topic tag ids]} of the photo categories (the create form's tag filter)."""
        tags = {cid: topic_tags(entry.get('tags')) for cid, entry in self._category_file().items()
                if isinstance(entry, dict)}
        return {cid: ids for cid, ids in tags.items() if ids}

    def category_id_for(self, name: str) -> str:
        """The id of the category a typed name means: an existing category whose id or
        name (English or Arabic) matches, else a new id made from the name.
        "Movies & TV" -> "movies_and_tv" (its name in categories.json), not "movies_&_tv"."""
        wanted = str(name or '').strip().casefold()
        names = self._category_file()
        known = set(names) | {c.get('category_id') for c in self.questions.values()}
        for category_id in sorted(k for k in known if k):
            entry = names.get(category_id) if isinstance(names.get(category_id), dict) else {}
            labels = {category_id, display_name(category_id)} | {entry.get(k) or '' for k in NAME_KEYS}
            if wanted in {str(label).strip().casefold() for label in labels if label}:
                return category_id
        return category_id_of(name)

    def image_path(self, card_id: str) -> Optional[str]:
        """Absolute path of a card's photo, or None when the card or the file is missing."""
        card = self.questions.get(card_id)
        name = os.path.basename(str(((card or {}).get('photo') or {}).get('file') or ''))
        if not name or os.path.splitext(name)[1].lower() not in IMAGE_TYPES:
            return None
        path = os.path.join(self.images_dir, name)
        return path if os.path.isfile(path) else None

    # -- writing -------------------------------------------------------------
    def _last_id(self) -> int:
        try:
            with open(os.path.join(self.root, 'state.json'), encoding='utf-8') as fh:
                return int(json.load(fh).get('last_id', 0))
        except Exception:
            return 0

    def next_id(self) -> str:
        """The next card id. An id is never given out twice, even after its card is deleted,
        so play counts recorded for an old card can never land on a new one."""
        highest = max((int(card_id[1:]) for card_id in self.questions), default=0)
        return f'P{max(highest, self._last_id()) + 1:07d}'

    def add_card(self, category_id: str, card: Dict[str, Any], image: bytes, extension: str) -> Optional[str]:
        """Save one new card with its photo. Returns the new id, or None if the card is not valid."""
        extension = extension.lower() if extension.startswith('.') else f'.{extension.lower()}'
        main = clean_question(card)
        if not main or extension not in IMAGE_TYPES or not image:
            return None
        category_id = self.category_id_for(category_id)
        with self._lock:
            card_id = self.next_id()
            photo = dict(card.get('photo') or {})
            # The content hash keeps two servers that made the same id from overwriting each other's photo.
            photo['file'] = f'{card_id}_{hashlib.sha1(image).hexdigest()[:8]}{extension}'
            bonus = clean_question(card.get('bonus') or {})
            if bonus:
                bonus['points'] = clean_points((card.get('bonus') or {}).get('points'), 100)
            record = {
                'id': card_id, 'points': clean_points(card.get('points')),
                'subject': str(card.get('subject') or '').strip(),
                **main,
                'hint': str(card.get('hint') or '').strip(),
                'bonus': bonus, 'photo': photo,
                'source': card.get('source') or {},
                'language': str(card.get('language') or 'english'),
                'active': True,
                'created_at': datetime.now().isoformat(timespec='seconds'),
            }
            # The same questions in the other language, when given and consistent.
            other = 'en' if language_code(record['language']) == 'ar' else 'ar'
            translation = clean_translation(card.get(other), record)
            if translation:
                record[other] = translation
            os.makedirs(self.images_dir, exist_ok=True)
            with open(os.path.join(self.images_dir, photo['file']), 'wb') as fh:
                fh.write(image)
            with open(os.path.join(self.root, 'state.json'), 'w', encoding='utf-8') as fh:
                json.dump({'last_id': int(card_id[1:])}, fh)
            self._write_category(category_id, extra=record)
            record['category_id'] = category_id
            self.questions[card_id] = record
            return card_id

    def set_translation(self, card_id: str, lang: str, block: Dict[str, Any]) -> bool:
        """Give an existing card its questions in the other language. False if it does not match the card."""
        lang = language_code(lang)
        with self._lock:
            card = self.questions.get(card_id)
            if not card or language_code(card.get('language')) == lang:
                return False
            translation = clean_translation(block, card)
            if not translation:
                return False
            card[lang] = translation
            self._write_category(card['category_id'])
            return True

    def update_card(self, card_id: str, changes: Dict[str, Any], image: Optional[bytes] = None) -> Optional[str]:
        """Edit a saved card. Returns None when saved, else the reason it was refused.

        ``changes`` holds the card's editable fields as the edit page sends them:
        "category", "subject", "points", "active", the main question ("type",
        "question", "options", "correct_answer", "acceptable_answers",
        "explanation"), "hint", "bonus" (a question dict, or None for no bonus),
        the translation block named after the other language ("ar"/"en", or None
        to remove it), and "photo" ({"focus", "author", "license", "license_url",
        "source_url"}). ``image``: a new photo (any picture; it is resized).
        """
        with self._lock:
            card = self.questions.get(card_id)
            if not card:
                return 'Card not found.'
            main = clean_question(dict(changes, type=changes.get('type') or card.get('type')))
            if not main:
                return 'The main question is incomplete (multiple choice needs 4 different options including the answer).'
            bonus = None
            if changes.get('bonus'):
                bonus = clean_question(changes['bonus'])
                if not bonus:
                    return 'The bonus question is incomplete.'
                bonus['points'] = clean_points((card.get('bonus') or {}).get('points'), 100)
            record = {k: v for k, v in card.items() if k not in ('ar', 'en')}     # same field order as before
            record.update(main,hint=str(changes.get('hint') or '').strip(), bonus=bonus,
                          subject=str(changes.get('subject') or card.get('subject') or '').strip(),
                          points=clean_points(changes.get('points'), card.get('points') or 300),
                          active=bool(changes.get('active', card.get('active', True))))
            other = 'en' if language_code(record.get('language')) == 'ar' else 'ar'
            if changes.get(other):
                translation = clean_translation(changes[other], record)
                if not translation:
                    return ('The Arabic does not match the English: fill every field, keep the right option at '
                            'the same place and the same True/False answers.')
                record[other] = translation
            photo = dict(card.get('photo') or {})
            given = changes.get('photo') or {}
            for key in ('author', 'license', 'license_url', 'source_url'):
                if key in given:
                    photo[key] = str(given.get(key) or '').strip()
            if 'focus' in given:
                photo['focus'] = clean_focus(given.get('focus'))
            old_path = self.image_path(card_id)
            if image is not None:
                prepared = prepare_photo(image)
                if not prepared:
                    return 'The new photo could not be read. Upload a JPEG, PNG or WebP picture.'
                for key in ('edited', 'parts'):     # they described the old picture
                    photo.pop(key, None)
                photo.update(file=f"{card_id}_{hashlib.sha1(prepared['image']).hexdigest()[:8]}.jpg",
                             width=prepared['width'], height=prepared['height'])
                os.makedirs(self.images_dir, exist_ok=True)
                with open(os.path.join(self.images_dir, photo['file']), 'wb') as fh:
                    fh.write(prepared['image'])
            record['photo'] = photo
            record['updated_at'] = datetime.now().isoformat(timespec='seconds')
            old_category = card['category_id']
            new_category = self.category_id_for(changes['category']) if changes.get('category') else old_category
            record['category_id'] = new_category
            self.questions[card_id] = record
            self._write_category(new_category)
            if new_category != old_category:
                self._write_category(old_category)
            if image is not None and old_path and os.path.basename(old_path) != photo['file']:
                try:
                    os.remove(old_path)
                except OSError:
                    pass
            return None

    def delete_card(self, card_id: str) -> bool:
        with self._lock:
            card = self.questions.get(card_id)
            if not card:
                return False
            path = self.image_path(card_id)
            del self.questions[card_id]
            self._write_category(card['category_id'])
            if path:
                try:
                    os.remove(path)
                except OSError:
                    pass
            return True

    def _write_category(self, category_id: str, extra: Optional[Dict[str, Any]] = None) -> None:
        """Rewrite one category file from memory (plus ``extra``). Play counts are
        kept per account (contents/accounts), never in the card files."""
        cards = [c for c in self.questions.values() if c.get('category_id') == category_id]
        if extra:
            cards.append(extra)
        # A count from before accounts stays until it has been moved (migration.py).
        from contents.accounts.migration import counts_moved
        drop = ('category_id', 'use_count') if counts_moved() else ('category_id',)
        rows = []
        for card in sorted(cards, key=lambda c: c['id']):
            row = {k: v for k, v in card.items() if k not in drop}
            rows.append(row)
        os.makedirs(self.cards_dir, exist_ok=True)
        path = os.path.join(self.cards_dir, f'{category_id}.json')
        if not rows:
            if os.path.exists(path):
                os.remove(path)
            return
        with open(path, 'w', encoding='utf-8') as fh:
            json.dump(rows, fh, ensure_ascii=False, indent=1)


def record_use(card_id: str, account_id: Optional[str] = None) -> None:
    """Count one play of a card for the account that hosts the game (never raises)."""
    try:
        from contents.accounts import usage
        usage.record_use(account_id, card_id)
    except Exception:
        pass


_store: Optional[PhotoCardStore] = None


def get_store() -> PhotoCardStore:
    """The shared store for the app."""
    global _store
    if _store is None:
        _store = PhotoCardStore()
    return _store
