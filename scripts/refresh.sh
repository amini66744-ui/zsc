#!/bin/sh
# Refresh the app's data files and push them.
# Needs GIT_PASS_FILE: a file holding the GitHub token (the agent creates it from the vault
# for this run and deletes it afterwards). Nothing secret lives in the repo.
# Every three hours is enough; news alone refreshes on a short cadence via scripts/news_refresh.py.
set -e
cd "$(dirname "$0")/.."
exec python3 scripts/refresh_run.py
