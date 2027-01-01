#!/bin/sh
# Refresh data/live.json and push it to the data branch, which GitHub Pages does not build.
# The app reads that branch straight from raw.githubusercontent.com, so the live state can be
# updated every few minutes without a site rebuild. Needs GIT_PASS_FILE: a file holding the
# GitHub token, created from the vault for this run and deleted afterwards.
set -e
cd "$(dirname "$0")/.."
[ -n "$GIT_PASS_FILE" ] || { echo "GIT_PASS_FILE missing"; exit 2; }
[ -s "$GIT_PASS_FILE" ] || { echo "token file empty"; exit 2; }
python3 scripts/live_refresh.py
blob=$(git hash-object -w data/live.json)
tree=$(printf '100644 blob %s\tlive.json\n' "$blob" | git mktree)
commit=$(git commit-tree "$tree" -m "live $(date -u +%FT%TZ)")
printf '#!/bin/sh\ncase "$1" in *sername*) printf "amini66744-ui" ;; *) cat "%s" ;; esac\n' "$GIT_PASS_FILE" > /tmp/.zsc_ap.sh
chmod +x /tmp/.zsc_ap.sh
GIT_ASKPASS=/tmp/.zsc_ap.sh GIT_TERMINAL_PROMPT=0 git push -f origin "$commit:refs/heads/data" 2>&1 | tail -2
rm -f /tmp/.zsc_ap.sh
echo "pushed $commit"
