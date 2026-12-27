====
pyWL
====

python lib for WienerLinien API

Station DB
----------

use `python -m db.importer` to import wienerlinien stop/station/line csv

uses the reference data published since 2021 (haltestellen, haltepunkte,
linien, fahrwegverlaeufe), download them with the `bin/fetch_csv.sh` script and
run the importer in the same directory

Realtime API
------------

https://www.wienerlinien.at/ogd_realtime/monitor?stopId=... (no API key needed)

Only the python standard library is required at runtime.

CLI
---

`python3 -m ui.cli`

e.g. `python3 -m ui.cli -l U1`
