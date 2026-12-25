---
name: verify
description: Verify a quiz-pack-api change (orders API, worker, migrations) on a throwaway database, or a question generation change by taking a small sample through the whole pipeline including fact-check, without production data and without paid API calls.
---

# Verify quiz-pack-api and question generation

`scripts/backend-local.sh` gives a throwaway database, placeholder keys and no `.env`; details and limits are in `apps/quiz-agent/.claude/skills/verify/SKILL.md`.

## API, orders, migrations (cloud and Mac)

```bash
scripts/backend-local.sh up && scripts/backend-local.sh play    # both APIs, fresh migrations
TOKEN=$(scripts/backend-local.sh token)
curl -si http://127.0.0.1:18003/api/v1/orders -H "Authorization: Bearer $TOKEN"
scripts/backend-local.sh admin http://127.0.0.1:18003/api/v1/<endpoint>
scripts/backend-local.sh contract
scripts/backend-local.sh test quiz-pack-api      # unit, then integration with Postgres + Redis
scripts/backend-local.sh down
```

- A new migration: `up` applies all of them to an empty database. Check the result with `scripts/backend-local.sh db -c '\d <table>'`. Remember that quiz-agent reads `questions` (`.claude/rules/backend.md`, Migrations).
- A real purchase needs an Apple-signed receipt, so creating an order is covered by `tests/api` and `tests/integration/test_order_e2e.py`. Say that a real purchase was not tried.

## Question generation

**Everywhere, first:** the whole pipeline with canned AI answers. It proves the stages fit together, nothing about question quality. It is part of `test quiz-pack-api`; alone: `tests/integration/test_generate_pack_cli.py`.

**Mac only, a real sample on the Claude subscription** (no money; it uses the shared weekly limit, so 2 to 6 questions). The placeholder OpenAI key makes any paid call fail instead of being billed. `OUT` is an absolute path outside the repo:

```bash
scripts/backend-local.sh run . claude auth status      # must say "authMethod": "claude.ai"
scripts/backend-local.sh run apps/quiz-pack-api LLM_GATEWAY=session OPENAI_API_KEY=sk-test-key \
  python scripts/generate_pack.py --dry-run --direct --no-judges --floor-fraction 0 \
  --target-count 2 --per-topic-cap 2 --language <en|sk|cs> --theme "<narrow theme>" --out $OUT/sample.json
jq -c '.[]' $OUT/sample.json > $OUT/sample.jsonl
scripts/backend-local.sh run apps/quiz-pack-api python scripts/factcheck_recheck_subscription.py \
  --input $OUT/sample.jsonl --out $OUT/factcheck.jsonl
```

- `--dry-run` writes to no database. Duplicates are **not** checked against the live questions here; say so if the change is about duplicates.
- Set the feature flags your change is about on the `run` line (`GEN_HOUSE_STYLE=1` …); the production set is in `app/corpus/fresh_pins.py`.
- Prompt or model change: the same theme before and after, side by side. Model swaps need the founder's approval.
- Read every question yourself: one clear answer, answer not in the question, correct language, working `source_url`, options sensible. Bulk runs have their own gate: `docs/setup/general-corpus-recipe.md`.
- Never use `import_questions_json.py --execute`, `push_sources_to_prod.py` or a tunnel to production as part of verifying.

## Verified means

API: the changed call answered as promised, one wrong call was refused, `contract` and the tests passed. Generation: the sample's questions and their fact-check verdicts are in the report and every verdict other than a pass is explained; `unchecked` means the check did not happen. In a cloud thread only the mocked pipeline ran, so write **NOT VERIFIED: real questions, needs a thread on the Mac**.
