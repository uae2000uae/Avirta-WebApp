# Group 3 review: أين_يقع, جغرافيا, أعلام_الدول

Change-set: `group_3_changes.json` (same folder). Validator: `0 errors, 0 warnings. reviewed 238/238, edits 103, removals 42, additions 61`.

## Counts per category

| Category | Reviewed | Edited | Removed (by reason) | Added (TF / MC / text) | Before → after | All true/false after (True : False) |
|---|---|---|---|---|---|---|
| أين_يقع | 103 | 41 | 21: duplicate 13, too_easy 7, too_obscure 1 | 23: 8 (4 False) / 8 / 7 | 103 → 105 | 6 : 10 |
| جغرافيا | 83 | 37 | 20: duplicate 12, too_easy 4, bad_true_false 2, off_topic 1, ambiguous 1 | 21: 8 (5 False) / 7 / 6 | 83 → 84 | 9 : 11 |
| أعلام_الدول | 52 | 25 | 1: too_easy 1 | 17: 8 (5 False) / 4 / 5 | 52 → 68 | 7 : 10 |

**True/false balance in أين_يقع.** Most of the removed true/false statements were True, so the category leaned heavily False. To fix this:
- the new statements at 100 and 200 are True (Bali, Louvre Abu Dhabi);
- Q0002338 (Christ the Redeemer) was rewritten into its true form;
- every level now has a mix of True and False.

New multiple-choice options are shuffled with a fixed seed. The app also shuffles options when it displays them.

After the changes every (type × points) cell has at least 2 questions, and true/false has at least 3 at every level in all three categories. The thin cells were filled first: جغرافيا MC at 500 (had 0), أعلام text at 500 (had 0), and true/false at 400/500 everywhere.

Most edits change difficulty. Many Arab and Gulf landmarks were rated too high for this audience, for example Mada'in Salih at 500 went to 200 and the Maldives' ocean at 400 went to 100. Many obscure European items were rated too low, for example Lake Bled, Gulf of Gabès and Banff were raised.

## Main factual corrections (with sources)

