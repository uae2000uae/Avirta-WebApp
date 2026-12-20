"""AI photo-card generator: subjects -> free photo + article -> questions -> checked cards.

The built-in AI reads text only, so it never looks at a photo. Instead:

  1. subjects   the admin lists them (loosely typed names are searched for), or the AI
                proposes well-known ones for the category, following the admin's
                instructions when the box holds a sentence instead (read_requests);
  2. sources    each subject is looked up in the encyclopedia (photo_sources): article
                text plus one freely licensed photo with its author and licence;
  3. write      the AI writes, from the article text only, a main question to ask while
                the photo is on screen, a bonus question and a short hint, in English
                with the same card in Arabic (kept only when the two match);
  4. check      an independent blind solver answers every question knowing only what the
                photo shows; a card whose key it does not confirm is dropped (a bonus
                question it does not confirm is removed and the card kept);
  5. photos     the photos of the surviving cards are downloaded.

Subjects are lost at every step (no free photo, thin article, a failed check), so
when the AI chooses them the steps are repeated with new subjects, up to
MAX_ROUNDS times, until the number of cards asked for is reached. The job's last
message says how many subjects were lost at each step.

The result waits in the job for the admin to review next to each photo (a lead
photo is sometimes a detail or an odd view) and is only saved on request.
"""
from __future__ import annotations

import re
from typing import Any, Dict, List, Optional, Tuple

from questionmanagement import photo_sources
from questionmanagement.ai_engine import prompts, service, verify
from questionmanagement.ai_engine.client import AIError, LLMClient
from questionmanagement.photo_cards import (POINT_VALUES, TEXT_FIELDS, clean_points, clean_question,
                                            clean_translation)

MAX_CARDS = 20
DEFAULT_CARDS = 10
WRITE_CHUNK = 6
MAX_ROUNDS = 3          # how many times new subjects are chosen to reach the number asked for
MAX_AVOID = 400         # subjects named in the "do not repeat" list
MAX_INSTRUCTIONS = 1500 # characters of typed instructions kept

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
    return ("\nCATEGORY GUIDANCE from the admin (follow it within the rules below; it never overrides them).\n"
            "It may describe a bigger job or tools you do not have (a total number of cards, searching for or\n"
            "editing photos): take from it what fits this request and ignore the rest.\n"
            f"{guidance}\n")


# How a typed instruction starts ("Get the flag of...", "Please ask...", "استخدم..."). A name can start
# like this too ("Get Out"), so a line also needs MIN_INSTRUCTION_WORDS words to count as one.
_REQUEST_START = re.compile(
    r"^(please\b|(i|we) (want|need|would like)\b|"
    r"(get|use|ask|choose|pick|select|find|include|exclude|avoid|add|create|generate|write|focus|give|prefer|"
    r"search|don'?t|do not|only|make sure|make (the|all|every|each|it|them|cards|questions))\b|"
    r"(من فضلك|اريد|نريد|استخدم|استعمل|اسال|اختر|اختار|احصل|ابحث|اضف|اكتب|اجعل|ركز|تجنب|انشئ|هات|ضع|لا (تستخدم|تستعمل|تضع|تضف|تختر|تسال))\s)", re.I)
MIN_INSTRUCTION_WORDS = 4
# A sentence that starts some other way: this long, and it ends like a sentence.
SENTENCE_WORDS = 7


def _title_case(line: str) -> bool:
    """True for a line written like a title: every longer word after the first has a capital
    ("Only Murders in the Building"), which a typed request does not."""
    longer = [w for w in re.findall(r"[A-Za-z']+", line)[1:] if len(w) > 3]
    return bool(longer) and all(w[0].isupper() for w in longer)


def is_instruction(line: str) -> bool:
    """True when a typed line tells the AI what to do instead of naming one subject."""
    line = re.sub("[أإآ]", "ا", str(line or "").strip()).replace("\u2019", "'")
    words = len(line.split())
    return (words >= MIN_INSTRUCTION_WORDS and bool(_REQUEST_START.match(line)) and not _title_case(line)) or \
        (words >= SENTENCE_WORDS and line[-1] in ".!?؟")


def read_requests(text: str) -> Tuple[List[str], str]:
    """What the admin typed in the subjects box: (subject names, instructions for the AI).
    One subject per line; a comma stays part of its line ("Paris, Texas")."""
    lines = [line.strip() for line in str(text or "").splitlines() if line.strip()]
    instructions = "\n".join(line for line in lines if is_instruction(line))
    return [line[:120] for line in lines if not is_instruction(line)], instructions[:MAX_INSTRUCTIONS]


_FLAGS = re.compile(r"\bflags?\b|اعلام|علم\s+(ال)?(دول|بلد|بلاد)", re.I)

