#!/bin/bash

vars=$(java -jar bioLQM-0.6.1.jar "$1" -r random | tr -d '\n' | wc -c)
state=$(LC_ALL=C tr -dc 0-1 </dev/urandom | head -c $vars)
echo $state
tmpname=$(mktemp -u -p.)
mkfifo "$tmpname"

java -jar bioLQM-0.6.1.jar "$1" -r random -i $state -m "$(($2-1))" | tee "$tmpname" &
count=$(wc -l <"$tmpname")
echo $(($count))
rm "$tmpname"

