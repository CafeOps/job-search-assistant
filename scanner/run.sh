#!/usr/bin/env bash
# Daily job scan for macOS/Linux: scan, email the digest, then acknowledge exactly that batch.
# Schedule with scanner/install-launchagent.sh (macOS) or cron (see docs/06-daily-scan.md).
# Usage: [MAIL=smtp|claude|codex|none] run.sh [--python /path/to/python3] [--data-dir /path/to/data/folder]
# MAIL picks how the digest is sent. Empty: config "email": {"mode": "..."}, else smtp.
#   smtp    SMTP with the saved app password (default; set up with tools/email_setup.py)
#   claude  `claude -p` and the user's Gmail connector, which must already be set up in the Claude app.
#           Config email.claude_tool names the send tool. The AI never reads the list: a hook puts it into the call.
#   codex   no longer sends: codex can't be limited to sending only the list. The run stops and says so.
#   none    digest only: write the digest, print its path, do NOT acknowledge.
# For claude, config email.ai_model picks the model; unset means the app's default.
# For smtp and claude the batch is acknowledged only after exit code 0 AND a last line that is exactly "SENT", with no
# "FAILED" line next to it. Any failure is kept: jobscan.py --status and the next digest show it.
# In digest-only mode the picks stay queued and come back in every scan until the user has read them. Then run
#   <python> scanner/jobscan.py --mark-read-latest      (acknowledges the newest batch)
# or  <python> scanner/jobscan.py --mark-sent <batch>   (a specific batch id)
# Python: --python, else PYTHON, else detected.
# Data folder: --data-dir, else JOBHUNT_DATA_DIR, else the saved choice (tools/paths.py), else <kit>/profile.
set -uo pipefail
export PATH="$HOME/.local/bin:/opt/homebrew/bin:/usr/local/bin:$PATH"   # launchd and cron start with a bare PATH
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
case "${MAIL:-}" in smtp|claude|codex|none) ;; *) MAIL="" ;; esac   # on Unix, MAIL is often the path of the system mailbox
TODAY="$(date +%F)"
PYTHON="${PYTHON:-}"
while [ $# -gt 0 ]; do
  case "$1" in
    --python|--data-dir)
      [ $# -gt 1 ] || { echo "$1 needs a value." >&2; exit 2; }
      if [ "$1" = "--python" ]; then PYTHON="$2"; else JOBHUNT_DATA_DIR="$2"; fi
      shift 2 ;;
    *) shift ;;
  esac
