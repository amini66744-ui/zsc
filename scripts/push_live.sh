#!/bin/sh
# Refresh data/live.json and push it to the data branch, which GitHub Pages does not build.
# The app reads that branch straight from raw.githubusercontent.com, so the live state can be
# updated every few minutes without a site rebuild. Needs GIT_PASS_FILE: a file holding the
# GitHub token, created from the vault for this run and deleted afterwards.
#
# A failed push used to print "pushed" anyway, which left the live screen frozen on an old
# file with nobody the wiser. The push status is now the script's own status: it retries once
# (rewriting the blob, because a half-written object is the failure we actually saw), and
# exits non-zero with the git error when both attempts fail.
set -e
cd "$(dirname "$0")/.."
[ -n "$GIT_PASS_FILE" ] || { echo "GIT_PASS_FILE missing"; exit 2; }
[ -s "$GIT_PASS_FILE" ] || { echo "token file empty"; exit 2; }
python3 scripts/live_refresh.py
printf '#!/bin/sh\ncase "$1" in *sername*) printf "amini66744-ui" ;; *) cat "%s" ;; esac\n' "$GIT_PASS_FILE" > /tmp/.zsc_ap.sh
chmod +x /tmp/.zsc_ap.sh
trap 'rm -f /tmp/.zsc_ap.sh' EXIT

publish() {
  blob=$(git hash-object -w data/live.json)
  tree=$(printf '100644 blob %s\tlive.json\n' "$blob" | git mktree)
  commit=$(git commit-tree "$tree" -m "live $(date -u +%FT%TZ)")
  echo "$commit"
}

commit=$(publish)
if ! GIT_ASKPASS=/tmp/.zsc_ap.sh GIT_TERMINAL_PROMPT=0 \
      git push -f origin "$commit:refs/heads/data" > /tmp/.zsc_push.log 2>&1; then
  echo "push failed, retrying with a rewritten object:"
  tail -3 /tmp/.zsc_push.log
  blob=$(git hash-object data/live.json)
  rm -f ".git/objects/$(echo "$blob" | cut -c1-2)/$(echo "$blob" | cut -c3-)"
  commit=$(publish)
  if ! GIT_ASKPASS=/tmp/.zsc_ap.sh GIT_TERMINAL_PROMPT=0 \
        git push -f origin "$commit:refs/heads/data" > /tmp/.zsc_push.log 2>&1; then
    echo "PUSH FAILED twice, live state is stale:"
    tail -5 /tmp/.zsc_push.log
    exit 1
  fi
fi
echo "pushed $commit"
