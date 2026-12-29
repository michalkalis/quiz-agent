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

## Independent critic, 2026-12-29
Founder's ask: somebody independent who says what is good, what is bad and what to improve. `apps/quiz-pack-api/scripts/critic_review.py` reads finished
questions with a different model than the writer and the judges, by ear and without knowing the author; five known-weak questions are hidden in every fifty. It only advises.
- 736 approved questions: average 3.23 of 5, hidden controls 2.53. Scores 2/3/4/5: 46/481/203/6. Most frequent: too_obvious 147, cliche 87, answer_given_away 41.
- The critic was not told that easy questions are wanted, so part of too_obvious is by design.
- Lessons for the next wave are in `lessons.py` (append to LEVEL). Baseline to beat: 3.23.
- Proposal of 46 questions to archive and 24 to fix: `critic/navrh-uprav.md`. Waits for the founder; nothing in the database has changed.