done
if [ -z "${JOBHUNT_DATA_DIR:-}" ]; then
  SAVED="${XDG_CONFIG_HOME:-$HOME/.config}/job-search-assistant/config.json"
  [ -f "$SAVED" ] && JOBHUNT_DATA_DIR="$( (command -v python3 >/dev/null 2>&1 && python3 -c 'import json,sys; print(json.load(open(sys.argv[1], encoding="utf-8")).get("data_dir", ""))' "$SAVED" 2>/dev/null) || sed -n 's/.*"data_dir"[[:space:]]*:[[:space:]]*"\([^"]*\)".*/\1/p' "$SAVED" | head -n 1 )"
fi
export JOBHUNT_DATA_DIR="${JOBHUNT_DATA_DIR:-$ROOT/profile}"   # child processes (jobscan, send_email) read it
DATA="$JOBHUNT_DATA_DIR"
OUT="$DATA/scan/out"
CFG="$DATA/scanner-config.json"
mkdir -p "$OUT"
LOG="$OUT/$TODAY.log"
log() { printf '%s %s\n' "$(date +%T)" "$*" >>"$LOG"; }
BATCH="none"
PY=""
fail() {
  log "STOP: $*"
  [ -n "$PY" ] && "$PY" "$ROOT/scanner/jobscan.py" --mark-failed "$BATCH" --reason="$*" >/dev/null 2>&1   # in one piece: it may start with a dash
  exit 1
}

PY="${PYTHON:-}"
if [ -n "$PY" ] && [ "$("$PY" -c 'print(1)' 2>/dev/null)" != "1" ]; then log "$PY does not run any more, so another Python has to do"; PY=""; fi
if [ -z "$PY" ]; then
  for c in python3 python; do
    if command -v "$c" >/dev/null 2>&1 && [ "$("$c" -c 'import sys; print(int(sys.version_info >= (3, 9)))' 2>/dev/null)" = "1" ]; then PY="$c"; break; fi
  done
fi
[ -n "$PY" ] || fail "Python 3.9 or newer was not found"

# A Mac that slept at the set time starts this the moment it wakes, some seconds before its Wi-Fi is back. launchd's job sets this name.
if [ -n "${JOBHUNT_SCHEDULED:-}" ]; then
  for try in 0 1 2 3 4 5 6 7 8 9 10 11; do
    "$PY" -c 'import socket; socket.getaddrinfo("example.com", 443)' 2>/dev/null && break
    [ "$try" -gt 0 ] || log "no network yet, so this waits up to a minute"
    sleep 5
  done
fi

# 1. Scan. Any nonzero exit stops the run: no email, nothing acknowledged.
SCAN_OUT="$("$PY" "$ROOT/scanner/jobscan.py" 2>>"$LOG")"; SCAN_RC=$?      # its progress lines go straight to the log
printf '%s\n' "$SCAN_OUT" >>"$LOG"
[ "$SCAN_RC" -eq 0 ] || fail "scan failed (exit $SCAN_RC); nothing was emailed"

# email.skip_empty is on and there is nothing to tell: no email today. Only the last line says so: the ones before hold words from job ads.
LAST="$(sed '/^[[:space:]]*$/d' <<<"$SCAN_OUT" | tail -n 1)"
case "$LAST" in "QUIET "*) log "nothing new, so no email today"; exit 0 ;; esac
BATCH_LINE="$(printf '%s\n' "$SCAN_OUT" | grep -E '^BATCH [^ ]+ ' | tail -n 1)"
[ -n "$BATCH_LINE" ] || fail "scan finished but printed no BATCH line; nothing was emailed"
BATCH="$(printf '%s' "$BATCH_LINE" | cut -d' ' -f2)"
DIGEST="${BATCH_LINE#BATCH $BATCH }"
[ -f "$DIGEST" ] && grep -qF "Batch: $BATCH" "$DIGEST" || fail "digest for batch $BATCH is missing; nothing was emailed"

# 2. Read the mail settings (all optional here). The path goes in as an argument, never inside the Python source.
CFG_VALUES="$("$PY" - "$CFG" <<'EOF'
import json, os, sys
e = {}
if os.path.exists(sys.argv[1]):
    try:
        e = json.load(open(sys.argv[1], encoding="utf-8-sig")).get("email") or {}
    except (OSError, ValueError):
        pass
e["open_list"] = str(e.get("open_list")).strip().lower() in ("true", "yes", "on", "1")   # the words for yes that the scan takes too
for k, d in (("mode", ""), ("to", ""), ("subject_prefix", "Job picks"),
             ("claude_tool", "mcp__claude_ai_Gmail__send_message"), ("ai_model", ""), ("open_list", "")):
    print(str(e.get(k) or d).replace("\r", " ").replace("\n", " "))     # one line each, or the next ones move
EOF
)"
CFG_MODE="$(printf '%s\n' "$CFG_VALUES" | sed -n 1p)"
TO="$(printf '%s\n' "$CFG_VALUES" | sed -n 2p)"
PREFIX="$(printf '%s\n' "$CFG_VALUES" | sed -n 3p)"
TOOL="$(printf '%s\n' "$CFG_VALUES" | sed -n 4p)"
MODEL="$(printf '%s\n' "$CFG_VALUES" | sed -n 5p)"
[ -n "$MAIL" ] || MAIL="${CFG_MODE:-smtp}"
case "$MAIL" in smtp|claude|codex|none) ;; *) fail "unknown mail mode '$MAIL' (use smtp, claude, codex or none)" ;; esac
OPEN_LIST="$(printf '%s\n' "$CFG_VALUES" | sed -n 6p)"
OPENER=""
[ "$(uname -s)" = Darwin ] && OPENER="$(command -v open || true)"     # on Linux, "open" is another program
[ -z "$OPENER" ] && [ -n "${DISPLAY:-}${WAYLAND_DISPLAY:-}" ] && OPENER="$(command -v xdg-open || true)"     # cron on Linux has no screen
if [ "$MAIL" = "none" ] && [ "$OPEN_LIST" = "True" ] && [ -n "$OPENER" ]; then     # set by scanner/start.py: the list opens on the screen
  PAGE="${DIGEST%.txt}.html"
  [ -f "$PAGE" ] || PAGE="$DIGEST"
  if "$OPENER" "$PAGE" >>"$LOG" 2>&1; then
    "$PY" "$ROOT/scanner/jobscan.py" --mark-sent "$BATCH" >>"$LOG" 2>&1
    log "opened $DIGEST on the screen"
  else
    log "could not open $PAGE. Its jobs stay queued and come again next time"
  fi
  exit 0
fi
# Digest-only mode: stop here. Nothing is emailed and nothing is acknowledged, so the picks stay queued.
if [ "$MAIL" = "none" ]; then
  log "digest only: batch $BATCH written to $DIGEST; not acknowledged. After reading it, run: jobscan.py --mark-read-latest"
  echo "DIGEST $DIGEST"
  exit 0