# "Don't use flags", "no maps or flags", "بدون أعلام": flags named only to leave them out.
_NO_FLAGS = re.compile(r"(\b(no|not|don'?t|without|avoid|exclude|except)\b|بدون|تجنب|لا تستخدم|ما عدا)"
                       r"[^.,;!?\n]{0,30}?(\bflags?\b|اعلام)", re.I)


def wants_flags(text: str) -> bool:
    """True when what the admin typed (category name, instructions, subjects) asks for flags. Flag pictures are refused otherwise:
    they are drawings, not photos of the subject."""
    text = re.sub("[أإآ]", "ا", str(text or "")).replace("\u2019", "'")
    return bool(_FLAGS.search(_NO_FLAGS.sub(" ", text)))


def instructions_block(instructions: str) -> str:
    """The admin's instructions for this batch, as a section of a prompt."""
    instructions = str(instructions or "").strip()
    if not instructions:
        return ""
    return ("\nINSTRUCTIONS FOR THIS BATCH from the admin. They say which subjects to choose and what to ask: follow\n"
            "them within the rules below. Where they differ from the category guidance, they win.\n"
            f"{instructions}\n")


def subjects_prompt(category: str, count: int, avoid: List[str], points: Optional[int] = None,
                    guidance: str = "", instructions: str = "") -> str:
    unfree = "company logos, maps or film posters: their pictures are" if wants_flags(f"{category}\n{instructions}") else \
        "company logos, flags, maps or film posters: their pictures are"
    flags = ('\n- Flags are allowed for this batch: give each one as its own article, "Flag of <country>".'
             if wants_flags(f"{category}\n{instructions}") else "")
    level = (f"- Every subject must suit a {points}-point ({LEVELS[points]}) question for an adult audience in the "
             f"Gulf/Arab region." if points else
             "- Mix very famous subjects with a few that only enthusiasts recognise.")
    return f"""Choose {count} subjects for the photo-trivia category "{category}".
{guidance_block(guidance)}{instructions_block(instructions)}
RULES:
- Each subject must be one specific, well-known thing that can be photographed: a place, building, animal,
  plant, object, artwork, vehicle, dish, celestial body and so on. No abstract ideas, events or lists.
- People, living or dead, are subjects only when the category is about people (celebrities, athletes,
  artists, scientists...). Then choose adult public figures who are famous for their work; nobody known
  mainly for a crime or a scandal, and no politicians or religious figures unless the category is about them.
- Give each subject as the exact title of its English Wikipedia article. Its article must open with a
  photograph of the subject itself.
{level}
- Do not choose {unfree} not free photographs.{flags}
- Do not repeat these subjects: {prompts._json(avoid[:MAX_AVOID])}

Return only JSON: {{"subjects": ["Article title", "..."]}}"""


