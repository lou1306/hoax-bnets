#!/bin/bash

## CONFIGURATION #############################################################
RUNS=$1         # Number of simultion per tool per model
LENGTH=10000    # Max number of steps in each simulation
##############################################################################
# Please do not change below this line
##############################################################################
if [ -z "$RUNS" ]; then
    RUNS=1000
fi

# Models to simulate
BNETS=$(find benchmarks -name "*.bnet")
TOOLS=${TOOLS:-'aeon biolqm pbn rbn'}
# hoaxbn needs a local hoax checkout on the bnets branch; opt in explicitly.
# The AllSAT hoax tools need the pinned sympy revision, so skip them then.
if [ -n "$HOAX_BN" ]; then
    TOOLS="$TOOLS hoaxbn"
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
        if [ -f "${bnet/.bnet/.pbn}" ]; then
            echo "Running assa on ${bnet/.bnet/.pbn} ($run/$RUNS)"
            uv run assa ${bnet/.bnet/.pbn} $LENGTH > /dev/null
        else
            echo "Skipping assa (no ${bnet/.bnet/.pbn})"
        fi
        for tool in $TOOLS; do
            echo "Running $tool on $bnet ($run/$RUNS)"
            uv run $tool $bnet $LENGTH > /dev/null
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
