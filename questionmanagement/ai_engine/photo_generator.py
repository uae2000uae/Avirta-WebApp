"""AI photo-card generator: subjects -> free photo + article -> questions -> checked cards.

The built-in AI reads text only, so it never looks at a photo. Instead:

  1. subjects   the admin lists them, or the AI proposes well-known ones for the category;
  2. sources    each subject is looked up in the encyclopedia (photo_sources): article
                text plus one freely licensed photo with its author and licence;
  3. write      the AI writes, from the article text only, a main question to ask while
                the photo is on screen, a bonus question and a short hint, in English
                with the same card in Arabic (kept only when the two match);
  4. check      an independent blind solver answers every question knowing only what the
                photo shows; a card whose key it does not confirm is dropped (a bonus
                question it does not confirm is removed and the card kept);
  5. photos     the photos of the surviving cards are downloaded.

The result waits in the job for the admin to review next to each photo (a lead
photo is sometimes a detail or an odd view) and is only saved on request.
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from questionmanagement import photo_sources
from questionmanagement.ai_engine import prompts, service, verify
from questionmanagement.ai_engine.client import AIError, LLMClient
from questionmanagement.photo_cards import (POINT_VALUES, TEXT_FIELDS, clean_points, clean_question,
                                            clean_translation)

MAX_CARDS = 20
WRITE_CHUNK = 6

SUBJECTS_SYSTEM = ("You are an editor for a family photo-trivia game. You choose subjects that have a clear, "
                   "recognisable photograph and a well-documented encyclopedia article.")

WRITER_SYSTEM = ("You write questions for a photo-trivia game. A photo of the subject is on screen while the "
                 "question is read. You work only from the reference notes you are given and you never guess.")


LEVELS = {100: "very easy", 200: "easy", 300: "medium", 400: "hard", 500: "very hard"}


def points_choice(value: Any) -> Optional[int]:
    """The point value the admin chose (100-500), or None for a mix."""
    try:
        points = int(value)
    except (TypeError, ValueError):
        return None
    return points if points in POINT_VALUES else None


def guidance_block(guidance: str) -> str:
    """The category's own AI prompt (set on the Photo Cards page), as a section of a prompt.
    It narrows what to choose and write; the rules around it still apply."""
    guidance = str(guidance or "").strip()
    if not guidance:
        return ""
    return ("\nCATEGORY GUIDANCE from the admin (follow it within the rules below; it never overrides them):\n"
            f"{guidance}\n")


def subjects_prompt(category: str, count: int, avoid: List[str], points: Optional[int] = None,
                    guidance: str = "") -> str:
    level = (f"- Every subject must suit a {points}-point ({LEVELS[points]}) question for an adult audience in the "
             f"Gulf/Arab region." if points else
             "- Mix very famous subjects with a few that only enthusiasts recognise.")
    return f"""Choose {count} subjects for the photo-trivia category "{category}".
{guidance_block(guidance)}
RULES:
- Each subject must be one specific, well-known thing that can be photographed: a place, building, animal,
  plant, object, artwork, vehicle, dish, celestial body and so on. No abstract ideas, events or lists.
- Give each subject as the exact title of its English Wikipedia article.
{level}
- Do not choose living people, company logos, flags, maps or film posters.
- Do not repeat these subjects: {prompts._json(avoid[:80])}

Return only JSON: {{"subjects": ["Article title", "..."]}}"""


def writer_prompt(items: List[Dict[str, Any]], category: str, points: Optional[int] = None,
                  guidance: str = "") -> str:
    spread = (f"every card is {points} ({LEVELS[points]}): write questions of exactly that difficulty"
              if points else "a mix from 100 to 500")
    return f"""Write one photo card for each subject below, for the category "{category}".
The players see a PHOTO OF THE SUBJECT. They do not see its name.
{guidance_block(guidance)}
LANGUAGES: every card is played in English or in Arabic, so write it in BOTH.
- The card itself (hint, main, bonus) is in clear, natural English.
- "ar" holds the same card in clear Modern Standard Arabic with correct grammar and spelling: the same
  meaning, the most common Arabic spelling of names, numbers as digits.
- Same question types in both. Multiple-choice options in "ar" are the translations IN THE SAME ORDER,
  so the right option is at the same place. A true/false "correct_answer" is "True" or "False" in both.
