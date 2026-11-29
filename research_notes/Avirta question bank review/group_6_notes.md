# Group 6 review — القرآن_الكريم, كلمات_قرآنية, النحو

Change-set: `group_6_changes.json` (same folder). Validator: `0 errors, 0 warnings. reviewed 242/242, edits 102, removals 52, additions 58`.

## Counts per category

| Category | Reviewed | Edited (points changed) | Removed (by reason) | Added (TF / MC / text) | New TF False | Before -> after |
|---|---|---|---|---|---|---|
| القرآن_الكريم | 98 | 39 (16) | 13: duplicate 8, too_easy 4, ambiguous 1 | 16 (8 / 4 / 4) | 5 of 8 | 98 -> 101 |
| كلمات_قرآنية | 63 | 29 (20) | 23: too_easy 13, duplicate 4, bad_true_false 3, ambiguous 2, off_topic 1 | 23 (12 / 5 / 6) | 7 of 12 | 63 -> 63 |
| النحو | 81 | 34 (17) | 16: duplicate 12, too_easy 3, bad_true_false 1 | 19 (7 / 6 / 6) | 5 of 7 | 81 -> 84 |

After the changes, every (type × points) cell holds at least 2 questions and every TF level at least 3. Quran text-200 (20) and grammar text-100/300 (10/12) are still heavy. The thin cells were Quran TF 400/500 and MC 500, Words TF at every level, and grammar TF 200/500 and text 500. All of them are filled.

## Main factual corrections (with sources)