def writer_prompt(items: List[Dict[str, Any]], category: str, points: Optional[int] = None,
                  guidance: str = "", instructions: str = "") -> str:
    spread = (f"every card is {points} ({LEVELS[points]}): write questions of exactly that difficulty"
              if points else "a mix from 100 to 500")
    return f"""Write one photo card for each subject below, for the category "{category}".
The players see a PHOTO OF THE SUBJECT. They do not see its name.
{guidance_block(guidance)}{instructions_block(instructions)}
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
  Never write the subject's name in a "main" question or in its options unless it is the answer. Never ask
  about colours, counts or other details that would need you to see the photo.
- "bonus": a second question about a DIFFERENT fact of the same subject. It may name the subject.
  It is asked right after the main answer and its explanation have been shown, so it must not be
  answerable from them: never ask for the subject's name, or for anything the main answer,
  the main explanation or the hint states.
- "hint": one short clue that helps with the main question without containing its answer or the subject's name.
- "points": the difficulty of the main question ({spread}).

{prompts.DIFFICULTY_RUBRIC}

{prompts.TYPE_RULES}
"main" is "multiple_choice" for most cards. It may be "text" for a recognition question whose answer is a
short name: then give the other common names and spellings in "acceptable_answers", in each language.
"bonus" is "multiple_choice" or "true_false". Use "true_false" for "main" only when the guidance asks for it.

{prompts.FACT_RULES}
6. Every fact must be stated in the notes of that subject. If the notes are too thin for a good card, or the
   subject is not something a photo can show, leave that subject out.
7. When the subject is a person: ask only about their public work (field, famous works with their years,
   awards, nickname, birthplace). Nothing about private life, health, relationships, wealth, politics,
   religion or controversies, and nothing that can change (current club, age, "latest"). Respectful wording.

SUBJECTS (id, name, notes):
{prompts._json(items)}

Return only JSON:
{{"cards": [{{"id": "<subject id>", "points": 300, "hint": "...",
  "main": {{"type": "multiple_choice", "question": "...", "options": ["...", "...", "...", "..."],
            "correct_answer": "...", "acceptable_answers": [], "explanation": "one sentence"}},
  "bonus": {{"type": "true_false", "question": "...", "options": [], "correct_answer": "True",
             "explanation": "one sentence"}},
  "ar": {{"hint": "...",
         "main": {{"question": "...", "options": ["...", "...", "...", "..."], "correct_answer": "...",
                  "acceptable_answers": [], "explanation": "..."}},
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
                     points: Optional[int] = None, guidance: str = "", instructions: str = "") -> List[str]:
    data, _ = client.complete_json(SUBJECTS_SYSTEM,
                                   subjects_prompt(category, count, avoid, points, guidance, instructions),
                                   list_key="subjects")
    subjects = data.get("subjects") if isinstance(data, dict) else data
    return [str(s).strip() for s in (subjects or []) if isinstance(s, str) and s.strip()]


def write_cards(client: LLMClient, candidates: List[Dict[str, Any]], category: str,
                points: Optional[int] = None, guidance: str = "", instructions: str = "") -> List[Dict[str, Any]]:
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
            data, _ = client.complete_json(WRITER_SYSTEM, writer_prompt(items, category, points, guidance, instructions),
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
            if not main:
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


def _names(names: List[str], limit: int = 6) -> str:
    """A short list of names for a message: "A, B, C and 4 more"."""
    names = [n for n in names if n]
    more = len(names) - limit
    return ", ".join(names[:limit]) + (f" and {more} more" if more > 0 else "")


def lost_summary(lost: Dict[str, int]) -> str:
    """Why subjects did not become cards, for the job's last message ("" when none was lost)."""
    labels = (("known", "already in the category"), ("no_source", "no article with a free photo"),
              ("not_written", "not written (thin article, or the Arabic did not match)"),
              ("failed_check", "failed the answer check"), ("no_photo", "photo could not be downloaded"))
    parts = [f"{lost[key]} {label}" for key, label in labels if lost.get(key)]
    return "Subjects left out: " + "; ".join(parts) + "." if parts else ""


