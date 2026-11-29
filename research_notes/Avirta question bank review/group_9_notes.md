# Group 9 review notes: جسم_الإنسان, عالم_الحيوان, رياضيات

Change-set: `group_9_changes.json`, in this folder. The validator reports `0 errors, 0 warnings. reviewed 240/240, edits 118, removals 48, additions 71`.

The build and check scripts are in `C:\Users\shiha\AppData\Local\Temp\claude\c8339caea8a89832\bc1dfeef-4428-40fb-8936-eb2453150050\scratchpad\`:
- Decision files: `g9_body.py`, `g9_animals.py`, `g9_math.py`.
- `g9_build.py` writes the JSON.
- `g9_verify_math.py` recomputes every math answer.
- `g9_crossdup.py` and `g9_dupscan.py` check new and kept questions against the whole bank.

## Counts

| Category | Reviewed | Edited | Removed | Added (MC / TF / text) | New TF that are False | Before → after |
|---|---|---|---|---|---|---|
| جسم_الإنسان | 94 | 38 | 25: 15 duplicate, 7 too_easy, 2 too_obscure, 1 bad_true_false | 27 (12 / 9 / 6) | 6 of 9 | 94 → 96 |
| عالم_الحيوان | 56 | 25 | 17: 5 too_easy, 5 bad_true_false, 3 too_obscure, 2 duplicate, 1 ambiguous, 1 off_topic | 26 (7 / 13 / 6) | 11 of 13 | 56 → 65 |
| رياضيات | 90 | 55 | 6: 3 too_easy, 2 bad_true_false, 1 duplicate | 18 (5 / 7 / 6) | 5 of 7 | 90 → 102 |

After the change-set, every type × points cell has at least 2 questions and every level has at least 3 true/false. Two cells needed adds:
- Animals true/false at 500 had none in the input.
- Math text at 400 and 500 would have been empty after re-rating. Text 500 had none in the input, and the 5 text questions at 400 were all simple drills that I moved down to 100–300.

True/false balance after the change-set:
- Body: 12 True / 12 False.
- Animals: 8 True / 11 False. All 12 original animal true/false statements were True.
- Math: 11 True / 9 False.

Most edits are re-ratings of difficulty. Other edits add `acceptable_answers` to text questions (spelling variants, the number without its unit, reversed order), apply the good suggestions from `docs/QUESTION_WORDING_SUGGESTIONS.md`, and fix explanations.

## Math recomputation

`g9_verify_math.py` checks each answer from its own Python expression:
- All 79 surviving numeric answers and true/false items match.
- All 18 new math questions match.
- For multiple choice, the script also checks that exactly one option is numerically correct. The distractors for the "smallest number divisible by 1 to 10" question were checked separately: 1260 and 3600 do not work, and 5040 works but is larger than 2520.

Five history true/false items cannot be computed. Three were checked on the web:
- Fields Medal first awarded in 1936 ([IMU](https://www.mathunion.org/imu-awards/fields-medal/fields-medals-1936)).
- Wiles's proof published in 1995 ([Britannica](https://www.britannica.com/biography/Andrew-Wiles)).
- Hilbert's 23 problems, 1900 ([MacTutor](https://mathshistory.st-andrews.ac.uk/Extras/Hilbert_Problems/)).

Euclid's *Elements* and al-Khwarizmi's algebra book are treated as common knowledge.

## Most important factual corrections

- **Q0002527 (Hilbert):** the explanation said he presented all 23 problems at the 1900 Paris congress. In fact he presented 10 of them in his talk on 8 August 1900, and the full list of 23 was published the same year. The statement now says "نشر" (published), and the explanation is fixed ([MacTutor](https://mathshistory.st-andrews.ac.uk/Extras/Hilbert_Problems/)).
- **Q0001739 (great white shark):** the explanation said the shark is "a warm-water fish", which is wrong. It keeps only some body parts warm (swimming muscles, stomach, brain) through networks of blood vessels. The statement now says "أجزاء من جسمه", and it moved to 500 points ([ReefQuest/elasmo-research](https://www.elasmo-research.org/education/white_shark/p_body_temp.htm)).
- **Q0001749 (pelican):** the explanation called the throat pouch "الحوصلة", but that word means the crop, which is part of the gullet. It now says "الجراب الحلقي". The question also dropped from 500 to 200.
- **Q0001734 (hummingbird):** "the only bird that can fly in all directions… circular wing motion" is replaced with "the only birds known to sustain backward flight; figure-8 wing stroke" ([Discover](https://www.discovermagazine.com/watch-this-hummingbirds-fly-forwards-and-backwards-with-equal-ease-649)). It moved from 500 to 300.
- **Q0001718 (blue whale status):** this depended on today's date. It is now dated to the 2018 IUCN assessment, which rated the species Endangered ([IUCN Cetacean Specialist Group](https://iucn-csg.org/35-updated-cetacean-red-list-assessments-published-in-nov-2018/)).
- **Q0001729 (camel as desert symbol):** removed as too easy; its explanation also implied the camel stores water. I added a False statement that the hump stores water; it stores fat ([Live Science](https://www.livescience.com/32366-why-do-camels-have-humps.html)). I also added the ostrich head-burying myth as False ([Live Science](https://www.livescience.com/animals/birds/do-ostriches-really-bury-their-heads-in-the-sand)) and "bats are blind" as False.
- **Q0002276 (seahorse):** the question gave the answer away by mentioning "a head like a horse's head".
- **Q0002278 (axolotl):** removed the wrong term "التعادل" for neoteny.
- **Q0001746 (bat):** it repeated Q0001708's echolocation clue, so it now asks only about true flight.
- **Body ambiguities fixed:**
  - Q0000993: muscles also store glycogen. The question now asks which organ releases glucose into the blood, which only the liver does.
  - Q0000330: "voluntary activities" could also mean the cerebellum. "Thinking" was added, and it dropped from 500 to 300.
  - Q0000981: the question now says "adult", because the liver makes red blood cells in the fetus.
  - Q0000324: "cleans the blood" could also mean the liver. Mentioning urine makes the kidneys the only answer.
  - Q0000328: platelets are cell fragments, not whole cells.
  - Q0000997 and Q0001941: the rib cage is not an organ, and the skull is a bony structure, not a single bone.
- **Math wording fixes:**
  - Q0000854 contained its own answer (6 is in the list), so it now asks for the LCM of 2, 3, 4 and 5, which is 60.
  - Q0000845 gave the answer away ("سداسي" = 6). It now uses the honeycomb suggestion.
  - Q0001578: the explanation said "sum" where it meant "count".
  - Q0000231 used Arabic-Indic digits; it now uses Western digits like the rest of the bank.
- **Q0001740 (player-reported):** the fact itself is correct. Classical Arabic calls the male ostrich's call «العِرار» and the female's «الزِّمار»; this was confirmed by a lexicon excerpt quoting a verse by Labid and by a list of animal sounds ([usul.ai text](https://usul.ai/fa/t/farq-1/30), [mawdoo3](https://mawdoo3.com/أسماء_أصوات_الطيور_والحيوانات)). I removed it as `too_obscure` because it is word-lore, not animal knowledge, it was rated 200, and a player flagged it.

## Removals I hesitated over

- **Q0001740:** this could move to an Arabic-language category at 500, accepting «الظليم».
- **Q0002516 (Abel Prize, 1993/2003) and Q0002526 (Wolf Prize, 1978):** removed because for ordinary players the year is a pure guess. I kept Q0002517 (Fields Medal, 1936) and Q0002527 (Hilbert, 1900) at 500.
- **Q0002493 (Kupffer cells):** a correct fact, but nobody except a doctor would know it. TF 500 is refilled with "visual centre in the frontal lobe" (False) and "alpha cells secrete insulin" (False).
- **Body duplicates (15 removed):** the body category had many same-fact copies.
  - Pancreas and insulin: 3 copies.
  - The ear and hearing, and the iris: 2 copies each.
  - One extra copy each of: liver detox, 206 bones, heart pumping blood, lungs, cerebellum, heart chambers, small-intestine absorption, nephron, mitral valve, epiglottis, thyroxine, and the SA node.

  When a copy was multiple choice and the other was text or true/false, I kept the text or true/false one, because those cells are thinner.
- **Animals too_easy removals:** woodpecker's beak, bee as pollinator, elephant's trunk, camel in the desert, bees in colonies. These sit below the 100 level for a Gulf audience. Ordinary 100-point questions (giraffe, cheetah, bat) were kept.

## Same fact in another category (coordinator or owner to resolve)

I kept these in the topic's natural home and did not remove them. The validator checks only additions for duplicates, so these surfaced in my own scan of the whole bank.
- Q0000991 (largest gland = liver) and علوم_عامة **Q0000770**.
- Q0000324 (kidneys filter blood and make urine) and علوم_عامة **Q0000092** and معلومات_عامة **Q0000501**.
- Q0001951 (stapes is the smallest bone) and علوم_عامة **Q0000747**.
- Q0002274 (cheetah is the fastest land animal) and معلومات_عامة **Q0000505**.
- Q0000319 (bones need calcium) is close to علوم_عامة **Q0000751**.
- I dropped my planned "salmon spawn in fresh water" true/false because علوم_عامة **Q0000774** covers the salmon life cycle. It was replaced by "male lions do most of the hunting" (False) ([National Geographic Kids](https://kids.nationalgeographic.com/animals/mammals/lion/)).

## Facts kept with a caveat

- **Q0002492 (hyoid bone):** "the only bone that does not articulate with another bone" is the standard textbook claim ([Cleveland Clinic](https://my.clevelandclinic.org/health/body/hyoid-bone)). Radiopaedia adds "other than sesamoid bones".
- **Q0001744 (crocodile holds its breath longest):** the ranking against hippo, beaver and otter is safe. Crocodile figures vary: 10–15 minutes on routine dives, up to about 2 hours at rest ([Live Science](https://www.livescience.com/animals/which-animals-can-hold-their-breath-underwater-the-longest)).
- **Q0001397 (Arctic tern, longest migration):** confirmed by [National Geographic](https://www.nationalgeographic.com/animals/birds/facts/arctic-tern).
- **Q0002277 (kiwi, only bird with nostrils at the beak tip):** confirmed by [Save the Kiwi](https://savethekiwi.nz/about-kiwi/kiwi-facts/an-unusual-beak/).

## Sources for new questions

Facts that are textbook-level are marked "common knowledge". This includes the femur as the longest bone and enamel as the hardest substance. The others, with the source I checked:
- Arabian oryx, the first species moved from "extinct in the wild" to "vulnerable" in 2011: [Scientific American](https://www.scientificamerican.com/blog/extinction-countdown/arabian-oryx-makes-history-as-first-species-to-be-upgraded-from-extinct-in-the-wild-to-vulnerable/).
- Sperm whale has the largest brain: [ScienceDaily](https://sciencedaily.com/terms/sperm_whale.htm).
- Wandering albatross has the largest wingspan: [NHM](https://www.nhm.ac.uk/discover/what-is-the-biggest-bird-in-the-world.html).
- Whale shark is the largest fish: [Live Science](https://livescience.com/58992-largest-animals-of-their-kind.html).
- Komodo dragon is the largest lizard: [EarthSky](https://earthsky.org/earth/the-komodo-dragon-is-the-world-largest-living-lizard/).
- Hippos are whales' closest living relatives: [PBS Nature](https://www.pbs.org/wnet/nature/group/mammals/hippopotamus-mammals).
- Cheetahs cannot roar: [Smithsonian's National Zoo](https://nationalzoo.si.edu/node/10504).
- Only male platypuses have the venomous spur: [Australian Platypus Conservancy](https://platypus.asn.au/platypus-venom-and-spurs/).
- Octopus has three hearts: [Smithsonian magazine](https://www.smithsonianmag.com/science-nature/ten-wild-facts-about-octopuses-they-have-three-hearts-big-brains-and-blue-blood-7625828/).
- Peregrine falcon dive speed: [National Geographic Kids](https://kids.nationalgeographic.com/animals/birds/facts/peregrine-falcon).
- Dugong in Abu Dhabi: [EAD](https://ead.gov.ae/en/Discover-Our-Biodiversity/Mammals/Dugong).
- Emu: [Britannica](https://www.britannica.com/animal/emu).
- Universal donor and recipient blood types: [Red Cross](https://www.redcrossblood.org/donate-blood/blood-types).
- Sciatic nerve is the longest nerve: [Cleveland Clinic](https://my.clevelandclinic.org/health/body/21618-sciatic-nerve).
- Stapedius is the smallest skeletal muscle, and gluteus maximus the largest: [Live Science](https://www.livescience.com/health/anatomy/whats-the-largest-muscle-in-the-body-and-the-smallest).

I avoided popular myths except where a False statement corrects them, and avoided approximate numbers in statements; speeds, weights and so on appear only in explanations. No new body question gives medical advice.

## For the owner to decide

1. **Math drills:** math is still dominated by "what number…" text drills (22 text questions at 100 and 21 at 200). They are correct and correctly rated, and drills with the same pattern but different numbers are not duplicates, so I did not remove them. The owner may want to thin them out for variety.
2. **Q0001740:** move it to an Arabic-language category, or drop it.
3. **Q0002517 and Q0002527 (prize and history years):** keep or drop.
4. **Cross-category duplicates:** the five pairs listed above need a decision.
5. **Q0000845 (honeycomb hexagon):** it sits between math and animals; it is kept in math.
