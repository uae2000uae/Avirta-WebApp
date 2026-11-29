# Group 4 review notes: دول_العالم, دول_عربية, تاريخ_الإمارات, مشاهير_عرب

Change-set: `group_4_changes.json` (same folder). Validator result: **0 errors, 0 warnings. reviewed 242/242, edits 120, removals 38, additions 74.**

## Counts per category

| Category | Before | Edited | Removed (by reason) | Added (MC / TF / text) | New TF that are False | After |
|---|---|---|---|---|---|---|
| دول_العالم | 61 | 32 | 6 (duplicate 4, too_easy 1, too_obscure 1) | 17 (4 / 7 / 6) | 5 of 7 | 72 |
| دول_عربية | 63 | 34 | 11 (too_easy 8, duplicate 2, bad_true_false 1) | 17 (5 / 8 / 4) | 5 of 8 | 69 |
| تاريخ_الإمارات | 46 | 25 | 14 (too_easy 5, duplicate 3, bad_true_false 2, ambiguous 2, wrong 1, other 1) | 22 (5 / 9 / 8) | 6 of 9 | 54 |
| مشاهير_عرب | 72 | 29 | 7 (too_obscure 3, duplicate 1, ambiguous 1, off_topic 1, other 1) | 18 (6 / 8 / 4) | 5 of 8 | 83 |

After the change-set, every category has at least 2 questions in every type × points cell and at least 3 true/false at every points level. Many edits only change `points`: the bank over-rated common Gulf knowledge (UAE basics, Gulf capitals, famous nicknames) and under-rated a few niche items.

## Most important factual corrections

