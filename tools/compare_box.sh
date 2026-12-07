#!/bin/sh
# THE COMPARISON PATH, the box's half. It is never deployed: tools/compare_ship.sh sends it inside a bundle, it
# runs from the temporary directory the bundle was opened in, and that directory is removed when it ends.
#
#   sh compare_box.sh <bundle dir> <the engine's directory> <seeds, comma-separated> <asks file inside the bundle>
#
# The bundle holds the candidate files at their repository paths (src/concordance/...), tools/face_gathers.py and
# the questions. Two source trees are built INSIDE the bundle directory and nowhere else:
#   old  a copy of the engine's src as it stands on this machine
#   new  the same copy with the candidate files laid over it
# and tools/face_gathers.py walks each, at each seed, in a transient unit with the hive's own environment file
# and limits, so each arm reads what the hive would read and can cost no more than the hive may.
#
# It writes nothing outside the bundle directory. It restarts nothing and installs nothing. The engine that is
# serving never sees the candidate files. It refuses to run beside the hive, or with less than 3.5 G to spare.
set -eu

B=$1; DEST=$2; SEEDS=$3; ASKS=$4
refuse() { echo "compare_box: refused: $*"; exit 2; }

cd "$DEST" || refuse "the engine's directory is not here"
[ -d src/concordance ] && [ -x .venv/bin/python ] || refuse "this is not the engine's directory"
[ -f "$B/tools/face_gathers.py" ] && [ -f "$B/$ASKS" ] && [ -d "$B/src/concordance" ] || refuse "the bundle is not whole"
if systemctl is-active --quiet nh-hive.service 2>/dev/null; then refuse "the hive is running; this never runs beside it"; fi
avail=$(awk '/MemAvailable/ {print int($2/1024)}' /proc/meminfo)
# THE FLOOR IS 3.5 G (2026-12-02, the owner's word). It was 4 G: the 3 G an arm is capped at and 1 G beside it.
# The first morning the box held 4.0 G available, both engines having been restarted cold together by an automatic
# update, 3,974 MB was refused and no reading could be made. An arm has been measured at 2.5 G at most, and the
# hive runs the same walk each day with no floor at all. The cap is unchanged: an arm that reaches 3 G is ended.
[ "$avail" -ge 3584 ] || refuse "only $avail MB is available; an arm may take 3 G and the floor is 3,584 MB"

# the hive's own environment file: the switches and the frozen shelves this machine really runs with
envfile=$(systemctl show nh-hive.service -p EnvironmentFiles --value 2>/dev/null | awk '{print $1}')
[ -n "$envfile" ] && [ -f "$envfile" ] || refuse "the hive's environment file could not be read"

for arm in old new; do
    mkdir "$B/$arm"
    cp -r src "$B/$arm/src"
    find "$B/$arm" -name __pycache__ -type d -prune -exec rm -rf {} +
done
(cd "$B/src" && find . -type f) | while IFS= read -r f; do
    mkdir -p "$B/new/src/$(dirname "$f")"
    cp "$B/src/$f" "$B/new/src/$f"
done
differing=$(diff -rq "$B/old/src" "$B/new/src" | wc -l)
echo "compare_box: $(date -u +%H:%M:%SZ) · $avail MB available · $differing file(s) differ between the two trees"
diff -rq "$B/old/src" "$B/new/src" | sed -e "s#$B/##g" -e 's/^/compare_box:   /' || true
[ "$differing" -ge 1 ] || refuse "the candidate files are what this machine already holds; there is nothing to compare"

state() {   # what a read-only run must leave as it found it
    w=$(sha256sum data/wants.jsonl 2>/dev/null | cut -c1-16)
    c=$(ls -la --time-style=+%s data/.cache 2>/dev/null | awk 'NR>1 && $7!="." && $7!=".." {print $6, $7}' | sort | sha256sum | cut -c1-12)
    echo "$w $c"
}
before=$(state)

for seed in $(echo "$SEEDS" | tr ',' ' '); do
    for arm in old new; do
        sudo -n systemd-run --wait --pipe --collect --quiet --uid="$(id -un)" --gid="$(id -gn)" \
            -p WorkingDirectory="$DEST" -p EnvironmentFile="$envfile" \
            -p MemoryMax=3G -p MemorySwapMax=0 -p Nice=15 -p IOSchedulingClass=idle \
            -E PYTHONPATH="$B/$arm/src" -E CONCORDANCE_DATA_DIR="$DEST/data" -E NH_REPO_ROOT="$DEST" \
            -E PYTHONIOENCODING=utf-8 -E PYTHONHASHSEED="$seed" -E PYTHONDONTWRITEBYTECODE=1 \
            "$DEST/.venv/bin/python" "$B/tools/face_gathers.py" walk --src "$B/$arm/src" --asks "$B/$ASKS" --arm "$arm" \
            || echo "compare_box: the $arm tree at seed $seed did not finish (exit $?)"
        echo "compare_box: $arm, seed $seed, done $(date -u +%H:%M:%SZ)"
    done
done

after=$(state)
[ "$before" = "$after" ] && echo "compare_box: the want list and the load cache are as they were" \
    || echo "compare_box: !! the want list or the load cache changed during the run ($before -> $after)"