- **Q0000953 Denali.** "Denali (formerly McKinley)" is out of date. The federal name went back to Mount McKinley in 2025, while the park is still Denali National Park. The question is now worded neutrally. [USGS](https://www.usgs.gov/news/featured-story/old-name-officially-returns-nations-highest-peak), [NPS](https://www.nps.gov/dena/learn/historyculture/denali-origins.htm)
- **Q0001324 Kyrgyzstan flag.** In December 2023 the sun's rays were made straight instead of wavy. The official count is still 40, so the answer stands and the explanation is updated. [The Diplomat](https://thediplomat.com/2024/01/kyrgyzstans-new-flag-debuts-in-bishkek), [FOTW](https://www.fotw.info/flags/kg.html)
- **Syria flag.** The March 2025 Constitutional Declaration made green-white-black with three red stars the national flag. A new false statement ("two red stars") uses this. Q0002140 still holds, because the new Syrian flag has no eagle. [Wikipedia](https://en.wikipedia.org/wiki/Flag_of_Syria), [Al Jazeera](https://www.aljazeera.com/program/newsfeed/2025/4/25/syrias-new-three-starred-flag-raised-at-un)
- **Q0000551 removed (ambiguous).** Red Sea coastline figures differ widely: Egypt is given as roughly 1,500–1,906 km, and Eritrea is longest if its islands are counted. [IndexMundi/CIA Eritrea](https://www.indexmundi.com/eritrea/coastline.html), [Global Statistics](https://www.theglobalstatistics.com/red-sea-coast-statistics/)
- **Q0002097 Darvaza.** By 2025 the fire had shrunk to a few flames and there is a plan to put it out. The question no longer depends on it still burning. [RFE/RL](https://www.rferl.org/amp/turkmenistan-gas-crater-extinguish-darvaza-fire/33637002.html)
- **Q0002011 (player-reported) Caspian.** "Largest lake" can also be read as Lake Superior, the largest freshwater lake. The question is re-scoped to "the enclosed body of water called a sea", the answer is shortened to «بحر قزوين», and alternative answers were added.
- **Q0001311 (player-reported) Turkey flag.** Equivalent answers were probably being rejected. Added «هلال ونجمة», «نجمة وهلال» and similar.
- **Q0000107.** "The only Arab country in two continents" is disputable, because Yemen's Socotra is sometimes counted as African. It is now a multiple-choice question with only African distractors.
- **Explanations fixed:**
  - Canada's colours carry no official meaning for maple or snow (Q1307).
  - Baalbek has no "Temple of the Sun"; its temples are to Jupiter and Bacchus (Q0550).
  - Serengeti National Park is entirely in Tanzania (Q1979).
  - Son Doong is the largest known cave *passage* (Q0973).
  - Elbrus is "usually counted" Europe's highest peak (Q0963).
  - The Ark story is tied to Ararat only in Jewish and Christian tradition; Islamic tradition has the Ark come to rest on al-Judi (Q0966).
  - The Bosphorus Bridge was renamed in 2016 (Q0943).
  - Sagrada Família is a basilica, and Taj Mahal is a mausoleum.
  - The Amazon "second longest" claim was dropped with Q0935.
- **Checked and unchanged:**
  - Three Gorges is still the largest hydro plant at 22.5 GW ([USGS](https://www.usgs.gov/water-science-school/science/three-gorges-dam-worlds-largest-hydroelectric-plant), [Guinness](https://www.guinnessworldrecords.com/world-records/81347-largest-hydroelectric-power-station-output)).
  - Jericho is about 250 m below sea level ([Travel Palestine](https://www.travelpalestine.ps/en/Category/14/Jericho)).

## Removals I hesitated over

- **Angkor Wat.** Q0000938 was removed because flag question Q0002148 already pairs Angkor Wat with Cambodia. The swap (keep 0938, drop 2148) is equally valid.
- **Kept one copy per pair:**
  - Aconcagua: Q0001988 kept, Q0002454 removed.
  - Baikal: Q0000931 kept, Q0002453 removed.
  - Toubkal: Q0000552 kept, Q0000959 and Q0000108 removed.
  - Wadi Rum: Q0000957 kept, Q0000547 removed.
  - Kilimanjaro: Q0000934 kept, Q0001961 and Q0002012 removed.
- **Kept true/false over multiple choice** (true/false was scarcer): Petra (kept Q2336, dropped MC Q0965) and Christ the Redeemer (kept Q2338, dropped MC Q1965).
- **Very easy Arab and Gulf landmarks removed as below 100:** Giza pyramids, Burj Khalifa, Aswan Dam, Luxor Temple, Makkah clock tower, and also Paris. أين_يقع still has 13 multiple-choice questions at 100.
- **Q0002006 removed** ("Australia is both a country and a continent"): it depends on definitions. **Q0002016 removed** (polar bear "home"): vague, and about animals rather than geography.

## For the owner and coordinator

- **Duplicates across groups.** I removed our copy in each case. If the other reviewer also removes theirs, restore ours:
  - Q0000952 ↔ Q0001685 (دول_العالم, Mammoth Cave)
  - Q0000110 ↔ Q0000315 (دول_العالم, Strait of Gibraltar)
  - Q0002005 ↔ Q0000495 (معلومات_عامة, largest continent)
- **Kept, but worth checking:**
  - Q0000530 has almost the same wording as Q0000519 (معلومات_عامة) but a different answer (Jordan vs Iraq).
  - Q0000106 (largest hot desert) has the same answer as Q0001304 (دول_عربية, largest desert in the Arab world).
- **Mozambique flag (Q0002136).** It is still correct, but in November 2025 a proposal to remove the AK-47 was submitted to parliament. Re-check if it is adopted. [Club of Mozambique](https://clubofmozambique.com/news/anamola-submits-proposal-for-new-flag-of-mozambique/)
- **أين_يقع is heavy on multiple choice** (67 of 105). Some could later be converted to text questions.
- **New-question sources are mostly English Wikipedia article URLs.** I opened the pages for the facts where a superlative or number decides the answer, and all were confirmed:
  - Lake Assal (−155 m) is the lowest point in Africa.
  - Jabal an-Nabi Shu'ayb (3,666 m) is the highest peak in the Arabian Peninsula.
  - Kazakhstan is the largest landlocked country, with Mongolia second.
  - The Congo River crosses the equator twice.
  - Switzerland and Vatican City have the only square national flags.
  - New Zealand's flag has four red stars.
  - Mozambique's flag still shows the AK-47.

  I did not open the other article pages. Their facts are textbook-level, for example the Volga, the Yangtze and Lake Victoria.
