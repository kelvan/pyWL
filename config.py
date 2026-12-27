import os

proj_dir = os.path.dirname(__file__)

realtime_baseurl = 'https://www.wienerlinien.at/ogd_realtime'
routing_baseurl = 'https://www.wienerlinien.at/ogd_routing/XML_TRIP_REQUEST2'

datetimeformat = '%Y-%m-%dT%H:%M:%S.%f%z'

# reference data (stations, stops, lines) used by db/importer.py / bin/fetch_csv.sh
csv_baseurl = 'https://www.wienerlinien.at/ogd_realtime/doku/ogd'

# network timeout in seconds
timeout = 15

database = os.path.join(proj_dir, 'stations.db')
