# Group 2 review notes: jurassic_park, براندات_عالمية, الاقتصاد_العالمي

Change-set: `group_2_changes.json` (same folder). Validator result: **0 errors, 0 warnings. reviewed 245/245, edits 122, removals 45, additions 63.**
It was built by `jp.py`, `br.py`, `ec.py` and `build.py` in `C:\Users\shiha\AppData\Local\Temp\claude\c8339caea8a89832\bc1dfeef-4428-40fb-8936-eb2453150050\scratchpad\g2work\`. That folder is temporary; the JSON is the deliverable.

## Counts

| Category | Reviewed | Edited | Removed (by reason) | Added (TF / MC / text) | New TF that are False | Before → after |
|---|---|---|---|---|---|---|
| jurassic_park | 120 | 52 | 28 (duplicate 24, bad_true_false 3, ambiguous 1) | 29 (10 / 12 / 7) | 5 of 10 | 120 → 121 |
| براندات_عالمية | 48 | 29 | 6 (duplicate 3, too_easy 2, too_obscure 1) | 17 (8 / 4 / 5) | 5 of 8 | 48 → 59 |
| الاقتصاد_العالمي | 77 | 41 | 11 (duplicate 6, too_easy 4, too_obscure 1) | 17 (8 / 6 / 3) | 6 of 8 | 77 → 83 |

After the change-set, every (type × points) cell has at least 2 questions and every points level has at least 3 true/false questions in all three categories.

## Most important factual corrections

**Euro area (time-sensitive)**
- Bulgaria adopted the euro on 1 January 2026 and became the 21st member ([ECB press release](https://www.ecb.europa.eu/press/pr/date/2026/html/ecb.pr260101~c830245e42.en.html)).
- Q0001415 said the euro is the currency of "EU countries". It now says "most EU countries" (21 of 27).
- Q0002411 tested whether Lithuania was the "20th" member, which players could only guess. It now reads "Romania adopted the euro on 1 January 2026" (answer False; it was Bulgaria).
- No existing question counted the euro members.

**Economy**
- Q0002125, El Salvador: the 2021 legal-tender question still stands. In 2025, under its IMF deal, El Salvador amended the law so that accepting bitcoin is voluntary, and the explanation now says so ([The Block/Reuters](https://www.theblock.co/amp/post/337885/el-salvador-passes-bill-to-revise-bitcoin-adoption-strategy-per-imf-deal-reuters)). Sources disagree on whether bitcoin is still "legal tender", so the question stays tied to 2021.
- Q0001444: the explanation figure is now precise. The Norwegian fund was worth NOK 15,765 bn (more than $1.5 tn) at the end of 2023 ([NBIM](https://www.nbim.no/en/news-and-insights/the-press/press-releases/2024/annual-report-for-the-government-pension-fund-global-in-2023/)).
- Q0002410 was a compound statement (founded in 1995 and headquartered in Vienna). It is now a single statement (WTO headquarters in Vienna, answer False: Geneva).
- Q0002408 was a false statement off by one year (1993 vs 1992). It is now a name swap: Black Wednesday vs Black Monday.

**Brands**
- Q0002196, Starbucks: the first 1971 store was at 2000 Western Ave, near Pike Place Market rather than inside it, and it moved to 1912 Pike Place in 1976 ([Wikipedia](https://en.wikipedia.org/wiki/Original_Starbucks)).
- Q0002040, Samsung in 1938: shortened to "a small food-trading business". Sources differ on the exact goods: [Britannica](https://www.britannica.com/money/Samsung-Electronics) says noodles and other goods, while other accounts say dried fish.
- Q0002042, Apple: the "garage" framing is semi-legend (Wozniak has played it down), and "California" gave the answer away. The question now asks about the 1 April 1976 founding in California, with HP, Microsoft and Amazon as distractors.
- Q0002043, the cocaine in early Coca-Cola, moved from 500 to 300 points.

**Jurassic Park**
- Q0001186 called the Mosasaurus a dinosaur. It is a marine reptile.
- Q0001219: the characters escape into the ceiling crawl space, not through air ducts.
- Q0001013 is now the Montana dig-site question (Snakewater, Montana) ([jurassic-pedia](https://jurassic-pedia.com/dig-site-near-snakewater-montana-cn/)).
- Q0001035: "Rexy" is a nickname used by fans and the filmmakers, not an on-screen name, so the question was reworded.
- Q0002325 had the same fact as Q0001045 (Johnston directed JP III). It now reads "The Lost World was directed by Joe Johnston" (answer False: Spielberg).
- Facts verified for the new Rebirth questions ([Wikipedia](https://en.wikipedia.org/wiki/Jurassic_World_Rebirth)):
  - Directed by Gareth Edwards and written by David Koepp.
  - Scarlett Johansson plays Zora Bennett.
  - The island is Île Saint-Hubert, and the mutant is the Distortus rex.
  - It is the seventh film in the franchise.
- Facts verified for the new novel questions ([Wikipedia](https://en.wikipedia.org/wiki/Jurassic_Park_(novel)), [CinemaBlend](https://www.cinemablend.com/news/2551906/jurassic-park-differences-between-the-book-and-movie-adaptation)):
  - Compys kill Hammond.
  - Gennaro survives; Ed Regis is the one eaten.
  - Tim is older than Lex.

**Verified for other new questions**
- The US was the top crude producer in 2023 ([EIA](https://www.eia.gov/todayinenergy/detail.php?id=61545)).
- Germany passed Japan as the third-largest economy in 2023, so Japan was fourth in 2024.
- The Kuwaiti dinar has been pegged to a currency basket since 20 May 2007 ([CBK](https://www.cbk.gov.kw/en/cbk-news/announcements-and-press-releases/press-releases/2007/05/200705200000-the-kuwaiti-dinar-kd-re-pegged-to-a-basket-of-currencies)).
- Nescafé was launched in Switzerland on 1 April 1938.
- Pepsi began as "Brad's Drink" in 1893.
- Samsung means "three stars".
- LG was called Lucky-Goldstar before 1995.
- Jurassic Park won 3 Oscars.
- Giacchino, not Williams, scored Jurassic World. This is not used, because "composer" there is arguable.
- Dominion's sanctuary is in the Dolomites.
- Nasdaq was the second-largest exchange in 2023 (Q0001437) and Ether the second-largest crypto (Q0001448).
- In 2024 China held the largest FX reserves ($3.2 tn) and was the largest goods exporter.
- EU GDP in 2024 was about $19.4 tn.
- Film scene facts for the new JP questions were checked against [filmsite.org](https://filmsite.org/jurassicpark.html): the goat bait, the Gallimimus flock, Muldoon's "problem-solving" line, Wu's "all female" line, the Explorer tour cars and Mr. DNA. "Hold on to your butts" was checked against [Mental Floss](https://www.mentalfloss.com/entertainment/movies/story-behind-hold-your-butts-jurassic-park-samuel-l-jackson) and the gyrosphere against the [JP wiki](https://jurassicpark.fandom.com/wiki/Gyrosphere).
- **Dropped as uncertain:** a "Costa Rica filming" true/false. Some sources claim aerial shots of Isla del Coco.

## Re-rating

Many economy MC questions were spread evenly at 10 per level and were badly over-rated. Examples moved down:
- CPI, from 500 to 200.
- The OPEC description, 500 (removed).
- Nikkei and the business cycle, from 400 to 200.
- Vision 2030, from 400 to 100.
- The yuan, from 300 to 100.

The economy MC column is now heavy at 100 points (17). Owner may want to bump a few, for example Q0001416 or Q0001420, to 200.

In jurassic_park, the Camp Cretaceous questions and minor-character names went up (300–500), and headline scenes went down to 100–200.

## Removals I hesitated over
- **Jurassic Park duplicates (24).** The bank had clusters of the same fact:
  - Henry Wu ×5.
  - Dilophosaurus/Nedry ×3.
  - Eric Kirby ×3.
  - Hammond, "Life finds a way", Muldoon, Ray Arnold, Mosasaurus, San Diego, kitchen raptors, Owen/Blue: ×2 each.
  
  I kept one per cluster, usually the clearer one.
  
  Four removals share an answer with a kept question but test a slightly different fact, so the owner could restore them:
  - Q0001194 (Spinosaurus causes the plane crash).
  - Q0001021 (Biosyn in the novel, vs Dominion in Q0001046).
  - Q0001019 (Blue's species).
  - Q0001024 (the frilled, venom-spitting dinosaur).
- **Q0001221 (Malcolm's warning)** was removed as ambiguous. "Tourist danger" is also defensible.
- **Q0002197 (Amouage founder's full name)** was removed as too obscure. Q0002189 now asks the brand's country (Oman) instead of a guessable founding year.
- **Q0001413 (WTO) and Q0001423 (African Union)** were removed as too_easy, because the answer is in the question. They are ordinary 100-pointers in style, so the owner may prefer to keep them.

## For the owner to decide
- **Cross-category duplicates outside my group:**
  - التاريخ_المعاصر Q0002388 repeats "OPEC founded in Baghdad in 1960". I changed Q0002116 to OPEC's headquarters (Vienna) to avoid it.
  - التاريخ_المعاصر Q0001093 covers Maastricht 1992, so I did not add it.
  - The English `cars` category repeats some brand facts (Toyota is Japanese, the Ferrari horse, Lamborghini's tractors). I kept the Arabic Q0002185 and Q0002180 because the audiences differ, and changed Q0002433 to the Lamborghini bull logo.
- **Q0001458** (USD in 2022) names the Federal Reserve in its question, and the new MC asks for the name of the US central bank. They are different facts, but the owner may not want them in the same game.
- **Rebirth coverage:** I kept recent-film coverage moderate. There are 6 Rebirth questions in total (2 existing and 4 new).