- **Q0000429 (verse misquoted).** The question quoted «فَاهْجُرِ الرِّجْزَ». The Quran reads «وَالرُّجْزَ فَاهْجُرْ» (المدثر: 5). Fixed. — [quran.com 74:5](https://quran.com/74/5)
- **Q0000184.** The option «العمران» was misspelt; it now reads «آل عمران».
- **Q0000822 / Q0000181 (reported).** "The surah without the letter meem" is الكوثر only if the basmala (بسم/الرحمن/الرحيم) is excluded. I added the qualifier to Q0000822 and removed the duplicate Q0000181. I checked every short surah: الإخلاص has «الصمد/لم», so it does contain meem. — [quran.com 108](https://quran.com/108)
- **Q0000835.** 6236 verses is true only under the Kufan count (حفص عن عاصم). The question now names the count, and 6666 (a common myth) replaces an invented distractor. — [alquran.cloud meta](https://api.alquran.cloud/v1/meta)
- **Q0000207 (قلب القرآن = يس) and Q0000813 (عروس القرآن = الرحمن).** Both labels come from weak hadiths. Tirmidhi 2887 has an unknown narrator, as Tirmidhi says himself; the Bayhaqi narration is graded ضعيف/منكر. Both are kept as "اشتُهر/تُلقّب" questions, and the explanation now states the weakness. The old Q0000207 explanation gave an invented reason. — [hadithprophet (Tirmidhi 2887)](https://hadithprophet.com/hadith-61090.html), [islamqa 224418](https://islamqa.info/ar/224418)
- **Q0000807.** Every one of المجادلة's 22 verses contains «الله», which I checked verse by verse. I moved it 200 -> 400. — [alquran.cloud 58](https://api.alquran.cloud/v1/surah/58)
- **Q0000424 (الملأ).** The old wording "الجماعة أو القوم" was only partly true. The tafsir meaning is the chiefs and notables (al-Muyassar 7:60: «سادتهم وكبراؤهم»). — [Muyassar 7:60](https://api.quran.com/api/v4/tafsirs/16/by_ayah/7:60)
- **Q0000443 (البأساء).** The old statement "الشدة والكرب" was vague. It is now one swapped detail: البأساء = الفقر and الضراء = المرض (al-Muyassar 2:177), so the statement "…بالمرض" is False. — [Muyassar 2:177](https://api.quran.com/api/v4/tafsirs/16/by_ayah/2:177)
- **Q0000453 (البأس).** The word has several meanings (strength, war, punishment). It is now tied to غافر 84, where it means عذابنا. — [Muyassar 40:84](https://api.quran.com/api/v4/tafsirs/16/by_ayah/40:84)
- **Q0000390.** السموم is "الريح الحارة", not just heat. I also replaced arguable distractors: Q0000440 (حيوان), Q0000450 (جبال, which is close to a reported tafsir) and Q0000452 (absurd options).
- **Q0000438 (القدر).** Two meanings are established (الشرف and التقدير). The question now asks "which of these is a meaning", and التقدير is not among the options.
- **Q0001523 and other grammar sentences.** Vowelling fixed (أكل محمدٌ…). Q0001531 had a grading note stored as its explanation; it now has a real explanation. The explanations of Q0001568 and Q0001566 were confusing and have been rewritten.

## Reported questions — verdicts

- **Q0000181 (no meem):** removed (duplicate of Q0000822; the basmala problem is fixed there).
- **Q0000708 (خشية إملاق):** the verse text is correct (الإسراء 31). The confusion is probably with الأنعام 151 «من إملاق», which the explanation now mentions. Set to 400 with an acceptable answer.
- **Q0000419 (الفتنة أكبر من القتل):** the answer is correct per al-Tabari, Ibn Kathir and al-Muyassar (الشرك and turning believers from Islam by torture). It contradicts the popular reading "النميمة". Kept, 300.
- **Q0001538 (جمع مدرسة):** removed as too_easy (vocabulary, not grammar).
- **Q0001560 (اكتب الدرس):** "جملة فعلية" is also a correct answer. The question now says "من حيث الخبر والإنشاء".

## Removals I hesitated over

- **Fill-in-the-blank verses Q0000681 (الإخلاص), Q0000683 (الفاتحة) and Q0000725 (إنا لله وإنا إليه راجعون):** removed as below the 100 bar, since nobody can miss them. 16 text-100 Quran questions remain.
- **Q0000810 (النصر is the last surah revealed, per Ibn Abbas in Muslim):** true as qualified, but the topic is disputed (براءة and others), so it is removed under the brief's "avoid scholarly disagreement" rule.
- **Q0000179 (العصر is not the shortest surah):** removed as a duplicate of Q0000817. It is also unfair by verse count, since العصر has 3 verses like الكوثر.
- **Words:** 23 of 63 removed (37%). Most were absurd TFs (الرحمن = القوي, الظلمات = النور) or MCs with joke distractors (دفتر/ورقة/تاريخ). Replaced one-for-one with tafsir-checked items.
- **Grammar:** five questions all answered "مفعول به منصوب" in near-identical sentences, and several pairs had the same fact in TF and MC form (المثنى بالألف, الممنوع من الصرف, لم يسعَ, نون النسوة). I kept one of each.

## New questions — notes

- **Word meanings:** each one is checked against Tafsir al-Muyassar via the quran.com API (for example أبابيل = «جماعات متتابعة», سجيل = «طين متحجر», دسر = «مسامير», النمارق = «وسائد», الزرابي = «بسط», زخرف = «ذهب», القسطاس = «الميزان», كنود = «جحود», سرمد = «دائم», جاثية = «جاثمين على ركبهم», الخناس, النفاثات = «الساحرات», الأحقاف = منازل عاد). Each item's `source` holds the URL.
- **Quran facts:** checked against the alquran.cloud surah table (verse counts, juz starts: juz 3 starts at البقرة 253, juz 29 at الملك 1), the API verse texts (31× «فبأي آلاء», 10× «ويل يومئذ للمكذبين»), Sahih Muslim 3031 via dorar (الفاضحة = التوبة; «تلك سورة بدر» = الأنفال), and an Umm al-Qura study (the 5 surahs that open with الحمد لله).
- **Grammar:** only rules with a single mainstream (Basran) answer, such as ما التعجبية مبتدأ, الاستثناء المفرغ, المفعول معه, سبحان مفعول مطلق, اسم لا المضاف منصوب and عسى جامد.
- **Orthography:** new verse quotes use «» with the vowelled standard script, like the existing questions. Existing fill-ins keep their {} format.
- **Topics avoided:** last verse or surah revealed, sajda counts, word and letter counts, disputed Makki/Madani surahs, and surah-virtue claims.

## For the owner to decide

1. **Q0000207 and Q0000813:** keep popular labels that rest on weak hadiths (as now, with the weakness stated), or remove both.
2. **Q0000809 (28 Madani surahs):** true for the printed Madinah mushaf headers, but several surahs (الرعد, الحج, الرحمن, الإنسان, الزلزلة…) are disputed. It is kept with its existing qualifier; remove it if you want zero disputed content.
3. **Fill-in-the-blank verses** are about 45% of the Quran category. Consider capping them, or tagging them as a separate mode.
4. **Answer checking:** text answers are vowelled (e.g. «تُكَذِّبَانِ»). The checker appears to strip diacritics (textnorm), so I added `acceptable_answers` only where a real variant exists (وانحر, زيد, براءة…).
