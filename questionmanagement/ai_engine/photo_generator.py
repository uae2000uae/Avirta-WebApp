"""AI photo-card generator: subjects -> free photo + article -> questions -> checked cards.

The built-in AI reads text only, so it never looks at a photo. Instead:

  1. subjects   the admin lists them, or the AI proposes well-known ones for the category;
  2. sources    each subject is looked up in the encyclopedia (photo_sources): article
                text plus one freely licensed photo with its author and licence;
  3. write      the AI writes, from the article text only, a main question to ask while
                the photo is on screen, a bonus question and a short hint;
  4. check      an independent blind solver answers every question knowing only what the
                photo shows; a card whose key it does not confirm is dropped (a bonus
                question it does not confirm is removed and the card kept);
  5. photos     the photos of the surviving cards are downloaded.

The result waits in the job for the admin to review next to each photo (a lead
photo is sometimes a detail or an odd view) and is only saved on request.
"""
from __future__ import annotations

from typing import Any, Dict, List

from questionmanagement import photo_sources
from questionmanagement.ai_engine import prompts, service, verify
from questionmanagement.ai_engine.client import AIError, LLMClient
from questionmanagement.photo_cards import clean_points, clean_question

MAX_CARDS = 20
WRITE_CHUNK = 6

SUBJECTS_SYSTEM = ("You are an editor for a family photo-trivia game. You choose subjects that have a clear, "
                   "recognisable photograph and a well-documented encyclopedia article.")

WRITER_SYSTEM = ("You write questions for a photo-trivia game. A photo of the subject is on screen while the "
                 "question is read. You work only from the reference notes you are given and you never guess.")


def subjects_prompt(category: str, count: int, language: str, avoid: List[str]) -> str:
    wiki = "Arabic" if str(language).lower().startswith("ar") else "English"
    return f"""Choose {count} subjects for the photo-trivia category "{category}".

RULES:
- Each subject must be one specific, well-known thing that can be photographed: a place, building, animal,
  plant, object, artwork, vehicle, dish, celestial body and so on. No abstract ideas, events or lists.
- Give each subject as the exact title of its {wiki} Wikipedia article.
- Mix very famous subjects with a few that only enthusiasts recognise.
- Do not choose living people, company logos, flags, maps or film posters.
- Do not repeat these subjects: {prompts._json(avoid[:80])}

Return only JSON: {{"subjects": ["Article title", "..."]}}"""


def writer_prompt(items: List[Dict[str, Any]], category: str, language: str, difficulty: str) -> str:
    spread = {"easy": "mostly 100-200", "hard": "mostly 400-500"}.get(difficulty, "a mix from 100 to 500")
    return f"""Write one photo card for each subject below, for the category "{category}".
The players see a PHOTO OF THE SUBJECT. They do not see its name.

{prompts._lang_rule(language)}

EACH CARD HAS:
- "main": the question asked while the photo is on screen. Use one of two kinds:
    recognition - asks what, who or where is shown ("What is this building called?", "Which animal is this?");
    context     - asks one fact about what is shown, without naming it ("In which country is this temple?").
  Never write the subject's name in a recognition question. Never ask about colours, counts or other details
  that would need you to see the photo.
- "bonus": a second question about a DIFFERENT fact of the same subject. It may name the subject.
  It is asked right after the main answer and its explanation have been shown, so it must not be
  answerable from them: never ask for the subject's name, or for anything the main answer,
  the main explanation or the hint states.
- "hint": one short clue that helps with the main question without containing its answer or the subject's name.
- "points": the difficulty of the main question ({spread}).

{prompts.DIFFICULTY_RUBRIC}

{prompts.TYPE_RULES}
Use "multiple_choice" or "true_false" for "main" and "bonus" ("true_false" only for "bonus").

{prompts.FACT_RULES}
6. Every fact must be stated in the notes of that subject. If the notes are too thin for a good card, or the
   subject is not something a photo can show, leave that subject out.

SUBJECTS (id, name, notes):
{prompts._json(items)}

Return only JSON:
{{"cards": [{{"id": "<subject id>", "points": 300, "hint": "...",
  "main": {{"type": "multiple_choice", "question": "...", "options": ["...", "...", "...", "..."],
            "correct_answer": "...", "explanation": "one sentence"}},
  "bonus": {{"type": "true_false", "question": "...", "options": [], "correct_answer": "True",
             "explanation": "one sentence"}}}}]}}"""


def propose_subjects(client: LLMClient, category: str, count: int, language: str, avoid: List[str]) -> List[str]:
    data, _ = client.complete_json(SUBJECTS_SYSTEM, subjects_prompt(category, count, language, avoid),
                                   list_key="subjects")
    subjects = data.get("subjects") if isinstance(data, dict) else data
    return [str(s).strip() for s in (subjects or []) if isinstance(s, str) and s.strip()]


