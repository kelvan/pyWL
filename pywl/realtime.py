import json
import logging
import operator
import urllib.error
import urllib.parse
import urllib.request
import gzip
from datetime import datetime

import config
from db.database import Stop, Station, Line

logger = logging.getLogger(__name__)

apiurl = '{config.realtime_baseurl}/monitor'.format(config=config)

disruption_choices = {'short': 'stoerungkurz', 'long': 'stoerunglang',
                      'elevator': 'aufzugsinfo'}
traf_option = 'activateTrafficInfo'
position_option = 'stopId'  # was 'rbl' until the 2021 API update
def _read_response(resp):
    raw = resp.read()
    if resp.headers.get('Content-Encoding') == 'gzip':
        raw = gzip.decompress(raw)
    return json.loads(raw.decode('utf-8'))

def fetch_json(url, params):
    """ GET url with params, returns (status_code, decoded json or None)

    uses urllib instead of requests, so no third party module is needed
    (requests is not available in the default SailfishOS repositories)
    """
    url = '{}?{}'.format(url, urllib.parse.urlencode(params, doseq=True))
    logger.debug('processing %s', url)
    req = urllib.request.Request(
        url,
        headers={
            'Accept': 'application/json',
            'Accept-Encoding': 'gzip',
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=config.timeout) as r:
            return r.status, _read_response(r)
    except urllib.error.HTTPError as e:
        try:
            return e.code, _read_response(e)
        except ValueError:
            return e.code, None
    except (urllib.error.URLError, OSError, ValueError) as e:
        logger.error('unable to fetch data: %s', e)
        return None, None



def datify(date_string):
    """ parse an API timestamp, None for missing or malformed values

    (metro departures sometimes contain "timePlanned": null)
    """
    if not date_string:
        return None
    try:
        return datetime.strptime(date_string, config.datetimeformat)
    except (TypeError, ValueError):
        logger.warning('unable to parse timestamp %r', date_string)
        return None


class Departures(dict):

    def __init__(self, positions, disruptions=None):
        """ position: rbl as int or iterable
            disruptions: get disruption info ['short', 'long', 'elevator']
        """
        self.disruptions = []
        self.last_updated = None

        if isinstance(positions, int):
            self.positions = [positions]
        else:
            self.positions = positions

        self.positions = [p['id'] if isinstance(p, Stop) else p
                          for p in self.positions]

        if isinstance(disruptions, str):
            disruptions = [disruptions]
        if disruptions is not None:
            for disruption in disruptions:
                if disruption in disruption_choices:
                    self.disruptions.append(disruption_choices[disruption])
                else:
                    logger.error('invalid disruption type: %s', disruption)

    @classmethod
    def get_by_station(cls, station, disruptions=None):
        if isinstance(station, Station):
            station = station['id']
        rbl = map(operator.itemgetter('id'), Station.get(station).get_stops())
        c = cls(list(rbl), disruptions)
        c.refresh()
        return c

    @classmethod
    def get_by_stops(cls, stops, disruptions=None):
        if not stops:
            # FIXME
            return {}
        if isinstance(stops[0], Stop):
            stops = list(map(lambda st: st['id'], stops))
        c = cls(stops, disruptions)
        c.refresh()
        return c

    @classmethod
    def get_nearby(cls, lat, lon, distance=0.005):
        stops = Stop.get_nearby(lat, lon, distance)
        c = cls.get_by_station(stops)
        return c

    def refresh(self):
        # XXX too complex
        params = {position_option: self.positions}
        if len(self.disruptions) > 0:
            params[traf_option] = self.disruptions

        status_code, j = fetch_json(apiurl, params)

        if not status_code == 200:
            logger.error('unable to fetch data, statuscode: %s', status_code)

        if not j or 'message' not in j:
            self.last_status = 'no data'
            return

        self.last_status = j['message'].get('value')
        if not self.last_status == 'OK':
            logger.error('error server status: %s', self.last_status)
        if 'serverTime' in j['message']:
            self.last_updated = datify(j['message']['serverTime'])

        for stop in j.get('data', {}).get('monitors', []):
            prop = stop['locationStop']['properties']
            stopid = prop['attributes']['rbl']
            stop_db = Stop.get(stopid)
            if stop_db and stop_db['station']:
                station_name = stop_db['station']['name']
                station_type = stop_db['station']['type']
            else:
                # stop not (yet) in local database, use name from API
                station_name = prop.get('title', str(stopid))
                station_type = None
            if station_name not in self:
                self[station_name] = {'name': station_name,
                                      'type': station_type}
                self[station_name]['departures'] = []

            for line in stop['lines']:
                for dep in line['departures']['departure']:
                    deptime = dep['departureTime']
                    if deptime.get('countdown') is None:
                        # ignore empty or incomplete departures, the
                        # countdown is what gets displayed and sorted by
                        continue

                    if 'timePlanned' in deptime:
                        deptime['timePlanned'] = datify(deptime['timePlanned'])
                    if 'timeReal' in deptime:
                        deptime['timeReal'] = datify(deptime['timeReal'])
                    if 'departures' in line:
                        del(line['departures'])
                    deptime['line'] = line
                    line_db = Line.get_by_name(line['name'])
                    if line_db:
                        line['colour'] = line_db.hex_colour
                    else:
                        # Line not found in DB
                        line['colour'] = None
                    self[station_name]['departures'].append(deptime)
