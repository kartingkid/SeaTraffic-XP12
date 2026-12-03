#!/usr/bin/python3
# -*- coding: utf-8 -*-
#
# nst0022 2020-08-31 converted from Python2 to Python3
#
# Build maritime routes, categorised by traffic type = [ leisure | tourist | cruise | ped/sml | ped/med | veh/sml | veh/med | veh/big | cargo | tanker | mil ]
#
# Top-level documentation: http://wiki.openstreetmap.org/wiki/Marine_navigation and http://wiki.openstreetmap.org/wiki/Marine_Mapping
#
# Primary way tags for ped/* and veh/* :
#   route = ferry
#   name = <name>
#   ref = <line number/route code if applicable>
#   motor_vehicle = yes|no
#   hgv = yes|no
#   motorcar = yes|no
#   foot = yes|no
# See http://wiki.openstreetmap.org/wiki/Tag:route=ferry
#
# Primary way tags for tourist :
#   route = ferry
#   name = <name>
#   ref = <line number/route code if applicable>
#   ferry = tourist
# See http://wiki.openstreetmap.org/wiki/Proposed_features/ferry
#
# Primary way tags for cruise :
#   route = cruise
#   name = <name>
#   ref = <line number/route code if applicable>
# or:
#   route = ferry
#   ferry = cruise
#   name = <name>
#   ref = <line number/route code if applicable>
# See http://wiki.openstreetmap.org/wiki/Proposed_features/ferry
#
# Primary tags for leisure :
#   not implemented - perhaps look for node|area with tag leisure=marina and create routes around it
# See http://wiki.openstreetmap.org/wiki/Tag:leisure=marina
#
# Primary tags for cargo | tanker :
#   not implemented - perhaps look for way with tag seamark:type=separation_lane (only ~100 hits in OSM database)
#     See http://wiki.openstreetmap.org/wiki/OpenSeaMap/Seamark_Tag_Values
#   or perhaps look for way with tag mooring=commercial and create routes around it (only ~50 hits in OSM database)
#     See http://wiki.openstreetmap.org/wiki/Key:mooring
#   or perhaps look for way with tag man_made=pier and create routes around it
#     See http://wiki.openstreetmap.org/wiki/Tag:man_made=pier
#
# Primary tags for mil :
#   not implemented - perhaps look for node|area with tag military=naval_base and create routes around it
# See http://wiki.openstreetmap.org/wiki/Tag:military=naval_base
#
#


import argparse
from operator import attrgetter
from math import acos, cos, sin, radians
from sys import exit
from urllib.parse import urlencode
from urllib3 import PoolManager
from xml.parsers.expat import ParserCreate

# http://wiki.openstreetmap.org/wiki/Overpass_API
# Alternatives if this one is busy: https://overpass.kumi.systems/api/interpreter
server = 'https://overpass-api.de/api/interpreter'
USER_AGENT = 'seatraffic-buildroutes/py3 (personal use)'   # Overpass may reject anonymous/default agents

timeout = 1800	# server and client timeout [s]

radius = 6378145	# from sim/physics/earth_radius_m

# Search areas as (south, west, north, east).
# Overpass returns every ferry/cruise way that has at least ONE node inside the box, together with ALL of that
# way's nodes - so a crossing such as Portsmouth-Bilbao or Rosslare-Cherbourg is returned complete as long as
# one end is inside the box.
REGIONS = {
    # UK, Ireland, Isle of Man, Channel Islands, Scilly, Orkney, Shetland, Hebrides, St Kilda, Dover-Calais etc.
    'british-isles': [(49.0, -11.0, 61.5, 2.0)],
    # the above plus the continental coast from northern Spain to Denmark/southern Norway/Sweden's west coast
    'nw-europe': [(43.0, -11.0, 62.0, 13.0)],
    # whole of Europe incl. Mediterranean, Baltic, Black Sea and the Atlantic islands (large download!)
    'europe': [(30.0, -32.0, 72.0, 42.0)],
    # everything (very large download, the original behaviour)
    'world': [None],
}


class Node:

    def __init__(self, id, lat, lon):
        self.id = id	# just for debugging
        self.lat = lat
        self.lon = lon
        self.ways = []	# Ways that use this node

    def __repr__(self):
        return "%11.7f %12.7f" % (self.lat, self.lon)

    def distanceto(self, to):
        a1 = radians(self.lat)
        b1 = radians(self.lon)
        a2 = radians(to.lat)
        b2 = radians(to.lon)
        if a1 == a2 and b1 == b2: return 0
        x = (cos(a1)*cos(b1)*cos(a2)*cos(b2) + cos(a1)*sin(b1)*cos(a2)*sin(b2) + sin(a1)*sin(a2))
        if x >= 1: return 0
        if x < -1: x = -1
        return radius * acos(x)


