# Group 5 review: التاريخ_المعاصر, الحرب_العالمية_الثانية, تاريخ_كوارث_طبيعية

Change-set: `group_5_changes.json`, in this folder. The validator's last run reported: **0 errors, 0 warnings. reviewed 211/211, edits 85, removals 61, additions 82.**

| Category | Before → after | Edited | Removed (by reason) | Added (MC / TF / text) | New T/F that are False |
|---|---|---|---|---|---|
| التاريخ_المعاصر | 83 → 88 | 36 | 25 (duplicate 24, bad_true_false 1) | 30 (11 / 12 / 7) | 7 of 12 |
| الحرب_العالمية_الثانية | 45 → 61 | 16 | 5 (duplicate 2, bad_true_false 2, too_easy 1) | 21 (11 / 7 / 3) | 4 of 7 |
| تاريخ_كوارث_طبيعية | 83 → 83 | 33 | 31 (off_topic 14, duplicate 8, too_obscure 6, ambiguous 1, bad_true_false 1, other 1) | 31 (15 / 10 / 6) | 5 of 10 |

Every type × points cell now has at least 2 questions, and every points level has at least 3 true/false questions.

## Which questions had a wrong answer, option, explanation or outdated fact?

### Takeaway
No answer key was actually wrong. The real errors were one wrong explanation, several wrong or circular answers in the disasters category, and questions that gave away their own answer.

