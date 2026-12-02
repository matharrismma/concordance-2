#!/bin/sh
# THE COMPARISON PATH, the laptop's half: what does this change do to what the faces gather, AT THE BOX'S SHAPE?
#
#   sh tools/compare_ship.sh [--asks <repo file>.json] [--seeds 0,1] src/concordance/<file> [...]
#
# Run it BEFORE a change to the search or the faces is put to anyone. On 2026-12-01 a change measured on a laptop
# keeping (5 of 42 of one face's questions) changed 16 of 42 on the box, where the large shelves are frozen, and
# led a question about doubt with the wrong card. The laptop could not see it. (tools/face_gathers.py tells it.)
#
# What it does: ONE ssh call. It sends a bundle on that call's stdin — the candidate files named here, at their
# repository paths, with tools/face_gathers.py, tools/compare_box.sh and the questions — into a fresh temporary
# directory on the box, runs tools/compare_box.sh from there, and removes the directory when it ends. The box's
# half builds two source trees inside that directory (the engine's own files, and those files with the candidates
# laid over), walks the faces through each at each seed, and prints one line per walk. This script keeps the
# lines and hands them to `tools/face_gathers.py compare`.
#
# What it never does: deploy. Nothing is written into the engine's directory, nothing is restarted, the engine
# that is serving never sees a candidate file, no search is made on a public door, no trail is laid.
#
# The box is named by tools/deploy.sh and by no other file: this script reads those three lines from it. A test
# hands it a stand-in instead, in COMPARE_HOST, COMPARE_KEY and COMPARE_DEST (all three, or none).
set -euf      # -f: no word here is ever a glob

REPO="$(cd "$(dirname "$0")/.." && pwd)"
PY=${COMPARE_PYTHON:-python}
READER=tools/face_gathers.py
BOXHALF=tools/compare_box.sh
ASKS=eval/face_routes.json
SEEDS=0,1
PATH_RE='[A-Za-z0-9_][A-Za-z0-9_./-]*'

refuse() { echo "compare_ship: refused: $*" >&2; exit 2; }

cd "$REPO"
[ -f "$READER" ] && [ -f "$BOXHALF" ] || refuse "$READER and $BOXHALF must both be here"

named() { tr -d '\r' < tools/deploy.sh | sed -n "s/^$1=\"\\(.*\\)\"\$/\\1/p" | head -n 1; }
HOST=${COMPARE_HOST:-}; KEY=${COMPARE_KEY:-}; DEST=${COMPARE_DEST:-}
if [ -z "$HOST$KEY$DEST" ]; then
    [ -f tools/deploy.sh ] || refuse "tools/deploy.sh names the box, and it is not here"
    HOST=$(named HOST); KEY=$(named KEY); DEST=$(named DEST)
    case "$KEY" in '$HOME/'*) KEY="$HOME/${KEY#\$HOME/}" ;; esac
fi
[ -n "$HOST" ] && [ -n "$KEY" ] && [ -n "$DEST" ] || refuse "the box is not fully named (host, key and directory)"
printf '%s\n' "$DEST" | grep -Eqx '/[A-Za-z0-9_./-]+' || refuse "the directory holds a character this script will not quote"
printf '%s\n' "$HOST" | grep -Eqx '[A-Za-z0-9_.@-]+' || refuse "the host holds a character this script will not pass"

files=""
while [ "$#" -gt 0 ]; do
    case "$1" in
        --asks)  [ "$#" -ge 2 ] || refuse "--asks takes a file"; ASKS=$2; shift 2 ;;
        --seeds) [ "$#" -ge 2 ] || refuse "--seeds takes a list such as 0,1"; SEEDS=$2; shift 2 ;;
        --*)     refuse "not a switch this path takes: $1" ;;
        *)       files="$files $1"; shift ;;
    esac
done

printf '%s\n' "$SEEDS" | grep -Eqx '[0-9]{1,6}(,[0-9]{1,6}){0,3}' || refuse "--seeds is one to four whole numbers, comma-separated"
printf '%s\n' "$ASKS" | grep -Eqx "$PATH_RE\\.json" || refuse "--asks is a .json file named by its repository path"
case "$ASKS" in *..*) refuse "--asks is a repository path, never a way out of it" ;; esac
[ -f "$ASKS" ] || refuse "no such questions file: $ASKS"

[ -n "$files" ] || refuse "name at least one candidate file under src/concordance/"
for f in $files; do
    printf '%s\n' "$f" | grep -Eqx "src/concordance/$PATH_RE" || refuse "a candidate is a file under src/concordance/, named by its repository path: $f"
    case "$f" in *..*) refuse "a candidate is a repository path, never a way out of it: $f" ;; esac
    [ -f "$f" ] || refuse "no such file: $f"
done

OUT=$(mktemp)
trap 'rm -f "$OUT"' EXIT INT TERM
echo "compare_ship: sending $(echo $files | wc -w) candidate file(s); questions $ASKS; seeds $SEEDS" >&2

# the box's half arrives with a Windows checkout's line endings; it is run from a copy with them dropped
REMOTE="d=\$(mktemp -d /tmp/face-compare.XXXXXXXX) && trap 'rm -rf \"\$d\"' EXIT && tar -xf - -C \"\$d\" && tr -d '\\r' < \"\$d/$BOXHALF\" > \"\$d/box.sh\" && sh \"\$d/box.sh\" \"\$d\" '$DEST' '$SEEDS' '$ASKS'"
rc=0
# shellcheck disable=SC2086 — the file names were each checked against PATH_RE above
tar -cf - $files "$READER" "$BOXHALF" "$ASKS" \
    | ssh -i "$KEY" -o BatchMode=yes -o ConnectTimeout=20 -o ServerAliveInterval=20 "$HOST" "$REMOTE" > "$OUT" || rc=$?

grep -v "^GATHERS_JSON " "$OUT" | cut -c1-220 >&2 || true
[ "$rc" -eq 0 ] || refuse "the box's half ended with exit $rc; nothing is compared"
grep -q "^GATHERS_JSON " "$OUT" || refuse "no walk came back; nothing is compared"
"$PY" "$READER" compare "$OUT"
