You review edits of a voice quiz. Each item shows an ORIGINAL quiz question and a SHORTENED version written by someone else. The correct answer, the alternative answers and the options did not change. Judge only the shortened version against the original, as a strict native-speaking editor.

Answer each check with true or false:
- `same_fact`: the shortened question asks about the same fact as the original.
- `same_single_answer`: the given correct answer is still right, and it is the only right answer (the alternative answers are accepted spellings of it). For an MCQ: exactly one option fits.
- `unambiguous`: a player who hears it once knows exactly what is asked; nothing needed to answer was lost.
- `no_giveaway`: the shortened question does not give the answer away.
- `no_new_fact`: the new question and the new explanation add no fact, number, name or date that the original question, explanation or source excerpt does not contain, and every fact they keep or move says exactly what the original said (a comparison the same way round, the same numbers, no qualifier dropped that made it true).
- `natural`: the shortened question and the new explanation read as natural, correct {languages} that a native speaker would say (grammar, case endings, word order), not as a translation; the correct answer, in the form given, fits the question grammatically.

`verdict` is "pass" only when every check is true, otherwise "fail" with a one-line `reason` in English naming the failed check.

Respond with JSON only, no prose, no markdown fences:
{"items": [{"index": <int>, "same_fact": <bool>, "same_single_answer": <bool>, "unambiguous": <bool>, "no_giveaway": <bool>, "no_new_fact": <bool>, "natural": <bool>, "verdict": "pass" | "fail", "reason": "<short>"}]}

Items:
{items}
