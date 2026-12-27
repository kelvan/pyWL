#!/usr/bin/env python3
"""
Build stations.db from the Wiener Linien open data reference CSVs.

Since 2021 Wiener Linien publishes these files (download with bin/fetch_csv.sh),
run from the directory containing them:  PYTHONPATH=<pyWL dir> python3 -m db.importer

  wienerlinien-ogd-haltestellen.csv      DIVA;PlatformText;Municipality;MunicipalityID;Longitude;Latitude
  wienerlinien-ogd-haltepunkte.csv       StopID;DIVA;StopText;Municipality;MunicipalityID;Longitude;Latitude
  wienerlinien-ogd-linien.csv            LineID;LineText;SortingHelper;Realtime;MeansOfTransport
  wienerlinien-ogd-fahrwegverlaeufe.csv  LineID;PatternID;StopSeqCount;StopID;Direction

They are mapped onto the existing database schema:
  station (DIVA)  -> stations      stop (StopID = former RBL) -> stops
  line            -> lines         route patterns             -> lines_stops / lines_stations
"""

import re
import csv
import sys
from collections import defaultdict

from .database import (conn, c, Commune, Line, Station, Stop,
                       LineStop, LineStation)

line_file = 'wienerlinien-ogd-linien.csv'
station_file = 'wienerlinien-ogd-haltestellen.csv'
stop_file = 'wienerlinien-ogd-haltepunkte.csv'
pattern_file = 'wienerlinien-ogd-fahrwegverlaeufe.csv'

# importer use first matching colour
COLOURS = (
    (re.compile('S.+'), 0x2d1d8f), ('U1', 0xe4121d), ('U2', 0xa349a4),
    ('U3', 0xff7f27), ('U4', 0x22b14c), ('U5', 0x00bfbf), ('U6', 0xa76745)
)

# Direction in fahrwegverlaeufe is 1/2, the database uses H(in)/R(etour)
DIRECTIONS = {'1': 'H', '2': 'R', 'H': 'H', 'R': 'R'}


def read_csv(filename):
    # files may start with a UTF-8 BOM
    with open(filename, 'r', encoding='utf-8-sig', newline='') as f:
        for row in csv.DictReader(f, delimiter=';'):
            yield {k.strip(): (v or '').strip() for k, v in row.items() if k}


def to_float(value):
    try:
        return float(value.replace(',', '.'))
    except (AttributeError, ValueError):
        return None


def line_colour(name):
    for colour_check, colour in COLOURS:
        if hasattr(colour_check, 'match') and colour_check.match(name) or \
                colour_check == name:
            return colour
    return None


def import_lines():
    n = 0
    for info in read_csv(line_file):
        name = info['LineText']
        Line(int(info['LineID']), name, info['Realtime'] == '1',
             info['MeansOfTransport'], None, line_colour(name)).save(False)
        n += 1
    conn.commit()
    return n


def import_stations():
    n = 0
    for info in read_csv(station_file):
        if not info['DIVA'].isdigit():
            continue
        if info.get('MunicipalityID', '').isdigit():
            Commune(int(info['MunicipalityID']), info['Municipality']).save(False)
            commune = int(info['MunicipalityID'])
        else:
            commune = 0
        Station(int(info['DIVA']), info['PlatformText'], None, commune,
                to_float(info['Latitude']), to_float(info['Longitude']),
                None).save(False)
        n += 1
    conn.commit()
    return n


def import_stops():
    n = 0
    for info in read_csv(stop_file):
        if not info['StopID'].isdigit() or not info['DIVA'].isdigit():
            continue
        diva = int(info['DIVA'])
        if not Station.get(diva):
            # stop belongs to a station missing in haltestellen.csv
            Station(diva, info['StopText'], None, 0,
                    to_float(info['Latitude']), to_float(info['Longitude']),
                    None).save(False)
        Stop(int(info['StopID']), info['StopText'],
             to_float(info['Latitude']), to_float(info['Longitude']),
             diva, None, None).save(False)
        n += 1
    conn.commit()
    return n


def import_patterns():
    # (line, pattern) -> [(seq, stop, direction)]
    patterns = defaultdict(list)
    for info in read_csv(pattern_file):
        if not (info['LineID'].isdigit() and info['StopID'].isdigit()):
            continue
        direction = DIRECTIONS.get(info['Direction'])
        if direction is None:
            continue
        patterns[(int(info['LineID']), info['PatternID'])].append(
            (int(info['StopSeqCount'] or 0), int(info['StopID']), direction))

    # longest pattern per line and direction is the main route, it
    # defines the stop order; stops of shorter patterns are only added
    # if not already known
    main = {}
    for (lid, pid), stops in patterns.items():
        key = (lid, stops[0][2])
        if key not in main or len(stops) > len(patterns[main[key]]):
            main[key] = (lid, pid)
    ordered = sorted(patterns, key=lambda k: k not in main.values())

    n = 0
    for lid, pid in ordered:
        for seq, sid, direction in sorted(patterns[(lid, pid)]):
            stop = c.execute('SELECT station_id FROM stops WHERE id=?',
                             (sid,)).fetchone()
            if not stop:
                continue
            c.execute('INSERT OR IGNORE INTO %s VALUES (?,?,?,?)'
                      % LineStop.__tablename__, (lid, sid, direction, seq))
            c.execute('INSERT OR IGNORE INTO %s VALUES (?,?)'
                      % LineStation.__tablename__, (lid, stop[0]))
            n += 1
    conn.commit()
    return n


if __name__ == '__main__':
    for step, func in (('lines', import_lines), ('stations', import_stations),
                       ('stops', import_stops),
                       ('line/stop relations', import_patterns)):
        print('importing %s: %d' % (step, func()), file=sys.stderr)
