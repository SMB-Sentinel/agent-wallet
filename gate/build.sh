#!/bin/bash
# Compiles the gate with Rattle's own first stage: AnTT runs a Rattle compiler that is written in AnTT.
# RATTLE is a checkout of github.com/anthropics/rattle with antt built (cargo build --release -p antt, in antt/).
set -euo pipefail
here=$(dirname "$(realpath "$0")") rattle=$(realpath "${RATTLE:?a checkout of anthropics/rattle}")
export ANTT=$rattle/antt/target/release/antt WORK=${WORK:-$here/work} JOBS=${JOBS:-2} JOB_MEMORY=${JOB_MEMORY:-4}
mkdir -p "$WORK" "$here/../bin" "$rattle/rattle/build/cargo/release"
cp "$ANTT" "$rattle/rattle/build/cargo/release/antt"
(cd "$rattle/rattle" && source bootstrap/steps.sh && { [ -d build/call-table ] || generate_sources; bootstrap/mounts/generate.sh; })
printf 'core %s\nos %s\ngate %s os\n' "$rattle/rattle/library/core/src/lib.rt" "$here/os/lib.rt" "$here/src/main.rt" > "$WORK/crates"
"$rattle/rattle/reference/stage0/stage0.sh" --unproved "$WORK/crates" "$here/../bin/gate"
