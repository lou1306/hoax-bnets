#/bin/bash

CONF=$(mktemp)
mv $CONF $CONF.toml
sed "s/bound = 1/bound = $2/" ./boolnet_random_walk/hoax-random.toml > $CONF.toml
outcome=$(gtime uv run hoax "$1" --config "$CONF.toml" 2>&1 > /dev/null)

steps=$(echo "$outcome" | grep 'steps done in' | awk '{print $1}' | awk -F: '{print $(NF)}' )
time=$(echo "$outcome" | grep total | awk '{print $(NF-1)}' )
echo "$outcome" | grep resident
rm $CONF.toml


model=$(basename "$1" '.bnet')
[ $model == 'model' ] && model=$(basename $(dirname $1) | awk -F_ '{print tolower($NF)}' | tr -d '[]') 

echo "hoax,$model,$steps,$time" > /dev/stderr


