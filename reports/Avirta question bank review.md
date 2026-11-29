# Ten reviewers fact-check and rebalance Avirta's questions

Ten reviewers read every one of the 2,253 questions in Avirta's 31 categories. Each reviewer covered three or four categories and followed one shared set of rules. The bank now holds **2,467 questions: 1,073 were edited, 454 removed and 668 added**, and no category is smaller than before. Very few answers were actually wrong. The real problems were **242 duplicates** (the same fact asked in more than one place), facts that had gone out of date (the 2026 World Cup, the euro area, the Dakar quad class, the name of North America's highest peak), questions whose wording gave away the answer, and difficulty that was off by a level. **697 questions were re-rated, 439 of them to a lower value**, because common Gulf and Arab knowledge had often been priced too high. True/false got the hardest clean-up: 48 statements that did not work as true/false were removed, 280 new ones were written, and the balance moved from **273 True / 183 False to 294 True / 316 False**. The coordinator reports that the checker passes, that every category can still build every kind of board, and that the project's 125 tests pass. Nothing is committed yet, and merging into the Avirta-1 branch deploys the live game. The live game also keeps writing play counts into these same files, so the safe route is to re-apply the changes to fresh copies of the live files rather than merge by hand. What is left for you is a short list of judgement calls: a few sensitive items, popular "too easy" questions you may want back, some repetitive question styles, a handful of facts still asked in two categories, and a final look at the brand-new 2026 World Cup questions (their key facts were checked again independently).

## 2,253 questions became 2,467, and no category shrank

Every reviewer worked from the same brief. Difficulty runs from 100 (most people know it instantly) to 500 (a well-read fan of the topic can still get it), judged for an ordinary adult in the Gulf and Arab region. Multiple-choice questions need four options of the same kind with exactly one correct. A true/false must be one clear statement. A text question needs a short answer the host can judge at once. Facts that change over time must be dated or dropped. Each category needed **at least 15 new questions, at least 6 of them true/false and at least half of those False**. When the work was done, every category also had to have **at least 2 questions for every type at every points level, and at least 3 true/false at every level** (relaxed to 2 for easy true/false in General science and General knowledge after a final read; see below). The numbers below come from the log of what was actually applied, which already includes the coordinator's final clean-up. They therefore differ by one or two from some reviewers' own notes in seven categories.

| Group | Category | File name | Before | Edited | Removed | Added | After | True : False, before → after |
|---|---|---|---|---|---|---|---|---|
| 1 | Cars | cars | 95 | 47 | 14 | 16 | 97 | 8:9 → 9:12 |
| 1 | Quads and bikes | quads_and_bikes | 30 | 12 | 4 | 25 | 51 | 0:0 → 7:8 |
| 1 | Superhero movies | superhero_movies | 82 | 42 | 13 | 20 | 89 | 6:8 → 9:11 |
| 2 | Jurassic Park | jurassic_park | 120 | 52 | 28 | 29 | 121 | 12:6 → 13:9 |
| 2 | Global brands | براندات_عالمية | 48 | 29 | 6 | 17 | 59 | 11:5 → 10:11 |
| 2 | World economy | الاقتصاد_العالمي | 77 | 41 | 11 | 17 | 83 | 5:7 → 7:12 |
| 3 | Where is it? | أين_يقع | 103 | 41 | 20 | 23 | 106 | 5:8 → 6:10 |
| 3 | Geography | جغرافيا | 83 | 37 | 19 | 21 | 85 | 10:8 → 9:11 |
| 3 | Flags | أعلام_الدول | 52 | 25 | 1 | 17 | 68 | 5:5 → 7:10 |
| 4 | Countries of the world | دول_العالم | 61 | 31 | 7 | 16 | 70 | 11:6 → 13:8 |
| 4 | Arab countries | دول_عربية | 63 | 34 | 11 | 17 | 69 | 11:1 → 11:6 |
| 4 | UAE history | تاريخ_الإمارات | 46 | 25 | 14 | 22 | 54 | 10:4 → 10:9 |
| 4 | Famous Arabs | مشاهير_عرب | 72 | 29 | 7 | 18 | 83 | 4:7 → 7:12 |
| 5 | Contemporary history | التاريخ_المعاصر | 83 | 36 | 23 | 30 | 90 | 9:5 → 10:12 |
| 5 | World War II | الحرب_العالمية_الثانية | 45 | 16 | 5 | 21 | 61 | 10:6 → 11:8 |
| 5 | Natural disasters | تاريخ_كوارث_طبيعية | 83 | 33 | 31 | 31 | 83 | 9:9 → 14:12 |
| 6 | The Holy Quran | القرآن_الكريم | 98 | 39 | 13 | 16 | 101 | 10:3 → 10:6 |
| 6 | Quranic words | كلمات_قرآنية | 63 | 29 | 23 | 23 | 63 | 8:5 → 8:8 |
| 6 | Arabic grammar | النحو | 81 | 34 | 16 | 19 | 84 | 7:7 → 7:11 |
| 7 | Islamic history | تاريخ_الإسلام | 59 | 43 | 11 | 21 | 69 | 10:3 → 7:10 |
| 7 | Islamic Golden Age | العصر_الذهبي | 45 | 15 | 6 | 17 | 56 | 8:8 → 9:11 |
| 7 | Inventors and discoverers | مخترعون_ومكتشفون | 79 | 34 | 6 | 17 | 90 | 3:8 → 6:12 |
| 8 | Physics | الفيزياء | 66 | 39 | 15 | 16 | 67 | 17:4 → 9:11 |
| 8 | Astronomy | علم_الفلك | 88 | 43 | 25 | 26 | 89 | 21:14 → 15:13 |
| 8 | General science | علوم_عامة | 48 | 28 | 18 | 19 | 49 | 6:6 → 5:11 |
| 9 | Human body | جسم_الإنسان | 94 | 38 | 25 | 27 | 96 | 9:7 → 12:12 |
| 9 | Animal world | عالم_الحيوان | 56 | 25 | 17 | 26 | 65 | 12:0 → 8:11 |
| 9 | Mathematics | رياضيات | 90 | 55 | 6 | 18 | 102 | 10:6 → 11:9 |
| 10 | Sport | رياضة | 81 | 47 | 11 | 21 | 91 | 5:5 → 9:10 |
| 10 | World Cup | كأس_العالم | 76 | 45 | 5 | 19 | 90 | 13:5 → 14:9 |
| 10 | General knowledge | معلومات_عامة | 86 | 29 | 43 | 43 | 86 | 8:8 → 11:11 |
| | **Total** | | **2,253** | **1,073** | **454** | **668** | **2,467** | **273:183 → 294:316** |

