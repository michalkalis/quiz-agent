"""The critic's scores only mean something if every question is read exactly once and the hidden known-weak controls sit in every chunk."""

from scripts.critic_review import heard, make_chunks


def _rows(prefix: str, count: int, language: str) -> list[dict]:
    return [
        {
            "id": f"{prefix}-{language}-{i}",
            "language": language,
            "category": "sports",
            "question": f"Question {i}?",
            "correct_answer": "answer",
            "possible_answers": None,
            "explanation": "Because.",
        }
        for i in range(count)
    ]


def test_every_question_is_read_once_in_its_own_language_with_controls_hidden_in_each_chunk():
    rows = _rows("new", 120, "sk") + _rows("new", 30, "en")
    controls = _rows("weak", 40, "sk") + _rows("weak", 40, "en")

    chunks = make_chunks(rows, controls)

    read = [q["id"] for c in chunks for q in c["rows"] if q["id"].startswith("new")]
    assert sorted(read) == sorted(q["id"] for q in rows)
    for chunk in chunks:
        assert {q["language"] for q in chunk["rows"]} == {chunk["language"]}
        assert any(q["id"].startswith("weak") for q in chunk["rows"])


def test_same_input_gives_same_chunks_so_an_interrupted_run_can_resume():
    rows, controls = _rows("new", 70, "cs"), _rows("weak", 10, "cs")
    assert make_chunks(rows, controls) == make_chunks(list(reversed(rows)), list(reversed(controls)))


def test_critic_does_not_see_which_question_is_a_control():
    assert "weak" not in heard(1, _rows("weak", 1, "en")[0])
