# Group 7 review notes: تاريخ_الإسلام, العصر_الذهبي, مخترعون_ومكتشفون

Change-set: `group_7_changes.json` (same folder). Validator: `0 errors, 0 warnings. reviewed 183/183, edits 92, removals 24, additions 55`.

## Counts

| Category | Reviewed | Edited | Removed (by reason) | Added (MC / TF / text) | Before -> after |
|---|---|---|---|---|---|
| تاريخ_الإسلام | 59 | 43 | 11: duplicate 5, bad_true_false 4, too_easy 2 | 21 (7 / 8 / 6), 6 of the 8 TF are False | 59 -> 69 |
| العصر_الذهبي | 45 | 15 | 6: duplicate 3, ambiguous 1, too_obscure 1, bad_true_false 1 | 17 (7 / 7 / 3), 4 of the 7 TF are False | 45 -> 56 |
| مخترعون_ومكتشفون | 79 | 34 | 7: duplicate 6, too_obscure 1 | 17 (3 / 8 / 6), 4 of the 8 TF are False | 79 -> 89 |

Every (type x points) cell now has at least 2 questions, and every points level has at least 3 true/false. The gaps that were filled:
- History: multiple choice at 100 and 500, and true/false at 500.
- Golden Age: multiple choice at 500.
- Inventors: multiple choice at 500, which came from re-rating.

## Most important factual corrections