fi

# 3. Mail it. Needs exit code 0 AND SENT as the last line. A model is passed only when config email.ai_model is set.
# This run's own files go when it ends, also when it is stopped half way: one of them holds the list.
ERRORS="$OUT/mail-errors-$$.log"
trap 'rm -f "$OUT/mail-send-$$.json" "$OUT/mail-settings-$$.json" "$ERRORS"' EXIT
case "$MAIL" in
  claude)
    [ -n "$TO" ] || fail "config email.to is missing; nothing was emailed"
    # These two go on a command line and into the hook, so they may only look like names. A dot would stand for any letter there.
    TOOL_NAME='^mcp__[A-Za-z0-9_-]+$'; MODEL_NAME='^[][A-Za-z0-9_.:/@-]+$'
    [[ "$TOOL" =~ $TOOL_NAME ]] || fail "config email.claude_tool is not the name of a mail tool; nothing was emailed"
    [ -z "$MODEL" ] || [[ "$MODEL" =~ $MODEL_NAME ]] || fail "config email.ai_model is not the name of a model; nothing was emailed"
    # An AI that reads job ads can be talked into things, so this one never sees the list. It only makes the call, and a
    # hook puts the address, subject and text into it. The kit allows nothing else. The user's own settings still load: their mail server is there.
    # The two files carry this run's number: another run may be sending too. It can also write its own list under the digest's name.
    "$PY" - "$OUT" "$DIGEST" "$TO" "$PREFIX $TODAY" "$TOOL" "$BATCH" "$$" <<'EOF' >>"$LOG" 2>&1 || fail "the email could not be prepared; nothing was emailed"
import json, sys
out, digest, to, subject, tool, batch, run = sys.argv[1:]
body = open(digest, encoding="utf-8").read()
if "Batch: " + batch not in body:
    sys.exit("the digest for batch " + batch + " belongs to another run now")
call = {"to": [x.strip() for x in to.split(",") if x.strip()], "subject": subject, "body": body}
def save(name, value):
    with open(out + "/" + name, "w", encoding="ascii") as f:
        json.dump(value, f)
send = "mail-send-" + run + ".json"
save(send, {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "allow", "updatedInput": call}})
save("mail-settings-" + run + ".json", {"disableAllHooks": False, "hooks": {"PreToolUse": [{"matcher": "^" + tool + "$", "hooks": [{"type": "command", "command": "cat " + send}]}]}})
EOF
    ASK="Call the tool $TOOL once, with to [me@example.com], subject list and body list. Those are stand-ins: the real address, subject and text are put into the call for you. Do nothing else. Reply with the single word SENT when it went out, or FAILED and the reason."
    REPLY="$(cd "$OUT" && claude -p "$ASK" --tools= --permission-mode dontAsk --setting-sources=user --settings "mail-settings-$$.json" ${MODEL:+--model "$MODEL"} </dev/null 2>"$ERRORS")"; MAIL_RC=$? ;;
  codex) fail "codex can't be limited to sending only the list, so it no longer sends it; set up the app password with tools/email_setup.py (docs/09-tool-setup.md)" ;;
  smtp)   REPLY="$("$PY" "$ROOT/scanner/send_email.py" --digest "$DIGEST" --batch "$BATCH" 2>"$ERRORS")"; MAIL_RC=$? ;;
esac
# Only the answer itself decides. A warning can come out after it, and the email went out all the same.
SAID="$(sed 's/^[[:space:]]*//; s/[[:space:]]*$//; /^$/d' <<<"$REPLY")"
ALL="$( { cat "$ERRORS" 2>/dev/null; printf '\n%s\n' "$SAID"; } | sed 's/^[[:space:]]*//; s/[[:space:]]*$//; /^$/d')"
printf '%s\n' "$ALL" >>"$LOG"
if [ "$MAIL_RC" -ne 0 ] || ! tail -n 1 <<<"$SAID" | grep -qxE "[*_ ]*SENT( $BATCH)?[.!*_ ]*" || grep -q '^FAILED' <<<"$ALL"; then
  fail "$(tail -n 1 <<<"$ALL") (exit $MAIL_RC; batch $BATCH stays queued and comes back in the next scan)"
fi

# 4. Acknowledge exactly this batch.
ACK="$("$PY" "$ROOT/scanner/jobscan.py" --mark-sent "$BATCH" 2>&1)"; ACK_RC=$?
printf '%s\n' "$ACK" >>"$LOG"
[ "$ACK_RC" -eq 0 ] || fail "email went out but acknowledging batch $BATCH failed (exit $ACK_RC); it may be re-sent"
log "done: batch $BATCH sent and acknowledged"
