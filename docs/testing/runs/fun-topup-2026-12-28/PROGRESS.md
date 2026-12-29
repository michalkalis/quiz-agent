# Fun question top-up 2026-12-28 (wave fun8: easy core questions)

Why: founder 12-28: new questions may be generated. The mixed game serves about half easy questions since 12-25, but only about a
third of the fun core stock was easy (`matrix-before.txt`). Thinnest in easy: sports, movies-music, history, science.

- Scope: 132 new subtopics in sk, cs and en, all asked as easy (`make_themes8.py`). World-famous fictional worlds (Harry Potter, Star Wars,
  classic Disney, The Lord of the Rings, Bond, The Simpsons and similar) are now in the mixed game, as `docs/PRODUCT.md` allows; the list was chosen by the agent.
- Ukrainian left out by mistake: the task list said 505 prepared questions were waiting, but they had been imported on 12-13 and 14 (see wave fun10).
- Pipeline and rules unchanged from `../fun-topup-2026-12-22/PROGRESS.md`; writer claude-opus-5-6, judge and review claude-opus-5-5, web check claude-sonnet-5-5,
  all on the subscription. `chain8.sh` = generation to merge, then `twins.py` (en first), read by the driver (`driver_drop.py`), `import_wave.sh`.

## Result
- 1574 candidates -> 1113 judged fun -> 968 after review and web check -> 627 after twins -> 622 inserted, 582 approved
  (en 276/283, sk 153/163, cs 153/176). The other 40 are pending_review (beta only). Checked in the production database: 622 rows, all with an embedding.
- Blind difficulty of the 622: easy 384, medium 226, hard 12.
- Fun rows per core category after (`matrix-after.txt`): smallest en 141 (was 109), sk 103 (was 87), cs 108 (was 89).
- Paid spend 0 apart from the embeddings. Weekly subscription usage went from 19 % to 27 %, other sessions included.

## Lesson for the next wave
The same subtopics in all three languages cost about half of the sk and cs rows: they were twins of the new English ones, which sk and cs players
also get (translated while playing). Give each language its own subtopics.
Easy fun rows are still fewest in sports (sk 37, cs 46), cs history (41), cs movies-music (43) and en history (43).

## Second wave the same evening (fun9)
- 94 subtopics, different for every language, sports first (`make_themes9.py`, `chain9.sh`). 375 candidates -> 246 judged fun -> 203 after review -> 167 after twins;
  19 % (cs) and 24 % (sk) left as twins instead of about half. Inserted 167, approved 154 (en 44, sk 56, cs 54). Difficulty of the 167: easy 108, medium 59.
- Both waves together: 789 rows, 736 approved, checked in the production database. Stock after: `matrix-after-fun9.txt`.
- Easy fun rows in sports now: en 66 (31 before fun8), sk 47 (31), cs 55 (30). Weekly subscription usage 29 %.

## Ukrainian wave, 2026-12-29 (fun10-uk, beta only)
- 90 easy subtopics from fun8 (`make_themes10.py`, `chain10.sh`). 355 candidates -> 241 judged fun -> 217 after review and web check -> 194 after twins -> 189 after the
  driver's reading (`driver_drop10.py`: nothing close to the war). Inserted 189, approved 167, 22 pending_review; checked in the production database, all with an embedding.
- Blind difficulty of the 217: easy 138, medium 78, hard 1. Paid spend 0 apart from the embeddings.
- The whole run in production: 978 rows, 903 approved (en 320, sk 209, cs 207, uk 167).

## Independent critic, 2026-12-29: tried and dropped
- A different model than the writer and the judges scored the 736 approved questions by ear (average 3.23, hidden known-weak controls 2.53) and proposed 46 to archive.
- The founder read the list and kept question after question ("toto je napriklad ok", "toto je tiez zaujimava otazka", "aj toto je zaujimave"), then: "mozno netreba robit
  takeho povrchneho kritika, kedze mame poriadne kontroly". The script is removed; the result stays in `critic/`.
- Then: "ale teda boli aj dobre vyradene niektore otazky, ktore zneli divne alebo neboli zaujimave". The driver picked 14 of those to archive.
- Founder's yes on 2026-12-29 to archive 14 and fix 26. Archived 14 (`founder_archive.py`, `--undo` restores them). Of the 26, 7 needed nothing: the critic had not seen
  the accepted answers, which already held what it missed. 18 fixes are in the database through the approval gates and approved (`critic/applied.jsonl`, rows before the
  change in `critic/before.json`, `check_fixes.py`). 1 was refused by the language gate (accept "Amerika" for the birthplace of Pope Francis); that question plays unchanged.
- `apply_reviewed_fixes.py` stopped on a fix that only adds an accepted answer; corrected with a test. Rules kept for the next wave: `lessons.py`.
- Approved in this run after the change: 889 (en 316, sk 205, cs 201, uk 167).