### Cited Findings
- **Q0001085** said the Bolshevik revolution toppled the Tsar. That was the February Revolution of 1917. The October (Bolshevik) Revolution overthrew the Provisional Government, and the explanation now says so. — [Britannica](https://www.britannica.com/event/Russian-Revolution)
- **Q0001090** asked who "launched Apollo", but the programme began under Eisenhower in 1960. The question now asks who announced the Moon goal on 25 May 1961, which can only be Kennedy. — [Britannica](https://www.britannica.com/search?query=Apollo+program+Kennedy+1961)
- **Q0001107** gave the Dust Bowl as «الغبار العظيم», which is a wrong Arabic name. It was removed as a duplicate of Q0001132, which now accepts «قصعة الغبار / وعاء الغبار / Dust Bowl».
- **Q0001117:** «نهر الأصفر» corrected to «النهر الأصفر». — [Britannica](https://www.britannica.com/place/Huang-He)
- **Q0001142:** the answer «فيضانات أوروبا 2002» was circular. The question now asks which river flooded Dresden, and the answer is «نهر إلبه».
- **Q0001148 and Q0001120:** Q0001148's answer «زلزال كويتا» was printed in the question. Q0001120's wording ("a day that exists only in leap years") gave away 29 February. Both now ask for something else: the city (كويتا) and the year (1960).
- **Q0001104:** the question named Lisbon and asked for its country. It now asks for the city. — [Britannica](https://www.britannica.com/event/Lisbon-earthquake-of-1755)
- **Q0001128:** the explanation said 9.0. USGS lists the 2011 Tōhoku earthquake at 9.1, while the Japan Meteorological Agency uses 9.0, so it now says "about 9". — [USGS 20 largest](https://www.usgs.gov/programs/earthquake-hazards/science/20-largest-earthquakes-world)
- **Valdivia 1960 (M9.5) is still the strongest earthquake recorded**, so Q0002469 stays as it is. The new Alaska 1964 M9.2 item also checks out. — [USGS](https://www.usgs.gov/programs/earthquake-hazards/science/20-largest-earthquakes-world)
- **Death tolls taken out of the question text:** Q0001124 (the 2003 heat wave) and Q0002475 (Cyclone Nargis). Tolls that remain in explanations are hedged.
- **Facts checked on the web for the new questions:**
  - Jeddah floods, 25 November 2009. — [Wikipedia](https://en.wikipedia.org/wiki/2009_Jeddah_floods)
  - Cyclone Shaheen reached Oman on 3 October 2021. — [Wikipedia](https://en.wikipedia.org/wiki/Cyclone_Shaheen)
  - Cairo/Dahshur earthquake, 12 October 1992, M5.8. — [USGS](https://www.usgs.gov/publications/october-12-1992-dahshur-egypt-earthquake)
  - Aleppo earthquake, October 1138. — [Britannica](https://www.britannica.com/event/Aleppo-earthquake-of-1138)
  - El Asnam (now Chlef), Algeria, 10 October 1980. — [Wikipedia](https://en.wikipedia.org/wiki/1980_El_Asnam_earthquake)
  - Palu, on Sulawesi rather than Java, 28 September 2018, M7.5. — [USGS](https://earthquake.usgs.gov/earthquakes/eventpage/us1000h3p4)

### Inferences
- I left out every magnitude that sources disagree on (Sichuan 7.9/8.0, El Asnam 7.1/7.3).

### Gaps
- Most source links are Britannica topic or search URLs. Not every topic page was opened. The facts behind them are standard reference facts; the web-checked ones are listed above.

## Which questions were rated at the wrong difficulty?

### Takeaway
Many 400/500 questions were famous facts and were moved down. Many 100s in the disasters category were really 400–500 detail and were moved up.

### Cited Findings
- **Moved down:**
  - Q0001092 Srebrenica (500 → 300)
  - Q0001090 Kennedy (500 → 300)
  - Q0000255 ANC (500 → 300)
  - Q0000472 Churchill (400 → 200)
  - Q0001075 Israel 1948 (300 → 200, well known to Arab players)
  - Q0000251 Desert Storm (300 → 200)
  - Q0001081 Oslo (400 → 300)
- **Moved up:**
  - Q0001140 Samos (100 → 500)
  - Q0001121 Irish famine year (100 → 400)
  - Q0001130 Tangshan, Q0001110 Bhola, Q0001132 Dust Bowl (→ 400)
  - Q0001119 Mexico month, Q0001135 Spitak year (→ 500)
  - Q0002079 Fukuyama (400 → 500)
  - Q0000478 Reims (400 → 500)

### Gaps
- The disasters text 400 cell is crowded (14), because many old 100/200 questions were really 400-level. The 100-point bucket there is thin: 10 questions in all.

## Which questions were too easy, ambiguous, time-sensitive, duplicated or bad as true/false?

### Takeaway
Duplicates were the biggest problem. Contemporary history held about 20 internal repeats and WWII facts that belong in the WWII category. The disasters category was 20% earth science (Pangaea, the Hadean eon, coal, the Moon, Snowball Earth), not disasters.

### Cited Findings
- **Bad true/false:**
  - Q0000253 says the Versailles treaty was a cause of WWII (an opinion).
  - Q0000460 says Stalingrad was "one of the biggest" battles (vague).
  - Q0000469 says France was an Axis power. This is partly true because of Vichy.
  - Q0002477 asks whether the 1994 earthquake was off Sumatra or Java, which everyone would have to guess.
- **Reported by players:**
  - Q0001118 (1888 blizzard) removed as too_obscure. The answer is a generic name that can be guessed.
  - Q0001145 (Bam) removed because the question contains the answer, and fixing it would duplicate Q0002465.
- **Questions that gave away a sibling's answer, fixed by edit or removal:**
  - Q0002076/Q0001089 (1956), Q0002083/Q0002387 (1947), Q0001096/Q0001058 (1979), Q0001077/Q0001052 (1991)
  - Q0001134/Q0002468 (Pinatubo), Q0001138/Q0001146 (Santorini), Q0002400/Q0002161 (Yamamoto)
- **Cross-category duplicates.** Rule used: keep the fact where it is core to my category, remove it where it is not.
  - **Removed here:**
    - Edison: Q0001073 duplicates Q0000758, Q0000871 and Q0000481
    - Lehman: Q0001083 duplicates Q0001452
    - OPEC: Q0002388 duplicates Q0002116
    - Gagarin: Q0002075 duplicates Q0001515
    - Armstrong: Q0002082 duplicates Q0001494
  - **Kept here, the other copy is the owner's call:**
    - UN 1945: Q0000244 and Q0000504 (معلومات_عامة)
    - Berlin Wall 1989: Q0000238 and Q0002548 (معلومات_عامة)
    - India 1947: Q0002387 and Q0001673 (دول_العالم)

### Inferences
- Within my group, WWII facts were kept in الحرب_العالمية_الثانية. The copies in التاريخ_المعاصر were removed: Pearl Harbor, Hitler, Hiroshima, Churchill (whose better wording was moved into Q0000472) and El Alamein.

### Gaps
- Some siblings in the WWII category still hint at each other, and I accepted this. Roosevelt is named in the Yalta, Tehran and Atlantic Charter questions, which hints at Q0000467. Q0001100 (Dayton) mentions the Bosnian war, which hints at Q0001092.

## What new questions fill the thin cells?

### Takeaway
82 new questions: 30 in contemporary history, 21 in WWII and 31 in disasters. The missing 400/500 cells are filled, and true/false now exists at every level.

### Cited Findings
- **Contemporary history:**
  - Arab-world items: the October War, the United Arab Republic, Taif, Naguib, Farouk, Gaddafi 1969, Boutros-Ghali.
  - Cold War items: NATO 1949, Prague 1968, Bay of Pigs, Afghanistan 1989, Hong Kong 1997, the Iron Curtain, the Marshall Plan.
  - Decolonisation: Sukarno, Ho Chi Minh, Bangladesh, Mandela 1990.
- **WWII:** Manhattan Project, Enigma, Enola Gay, Iwo Jima, the Atlantic Charter, Pétain, the Bulge, Nuremberg, Blitzkrieg, Dönitz, Italy's 1943 armistice, the USSR's August 1945 declaration of war on Japan.
- **Disasters:**
  - Gulf and Arab items: Cyclone Gonu 2007, Shaheen 2021, Jeddah 2009, Cairo 1992, El Asnam 1980, Aleppo 1138.
  - Hurricanes and cyclones: Sandy, Harvey, Maria, Dorian, Tracy.
  - Earthquakes and volcanoes: Christchurch, Gujarat, Sichuan, L'Aquila, Amatrice, İzmit, Palu, Alaska 1964, Hunga Tonga, Toba, Herculaneum.
  - Other events: Tunguska, Lake Nyos, Idai, the Black Summer fires.
  - Pandemics: the Spanish flu and the Black Death.
- None of the new questions is a superlative that could change over time, and none states a death toll.

### Gaps / owner decisions
1. **Disasters category scope.** I removed 14 earth-science questions as off_topic (Pangaea, Panthalassa, the Hadean eon, the Cambrian explosion, coal, the Moon's origin, Snowball Earth, the Himalayas, the Great Oxidation Event, and others). If you want to keep them, they could move to a geology or general-science category rather than be lost. I kept the real catastrophes: the dinosaur impact (Q0001152, Q0001165) and the Permian "Great Dying" (Q0001162).
2. **Pandemics.** The Spanish flu and the Black Death were added as disasters. Remove them if you count only geophysical and weather events.
3. **Sensitive but kept, in neutral wording:** Israel 1948 (Q0001075), Srebrenica (Q0001092), the Holodomor famine (Q0001097), Oslo (Q0001081).
4. **Removals I hesitated over:**
   - Q0001109 (the name of the 2011 Japan earthquake): it has several accepted names, so it was removed.
   - Q0000476 (Yalta): fixing it would duplicate Q0000468.
   - Q0001053 (the French Revolution in the 18th century): kept, since in Arabic usage "contemporary history" can start in 1789.
