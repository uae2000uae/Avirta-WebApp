# Avirta question bank review — reviewer brief

You are reviewing part of the question bank of **Avirta**, a competitive team trivia game
(Jeopardy-style board, also "The Hive" and "Fastest" modes). A host reads each question aloud
and judges the answer. Players are **ordinary adults in the Gulf/Arab region**, not experts.
The owner's instructions, in their words: check every question, correct all factual
information, re-evaluate the difficulty of each question, remove questions that are very easy,
add more questions that suit this kind of game, review every true/false question and remove
the ones that don't make sense, add true/false questions **only where true/false is the right
way to answer**, use general and common knowledge, and don't make questions too difficult
for common people.

Today is **2026-11-29**. Your own knowledge may end before that: anything that could have
changed recently (records, titles, "most/largest", rankings, current office holders, company
facts, prices, the 2026 FIFA World Cup, recent films) must be checked on the web or dated
("In 2022, ..."), or removed.

## Your input

`C:/Users/shiha/AppData/Local/Temp/claude/c8339caea8a89832/bc1dfeef-4428-40fb-8936-eb2453150050/scratchpad/inputs/group_<N>.json`

`categories -> <category_id> -> {count, cell_counts, questions[]}`; each question has `id, type,
points, question, options (multiple choice only), correct_answer, acceptable_answers?,
explanation?, reported_by_players?`. `reported_by_players: true` means a player flagged it —
look extra hard at those.

Earlier wording suggestions (not applied) for your categories are in
`C:/Users/shiha/OneDrive/Documents/PythonProjects/WebGames/Avirta/.claude/worktrees/question-database-review-491ce3/docs/QUESTION_WORDING_SUGGESTIONS.md`
(one `## <category>` section each). Use them as leads only; apply the ones that are good.

Do **not** edit anything under `contents/` — you only write the change-set described below.

## What to do with every existing question

Read **every** question in your group. For each one decide: keep as is, edit, or remove.

1. **Fact-check** the question, the answer, every option and the explanation. Fix anything wrong.
   Verify on the web (WebSearch / web-fetch) anything you are not completely sure of, and
   always for numbers, dates, superlatives ("first", "largest", "only"), records and anything
   time-sensitive. If a question cannot be made certainly correct, remove it.
   Fewer questions are better than one wrong question.
2. **Re-rate difficulty** (`points`) with the rubric below, for an ordinary adult in the Gulf/Arab
   region (for English categories: an ordinary adult who knows the topic casually). Change
   `points` whenever the current value is off by a level or more.
3. **Remove** a question when it is:
   - `too_easy`: trivially obvious, below the 100-point bar — the answer is given away by the
     question, a child would know it, or nobody could get it wrong (e.g. "What colour is snow?",
     a false statement so absurd no one would believe it). Do **not** remove ordinary 100-point
     questions: the board needs a 100-point question in every category. Only remove what is
     below "very easy".
   - `wrong` and not fixable, `ambiguous` (more than one defensible answer, unclear wording),
     `time_sensitive` (answer changes over time and cannot be dated), `duplicate` (same fact as
     another question in your group or the bank — keep the better one), `too_obscure`
     (expert/academic detail ordinary players could never know even at 500 — or fix it by making
     it easier), `off_topic` for the category, `bad_true_false` (see below), or `other`.
4. **Wording**: fix grammar/spelling, remove ambiguity, add qualifiers (year, country, film),
   make sure the question does not reveal its answer. Arabic must be clear Modern Standard Arabic.

## True/false review (important)

Keep a true/false only when "True" or "False" is the natural, fair way to answer it. It must be:
- one clear **declarative statement** (not a question; never ends with "?" or "؟");
- **unambiguously** true or false — no partly-true statements, no "always/never/all" traps,
  no double negatives, no opinions or vague words ("very", "important", "famous", "about");
- a **false** statement changes exactly one key detail of a true fact (a name, number, place,
  date), and its explanation states the correct fact;
- not trivially obvious and not absurd.
Remove (`bad_true_false`) statements that don't make sense as true/false: vague or opinion
statements, statements that are really a multiple-choice question in disguise, statements
whose truth depends on definitions or on the date, compound statements (two facts joined by
"and"), and ones whose answer is a guess for everyone. If the underlying fact is good, you may
re-add it in `add` as a multiple_choice or text question.

## Rules from the game's own question rubric (follow them for edits and additions)

DIFFICULTY - "points" is the difficulty, judged for a general adult audience in the Gulf/Arab region:
- 100 very easy: common knowledge most people know instantly.
- 200 easy: well known, but needs a moment of recall.
- 300 medium: needs real knowledge of the topic or linking two facts.
- 400 hard: enthusiasts know it; specific names, dates or comparisons.
- 500 very hard: expert-level detail - still a single clear fact, never a trick.
  (Owner's guidance: "don't make the questions too difficult for common people" — a 500 should
  still be gettable by a well-read fan of the topic, not only by an academic.)

QUESTION TYPES:
- "multiple_choice": exactly 4 options of the same kind (all people, all years, all cities...) and similar length.
  Exactly one is correct; the other three are definitely wrong yet plausible. Never "all/none of the above".
  "correct_answer" must be copied character-for-character from "options".
