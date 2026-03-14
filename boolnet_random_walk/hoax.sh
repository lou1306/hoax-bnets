#/bin/bash

CONF=$(mktemp)
mv $CONF $CONF.toml
sed "s/bound = 1/bound = $2/" ./hoax-random.toml > $CONF.toml
outcome=$(uv run hoax "$1" --config "$CONF.toml" 2>&1 > /dev/null)

steps=$(echo "$outcome" | grep 'steps done in' | awk '{print $1}' | awk -F: '{print $(NF)}' )
time=$(echo "$outcome" | grep total | awk '{print $(NF-1)}' )
rm $CONF.toml


model=$(basename "$1" '.bnet')
[ $model == 'model' ] && model=$(basename $(dirname $1) | awk -F_ '{print tolower($NF)}' | tr -d '[]') 

echo "hoax,$model,$steps,$time" > /dev/stderr


