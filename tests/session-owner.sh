#!/usr/bin/env bash
# Session owner: Claude Code 2.1.339+ refuses to send in a resumed interactive
# session whose newest "session-owner" entry is another account. Resuming
# through tokenbaton must append an owner entry for the profile it launches on,
# and must leave the transcript alone when it already belongs to that account.
#   bash tests/session-owner.sh
set -uo pipefail
REPO="$(cd "$(dirname "$0")/.." && pwd)"
pass=0 fail=0
SID=11111111-2222-3333-4444-555555555555

setup() {
  T="$(mktemp -d)"; mkdir -p "$T/bin" "$T/home/.claude/projects/-p" "$T/acc"
  cp "$REPO/bin/tokenbaton" "$T/bin/"
  printf '#!/bin/sh\nexit 0\n' > "$T/bin/tokenbaton-profile"
  printf '#!/bin/sh\n' > "$T/bin/tokenbaton-statusline"
  chmod +x "$T/bin/"*
  for n in 1 2; do
    mkdir -p "$T/home/.claude-$n"
    echo '{"claudeAiOauth":{"refreshToken":"r"}}' > "$T/home/.claude-$n/.credentials.json"
    echo "{\"oauthAccount\":{\"accountUuid\":\"acct-$n\",\"organizationUuid\":\"org\"}}" > "$T/home/.claude-$n/.claude.json"
  done
  F="$T/home/.claude/projects/-p/$SID.jsonl"
  printf '%s\n' '{"type":"user","message":{"role":"user","content":"hi"}}' \
    '{"type":"session-owner","accountUuid":"acct-1","organizationUuid":"org","via":"login","sessionId":"'"$SID"'"}' > "$F"
}
run() {
  env -u CLAUDE_CONFIG_DIR HOME="$T/home" TOKENBATON_HOME="$T/acc" TOKENBATON_PROFILES=2 TOKENBATON_SWITCH_AT=0 \
    "$T/bin/tokenbaton" "$@" < /dev/null > /dev/null 2>&1
}
last_owner() { grep '"session-owner"' "$F" | tail -1 | python3 -c 'import json,sys;print(json.load(sys.stdin)["accountUuid"])'; }
check() {
  if [[ "$2" == "$3" ]]; then pass=$((pass + 1)); else fail=$((fail + 1)); echo "FAIL: $1: got '$2', want '$3'"; fi
}

setup
run 2 --resume "$SID"
check "resume on another account claims it" "$(last_owner)" acct-2
check "claim entry is valid JSON with the session id" \
  "$(tail -1 "$F" | python3 -c 'import json,sys;d=json.load(sys.stdin);print(d["type"],d["sessionId"],d["organizationUuid"])')" \
  "session-owner $SID org"
rm -rf "$T"

setup
before="$(wc -l < "$F")"
run 1 --resume "$SID"
check "resume on the owning account adds nothing" "$(wc -l < "$F")" "$before"
rm -rf "$T"

setup
run 2 "--resume=$SID"
check "--resume=ID form claims it" "$(last_owner)" acct-2
rm -rf "$T"

echo "session-owner: $pass passed, $fail failed"
(( fail == 0 ))