**Duplicates drove most removals.** The same easy facts had piled up across the bank long before this review: the Red Sea, Everest, the first Moon landing, Edison's bulb, Einstein's relativity. The reasons break down as follows.

| Reason code | What it means | Removed |
|---|---|---|
| duplicate | Same fact already asked elsewhere in the bank | 242 |
| too_easy | Below the 100-point bar: the answer is in the question, or nobody could miss it | 92 |
| bad_true_false | A statement that does not work as true/false (see below) | 48 |
| too_obscure | Expert detail that ordinary players could only guess | 26 |
| off_topic | Belongs in a different category | 23 |
| ambiguous | More than one defensible answer | 14 |
| other | Over-concentration on one film, or politically sensitive | 6 |
| wrong | Wrong and not fixable | 2 |
| time_sensitive | Answer keeps changing and cannot be dated | 1 |

**A final pass caught what single reviewers could not.** Because each reviewer removed "their" copy of a shared fact, some facts were removed everywhere. The coordinator restored seven such facts once each: Mammoth Cave in Where is it?, the largest continent in Geography, Gagarin in Contemporary history, Armstrong and Sputnik in Astronomy, Einstein's special relativity in Inventors, and the salmon question in General science (re-rated from 500 to 300). The coordinator also dropped five duplicates that had survived in two places: the Red Sea question in Countries of the world, Bell's telephone patent in General knowledge, and three new additions (the Bering Strait, the first Emirati astronaut, and an al-Mutanabbi verse). After the report's first draft, the OPEC founding question (Q0002388) was also restored, because the question it had been removed in favour of had meanwhile been rewritten to ask about OPEC's headquarters. On a final read of all 35 new 100-point true/false statements, two were dropped as below the bar ("a millennium is 100 years" and "fire needs oxygen to keep burning"); this leaves General science and General knowledge with 2 rather than 3 easy true/false, and every board type still builds. All new Quran and Quranic-word questions and answer changes were also re-read against the Quran text and found correct. Three facts were deliberately not restored because every copy was judged too easy: the UAE dirham, the capital of Egypt, and water boiling at 100 °C. The applied log still flags 9 pairs as possible duplicates, such as Etna and Vesuvius, which are both in Italy. These are different facts with the same answer, and they were kept.

**The checks passed, according to the coordinator.** Every change-set passes the checker script. After the changes were applied, every category can build both a 5-question and a 10-question board for every question-type setting (all types, multiple choice, true/false, text, and multiple choice plus true/false). The project's 125 tests pass. The coordinator also spot-checked a random sample of new questions and found them correct. These results come from the coordinator's run and were not re-run for this report. Group 10's reviewer (Sport, World Cup, General knowledge) was cut off by a usage limit after finishing its changes but before writing notes, so that group is summarised from its change-set alone.

## Few answers were wrong; out-of-date facts and giveaways were the real errors