def write_cards(client: LLMClient, candidates: List[Dict[str, Any]], category: str, language: str,
                difficulty: str) -> List[Dict[str, Any]]:
    """Cards written by the AI for the candidates it found good enough (best-effort per chunk)."""
    cards: List[Dict[str, Any]] = []
    last_error = None
    for start in range(0, len(candidates), WRITE_CHUNK):
        chunk = candidates[start:start + WRITE_CHUNK]
        items = [{"id": str(start + i), "name": c["subject"], "notes": c["extract"]} for i, c in enumerate(chunk)]
        try:
            data, _ = client.complete_json(WRITER_SYSTEM, writer_prompt(items, category, language, difficulty),
                                           list_key="cards")
        except AIError as exc:
            last_error = exc
            continue
        for raw in (data or {}).get("cards", []) if isinstance(data, dict) else []:
            try:
                candidate = candidates[int(raw.get("id"))]
            except (TypeError, ValueError, IndexError, AttributeError):
                continue
            main = clean_question(raw.get("main") or {})
            if not main or main["type"] == "text":
                continue
            card = dict(main, subject=candidate["subject"], points=clean_points(raw.get("points")),
                        hint=str(raw.get("hint") or "").strip(), language=language, candidate=candidate)
            bonus = clean_question(raw.get("bonus") or {})
            if bonus and bonus["question"] != main["question"]:
                card["bonus"] = dict(bonus, points=100)
            if candidate["subject"].lower() in card["hint"].lower():
                card["hint"] = ""
            cards.append(card)
    if candidates and not cards and last_error:
        raise last_error
    return cards


def check_cards(client: LLMClient, cards: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Keep the cards whose answers an independent solver confirms.

    The solver cannot see the photo, so each question is given to it with the
    subject named ("The photo shows X."), which is what a player would know.
    """
    asked: Dict[str, Dict[str, Any]] = {}
    for index, card in enumerate(cards):
        shown = f'The photo shows: {card["subject"]}. '
        asked[f"{index}m"] = dict(card, question=shown + card["question"])
        if card.get("bonus"):
            asked[f"{index}b"] = dict(card["bonus"], question=shown + card["bonus"]["question"])
    solved = verify.blind_solve(client, asked)
    kept = []
    for index, card in enumerate(cards):
        if not verify.agrees(card, solved.get(f"{index}m") or {}):
            continue
        if card.get("bonus") and not verify.agrees(card["bonus"], solved.get(f"{index}b") or {}):
            card = {k: v for k, v in card.items() if k != "bonus"}
        kept.append(card)
    return kept


def generate(job_id: str, client: LLMClient, runtime: Dict[str, Any], request: Dict[str, Any],
             existing_subjects: List[str]) -> None:
    """Run the whole pipeline as a background job; the cards end up in the job as ``cards``.

    ``request``: {"category", "subjects": [...] (optional), "count", "language", "difficulty"}.
    """
    def progress(percent: int, stage: str, **extra):
        service.jobs.update(job_id, percent=percent, stage=stage, **extra)

    category = request["category"]
    language = request.get("language") or "english"
    count = max(1, min(MAX_CARDS, int(request.get("count") or 6)))
    known = {s.lower() for s in existing_subjects}

    subjects = [s for s in request.get("subjects") or [] if s.lower() not in known]
    if not subjects:
        progress(5, "Choosing subjects…")
        # Ask for extra: some subjects have no free photo and some cards fail the check.
        subjects = [s for s in propose_subjects(client, category, count * 2, language, sorted(known))
                    if s.lower() not in known]
    if not subjects:
        raise AIError("No new subjects were found for this category.")

    progress(20, f"Looking up {len(subjects)} subjects and their photos…")
    candidates = photo_sources.find_candidates(subjects, language)
    if not candidates:
        raise AIError("None of the subjects has an encyclopedia article with a freely licensed photo.")

    progress(40, f"Writing questions for {len(candidates)} photos…")
    cards = write_cards(client, candidates, category, language, request.get("difficulty") or "mixed")

    progress(65, f"Checking {len(cards)} cards…")
    cards = check_cards(client, cards)[:count]

    progress(80, f"Downloading {len(cards)} photos…")
    ready = []
    for card in cards:
        candidate = card.pop("candidate")
        fetched = photo_sources.download_photo(candidate["photo"])
        if not fetched:
            continue
        photo = {k: candidate["photo"].get(k, "") for k in
                 ("width", "height", "author", "license", "license_url", "source_url")}
        photo["focus"] = [0.5, 0.5]
        card.update(photo=photo, source={"title": candidate["subject"], "url": candidate["article_url"]},
                    image=fetched[0], extension=fetched[1])
        ready.append(card)

    skipped = len(subjects) - len(ready)
    service.jobs.update(job_id, status="done", percent=100, cards=ready, category=category,
                        stage=f"{len(ready)} photo cards ready to review"
                              + (f" ({skipped} subjects had no usable photo or failed the check)" if skipped else ""))
