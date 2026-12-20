#!/bin/bash
# keychain-item-guard: PreToolUse hook for Bash.
# Denies a `security ...-generic-password` command that names a Keychain item listed in ITEMS. Each
# holds a tool's own BWS token, which only that tool needs: read in a session, it stays in the
# transcript. A command that only names the tool (`key-replace check`) is allowed.
# This prevents an accident, not an attack: a command can hide the name, and other programs can read
# the item. Fail-open on any parse error: a guard that crashes must not block legitimate commands.
# Source of truth: ~/Projects/security-standards/hooks/keychain-item-guard.sh (deployed → ~/.claude/hooks/keychain-item-guard.sh)
# Edit here, not in place; then: cd ~/Projects/security-standards && make install
set -u

# Service names, as a regular-expression alternation: 'key-replace|another-tool'.
ITEMS='key-replace'

INPUT=$(cat)
command -v jq >/dev/null 2>&1 || exit 0
COMMAND=$(printf '%s' "$INPUT" | jq -r '.tool_input.command // empty' 2>/dev/null)
[ -n "$COMMAND" ] || exit 0

printf '%s' "$COMMAND" | grep -qE '(find|add|delete)-generic-password' || exit 0
# The name must stand alone, or follow `-s` or `-ws` with no space, so `key-replacement` doesn't match.
printf '%s' "$COMMAND" | grep -qE "(^|[^A-Za-z0-9_-]|[[:space:]]-[A-Za-z]*s)($ITEMS)([^A-Za-z0-9_-]|\$)" || exit 0

jq -nc --arg r "KEYCHAIN-ITEM-GUARD: this command names a Keychain item that holds a tool's own BWS token ($ITEMS). Only the tool reads it. To check or replace the token, run the tool's own command, such as 'key-replace setup'. (security-standards)" \
  '{hookSpecificOutput:{hookEventName:"PreToolUse",permissionDecision:"deny",permissionDecisionReason:$r}}'
exit 0
