#!/bin/bash

## CONFIGURATION #############################################################
RUNS=$1         # Number of simultion per tool per model
LENGTH=10000    # Max number of steps in each simulation
# Optional weight overrides for hoaxbn, e.g.
# HOAXBN_WEIGHTS='-wCycD=0.1 -wCycE=0.2'
HOAXBN_WEIGHTS=${HOAXBN_WEIGHTS:-}
# Optional per-run seed (run index added to SEED_BASE).
SEED_BASE=${SEED_BASE:-}
# Set SKIP_ASSA=1 for comparisons that do not need the ASSA baseline.
SKIP_ASSA=${SKIP_ASSA:-}
##############################################################################
# Please do not change below this line
##############################################################################
if [ -z "$RUNS" ]; then
    RUNS=1000
fi

# Models to simulate.  Override BNETS to restrict a comparison.
BNETS=${BNETS:-$(find benchmarks -name "*.bnet")}
TOOLS=${TOOLS:-'aeon biolqm pbn rbn'}
# hoaxbn needs a local hoax checkout on the bnets branch; opt in explicitly.
# The AllSAT hoax tools need the pinned sympy revision, so skip them then.
if [ -n "$HOAX_BN" ]; then
    case " $TOOLS " in
        *" hoaxbn "*|*" hoaxbn-stutter "*|*" hoaxbn-async "*|*" hoaxbn-async-weighted "*)
            ;;
        *)
            TOOLS="$TOOLS hoaxbn" ;;
    esac
    HOAX_SCRIPTS=''
else
    HOAX_SCRIPTS='scripts/hoax.sh scripts/hoax-old.sh'
fi

trap ctrl_c INT

function ctrl_c() {
    echo "[Ctrl + C]"
    exit 130
}

if [ -z "$HOAX_BN" ]; then
    $(cd boolnet_random_walk && uv lock &> /dev/null && uv sync &> /dev/null)
fi

source boolnet_random_walk/.venv/bin/activate
# Keep the local editable hoax checkout used by hoaxbn.
export UV_NO_SYNC=1
for bnet in $BNETS; do
    for run in $(seq 1 $RUNS); do
        if [ -n "$SEED_BASE" ]; then
            export WALK_SEED=$((SEED_BASE + run))
            export HOAX_SEED=$((SEED_BASE + run))
        fi
        if [ -z "$SKIP_ASSA" ]; then
            if [ -f "${bnet/.bnet/.pbn}" ]; then
                echo "Running assa on ${bnet/.bnet/.pbn} ($run/$RUNS)"
                uv run assa ${bnet/.bnet/.pbn} $LENGTH > /dev/null
            else
                echo "Skipping assa (no ${bnet/.bnet/.pbn})"
            fi
        fi
        for tool in $TOOLS; do
            echo "Running $tool on $bnet ($run/$RUNS)"
            case "$tool" in
                hoaxbn)
                    uv run hoaxbn $bnet $LENGTH $HOAXBN_WEIGHTS > /dev/null ;;
                hoaxbn-stutter)
                    uv run hoaxbn $bnet $LENGTH --stutter \
                        $HOAXBN_WEIGHTS > /dev/null ;;
                hoaxbn-async)
                    uv run hoaxbn $bnet $LENGTH --async > /dev/null ;;
                hoaxbn-async-weighted)
                    uv run hoaxbn $bnet $LENGTH --async-weighted \
                        $HOAXBN_WEIGHTS > /dev/null ;;
                *)
                    uv run $tool $bnet $LENGTH > /dev/null ;;
            esac
        done
        for script in $HOAX_SCRIPTS; do
            echo "Running $script on $bnet ($run/$RUNS)"
            bash $script $bnet $LENGTH > /dev/null
        done
    done
    if [ -z "$HOAX_BN" ]; then
        echo "Running hoax_cache on $bnet ($run/$RUNS)"
        uv run hoax_cache $bnet $LENGTH $RUNS > /dev/null
    fi
done
