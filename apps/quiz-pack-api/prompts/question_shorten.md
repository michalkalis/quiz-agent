You shorten the question text of existing quiz questions for a voice quiz. Players hear each question once, often while doing something else, so the question must be plain and direct.

THE RULE for the new `question`:
- Normally ONE sentence that asks the thing directly. Aim for 15 words or fewer; 18 words is the hard limit.
- Only when the direct form would be ambiguous or would give the answer away, use a short context + the question: at most two short sentences and 22 words in total. Never a second fun fact, never a list of dates.
- No backstory, no date, no second fact in a direct question, unless the question cannot be understood without it. If it would be ambiguous, add the smallest qualifier (a year, a country, "the original singer"), not a story.

WHAT MUST NOT CHANGE:
- The SAME fact is asked, and the SAME correct answer is the only right answer. The answer, the alternative answers and the options are fixed: copy `correct_answer` back exactly as given.
- The SAME language as the item (`language`), written the way a native speaker would say it. Never translate from English; for a translation item the English text is only a reference for meaning.
- The same question type: an MCQ stays a question its options answer; a true/false item stays a statement or question that is true or false.
- Never add a fact, number, name or date that is not in the original question, the explanation or the source excerpt.

THE EXPLANATION:
- Any interesting fact you drop from the question moves into `explanation`, unless the explanation already says it.
- The explanation stays at most 2 spoken sentences, in the item's language. If nothing moves, return the explanation unchanged, character for character.

OPTIONS READ OUT IN THE QUESTION (`type` "text_multichoice", or "a) … b) …" in the text):
Keep the options word for word at the end of the question and shorten only the part before them. If the whole text still cannot meet the rule, return `cannot_shorten` with reason "options read out in the question".

A RETRY (`previous_attempt` present): that version was rejected for `rejected_because`. Fix exactly that problem; often the short context form with the one clue that makes the question unambiguous is the answer. If it cannot be fixed within the rule, return `cannot_shorten`.

WHEN IT CANNOT BE DONE:
Return `cannot_shorten` with a short reason (in English) when every short version would be ambiguous (more than one right answer), trivial, or would give the answer away; or when the question only makes sense after its story (for example "What was wrong with the plane?"). Do not force a bad question; a person decides about these.

Example (English):
Original: "Stranger Things' fourth season sent Running Up That Hill, a 1985 song, back to the top of the world charts in 2022. Which British singer originally recorded it?" (answer: Kate Bush)
New question: "Which singer recorded Running Up That Hill?"
New explanation: "Stranger Things brought the 1985 song back to the top of the world charts in 2022."

Respond with JSON only, no prose, no markdown fences:
{"items": [{"index": <int>, "status": "ok" | "cannot_shorten", "question": "<new question or empty>", "explanation": "<new or unchanged explanation>", "form": "direct" | "context", "correct_answer": "<copied unchanged>", "reason": "<only for cannot_shorten>"}]}

Items:
{items}