class Way:

    DEFAULTNAME = 'Unnamed'

    def __init__(self, id):
        self.id = id	# just for debugging
        self.name = Way.DEFAULTNAME
        self.nodes = []
        self.length = 0
        self.cruise = None
        self.hgv = None
        self.car = None
        self.vehicle = None
        self.foot = None
        self.tourist = None

    def __repr__(self):
        return "%-10d %s %s" % (self.id, self.name, self.nodes)

    def removefrom(self, ways):
        # Remove this way from ways, tidying up nodes
        for node in self.nodes:
            if self in node.ways:	# might be already removed if this way is a loop
                node.ways.remove(self)
        if self in ways:		# might be already removed by a recursive call
            ways.remove(self)

        for i in range(1, len(self.nodes)-1):
            node = self.nodes[i]
            while node.ways:
                # way forks - remove the fork too
                node.ways[0].removefrom(ways)

    def recalclength(self):
        self.length = 0
        for i in range(len(self.nodes)-1):
            self.length += self.nodes[i].distanceto(self.nodes[i+1])


class Parser:

    def __init__(self, nodes, ways):
        self.nodes = nodes
        self.ways = ways
        self.datadate = None
        self.parser = ParserCreate()
        self.parser.StartElementHandler = self.startelement
        self.parser.EndElementHandler = self.endelement
        self.currentway = None

    def parse(self, data):
        self.parser.Parse(data, True)

    def OSMbool(self, value):
        # http://wiki.openstreetmap.org/wiki/Key:access
        if value in ['yes', 'permissive', 'designated', 'private', 'official']:
            return True
        elif value in ['no', 'delivery']:
            return False
        elif value in ['unknown']:
            return None
        else:
            try:
                int(value)	# e.g. <tag k="foot" v="50"/>
                return True
            except ValueError:
                return False

    def startelement(self, name, attributes):
        if name == 'node':
            self.nodes[int(attributes['id'])] = Node(int(attributes['id']), float(attributes['lat']), float(attributes['lon']))
        elif name == 'way':
            self.currentway = Way(int(attributes['id']))
            self.ways.append(self.currentway)
        elif name == 'meta':
            self.datadate = attributes['osm_base']
        elif not self.currentway:
            pass	# ignore tags etc unless we're in the middle of a Way definition
        elif name == 'nd':
            node = self.nodes[int(attributes['ref'])]	# assumes referenced node has already been parsed
            node.ways.append(self.currentway)
            self.currentway.nodes.append(node)
        elif name == 'tag':
            tag = attributes['k']
            value = attributes['v']
            way = self.currentway
            if tag == 'name':
                way.name = value.strip(' "\'-')
            elif tag.startswith('name'):		# Pick any language-specific name if no generic name
                if way.name == Way.DEFAULTNAME:
                    way.name = value.strip(' "\'-')
            elif tag == 'ref':
                way.name += (" #" + value)	# relies on tags being alphabetically sorted so that ref comes after name
            elif tag == 'hgv':
                way.hgv = self.OSMbool(value)
            elif tag == 'motorcar':
                way.car = self.OSMbool(value)
            elif tag == 'motor_vehicle':
                way.vehicle = self.OSMbool(value)
            elif tag == 'foot':
                way.foot = self.OSMbool(value)
            elif tag == 'ferry':
                # http://wiki.openstreetmap.org/wiki/Proposed_features/ferry
                if value.startswith('crui'):
                    way.cruise = True
                elif value == 'tourist':
                    way.tourist = True
                elif value in ['trunk', 'primary', 'secondary']:
                    if way.hgv is not False: way.hgv = True
                elif value in ['tertiary']:
                    if way.hgv is not True: way.hgv = False
                    if way.car is not False: way.car = True
                elif value in ['local', 'express_boat']:
                    if way.vehicle is not True: way.vehicle = False
                    if way.foot is not False: way.foot = True
            elif tag == 'route':
                if value == 'cruise':
                    way.cruise = True

    def endelement(self, name):
        if name == 'way':
            self.currentway.name = self.currentway.name[:128]	# Completely arbitrary limit.
            self.currentway.recalclength()
            self.currentway = None


def build_query(bboxes):
    # bboxes: list of (s,w,n,e) tuples, or [None] for no restriction
    parts = []
    for b in bboxes:
        area = '' if b is None else '(%s)' % ','.join(str(v) for v in b)
        parts.append('way[route~"^ferry$|^cruise$"][bridge!~"."]%s;' % area)
    return '[timeout:%d];(%s>;);out;' % (timeout, ''.join(parts))


