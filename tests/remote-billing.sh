#!/usr/bin/env bash
# bin/tokenbaton-remote: on the other machine Claude gets its account only through apiKeyHelper (a subscription OAuth
# token). Claude prefers ANTHROPIC_API_KEY / ANTHROPIC_AUTH_TOKEN from the environment over apiKeyHelper, so one set
# there would bill pay-as-you-go; a base URL or provider switch would send the tile elsewhere (2026-12-19).
# RUNPS clears them before it starts claude, and SETUP drops them from the tile's settings.json env block.
#   bash tests/remote-billing.sh
set -uo pipefail
REPO="$(cd "$(dirname "$0")/.." && pwd)"
T="$(mktemp -d)"; trap 'rm -rf "$T"' EXIT
HOME="$T" TOKENBATON_HOME="$T" source "$REPO/bin/tokenbaton-remote" host 'C:\x' || { echo "FAIL - source"; exit 1; }
pass=0 fail=0
ok() { if eval "$2"; then pass=$((pass + 1)); echo "ok   - $1"; else fail=$((fail + 1)); echo "FAIL - $1"; fi; }
VARS=(ANTHROPIC_API_KEY ANTHROPIC_AUTH_TOKEN ANTHROPIC_BASE_URL CLAUDE_CODE_OAUTH_TOKEN
      CLAUDE_CODE_USE_BEDROCK CLAUDE_CODE_USE_VERTEX CLAUDE_CODE_USE_FOUNDRY)
launch=$(grep -n '^& \$claude' <<< "$RUNPS" | cut -d: -f1)
clear=$(grep -n 'Remove-Item -LiteralPath "Env:\$v"' <<< "$RUNPS" | cut -d: -f1)
ok "RUNPS starts claude" '[[ -n "$launch" ]]'
ok "RUNPS clears the environment before it starts claude" '[[ -n "$clear" && "$clear" -lt "$launch" ]]'
clearlist=$(sed -n '/^foreach (\$v in/,/) {$/p' <<< "$RUNPS")
setuplist=$(sed -n '/^if (\$s.env)/,/^}/p' <<< "$SETUP")
for v in "${VARS[@]}"; do
  ok "RUNPS clears $v" '[[ "$clearlist" == *"\"$v\""* ]]'
  ok "SETUP drops $v from settings env" '[[ "$setuplist" == *"\"$v\""* ]]'
done
ok "SETUP drops them after it writes its own keys and before it saves" \
   '[[ $(grep -n "^if (\$s.env)" <<< "$SETUP" | cut -d: -f1) -lt $(grep -n "WriteAllText(\$sp" <<< "$SETUP" | cut -d: -f1) ]]'
ok "the account still comes from apiKeyHelper" '[[ "$SETUP" == *"apiKeyHelper = \"node \$fw/key.js\""* ]]'
ok "and no credential is put in the environment" '! grep -qE "env:(ANTHROPIC_API_KEY|ANTHROPIC_AUTH_TOKEN|CLAUDE_CODE_OAUTH_TOKEN) *=" <<< "$RUNPS"'
echo "$pass passed, $fail failed"
[[ $fail == 0 ]]