- **Q0001630**: the old claim that Byzantine presence in the Levant "ended for good" at Yarmouk was wrong. The Byzantines held Caesarea until 640 and later retook parts of Syria. The question now asks which battle was the decisive 636 victory ([Battle of the Yarmuk](https://en.wikipedia.org/wiki/Battle_of_the_Yarmuk)). It gives only the Gregorian year, because the Arabic sources disagree on the Hijri year (13 or 15 AH).
- **Q0001649**: the old False statement depended on confusing al-Mu'tasim with al-Musta'sim, which is a trick. It is now a True statement: al-Musta'sim was the last Abbasid caliph in Baghdad.
- **Q0001625, Q0001628, Q0001652, Q0001655**: these were partly true or depended on definitions. Each is now a single checkable fact.
  - Q0001625: Qadisiyyah was in Umar's reign, not Abu Bakr's (False).
  - Q0001628: the old statement said the Umayyad caliphate began right after Ali's death, but it actually began after al-Hasan's abdication. That topic is sectarian-sensitive, so I replaced it with a neutral fact: al-Hajjaj founded Wasit (True; [Wasit](https://en.wikipedia.org/wiki/Wasit)).
  - Q0001652: the Fatimid state began in Ifriqiya, not in al-Andalus (False; [Fatimid Caliphate](https://en.wikipedia.org/wiki/Fatimid_Caliphate)). I did not use "the Levant" as the false detail, because the movement's pre-909 base was Salamiyah in Syria.
  - Q0001655: Hattin was fought against the Crusader Kingdom of Jerusalem, not Byzantium (False).
- **Contested "who invented" claims** are now asked with careful wording:
  - Q0000873: Bell got the 1876 US telephone patent ([US174465](https://patents.google.com/patent/US174465)).
  - Q0000883: Baird gave the 1926 public TV demonstration in London.
  - Q0000891: Benz's 1886 patent.
  - Q0000879: Faraday discovered induction in 1831, rather than "invented the dynamo".
  - Q0000882: Mendeleev's 1869 table, rather than "first periodic table".
  - Q0000894: Galle first observed Neptune, using Le Verrier's calculations.
  - Q0000920: Chuck Hull's stereolithography ([US4575330](https://patents.google.com/patent/US4575330)).
  - Q0000876: Columbus reached the Caribbean in 1492, rather than "discovered America".
  - Q0000874: dropped the debatable claim that penicillin was the "first antibiotic".
- **Q0000905**: the explanation said Rutherford found the proton through scattering experiments. It came from bombarding nitrogen with alpha particles (1917-1919).
- **Q0000268**: now says Jabir ibn Hayyan "is called" the father of chemistry, because authorship of the Jabirian corpus is debated.
- **Q0001646**: was a compound statement. It is now one fact: Ibn Rushd was qadi of Seville under the Almohads. Sources give 1169 ([encyclopedia.com](https://www.encyclopedia.com/history/encyclopedias-almanacs-transcripts-and-maps/averroes-0)).
- **Q0001632**: sources disagree on which caliph first appointed Abu Yusuf as qadi (al-Mahdi, al-Hadi or Harun), but they agree that Harun gave him the title "قاضي القضاة". The question now asks about the title ([Abu Yusuf](https://en.wikipedia.org/wiki/Abu_Yusuf)).
- **Questions that gave away their answer**:
  - Q0001627: "soldiers" pointed to "ديوان الجند".
  - Q0001633: "Umar" pointed to "العهدة العمرية".
  - Q0001650: "Prophet's mosque in Medina" pointed to "المسجد النبوي".
  - Q0002171: "born in Rayy" pointed to "الرازي".
  - Some questions gave away the answer to another question:

    | Question | Its wording | Answered |
    |---|---|---|
    | Q0000099 | "in Umar's reign" | Q0001640 |
    | Q0002309 | "Toronto" | Q0002551 |
    | Q0000273 | "in Baghdad" | Q0000261 |
    | Q0001629 | named al-Mansur | Q0002166 |

    I reworded each so it no longer does.

## Biggest difficulty changes

- Re-rated as easier because the facts are widely known:
  - Q0000794 (Aws and Khazraj): 500 -> 200.
  - Q0000102 (Granada 1492): 500 -> 300.
  - Q0000268 (Jabir): 500 -> 200.
  - Q0000874 (Fleming): 400 -> 200.
- Re-rated as harder because they are expert-level: Ritter, Hess, Beijerinck and the Neptune question are now 500.

## Removals I hesitated over

- **Q0000100** (Qarawiyyin as the oldest university). Removed because دول_عربية Q0001298 asks the same Guinness fact, and the question named Fez, which gave the answer away.
- **Q0000872** (Newton) and **Q0002307** (Einstein). Removed because علوم_عامة and معلومات_عامة each already have two questions on these facts.
- **Kept, but duplicated elsewhere in the bank.** The owner or the other groups' reviewers should drop the copies outside this group, because inventors and Islamic history are the natural home for these facts:
  - Q0000871 (Edison bulb) duplicates علوم_عامة Q0000758 and التاريخ_المعاصر Q0001073.
  - Q0000873 (Bell) duplicates معلومات_عامة Q0000497.
  - Q0000874 (Fleming) duplicates معلومات_عامة Q0000517 and Q0002542. Q0002542 says "1945", which only tests the year.
  - Q0002421 (Ibn Khaldun born in Tunis) and Q0000271 (al-Muqaddima) overlap مشاهير_عرب Q0002297. Q0000271 was changed to ask the field (sociology), but the birthplace overlap remains.
- **Q0000258** was reported by a player. It was obviously true and duplicated Q0000261, so I removed it. There is also a scholarly debate (Gutas) over whether Bayt al-Hikma was really a translation academy rather than a library. The other Bayt al-Hikma questions avoid that claim.

## For the owner to decide

- **Disputed facts I avoided**:
  - The first name "Mariam" of al-Ijliya al-Asturlabi does not appear in the only known source.
  - Hunayn's role as head of Bayt al-Hikma is disputed.
  - The year of Dhat al-Sawari is given variously from 651 to 655; the new question gives no date.
  - The dates of Ain Zubayda are not agreed.
  - The Khayyam calendar is dated 1075 or 1079; the new question gives no year.
- **Source URLs were not checked for liveness.** There was no network access from the shell. Wikipedia and Britannica URLs use the standard page names, and the key facts were checked by web search.
- **مخترعون_ومكتشفون is still heavy at multiple choice 300/400** (20 and 17 questions). Most are fine; future additions should go to text and true/false.
- **The two Latin-name questions** in العصر_الذهبي (Averroes, Albategnius) are a similar pattern. Drop one if you want more variety.