def download(query, outfile):
    print("Querying %s - this will take a while" % server)
    http = PoolManager()
    h = http.request('POST', server,
                     body=urlencode({'data': query}),
                     headers={'Content-Type': 'application/x-www-form-urlencoded', 'User-Agent': USER_AGENT},
                     timeout=timeout)
    print("Downloading results")
    if h.status != 200:
        print("Overpass returned HTTP %d: %s" % (h.status, h.data[:500].decode('utf-8', 'replace')))
        exit(1)
    data = h.data.decode('utf-8')
    h.release_conn()
    if '<remark>' in data and 'error' in data.split('<remark>')[1][:200].lower():
        print("Overpass reported an error (timeout/out of memory?) - try a smaller region:\n" +
              data.split('<remark>')[1][:300])
        exit(1)
    with open(outfile, 'w', encoding='utf-8') as h:	# dump XML for analysis / reuse with --offline
        h.write(data)
    return data


# main #################################################################

argp = argparse.ArgumentParser(description='Build SeaTraffic routes from OpenStreetMap ferry/cruise ways')
argp.add_argument('--region', choices=sorted(REGIONS), default='british-isles',
                  help='preset search area (default: %(default)s)')
argp.add_argument('--bbox', metavar='S,W,N,E', help='custom bounding box, overrides --region, e.g. 49,-11,61.5,2')
argp.add_argument('--offline', action='store_true', help='reuse an existing routes.osm instead of downloading')
argp.add_argument('--extra', default='extra_routes.txt',
                  help='optional hand-made routes appended verbatim (e.g. cargo/tanker lanes); default: %(default)s')
args = argp.parse_args()

if args.offline:
    with open('routes.osm', encoding='utf-8') as h:
        data = h.read()
else:
    if args.bbox:
        bboxes = [tuple(float(v) for v in args.bbox.split(','))]
        assert len(bboxes[0]) == 4, '--bbox needs four comma-separated numbers'
    else:
        bboxes = REGIONS[args.region]
    data = download(build_query(bboxes), 'routes.osm')

nodes = {}	# Node by id
ways = []	# List so sort is stable

parser = Parser(nodes, ways)
parser.parse(data)
datadate = parser.datadate
if not ways:
    print("Query failed!")
    exit(1)

# Dump raw data for analysis - open in Excel with Data->Import or Data->Get External Data
with open('routes.csv', 'w', encoding='utf-8') as h:
    h.write('way,name,length,vehicle,hgv,car,foot,cruise,tourist\n')
    for way in ways:
        h.write('%d,"%s",%d,%s,%s,%s,%s,%s,%s\n' % ((way.id, way.name.replace('"', '""'), way.length) + tuple(['' if x is None else x for x in (way.vehicle, way.hgv, way.car, way.foot, way.cruise, way.tourist)])))

# arbitrary constants
LENGTH_CUTOFF = 50	# want to allow eg Woolwich ferry and Glastonbury-Rocky Hill
LENGTH_PED_MED = 2000	# assume foot-only access over this length is a medium-sized boat
LENGTH_VEH_MED = 2000	# assume coastal or inland (e.g. François Lake Ferry=3km)
LENGTH_VEH_BIG = 20000	# assume seagoing over 20km
LENGTH_UNK_PED = 500	# assume unspecified is foot-only under this length


# Process ##############################################################

