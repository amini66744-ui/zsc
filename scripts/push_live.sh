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
# The refresh writes the file and, when it can, also pushes a copy of it to main. That second
# push is housekeeping: if it loses a rebase race with another writer, the live screen must still
# get its file, so its failure cannot stop the publish to the data branch below.
python3 scripts/live_refresh.py || echo "main copy left unpushed; publishing the live file anyway"
printf '#!/bin/sh\ncase "$1" in *sername*) printf "amini66744-ui" ;; *) cat "%s" ;; esac\n' "$GIT_PASS_FILE" > /tmp/.zsc_ap.sh
chmod +x /tmp/.zsc_ap.sh
trap 'rm -f /tmp/.zsc_ap.sh' EXIT

publish() {
  blob=$(git hash-object -w data/live.json)
  tree=$(printf '100644 blob %s\tlive.json\n' "$blob" | git mktree)
  commit=$(git commit-tree "$tree" -m "live $(date -u +%FT%TZ)")
  echo "$commit"
}

# The workspace filesystem occasionally writes a corrupt git object, and then every push that
# carries it fails until the content changes. A rewrite of the same object can land corrupt
# again, so the retry builds the commit in a throwaway repository with nothing but the live
# file: a bad object in this clone cannot block the publish any more.
fresh_push() {
  tmp=$(mktemp -d)
  cp data/live.json "$tmp/live.json"
  (
    cd "$tmp" || exit 1
    git init -q
    git -c user.name="ZSC Bot" -c user.email=bot@zsc.local add live.json
    git -c user.name="ZSC Bot" -c user.email=bot@zsc.local commit -q -m "live $(date -u +%FT%TZ)"
    GIT_ASKPASS=/tmp/.zsc_ap.sh GIT_TERMINAL_PROMPT=0 \
      git push -f "https://github.com/amini66744-ui/zsc.git" HEAD:refs/heads/data
  )
  rc=$?
  rm -rf "$tmp"
  return $rc
}

# From here the script owns its own exit status: a failure is reported, never absorbed.
set +e
before=$(git ls-remote "https://github.com/amini66744-ui/zsc.git" refs/heads/data 2>/dev/null | cut -f1)
commit=$(publish)
ok=1
if [ -n "$commit" ]; then
  GIT_ASKPASS=/tmp/.zsc_ap.sh GIT_TERMINAL_PROMPT=0 \
    git push -f origin "$commit:refs/heads/data" > /tmp/.zsc_push.log 2>&1 && ok=0
fi
if [ "$ok" -ne 0 ]; then
  echo "push failed, publishing from a fresh repository instead:"
  tail -3 /tmp/.zsc_push.log
  if ! fresh_push > /tmp/.zsc_push.log 2>&1; then
    echo "PUSH FAILED twice, live state is stale:"
    tail -5 /tmp/.zsc_push.log
    exit 1
  fi
fi
# the branch that actually moved is the only proof the publish landed: a run once printed
# "pushed" while the data branch still held a snapshot from twenty minutes earlier.
now=$(git ls-remote "https://github.com/amini66744-ui/zsc.git" refs/heads/data 2>/dev/null | cut -f1)
if [ -z "$now" ]; then echo "PUSH UNVERIFIED: could not read the data branch"; exit 1; fi
if [ -n "$before" ] && [ "$now" = "$before" ]; then
  echo "PUSH DID NOT LAND: data branch still on $before"
  exit 1
fi
echo "pushed $now"