- "true_false": a single clear statement (not a question) that is unambiguously true or false.
  A false statement changes exactly one key detail of a true fact. No double negatives, no "always/never" traps.
  "correct_answer" is exactly "True" or "False" (in English, even for Arabic questions). Keep True and False roughly balanced.
- "text": the answer is a short canonical name, number or term (1-4 words) that a host can judge instantly.
  Put common alternative spellings or names in "acceptable_answers".

FACTUAL ACCURACY - the most important rules:
1. Use only facts that are well established and verifiable in mainstream reference works. If you are not
   completely certain, leave the question out. Fewer questions are better than one wrong question.
2. Avoid facts that change over time (current office holders, "current/latest", records, rankings, populations,
   prices, recent statistics) unless the question fixes the date, e.g. "In 1998, ...".
3. Avoid disputed claims, legends, popular misconceptions and approximate numbers. Use superlatives
   ("first", "largest", "only") only when they are undisputed.
4. Names, dates and numbers must be exact.
5. The wording must lead to exactly one defensible answer. Add qualifiers (country, year, field) to remove any
   ambiguity, and never reveal the answer in the question.

LANGUAGE: Arabic categories — every question, option, answer and explanation in clear Modern
Standard Arabic, most common Arabic spelling of names, numbers as digits. English categories
(cars, quads_and_bikes, superhero_movies, jurassic_park) — clear, natural English.

## New questions

For **each** category in your group:
- add **at least 15** new questions, of which **at least 6 are true/false**, and **at least half of
  your new true/false are False** (the bank currently leans True 273 : 183);
- also replace what you removed, so the category does not shrink;
- after your changes every category must have **at least 2 questions in every (type × points)
  cell** (3 types × 5 levels) and **at least 3 true/false at every points level** — fill the thin
  cells first (often 400/500, and any type the category lacks);
- spread the rest across 100–500 and across sub-topics; good, lively trivia that suits a team
  game read aloud; general and common knowledge; no repeats of facts already in the bank;
- every new question needs a one-sentence `explanation` (same language) that teaches why the
  answer is right, and a `source` (URL or "common knowledge").

## Output — a change-set (JSON), and short notes

Write `C:/Users/shiha/OneDrive/Documents/PythonProjects/WebGames/Avirta/.claude/worktrees/question-database-review-491ce3/research_notes/Avirta question bank review/group_<N>_changes.json`:

```json
{
  "reviewed_ids": ["Q0000090", "..."],
  "edit": [
    {"id": "Q0000123", "fields": {"correct_answer": "...", "explanation": "...", "points": 300},
     "kind": "fact|difficulty|wording|type|mixed", "reason": "short reason", "source": "URL or common knowledge"}
  ],
  "remove": [
    {"id": "Q0000456", "reason_code": "too_easy|wrong|ambiguous|bad_true_false|duplicate|time_sensitive|too_obscure|off_topic|other",
     "reason": "short reason"}
  ],
  "add": [
    {"category_id": "<category id exactly as in the input>", "type": "true_false", "points": 200,
     "question": "...", "correct_answer": "False", "explanation": "...", "source": "..."},
    {"category_id": "...", "type": "multiple_choice", "points": 300, "question": "...",
     "options": ["...", "...", "...", "..."], "correct_answer": "...", "explanation": "...", "source": "..."},
    {"category_id": "...", "type": "text", "points": 400, "question": "...", "correct_answer": "...",
     "acceptable_answers": ["..."], "explanation": "...", "source": "..."}
  ]
}
```

- `reviewed_ids` lists **every** id in your input (proof you read them all).
- `edit.fields` may contain only: question, options, correct_answer, acceptable_answers,
  explanation, points, type. Give the **full new value** of each field you change; leave out
  fields you don't change. One edit entry per id. An id is either edited or removed, not both.
  Changing `type` to multiple_choice requires `options`; changing it away drops the options.
- Do not include ids for new questions; they are assigned later.
- Write the file with Python (`json.dump(..., ensure_ascii=False, indent=1)`, UTF-8) so it is
  valid JSON. On Windows set `PYTHONIOENCODING=utf-8` when printing Arabic. It is fine to build
  the file in several steps (e.g. one Python script per category that appends).

**Validate before you finish** and fix every ERROR (read the warnings too):

```
PYTHONIOENCODING=utf-8 python "C:/Users/shiha/AppData/Local/Temp/claude/c8339caea8a89832/bc1dfeef-4428-40fb-8936-eb2453150050/scratchpad/validate_changeset.py" <N>
```

It checks coverage of `reviewed_ids`, the type rules, the language, duplicates against the
whole bank, and the per-category targets, and prints the after-change table.

Also write `.../research_notes/Avirta question bank review/group_<N>_notes.md` (short): per
category the counts (reviewed / edited / removed by reason / added by type), the most important
factual corrections with their sources, removals you hesitated over, and anything the owner
should decide.

Your final message (back to the coordinator): 5-10 lines — counts per category, the validator's
last summary line, and anything notable.
