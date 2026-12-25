#!/usr/bin/env bash
# Lists UI tests that passed only on a repeat in recent iOS CI runs (#264).
# The "Report unstable UI tests" step of ios-ci.yml leaves one warning per such
# test on the job; this collects them. Usage: scripts/ios-unstable-ui-tests.sh [runs=60]
set -euo pipefail
limit="${1:-60}"
repo="$(gh repo view --json nameWithOwner -q .nameWithOwner)"
gh run list --workflow ios-ci.yml --limit "$limit" --json databaseId -q '.[].databaseId' | while read -r run; do
  gh api "repos/$repo/actions/runs/$run/jobs" -q '.jobs[] | select(.name | startswith("iOS UI tests")) | .id' | while read -r job; do
    gh api "repos/$repo/check-runs/$job/annotations" \
      -q '.[] | select(.title == "Unstable UI test") | .message' | sed 's/ passed only on a repeat$//'
  done
done | sort | uniq -c | sort -rn