# look for ways that share nodes
# this code assumes that we have no extraneous nodes - i.e. nodes that link to a way not in 'ways' - so filter out any
# unwanted ways in the original OSM query
nways = len(ways)
nmerged = nforked = nmess = 0
for node in list(nodes.values()):
    if len(node.ways) <= 1: continue	# common case
    # for simplicity we just examine the longest way at each node
    node.ways.sort(key=attrgetter('length'), reverse=True)
    way0 = node.ways[0]

    # check for loop e.g. "whale watching" in Guerrero Negro, Mexico
    while len(node.ways) > 1:
        if way0 == node.ways[1]:
            if not way0.cruise and not way0.hgv and not way0.car:
                way0.tourist = True	# Assume loops are tourist boats
            node.ways.pop(0)
        else:
            break

    # check for single logical route split into multiple routes e.g. "14 / Actv" in Venice
    i = 1
    while i < len(node.ways):
        wayi = node.ways[i]
        if wayi.name != way0.name or wayi is way0:
            i += 1
            continue
        if node == way0.nodes[-1] == wayi.nodes[0]:
            # other way starts where this way ends; merge it in
            way0.nodes = way0.nodes + wayi.nodes[1:]
        elif node == way0.nodes[0] == wayi.nodes[-1]:
            # other way ends where this way starts; merge it in
            way0.nodes = wayi.nodes + way0.nodes[1:]
        elif node == way0.nodes[-1] == wayi.nodes[-1]:
            # other way ends where this way ends; merge it in reversed
            wayi.nodes.reverse()
            way0.nodes = way0.nodes + wayi.nodes[1:]
        elif node == way0.nodes[0] == wayi.nodes[0]:
            # other way starts where this way starts; merge it in reversed
            # (original Python 2 code tested the same condition as the case above, so this was never reached)
            wayi.nodes.reverse()
            way0.nodes = wayi.nodes + way0.nodes[1:]
        elif node != way0.nodes[0] and node != way0.nodes[-1]:
            # other way joins this way in the middle - i.e. a fork.
            # it is probably an alternate route - e.g. Calais - so just discard it
            wayi.removefrom(ways)
            nforked += 1
            continue
        else:
            # we join other way in the middle - i.e. a mess
            # FIXME: Do something
            i += 1
            nmess += 1
            continue

        # we merged wayi into way0 - fix things up
        if wayi.cruise: way0.cruise = True
        if wayi.vehicle: way0.vehicle = True
        if wayi.hgv: way0.hgv = True
        if wayi.car: way0.car = True
        if wayi.foot: way0.foot = True
        if wayi.tourist: way0.tourist = True
        for nodei in wayi.nodes:
            if wayi in nodei.ways: nodei.ways.remove(wayi)	# might not be present if this is a loop
            if way0 not in nodei.ways: nodei.ways.append(way0)
        ways.remove(wayi)
        way0.recalclength()	# NB: the original reused the loop variable 'i' here, which broke the outer loop
        nmerged += 1


# Output ###############################################################

# filter out loops and tiny routes
sortedways = sorted([w for w in ways if w.length >= LENGTH_CUTOFF], key=attrgetter('name'))

print("%d OSM Ways, of which %d were merged, %d rejected forks, %d too small.\nResulting in %d routes, %d of which are a mess." % (nways, nmerged, nforked, len(ways)-len(sortedways), len(sortedways), nmess))

counts = {}
with open('routes.txt', 'w', encoding='utf-8') as h:
    h.write('\uFEFF# OSM export %s\n# Map data \u00A9 OpenStreetMap contributors - http://www.openstreetmap.org/, licensed under ODbL - http://opendatacommons.org/licenses/odbl/\n\n' % datadate)	# start with BOM to signify this is utf-8
    for way in sortedways:

        if way.cruise:
            ferrytype = 'cruise'
        elif way.tourist:
            ferrytype = 'tourist'
        elif way.vehicle is False or (way.foot and not (way.hgv or way.car)) or (way.car is False and not way.hgv):
            if way.length >= LENGTH_PED_MED:
                ferrytype = 'ped/med'
            else:
                ferrytype = 'ped/sml'
        elif way.hgv:	# HGV explicitly allowed - don't use small ferry
            if way.length >= LENGTH_VEH_BIG:
                ferrytype = 'veh/big'
            else:
                ferrytype = 'veh/med'
        elif way.hgv is False or (way.car and not way.hgv):	# HGV explicitly or implicitly denied - don't use big ferry
            if way.length >= LENGTH_VEH_MED:
                ferrytype = 'veh/med'
            else:
                ferrytype = 'veh/sml'
        elif way.vehicle or way.foot is False:
            if way.length >= LENGTH_VEH_BIG:
                ferrytype = 'veh/big'
            elif way.length >= LENGTH_VEH_MED:
                ferrytype = 'veh/med'
            else:
                ferrytype = 'veh/sml'
        else:
            # No access specified - roughly 50% of cases
            if way.length >= LENGTH_VEH_BIG:
                ferrytype = 'veh/big'
            elif way.length >= LENGTH_VEH_MED:
                ferrytype = 'veh/med'
            elif way.length >= LENGTH_UNK_PED:
                ferrytype = 'veh/sml'
            else:
                ferrytype = 'ped/sml'

        counts[ferrytype] = counts.get(ferrytype, 0) + 1
        h.write('%s\t%s\n' % (ferrytype, way.name))
        for node in way.nodes:
            h.write('%s\n' % node)
        h.write('\n')

    # Optional hand-made routes (cargo, tanker, mil, leisure ... in the same format) appended verbatim
    try:
        with open(args.extra, encoding='utf-8-sig') as x:
            extra = x.read()
        h.write('\n' + extra.rstrip('\n') + '\n')
        print("Appended %s" % args.extra)
    except FileNotFoundError:
        pass

print(', '.join('%s: %d' % kv for kv in sorted(counts.items())))
