#!/bin/sh
# Refresh the app's data files and push them.
# Needs GIT_PASS_FILE: a file holding the GitHub token (the agent creates it from the vault
# for this run and deletes it afterwards). Nothing secret lives in the repo.
set -e
cd "$(dirname "$0")/.."
python3 scripts/build_data.py
if git diff --quiet -- data; then
  echo "no data change"
  exit 0
fi
git add data
git -c user.name="ZSC Bot" -c user.email="bot@zsc.local" commit -q -m "data: automatic refresh $(date -u +%Y-%m-%dT%H:%MZ)"
if [ -n "$GIT_PASS_FILE" ] && [ -f "$GIT_PASS_FILE" ]; then
  ASKPASS=$(mktemp)
  printf '#!/bin/sh\ncase "$1" in *sername*) printf "%%s\\n" amini66744-ui ;; *) cat "%s" ;; esac\n' "$GIT_PASS_FILE" > "$ASKPASS"
  chmod +x "$ASKPASS"
  GIT_ASKPASS="$ASKPASS" GIT_TERMINAL_PROMPT=0 git push origin HEAD:main
  rm -f "$ASKPASS"
else
  echo "no token: commit made locally only"
fi