- **Q0001826 (UAE): removed, `wrong`.** It said the Abu Dhabi Film Festival "is held". The festival was discontinued in May 2015 after eight editions ([Al-Monitor](https://www.al-monitor.com/originals/2015/05/gulf-uae-abu-dhabi-film-festival-cancelled-adff-dfi-cinema.html)).
- **Q0001828 (UAE): updated.** Zayed National Museum opened on 3 December 2025 ([Abu Dhabi Media Office](https://www.mediaoffice.abudhabi/en/arts-culture/zayed-national-museum-opens-to-the-public-in-saadiyat-cultural-district/)). The question is now dated and moved from 500 to 200.
- **Q0001808 (UAE): renamed.** The festival is now called "مهرجان الشيخ زايد" (formerly "…التراثي") and is held at Al Wathba, not in Abu Dhabi city ([Abu Dhabi Media Office](https://www.mediaoffice.abudhabi/en/abu-dhabi-events/sheikh-zayed-festival-1/)).
- **Q0000367 (UAE): explanation.** Jebel Jais's summit (about 1,934 m) is on the Omani side; the UAE's high point on the mountain is about 1,892 m ([Wikipedia](https://en.wikipedia.org/wiki/Jebel_Jais)). The UAE ministry still calls it the UAE's highest mountain, so the answer is unchanged.
- **Q0001820 (UAE): rewritten.** The vague "constitution" question now asks when the 1971 provisional constitution became permanent: 1996 ([u.ae](https://u.ae/en/about-the-uae/the-constitution-of-the-uae)).
- **Q0001677 (World): explanation was wrong.** The kangaroo is on Australia's coat of arms, not its flag.
- **Q0000298 (World): updated.** Japan's 2023 official recount found 14,125 islands; the old figure was 6,852 ([nippon.com](https://www.nippon.com/en/japan-data/h01615)). The statement stays True.
- **Q0001697 (World): dated.** Pew's 2020 figures are Indonesia about 239 M Muslims and Pakistan about 227 M, and Pakistan is projected to overtake ([Pew](https://www.pewresearch.org/religion/2025/06/09/muslim-population-change/)).
- **Q0000300 (World): rewritten.** It now asks which country overtook China in 2023 (India, per UN estimates), instead of the confusing "حتى عام 2020".
- **Q0001302 (Arab): explanation.** It called Cyrene/Shahhat Roman; it was a Greek foundation (7th century BC), later Roman.
- **Q0001291 (Arab): fixed two errors.** The Qalamoun mountains straddle the Syria–Lebanon border, so the Lebanon option was a second defensible answer; it was replaced. The explanation also wrongly placed the range in central Syria.
- **Q0001666 (World): reworded.** "Switzerland fought no war since 1815" conflicts with the 1847 Swiss civil war. The question now asks about the neutrality recognised in 1815.
- **Q0000672 (Famous): date corrected.** The nomination of *Hors-la-loi* was at the 2011 ceremony, not "in 2010", and Bouchareb had earlier nominations.
- **Q0000654 (Famous): disambiguated.** "The Tunisian swimmer with Olympic medals" now has two answers since Ahmed Hafnaoui's gold at Tokyo 2020, so the question names Beijing 2008 and the 1500 m freestyle.
- **Invented or wrong distractors replaced:**
  - Q0001667: Indira Gandhi and made-up names.
  - Q0000661: Malek Jaziri, a man, among women players.
  - Q0000659 and Q0000654: invented names.
  - Q0000652: "كاظم السعدي".
  - Q0001267: a town and a mountain range given as peaks.
- **New UAE add, checked:** the anthem lyrics were written in **1986**, not 1996 ([Gulf News](https://gulfnews.com/uae/watch-dr-arif-al-sheikh-the-man-who-penned-uae-national-anthems-lyrics-1.84049459)).

## Removals I hesitated over

- **Arab capitals and holy sites removed as `too_easy`:** Cairo (Q0001248), Damascus (Q0001260), Beirut (Q0000533), the Kaaba in Makkah (Q0002226), the Prophet's Mosque in Madinah (Q0002232) and "Saudi Arabia is in Asia" (Q0001249). I judged them below 100 for an Arab audience. Amman, Khartoum, Muscat and Rabat were kept as ordinary 100–200 questions.
- **UAE dirham removed in both places:** Q0001807 as too easy, and Q0001253 as its duplicate. If the owner wants one "currency of the UAE" question for non-Gulf players, restore Q0001807.
- **Q0000655 (Khashoggi killing): removed as `other`.** The fact is documented, but it is politically sensitive for a Gulf party game. **Owner to decide**; if restored, make the explanation neutral.
- **Q0001669 (Spanish constitution TF): removed.** It is basically "Spanish is Spain's official language" wrapped in legal wording.
- **Q0000369 (all emirates border Oman): removed.** I could not verify the exact list of emirates with an Oman border (Umm Al Quwain seems to have none) well enough to rebuild it as a multiple-choice question.

## Cross-category duplicates kept (coordinator/owner should keep only one)

I removed only within-group duplicates and the near-identical Q0001685. Each pair below is the same fact in two categories; the first id is in my group.

| My id | Twin in another category | Fact |
|---|---|---|
| Q0000299 | Q0002451 (جغرافيا) | Ottawa is Canada's capital |
| Q0000307 | Q0000555 (جغرافيا), Q0000516 (معلومات_عامة) | The Red Sea separates Arabia and Africa |
| Q0001683 | Q0000924 (أين_يقع) | Everest is in Nepal |
| Q0001662 | Q0000944 (أين_يقع) | Most of the Amazon is in Brazil |
| Q0001675 | Q0002075 (التاريخ_المعاصر), Q0001515 | First human in space |
| Q0001665 | Q0002027 (جغرافيا) | Greenland is the largest island |
| Q0001703 | Q0002270 (رياضة) | First modern Olympics, 1896 |
| Q0001677 | Q0002028 (جغرافيا) | Kangaroo and Australia |
| Q0002228 | Q0000110 (جغرافيا) | Strait of Gibraltar |
| Q0001267 | Q0000959 (أين_يقع) | Toubkal is in Morocco |
| Q0001268 | Q0000965 (أين_يقع) | Petra is in Jordan |
| Q0001276 | Q0000107 (جغرافيا) | Egypt spans two continents |
| Q0001298 | Q0000100 (تاريخ_الإسلام) | Al-Qarawiyyin is the oldest university |
| Q0001293 | Q0000506 (معلومات_عامة) | Casablanca |
| Q0000632 | Q0000521 (معلومات_عامة) | Mahfouz's Nobel |
| Q0000631 | Q0000581 (رياضة) | Salah at Liverpool since 2017 |
| Q0000657 | Q0000620 (رياضة) | Mahrez, African Player of the Year 2016 |
| Q0002297 | Q0000271 (العصر_الذهبي) | Ibn Khaldun's Muqaddimah |

Q0002301 (Taha Hussein) no longer mentions *Al-Ayyam*, so it no longer duplicates Q0000518.

## Other notes for the owner

- **Q0000536 (جغرافيا, not my group):** it places جبل الشيخ in Lebanon, but the mountain is on the Syria–Lebanon border. Worth checking.
- **New UAE add on the first Emirati martyr (Greater Tunb, 30 Nov 1971):** it follows the official UAE Commemoration Day narrative ([MOHAP](https://mohap.gov.ae/en/w/commemoration-day-1)). Remove it if the owner wants to avoid anything that touches the islands dispute.
- **Facts stable today that could change:**
  - Q0001689: Nigeria is Africa's most populous country.
  - Q0001700: Russia has the largest forest area.
  - Q0001670: Spain is the top olive producer.
  - Q0000314: cocoa ranking; this one is dated to 2022.

  The first three are stable for decades, but they are rankings worth re-checking in future reviews.
- **Sources for new questions:** they point to Britannica, Wikipedia, UNESCO or official sites. A few Wikipedia and Britannica links were written from the article title, not opened, so a link may need adjusting. The facts themselves were checked.
