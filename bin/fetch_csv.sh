#!/bin/sh
# Download the Wiener Linien reference data (format since 2021)
BASE=https://www.wienerlinien.at/ogd_realtime/doku/ogd

for f in haltestellen haltepunkte linien fahrwegverlaeufe; do
    wget "$BASE/wienerlinien-ogd-$f.csv" -O "wienerlinien-ogd-$f.csv" || exit 1
done