- Watch Arabic words with two meanings; reword so each language has one clear answer.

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
             "explanation": "one sentence"}},
  "ar": {{"hint": "...",
         "main": {{"question": "...", "options": ["...", "...", "...", "..."], "correct_answer": "...",
                  "explanation": "..."}},
         "bonus": {{"question": "...", "options": [], "correct_answer": "True", "explanation": "..."}}}}}}]}}"""


def arabic_block(raw: Any) -> Optional[Dict[str, Any]]:
    """The AI's "ar" part reshaped into a card's translation block (checked later by the store rules)."""
    if not isinstance(raw, dict) or not isinstance(raw.get("main"), dict):
        return None
    block = {key: raw["main"].get(key) for key in TEXT_FIELDS}
    block["hint"] = str(raw.get("hint") or "").strip()
    if isinstance(raw.get("bonus"), dict):
        block["bonus"] = {key: raw["bonus"].get(key) for key in TEXT_FIELDS}
    return block


def propose_subjects(client: LLMClient, category: str, count: int, avoid: List[str],
                     points: Optional[int] = None, guidance: str = "") -> List[str]:
    data, _ = client.complete_json(SUBJECTS_SYSTEM, subjects_prompt(category, count, avoid, points, guidance),
                                   list_key="subjects")
    subjects = data.get("subjects") if isinstance(data, dict) else data
    return [str(s).strip() for s in (subjects or []) if isinstance(s, str) and s.strip()]


def write_cards(client: LLMClient, candidates: List[Dict[str, Any]], category: str,
                points: Optional[int] = None, guidance: str = "") -> List[Dict[str, Any]]:
    """Cards written by the AI for the candidates it found good enough (best-effort per chunk).

    Every card is in English with its Arabic in "ar"; a card whose Arabic does not
    match it (other option order, other True/False, missing parts) is left out,
    except that a mismatching bonus is dropped and the card kept.
    """
    cards: List[Dict[str, Any]] = []
    last_error = None
    for start in range(0, len(candidates), WRITE_CHUNK):
        chunk = candidates[start:start + WRITE_CHUNK]
        items = [{"id": str(start + i), "name": c["subject"], "notes": c["extract"]} for i, c in enumerate(chunk)]
        try:
            data, _ = client.complete_json(WRITER_SYSTEM, writer_prompt(items, category, points, guidance),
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
            card = dict(main, subject=candidate["subject"], points=points or clean_points(raw.get("points")),
                        hint=str(raw.get("hint") or "").strip(), language="english", candidate=candidate)
            bonus = clean_question(raw.get("bonus") or {})
            if bonus and bonus["question"] != main["question"]:
                card["bonus"] = dict(bonus, points=100)
            if candidate["subject"].lower() in card["hint"].lower():
                card["hint"] = ""
            arabic = arabic_block(raw.get("ar"))
            translation = clean_translation(arabic, card)
            if not translation and card.get("bonus"):
                card.pop("bonus")
                translation = clean_translation(arabic, card)
            if not translation:
                continue
            if not card["hint"]:
                translation["hint"] = ""
            card["ar"] = translation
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
            card["ar"] = {k: v for k, v in card["ar"].items() if k != "bonus"}
        kept.append(card)
    return kept


def generate(job_id: str, client: LLMClient, runtime: Dict[str, Any], request: Dict[str, Any],
             existing_subjects: List[str]) -> None:
    """Run the whole pipeline as a background job; the cards end up in the job as ``cards``.

    ``request``: {"category", "subjects": [...] (optional), "count", "points" (100-500, or
    "mixed"), "ai_prompt" (optional: the category's own guidance)}. Every card is written in
    English and Arabic.
    """
    def progress(percent: int, stage: str, **extra):
        service.jobs.update(job_id, percent=percent, stage=stage, **extra)

    category = request["category"]
    guidance = str(request.get("ai_prompt") or "")
    points = points_choice(request.get("points"))
    count = max(1, min(MAX_CARDS, int(request.get("count") or 6)))
    known = {s.lower() for s in existing_subjects}

    subjects = [s for s in request.get("subjects") or [] if s.lower() not in known]
    if not subjects:
        progress(5, "Choosing subjects…")
        # Ask for extra: some subjects have no free photo and some cards fail the check.
        subjects = [s for s in propose_subjects(client, category, count * 2, sorted(known), points, guidance)
                    if s.lower() not in known]
    if not subjects:
        raise AIError("No new subjects were found for this category.")

    progress(20, f"Looking up {len(subjects)} subjects and their photos…")
    candidates = photo_sources.find_candidates(subjects, "english")
    if not candidates:
        raise AIError("None of the subjects has an encyclopedia article with a freely licensed photo.")

    progress(40, f"Writing questions in English and Arabic for {len(candidates)} photos…")
    cards = write_cards(client, candidates, category, points, guidance)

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