def generate(job_id: str, client: LLMClient, runtime: Dict[str, Any], request: Dict[str, Any],
             existing_subjects: List[str]) -> None:
    """Run the whole pipeline as a background job; the cards end up in the job as ``cards``.

    ``request``: {"category", "subjects": [...] (optional), "count", "points" (100-500, or
    "mixed"), "ai_prompt" (optional: the category's own guidance), "instructions" (optional: what
    the admin asked for in this batch)}. Every card is written in English and Arabic.
    With typed subjects only those are made; otherwise the AI chooses
    subjects, again and again (MAX_ROUNDS) until ``count`` cards passed every step.
    A job that ends with no card at all stops with an error that says why.
    """
    category = request["category"]
    guidance = str(request.get("ai_prompt") or "")
    instructions = str(request.get("instructions") or "")
    points = points_choice(request.get("points"))
    count = max(1, min(MAX_CARDS, int(request.get("count") or DEFAULT_CARDS)))
    known = {s.lower() for s in existing_subjects}
    typed = list(dict.fromkeys(s.strip() for s in request.get("subjects") or [] if s and s.strip()))
    lookup = {"flags": True} if wants_flags("\n".join([category, instructions] + typed)) else {}
    # Said with every result, so a subject mistaken for an instruction is easy to spot.
    short_text = instructions if len(instructions) <= 120 else instructions[:117] + "..."
    read_as = f' Read as instructions, not as a subject: "{short_text}"' if instructions else ""
    if typed:
        count = min(count, len(typed))          # with a typed list, the list is what was asked for
    lost = {"known": 0, "no_source": 0, "not_written": 0, "failed_check": 0, "no_photo": 0}
    tried: set = set()                 # every subject looked up so far, lower case
    unfound: List[str] = []            # subjects with no article or no free photo (named in the messages)
    ready: List[Dict[str, Any]] = []

    def one_round(round_no: int) -> bool:
        """One pass of the pipeline over a new batch of subjects. False when there is nothing more to try."""
        need = count - len(ready)
        if need <= 0 or (typed and round_no):
            return False
        base = 100 * len(ready) // count

        def progress(percent: int, stage: str, base=base):
            service.jobs.update(job_id, percent=min(99, base + (100 - base) * percent // 100), stage=stage)

        if typed:
            batch = [s for s in typed if s.lower() not in known]
            lost["known"] += len(typed) - len(batch)
        else:
            progress(5, "Choosing subjects…" if not round_no else f"{len(ready)} of {count} cards ready. Choosing more subjects…")
            # Ask for extra: some subjects have no free photo and some cards fail the check.
            proposed = propose_subjects(client, category, min(need * 2, MAX_CARDS * 2), sorted(known | tried),
                                        points, guidance, instructions)
            batch = [s for s in dict.fromkeys(proposed) if s.lower() not in known | tried]
        if not batch:
            return False
        tried.update(s.lower() for s in batch)

        progress(20, f"Looking up {len(batch)} subjects and their photos (the encyclopedia may make this wait a minute)…")
        candidates = photo_sources.find_candidates(batch, "english", **lookup)
        missing = [s for s in batch if s.lower() not in {c.get("asked", c["subject"]).lower() for c in candidates}]
        if typed and missing:
            # A typed name is often not the exact article title (or is in Arabic): search for it.
            titles = photo_sources.suggest_titles(missing)
            lost["known"] += sum(1 for s in missing if titles.get(s, "").lower() in known)
            have = known | {c["subject"].lower() for c in candidates}
            again = [t for t in dict.fromkeys(titles.values()) if t.lower() not in have]
            found = photo_sources.find_candidates(again, "english", **lookup) if again else []
            got = {c["subject"].lower() for c in found} | have
            missing = [s for s in missing if titles.get(s, "").lower() not in got]
            candidates += found
        # By article title: a subject proposed under another name must not become a second card.
        made = known | {c["subject"].lower() for c in ready}
        fresh = [c for c in candidates if c["subject"].lower() not in made]
        lost["known"] += len(candidates) - len(fresh)
        candidates = fresh
        tried.update(c["subject"].lower() for c in candidates)
        lost["no_source"] += len(missing)
        unfound.extend(missing)
        if not candidates:
            return True

        progress(40, f"Writing questions in English and Arabic for {len(candidates)} photos…")
        cards = write_cards(client, candidates, category, points, guidance, instructions)
        lost["not_written"] += len(candidates) - len(cards)

        progress(65, f"Checking {len(cards)} cards…")
        checked = check_cards(client, cards)
        lost["failed_check"] += len(cards) - len(checked)

        progress(80, f"Downloading {min(len(checked), need)} photos…")
        for card in checked:
            if len(ready) >= count:
                break
            candidate = card.pop("candidate")
            fetched = photo_sources.download_photo(candidate["photo"])
            if not fetched:
                lost["no_photo"] += 1
                continue
            photo = {k: candidate["photo"].get(k, "") for k in
                     ("width", "height", "author", "license", "license_url", "source_url")}
            photo["focus"] = [0.5, 0.5]
            card.update(photo=photo, source={"title": candidate["subject"], "url": candidate["article_url"]},
                        image=fetched[0], extension=fetched[1])
            ready.append(card)

        return True

    stopped = ""
    for round_no in range(MAX_ROUNDS):
        try:
            if not one_round(round_no):
                break
        except AIError as exc:
            if not ready:
                raise
            stopped = f" Stopped early: {exc}"      # keep the cards already made
            break

    summary = lost_summary(lost)
    if not ready:
        raise AIError(no_cards_reason(lost, unfound, bool(typed), bool(tried)) + (" " + summary if summary else "") + read_as)
    short = f" of the {count} asked for" if len(ready) < count else ""
    service.jobs.update(job_id, status="done", percent=100, cards=ready, category=category, lost=lost,
                        stage=f"{len(ready)} photo cards{short} ready to review." + (" " + summary if summary else "") + stopped + read_as)


def no_cards_reason(lost: Dict[str, int], unfound: List[str], typed: bool, looked_up: bool) -> str:
    """The first sentence of the error when a job made no card: what went wrong and what to try."""
    if not looked_up:
        return ("Every subject you listed is already a card in this category." if typed else
                "The AI found no new subjects for this category. Add to its AI prompt, or list subjects yourself.")
    if lost["not_written"] or lost["failed_check"] or lost["no_photo"]:
        return "No card passed every step. Try again, or list other subjects."
    if not photo_sources.reachable():
        return ("The encyclopedia (Wikipedia) did not answer this server: it limits how many requests an app may "
                "send in a minute. Wait a minute and try again."
                + ("" if photo_sources.has_contact() else
                   " It allows 20 times more to an app that names a contact address: set PHOTO_SOURCE_CONTACT "
                   "(a website or an email address) for the server."))
    return (f"No article with a freely licensed photo was found for: {_names(unfound).rstrip('.')}. "
            + ("Check the spelling, or leave the box empty and let the AI choose." if typed else
               "This category may need photos the encyclopedia does not offer freely (logos, film posters, edited photos)."))