The reviewers found the answer keys mostly sound. Group 1 reports that "no existing correct answer was wrong", and group 5 says the same of history and disasters. Only **two questions were removed as plainly wrong**. One said the Abu Dhabi Film Festival "is held", but the festival ended in 2015 ([Al-Monitor](https://www.al-monitor.com/originals/2015/05/gulf-uae-abu-dhabi-film-festival-cancelled-adff-dfi-cinema.html)). The other named Klose as the all-time World Cup top scorer, which stopped being true in 2026. The larger problems were facts that changed after the questions were written, explanations that taught something false, and wording that allowed a second correct answer.

**Facts that changed since the questions were written**

| Topic (category) | What the bank said | What it says now | Source |
|---|---|---|---|
| 2026 World Cup (World Cup, Sport) | Questions dated "until 2022/2023"; one listed Spain among teams with two titles | Spain won the 2026 final 1–0 against Argentina. Brazil's 5 titles, Argentina's 7 finals, Germany and Argentina's 4 lost finals each, and Europe's 13 titles to South America's 10 are now dated "to the end of the 2026 World Cup". Spain was swapped out of the "won twice" options | [NPR](https://www.npr.org/2026/07/19/nx-s1-5899071/2026-world-cup-fifa-argentina-spain-final-championship), [Wikipedia](https://en.wikipedia.org/wiki/2026_FIFA_World_Cup) |
| All-time World Cup top scorer | Klose, 16 goals | Mbappé, 22 goals (10 of them in 2026) | [Guinness World Records](https://www.guinnessworldrecords.com/news/2026/7/fifa-world-cup-2026-biggest-and-best-records-broken-as-spain-defeat-argentina) |
| Euro area (World economy) | "The currency of EU countries" | "Most EU countries": Bulgaria joined on 1 January 2026 as the 21st of 27. A new False statement says Romania joined | [ECB](https://www.ecb.europa.eu/press/pr/date/2026/html/ecb.pr260101~c830245e42.en.html) |
| Dakar quads (Quads and bikes) | The rally "includes bike and quad classes" | The quad class was dropped from 2025, so the question is now dated 2020–2026. Saudi Arabia hosted the 2026 event | [RideApart](https://www.rideapart.com/news/717895/dakar-atv-ban-quad/), [FIA](https://www.fia.com/news/record-equalling-al-attiyah-earns-his-sixth-dakar-victory-maiden-success-dacia-sandriders-and) |
| Denali (Where is it?) | "Denali (formerly McKinley)" | The US federal name went back to Mount McKinley in 2025, so the wording is now neutral | [USGS](https://www.usgs.gov/news/featured-story/old-name-officially-returns-nations-highest-peak) |
| Zayed National Museum (UAE history) | Rated 500, undated | Opened 3 December 2025. Now dated and rated 200 | [Abu Dhabi Media Office](https://www.mediaoffice.abudhabi/en/arts-culture/zayed-national-museum-opens-to-the-public-in-saadiyat-cultural-district/) |
| Sheikh Zayed Festival (UAE history) | Old name, placed in Abu Dhabi city | Current name, held at Al Wathba | [Abu Dhabi Media Office](https://www.mediaoffice.abudhabi/en/abu-dhabi-events/sheikh-zayed-festival-1/) |
| Saturn's moons (Astronomy, reported by players) | "Most moons as of 2025" | Moon counts keep changing, so the question is now tied to the March 2025 announcement of 128 new moons | [UBC](https://news.ubc.ca/2025/03/saturn-128-new-moons/) |
| Japan's islands (Countries of the world) | Old count of 6,852 | A 2023 official recount found 14,125. The statement is still True | [nippon.com](https://www.nippon.com/en/japan-data/h01615) |
| Syria's flag (Flags) | — | Three red stars since March 2025. A new False statement uses this | [Al Jazeera](https://www.aljazeera.com/program/newsfeed/2025/4/25/syrias-new-three-starred-flag-raised-at-un) |
| El Salvador bitcoin (World economy) | Legal tender since 2021 | The question stays tied to 2021. The explanation now notes that a 2025 change made accepting bitcoin voluntary | [The Block / Reuters](https://www.theblock.co/amp/post/337885/el-salvador-passes-bill-to-revise-bitcoin-adoption-strategy-per-imf-deal-reuters) |

**Errors inside questions or explanations**

| Topic (category) | Error | Fix | Source |
|---|---|---|---|
| Verse quotation (Quranic words) | Quoted as «فَاهْجُرِ الرِّجْزَ» | The Quran reads «وَالرُّجْزَ فَاهْجُرْ» (al-Muddaththir 5) | [quran.com](https://quran.com/74/5) |
| Number of verses (Holy Quran) | 6,236 given as the only count | True under the Kufan count used in the Hafs mushaf, which the question now names | [alquran.cloud](https://api.alquran.cloud/v1/meta) |
| Surah without the letter meem (Holy Quran, reported by players) | Al-Kawthar is right only if the basmala is excluded | Qualifier added, and the duplicate removed | [quran.com](https://quran.com/108) |
| Yarmouk (Islamic history) | "Ended Byzantine presence in the Levant for good" | Now asks which battle was the decisive victory of 636 | [Wikipedia](https://en.wikipedia.org/wiki/Battle_of_the_Yarmuk) |
| Russian Revolution (Contemporary history) | The Bolsheviks "toppled the Tsar" | That was the February Revolution. The October Revolution overthrew the Provisional Government | [Britannica](https://www.britannica.com/event/Russian-Revolution) |
| Mosasaurus (Jurassic Park) | Called a dinosaur | A marine reptile | [Wikipedia](https://en.wikipedia.org/wiki/Jurassic_World) |
| Kangaroo (Countries of the world) | "On Australia's flag" | On the coat of arms | [Wikipedia](https://en.wikipedia.org/wiki/Coat_of_arms_of_Australia) |
| Baalbek (Geography) | A "Temple of the Sun" | The temples are to Jupiter and Bacchus | [Wikipedia](https://en.wikipedia.org/wiki/Baalbek) |
| Great white shark (Animal world) | "A warm-water fish" | It keeps only some body parts warm | [ReefQuest](https://www.elasmo-research.org/education/white_shark/p_body_temp.htm) |
| Hilbert's problems (Mathematics) | Presented all 23 in Paris in 1900 | Presented 10 in the talk and published all 23 the same year | [MacTutor](https://mathshistory.st-andrews.ac.uk/Extras/Hilbert_Problems/) |
| Rutherford (Inventors) | Found the proton through scattering experiments | Found it by bombarding nitrogen, 1917–1919 | [Britannica](https://www.britannica.com/science/proton-subatomic-particle) |
| Lotus (Cars) | Founded in 1948 | The first car was built in 1948; the company was formed in 1952 | [Wikipedia](https://en.wikipedia.org/wiki/Lotus_Cars) |
| Neptune's colour (Astronomy) | "Green" offered as a wrong option | A 2024 re-analysis shows Neptune is pale greenish-blue, so the option was replaced | [University of Oxford](https://www.ox.ac.uk/news/2024-01-05-new-images-reveal-what-neptune-and-uranus-really-look-0) |
| Starbucks (Global brands) | First store "in" Pike Place Market | It was near the market and moved there in 1976 | [Wikipedia](https://en.wikipedia.org/wiki/Original_Starbucks) |

**Giveaways were the most common wording fault.** Dozens of questions contained their own answer or the answer to another question in the same category. One question asked what ABS stands for while using the word "anti-lock". One gave 29 February away by describing "a day that exists only in leap years". The Bam earthquake question named Bam. A tennis question mentioned "Wimbledon 8 times". Several explanations also claimed things the sources do not support, and these were softened or dated. Examples are Jabir ibn Hayyan as "the" father of chemistry, penicillin as the "first" antibiotic, and Columbus "discovering" America.

**All 26 questions flagged by players were dealt with: 11 removed and 15 edited.** Some flags led to fixes. The Turkey flag question now accepts common variants of the answer, such as «هلال ونجمة». "Al Ain Zoo is in Abu Dhabi" was removed, because it is true of the emirate and false of the city. "All seven emirates border Oman" was removed: it hinges on exclaves and had a wrong explanation. Other flags were checked and the answer kept. The meaning of «الفتنة» in «وَالْفِتْنَةُ أَكْبَرُ مِنَ الْقَتْلِ» stays as it is, because al-Tabari, Ibn Kathir and al-Muyassar support it even though it differs from the popular reading.

**The 2026 World Cup facts are sourced, and the key ones were re-checked independently.** In the World Cup and Sport categories, 15 new questions and 14 edited ones now mention 2026, most of them built on the tournament's results. The new ones cover the winner (Spain, with Ferran Torres scoring the only goal in the final), the 48-team format, Morocco reaching the quarter-finals ([WTOP](https://wtop.com/sports/2026/07/morocco-again-knocked-out-of-world-cup-by-france-2-0-this-time-in-the-quarterfinals/)), Ronaldo scoring at a sixth World Cup ([Guinness](https://www.guinnessworldrecords.com/news/2026/7/fifa-world-cup-2026-biggest-and-best-records-broken-as-spain-defeat-argentina)), Cape Verde becoming the smallest nation to reach the knockout stage ([Sports Illustrated](https://www.si.com/onsi/athlete-lifestyle/every-record-broken-at-the-2026-fifa-world-cup)), and Luis de la Fuente as the oldest winning coach ([FIFA](https://inside.fifa.com/en/news/spain-unprecedented-global-double-new-milestones-historic-world-cup-2026)). Each cites a news or official source. The coordinator re-checked the most important and most surprising of them against separate sources: Spain beat Argentina 1–0 after extra time with Ferran Torres scoring ([ESPN](https://www.espn.com/soccer/story/_/id/49402253/world-cup-spain-win-lionel-messi-argentina-reaction-analysis-ferran-torres)); England beat France 6–4 for third place ([ITV](https://www.itv.com/news/2026-07-18/england-v-france-world-cup-third-place-play-off-kick-off-time-latest-updates)); Rodri won the Golden Ball, Mbappé his second Golden Boot with 10 goals, and Unai Simón the Golden Glove with 7 clean sheets ([Irish Times](https://www.irishtimes.com/sport/soccer/2026/07/20/rodri-wins-world-cup-golden-ball-as-kylian-mbappe-wins-second-golden-boot/), [Al Jazeera](https://www.aljazeera.com/sports/2026/7/20/mbappe-takes-home-second-golden-boot-spain-sweeps-world-cup-awards)). All matched. The remaining record-type claims (Ronaldo's six tournaments, Messi's 34 matches, de la Fuente's age, Cape Verde) rest on the reviewer's sources only. More generally, 520 of the 668 new questions carry a web link and 114 are marked "common knowledge". Groups 3, 4, 5 and 7 each say some links were written from an article's title without being opened, so a few links may point to the wrong page even where the fact itself was checked.

## Gulf common knowledge got cheaper while new questions filled the hard end

Re-rating mostly moved questions down. Of the 697 point changes, **439 made a question cheaper and 258 made it dearer**, and 122 moved two or more levels. The most common moves were 300 → 200 (126 questions), 200 → 100 (98) and 400 → 300 (90). The pattern was the same in almost every group: the bank had over-rated what any Gulf adult knows and under-rated foreign or specialist detail. Mada'in Salih fell from 500 to 200, Saudi Vision 2030 from 400 to 100, the Aws and Khazraj from 500 to 200, and Kennedy's Moon-goal speech from 500 to 300. In the other direction, the Samos earthquake rose from 100 to 500 and the year of the Irish famine from 100 to 400, as did fan-only details in the superhero and Jurassic Park categories.

**Yet the bank as a whole is now weighted harder.** The rules required at least two questions of every type at every level. The thin spots were almost always at 400 and 500, so **349 of the 668 new questions sit at 400–500**. Meanwhile 253 of the 454 removals came from 100–200. As a result, the share of 400- and 500-point questions rose from **about 25% to about 31%**. This does not make a game harder: a board takes questions evenly from each points level (one per level first, then round-robin), so the mix of the pool only means there is more choice at the top levels.

| Points | Before | After | | Question type | Before | After |
|---|---|---|---|---|---|---|
| 100 | 472 | 477 | | Multiple choice | 1,022 | 1,017 |
| 200 | 633 | 621 | | Text | 775 | 840 |
| 300 | 592 | 614 | | True/false | 456 | 611 |
| 400 | 362 | 476 | | | | |
| 500 | 194 | 280 | | | | |

You asked that questions not be too difficult for ordinary people. The rubric already keeps a 500 within reach of a well-read fan rather than an academic, and reviewers removed 26 questions as too obscure. Even so, the new 400s and 500s have never been played, so they are the part of the bank most worth play-testing. A few cells remain lopsided. Natural disasters has 14 text questions at 400 but only 10 questions in total at 100, because many of its old "100s" were really 400-level detail.

## True/false now appears only where True or False is the fair answer

The brief set a strict test. A true/false statement must be one declarative sentence that is plainly true or false: no opinions, no vague words, no "always/never/all" traps, and no two facts joined by "and". A False statement must change exactly one detail of a real fact, and its explanation must state the correct fact. **126 true/false questions were removed in all: 48 because they failed this test**, and the rest mainly as duplicates (52) or too easy (20). Of the removed statements 85 were True, so the removals alone did much of the rebalancing.

The failures fell into a few groups. Some were opinions: "the Treaty of Versailles was a cause of WWII". Some were vague: "Stalingrad was one of the biggest battles". Some were only partly true: "France was an Axis power", which ignores Vichy. Some depended on definitions: "Australia is both a country and a continent". Some were coin-flips: was the 1994 earthquake off Sumatra or Java? And some were absurd, such as Quranic-word statements of the type "الرحمن means the strong". Where the underlying fact was good, reviewers rewrote it instead of dropping it. A compound statement about the WTO's founding year and headquarters became one claim, "the WTO is headquartered in Vienna" (False: Geneva). A trick that relied on confusing al-Mu'tasim with al-Musta'sim became a plain True statement about the last Abbasid caliph of Baghdad. One astronomy statement that mixed up moons and rings was turned into a multiple-choice question instead. (Four text questions whose answers were hard for a host to judge also became multiple choice.)

**280 new true/false statements were added, 170 of them False.** Each follows the one-changed-detail rule. "Einstein's Nobel Prize was for relativity" is False; it was for the photoelectric effect ([Nobel Prize](https://www.nobelprize.org/prizes/physics/1921/summary/)). "A camel's hump stores water" is False; it stores fat ([Live Science](https://www.livescience.com/32366-why-do-camels-have-humps.html)). "Roland-Garros is played on grass" is False ([Britannica](https://www.britannica.com/sports/French-Open)). "The Nobel Peace Prize is presented in Stockholm" is False ([Nobel Prize](https://www.nobelprize.org/ceremonies/)). Several popular myths now appear only as False statements that correct them, such as ostriches burying their heads ([Live Science](https://www.livescience.com/animals/birds/do-ostriches-really-bury-their-heads-in-the-sand)). Every category now has at least three true/false questions at every level. Quads and bikes went from no true/false at all to 15, and Animal world from 12 True and 0 False to 8 True and 11 False. One observation of my own: a few of the 35 new 100-point statements sit close to the "too obvious" line the brief warns against, such as "the English alphabet has 24 letters" and "a millennium is 100 years". A quick look at that set is worthwhile.

## Six kinds of decision are left for you

The reviewers recorded their judgement calls in their notes. They are merged and de-duplicated below, and checked against the final bank, so items that were already fixed are left out. For example, the Mount Hermon question was rewritten in Geography, and most of the General knowledge duplicates were removed by group 10. Question ids are given so the items can be found in the files.

**Sensitive or disputed content**

| Item | What was done | Your choice |
|---|---|---|
| Khashoggi killing (Famous Arabs, Q0000655) | Removed as politically sensitive for a Gulf party game, although the fact is documented | Leave out, or restore with a neutral explanation |
| First Emirati martyr, Greater Tunb, 30 Nov 1971 (UAE history, new Q0002828) | Added, following the official Commemoration Day account ([MOHAP](https://mohap.gov.ae/en/w/commemoration-day-1)) | Keep, or remove to avoid anything touching the islands dispute |
| Israel 1948, Srebrenica, the Holodomor, Oslo (Q0001075, Q0001092, Q0001097, Q0001081) | Kept in neutral wording | Keep or remove |
| "Heart of the Quran" = Yasin, "Bride of the Quran" = al-Rahman (Q0000207, Q0000813) | Kept as "popularly called"; the explanations say the hadiths behind them are weak ([Tirmidhi 2887](https://hadithprophet.com/hadith-61090.html), [IslamQA](https://islamqa.info/ar/224418)) | Keep as they are, or remove both |
| 28 Madani surahs (Q0000809) | Kept with its qualifier (the printed Madinah mushaf), though several surahs are disputed | Keep, or remove for zero disputed content |
| Astrology in Astronomy (Q0001468, Q0001476, Q0001489, Q0001495, Q0001497, Q0001509) | 4 removed, 6 kept and labelled "in astrology", none added | Keep, move, or drop zodiac questions entirely |
| Pandemics in Natural disasters (Spanish flu, Black Death) | Added | Keep, or remove if you count only earthquakes, storms and the like |

**Removed as too easy: restore any you want back**

| Item | Category | Ids | Note |
|---|---|---|---|
| UAE currency is the dirham | UAE history, Arab countries | Q0001807, Q0001253 | Restore Q0001807 if you get non-Gulf players |
| Capital of Egypt; water boils at 100 °C | Arab countries, General knowledge, General science | Q0001248, Q0000392; Q0000730, Q0002545 | The coordinator chose not to restore these |
| Capitals of Syria, Lebanon and Saudi Arabia | Arab countries, General knowledge | Q0001260, Q0000533, Q0000079 | Amman, Khartoum, Muscat and Rabat were kept |
| Kaaba in Makkah, the Prophet's Mosque in Madinah, "Saudi Arabia is in Asia" | Arab countries | Q0002226, Q0002232, Q0001249 | |
| Giza pyramids, Great Wall, Burj Khalifa, Aswan Dam, Luxor Temple, Paris, Makkah clock tower | Where is it? | Q0000926, Q0000927, Q0000936, Q0000962, Q0000954, Q0001960, Q0002342 | 13 multiple-choice 100s remain |
| WTO and African Union (answer in the question) | World economy | Q0001413, Q0001423 | Ordinary 100-pointers in style |
| Fill-in verses: al-Ikhlas, al-Fatiha, «إنا لله وإنا إليه راجعون» | Holy Quran | Q0000681, Q0000683, Q0000725 | 16 text questions at 100 remain |
| "BMW is French"; Honda and Porsche "founded by" | Cars | Q0002372, Q0002362, Q0002374 | The brand name gives the answer |

**Removed for other reasons: could be restored or moved**

| Item | Why removed | Your choice |
|---|---|---|
| OPEC founded in Baghdad in 1960 (Contemporary history, Q0002388) | Removed as a duplicate of Q0002116, but another reviewer had already rewritten Q0002116 to ask about OPEC's Vienna headquarters | **Done:** Q0002388 has been restored |
| Jurassic Park near-duplicates: Spinosaurus causes the plane crash (Q0001194), Biosyn in the novel (Q0001021), Blue's species (Q0001019), the frilled venom-spitter (Q0001024) | Same answer as a kept question, but each tests a slightly different fact | Restore any |
| Gemma Chan as Maria Rambeau (Q0002354) and two other casting questions | Thinned because Captain Marvel had 10 questions and Shazam! had 6 | Restore if you like them |
| 14 earth-science questions (Pangaea, the Hadean eon, Snowball Earth and others) | Off-topic for Natural disasters | Move them to a science category instead of losing them |
| Ostrich call «العِرار» (Animal world, Q0001740, reported by players) | Word lore rather than animal knowledge | Move to an Arabic-language category at 500 |
| Abel Prize (Q0002516) and Wolf Prize (Q0002526) years | The year is a pure guess; Fields Medal 1936 (Q0002517) and Hilbert 1900 (Q0002527) were kept at 500 | Keep or drop the two that remain |
| Angkor Wat (Q0000938) | It overlaps flag question Q0002148; either one could go | Swap if you prefer the place question |
| Malcolm's warning (Jurassic Park, Q0001221) | Ambiguous: "tourist danger" is also a defensible answer | Restore with tighter wording if you like it |
| Name of the 2011 Japan earthquake (Q0001109), Yalta (Q0000476) | The quake has several accepted names; fixing the Yalta question would duplicate Q0000468 | Leave out unless you want to rework them |
| Last surah revealed (Holy Quran, Q0000810) | Removed because scholars disagree | Leave out |

**Variety and balance**

| Category | Pattern | Suggestion from the reviewer |
|---|---|---|
| Cars | About 30 "which brand makes model X" or brand-country questions at 100–200 | Thin further |
| Mathematics | "What number…" drills: 22 text questions at 100 and 21 at 200 | Thin for variety |
| Holy Quran | Fill-in-the-blank verses make up about 45% | Cap them, or make them a separate mode |
| Where is it? | 68 of 106 are multiple choice | Convert some to text |
| Inventors | Heavy multiple choice at 300/400 | Future additions should be text or true/false |
| World economy | 17 multiple-choice questions at 100 | Raise Q0001416 or Q0001420 to 200 |
| World economy | Q0001458 names the Federal Reserve; a new question asks for the US central bank's name | Avoid having both in one game |
| Islamic Golden Age | Two "Latin name" questions (Averroes, Albategnius) | Drop one |
| Physics | Still a strong school-kinematics flavour; the new questions add everyday physics (mirages, rainbows, boiling at altitude) | Lean future additions the same way |
| Astronomy | String theory (Q0001859) is theoretical physics, kept at 500; Q0001484 keeps the word "most" (most meteors burn up), which is accurate | Keep, or move string theory to Physics |
| Mathematics | The honeycomb-hexagon question (Q0000845) sits between maths and animals | Kept in maths |
| Contemporary history | The French Revolution (Q0001053) was kept, because Arabic usage often starts "contemporary history" in 1789 | Keep or move |
| Jurassic Park | Six questions on *Jurassic World Rebirth* (2 old, 4 new) | Reviewer kept recent-film coverage moderate on purpose |
| Holy Quran, Quranic words | Text answers are stored with full vowel marks (e.g. «تُكَذِّبَانِ»); the reviewer believes the answer checker ignores vowel marks but did not confirm it | Answer one such question without vowel marks in a test game |
| General knowledge | 43 of its 86 questions are new and its reviewer left no notes | Read through it once |

**The same fact still asked in two categories.** The reviewers flagged many same-fact pairs across categories. Most were removed by later groups, and the coordinator dropped the five clearest of the rest. A check of the final bank shows that about a dozen flagged pairs still have both questions present. They are fair questions, but a player who picks both categories in one game can meet the same fact twice. These are separate from the 9 "possible duplicate" pairs in the log, which are different facts with the same answer.

| Fact | Questions |
|---|---|
| Ottawa is Canada's capital | Q0000299 (Countries of the world), Q0002451 (Geography) |
| India became independent in 1947 | Q0002387 (Contemporary history), Q0001673 (Countries of the world) |
| Egypt spans Africa and Asia | Q0001276 (Arab countries), Q0000107 (Geography). Q0001276 still says "the only Arab country", which the Geography reviewer judged disputable because Yemen's Socotra is sometimes counted as African |
| Greenland is the largest island | Q0002027 (Geography), Q0001665 (Countries of the world) |
| Air is mostly nitrogen | Q0000736 (General science), Q0000523 (General knowledge) |
| Fleming discovered penicillin | Q0000874 (Inventors), Q0002542 (General knowledge, tests the year) |
| Everest | Q0002450 (Geography), Q0001683 (Countries of the world), Q0000924 (Where is it?) |
| First human in space | Q0002075 (Contemporary history, restored), Q0001675 (Countries of the world) |
| First modern Olympics, Athens 1896 | Q0001703 (Countries of the world), Q0002270 (Sport) |
| Most of the Amazon is in Brazil | Q0001662 (Countries of the world), Q0000944 (Where is it?) |
| Ibn Khaldun | Q0002297 (Famous Arabs), Q0000271 and Q0002421 (Islamic Golden Age) |
| The Sahara | Q0000106 (Geography, largest hot desert), Q0001304 (Arab countries, largest desert in the Arab world) |
| Toubkal | Q0001267 (Arab countries, highest peak in Morocco), Q0000552 (Geography, highest peak in the Arab world) |
| Casablanca | Q0001293 (Arab countries, Morocco's largest city), Q0000506 (General knowledge, Morocco's economic capital) |
| Ferrari, Toyota, Karl Benz | Cars Q0001333, Q0001336, Q0002057; Global brands Q0002180, Q0002185; Inventors Q0000891. Kept on purpose, because the English and Arabic audiences differ |

**Facts to re-check later**

| Item | Why |
|---|---|
| Mozambique's flag shows an AK-47 (Q0002136) | Still correct, but a proposal to remove the rifle went to parliament in November 2025 ([Club of Mozambique](https://clubofmozambique.com/news/anamola-submits-proposal-for-new-flag-of-mozambique/)) |
| The 29 World Cup and Sport questions that mention 2026 | The newest facts in the bank; worth a human read before release |
| World Cup records still dated "until 2022" (Q0000353, Q0002002, Q0002004, Q0001591, Q0001996) | The reviewer could not confirm whether 2026 changed them; update them or leave them dated |
| *Avengers: Doomsday* (out 18 December 2026) and *Spider-Man: Brand New Day* | Deliberately not used yet; sources disagreed on the Spider-Man box-office record |
| Nigeria as Africa's most populous country (Q0001689), Russia's forest area (Q0001700), Spain's olive output (Q0001670) | Stable rankings, but rankings all the same |

## Commit, then re-apply on fresh live files before merging

Nothing has been committed or pushed. The changed files are the 31 `contents/questions/*.json` files on the branch `claude/question-database-review-491ce3`. These files are the question bank itself: the app uses its JSON backend by default, and there is no separate production database. The complication is that the live game keeps committing "Sync app data" changes (play counts) to these same files on Avirta-1. As of the last fetch, Avirta-1 had not moved past this branch's starting point, but it will. A normal merge may then conflict in all 31 files. The merge script avoids this. It matches every edit and removal by question id, gives new questions ids from Q0002590 upward, and never touches play counts. **Do not run it on files that already contain the changes.** It has no guard against repeat additions. A dry run on the current files confirms it would take the bank from 2,467 to 3,135 questions, adding the 668 new questions a second time, and report no errors. Always start from fresh copies of the live files.

**Put your decisions into the change-sets, not the question files.** Restoring the live files in step 3 wipes any hand edits made to `contents/questions/` before it. To bring back a removed question, delete its entry from the `remove` list of the right `group_N_changes.json`. To drop a new question, delete its entry from the `add` list. Alternatively, make your changes by hand after step 3. Note that new ids are handed out in order when the script runs, so dropping an added question shifts the ids of every new question after it. The new-question ids in this report, such as Q0002828, would then no longer match.

| Step | What to do | Why |
|---|---|---|
| 1. Review | Make the decisions above, read the 2026 World Cup questions and General knowledge, and play-test a few 400/500 boards | These are the least-tested parts |
| 2. Keep the working files | Commit or copy `research_notes/Avirta question bank review/`. It is untracked and holds the ten change-sets, the merge and checker scripts, and the applied log | The re-run needs them, and an untracked folder in a worktree can be lost |
| 3. Refresh from live | Fetch, restore the question files from Avirta-1, then run the merge script, with a dry run first | Picks up the latest play counts and avoids merge conflicts |
| 4. Check | Run the 125 tests with the project's own `.venv` (in the main Avirta folder), not the system Python | The system Python has Werkzeug 3, which breaks Flask 2.3's test client; the merge script also refuses to write if any category cannot build a board |
| 5. Commit and merge | Commit on the review branch, then merge into Avirta-1 | Merging deploys the game |
| 6. Watch | Follow player reports on the new questions for the first weeks | New questions have no play history yet |

Run step 3 from the worktree folder. The script's folder paths are written into it, so it must be run from this worktree or edited first. It also overwrites `applied_changes_log.json`, so keep a copy if you want the current one. The commands below are for PowerShell; the project's Python lives three folders up, in the main Avirta folder.

```
git fetch origin
git checkout origin/Avirta-1 -- contents/questions/
..\..\..\.venv\Scripts\python.exe "research_notes\Avirta question bank review\apply_changesets.py" --dry-run
..\..\..\.venv\Scripts\python.exe "research_notes\Avirta question bank review\apply_changesets.py"
..\..\..\.venv\Scripts\python.exe -m pytest
```

The dry run should report 2,253 → 2,467 (plus any questions added on the live site since), 454 removed, and "0 errors".

If the live bank gains new questions before you re-run, the new ids shift upward but stay unique. Any edited or removed id missing from the live files is skipped and listed in the log rather than failing.

## Conclusion

The bank was more accurate than tidy. The real risks were redundancy and age, not wrong answers. A bank built category by category piles up the same famous facts in different places, and a single fact like the 2026 World Cup result can quietly make several questions wrong at once. So keep the dated wording the reviewers introduced ("until the end of the 2026 World Cup", "in March 2025"), and plan a short re-check after each big event: a World Cup, a Dakar, a euro-area entry, a superhero release. That is cheaper than another full review.

After the duplicate clean-up, the true/false overhaul is the change players will feel most. It flipped the answer key from mostly True to slightly more False, and true/false is now about a quarter of all questions. The new questions were written to fill gaps rather than to match how hard the old ones were, so the bank is now weighted toward harder questions. Players will notice this sooner than any single correction, which is why play-testing the new 400- and 500-point questions matters more than re-reading the edits.
