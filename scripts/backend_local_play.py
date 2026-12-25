"""Plays one quiz against the local backends and checks the grading (#266).

Started by `scripts/backend-local.sh play`. One of three answers is wrong on
purpose, so the score proves that both verdicts reach the player. Seed questions
need no AI call to grade. Exits non-zero on any surprise.
"""

import json
import sys
import urllib.error
import urllib.request

AGENT, PACK = sys.argv[1:3]
RIGHT = {
    "Which planet is known as the Red Planet?": "Mars",
    "How many legs does a spider have?": "Eight",
    "Which ocean is the largest?": "Pacific",
    "Which gas do plants take in from the air?": "Carbon dioxide",
    "What is the capital of France?": "Paris",
    "What is frozen water called?": "Ice",
}


def call(method: str, url: str, body=None, token: str | None = None) -> dict | list:
    headers = {"Content-Type": "application/json", "X-Client-Capabilities": ""}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    data = None if body is None else json.dumps(body).encode()
    request = urllib.request.Request(url, data, headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            payload = json.load(response)
            print(f"{response.status} {method} {url}")
            return payload
    except urllib.error.HTTPError as e:
        sys.exit(f"FAILED {e.code} {method} {url}: {e.read().decode()[:500]}")


def main() -> None:
    api = f"{AGENT}/api/v1"
    token = call("POST", f"{api}/auth/anon-bootstrap", {})["access_token"]
    session = call(
        "POST",
        f"{api}/sessions",
        {"max_questions": 3, "difficulty": "random", "language": "en"},
        token,
    )
    sid = session["session_id"]
    reply = call("POST", f"{api}/sessions/{sid}/start", {}, token)
    question = reply["current_question"]
    missed = False
    for _ in range(3):
        answer = RIGHT[question["question"]]
        # The wrong answer goes to the first question with options: free text
        # that is not exact would need the AI judge. Only 2 seeds are free text.
        options = question.get("possible_answers") or {}
        correct = missed or not options
        if not correct:
            answer = next(o for o in options.values() if o != answer)
            missed = True
        body = {"input": answer, "question_id": question["id"]}
        reply = call("POST", f"{api}/sessions/{sid}/input", body, token)
        result = reply["evaluation"]["result"]
        print(f"  {question['question']} -> {answer}: {result}")
        if (result == "correct") != correct:
            sys.exit(f"FAILED: expected correct={correct}, got {result}")
        question = reply.get("current_question")
    final = call("GET", f"{api}/sessions/{sid}", token=token)
    score = final["participants"][0]["score"]
    if score != 2.0 or final["phase"] != "finished":
        sys.exit(f"FAILED: score {score}, phase {final['phase']}")
    # Same JWT secret in both services, as in production.
    orders = call("GET", f"{PACK}/api/v1/orders", token=token)
    print(f"PLAY PASSED: score 2 of 3, finished; pack orders reachable: {orders}")


if __name__ == "__main__":
    main()
