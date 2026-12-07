#!/usr/bin/env bash
set -euo pipefail
if python snapshot.py; then exit 0; fi
mkdir -p data
rm -f data/address.sqlite data/real-report.json
for run_id in $(gh api "repos/$GH_REPO/actions/artifacts?name=address-db-snapshot&per_page=10" --jq '.artifacts[] | select(.expired == false and .workflow_run.head_branch == "main") | .workflow_run.id' | sort -rn | uniq); do
  rm -f data/address.sqlite data/real-report.json
  if gh run download "$run_id" --repo "$GH_REPO" --name address-db-snapshot --dir data && python snapshot.py; then
    echo "RESTORED_ARTIFACT_RUN=$run_id"
    exit 0
  fi
done
rm -f data/address.sqlite data/real-report.json
if [ -n "$(printenv HF_TOKEN || true)" ] && python hf_restore.py && python snapshot.py; then exit 0; fi
rm -f data/address.sqlite data/real-report.json
echo "::warning::No valid prior snapshot. Full source rebuild required; publication regression guard remains enabled."
if [ "$(printenv REQUIRE_SNAPSHOT || true)" = true ]; then exit 1; fi
