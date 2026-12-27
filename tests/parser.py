import unittest
import json
from pathlib import Path

from pywl import realtime


def fetch_json_stub(content, status_code):
    def stub(url, params):
        return status_code, json.loads(content)

    return stub


class ParsingTestCase(unittest.TestCase):

    def setUp(self):
        data_dir = Path(__file__).parent / 'data'

        with open(data_dir / 'singlestation.json') as f:
            self.single_station_json = f.read()
        with open(data_dir / 'multistation.json') as f:
            self.multi_station_json = f.read()

    def testParsingSingleStation(self):
        realtime.fetch_json = fetch_json_stub(self.single_station_json, 200)
        d = realtime.Departures(0)

        d.refresh()

        self.assertEqual(1, len(d.keys()))
        self.assertIn('Karlsplatz', d.keys(), 'Stationname not found')
        self.assertEqual(22, len(d['Karlsplatz']['departures']), 'wrong departure count')

    def testParsingMultipleStations(self):
        realtime.fetch_json = fetch_json_stub(self.multi_station_json, 200)
        d = realtime.Departures(0)
        d.refresh()

        self.assertEqual(7, len(d.keys()))
        # stops missing in the local database are named by the API response
        stations = [
            'Erzherzog-Karl-Straße', 'Karlsplatz', 'Dr.-Karl-Renner-Ring', 'Karl-Meißl-Straße', 'Karl-Bekehrty-Straße',
            'Karl-Schwed-Gasse', 'Karl-Popper-Straße']
        self.assertCountEqual(stations, list(d.keys()))
        self.assertEqual(22, len(d['Karlsplatz']['departures']), 'wrong departure count')

    def test_incomplete_departures(self):
        """ null timestamps (seen on metro lines) must not break parsing """
        j = json.loads(self.single_station_json)
        deps = j['data']['monitors'][0]['lines'][0]['departures']['departure']
        valid = sum(1 for m in j['data']['monitors'] for line in m['lines']
                    for dep in line['departures']['departure']
                    if 'countdown' in dep['departureTime'])
        deps[0]['departureTime']['timePlanned'] = None
        deps[1]['departureTime'] = {'timePlanned': None, 'timeReal': None}
        realtime.fetch_json = fetch_json_stub(json.dumps(j), 200)
        d = realtime.Departures.get_by_stops([1490])
        departures = d['Karlsplatz']['departures']
        self.assertEqual(valid - 1, len(departures))
        self.assertIsNone(departures[0]['timePlanned'])


if __name__ == '__main__':
    unittest.main(verbosity=2)
