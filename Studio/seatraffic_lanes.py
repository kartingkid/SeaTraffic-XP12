#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
seatraffic_lanes.py - approximate deep-sea shipping lanes (cargo, tanker, cruise) for SeaTraffic.

SeaTraffic's OpenStreetMap data only contains ferries, so cargo / tanker / cruise ships never appear unless routes of those
types exist. This module provides hand-built lanes around the British Isles and NW Europe as chains of waypoints.

IMPORTANT: these are APPROXIMATE, hand-chosen waypoints for flight-sim scenery - not survey data, not traffic separation
scheme coordinates, and not for navigation. Waypoints are kept well offshore; check them on the map preview before use
(the GUI has a "Check against map tiles" button that tests every lane for land).
"""
import math

# ---------------------------------------------------------------------------------------------------------
# Waypoints  id: (lat, lon, label)
# ---------------------------------------------------------------------------------------------------------
WP = {
    # Atlantic / Western Approaches / Celtic Sea
    'atl_w': (49.00, -10.00, 'Atlantic W of the Western Approaches'),
    'atl_far': (48.00, -22.00, 'Mid-Atlantic (transatlantic)'),
    'wapp_w': (49.50, -7.20, 'Western Approaches (SW of Scilly)'),
    'fastnet_w': (51.00, -10.00, 'SW of Fastnet'),
    'celtic_mid': (51.20, -8.00, 'Celtic Sea'),
    'sw_lands': (50.40, -6.20, 'W of Cornwall'),
    'bristol_w': (51.30, -5.30, 'Bristol Channel approach'),
    'milford': (51.58, -5.45, 'Milford Haven approach'),
    'cork': (51.55, -8.10, 'Cork approach'),
    # Irish Sea
    'stg_s': (51.80, -6.10, "St George's Channel S"),
    'stg_n': (52.50, -5.30, "St George's Channel N"),
    'irish_mid': (53.70, -5.00, 'Irish Sea (mid)'),
    'mersey': (53.60, -3.50, 'Liverpool / Mersey Bar'),
    'dublin': (53.35, -5.80, 'Dublin approach'),
    'nchan_s': (54.30, -5.30, 'Irish Sea (north)'),
    'belfast': (54.70, -5.34, 'Belfast approach'),
    'ncp': (55.25, -5.93, 'North Channel'),
    'nc_exit': (55.40, -6.05, 'North Channel NW exit'),
    'rathlin_n': (55.45, -6.45, 'N of Rathlin'),
    'malin_nw': (55.62, -7.25, 'NW of Malin Head'),
    'atl_nw': (55.90, -8.30, 'Atlantic NW of Ireland'),
    'atl_n': (56.20, -10.00, 'Atlantic N'),
    # English Channel / Dover Strait
    'chan_w': (49.20, -5.30, 'Channel W entrance'),
    'chan_w2': (49.95, -3.30, 'Channel W'),
    'chan_mid': (50.05, -1.60, 'Channel (mid)'),
    'chan_e': (50.15, 0.00, 'Channel E'),
    'dover_sw': (50.55, 0.70, 'Dover Strait SW'),
    'dover': (51.00, 1.45, 'Dover Strait'),
    'dover_ne': (51.40, 2.05, 'Dover Strait NE'),
    'nab': (50.62, -0.88, 'Southampton / Nab'),
    'le_havre': (49.60, -0.20, 'Le Havre approach'),
    'cherbourg': (49.85, -1.60, 'Cherbourg approach'),
    # North Sea
    'north_hinder': (52.00, 2.80, 'North Hinder'),
    'maas': (52.00, 3.55, 'Rotterdam / Maas approach'),
    'zeebrugge': (51.48, 3.00, 'Zeebrugge / Antwerp approach'),
    'thames': (51.62, 1.62, 'Thames / Black Deep'),
    'felixstowe': (51.93, 1.52, 'Felixstowe / Harwich'),
    'north_sea_mid': (52.70, 2.30, 'Southern North Sea'),
    'nsea_c': (54.50, 3.00, 'Central North Sea'),
    'ijmuiden': (52.55, 4.00, 'IJmuiden approach'),
    'wadden_w': (53.50, 4.60, 'W of the Wadden Islands'),
    'wadden_n': (54.10, 6.00, 'N of the Wadden Islands'),
    'germ_bight': (54.05, 7.40, 'German Bight'),
    'elbe': (54.00, 8.00, 'Elbe approach'),
    'esbjerg': (55.40, 7.70, 'Esbjerg approach'),
    'jutland_w': (57.00, 7.50, 'W of Jutland'),
    'skag_w': (57.90, 9.20, 'Skagerrak W'),
    'skagen': (57.95, 10.90, 'Skagen'),
    'humber': (53.55, 0.60, 'Humber approach'),
    'flamb': (54.25, 0.35, 'E of Flamborough Head'),
    'tees': (54.72, -0.75, 'Tees approach'),
    'tyne': (55.05, -1.10, 'Tyne approach'),
    'berwick_e': (55.80, -1.20, 'E of Berwick'),
    'forth': (56.10, -2.10, 'Forth approach'),
    'montrose_e': (56.70, -1.70, 'E of Montrose'),
    'aberdeen': (57.15, -1.70, 'Aberdeen approach'),
    'stavanger': (58.80, 4.70, 'Stavanger approach'),
    'bergen': (60.40, 4.00, 'Bergen approach'),
    # Biscay / Iberia
    'ushant_w': (48.65, -6.05, 'W of Ushant'),
    'ushant_s': (48.00, -6.00, 'SW of Ushant'),
    'biscay_nw': (46.80, -4.50, 'Bay of Biscay (NW)'),
    'st_nazaire': (47.05, -2.70, 'Saint-Nazaire approach'),
    'bordeaux': (45.60, -1.60, 'Gironde approach'),
    'bilbao': (43.70, -3.10, 'Bilbao approach'),
    'santander': (43.75, -3.80, 'Santander approach'),
    'finisterre_w': (43.00, -10.20, 'W of Cape Finisterre'),
    'portugal_w': (40.00, -10.30, 'W of Portugal'),
    'lisbon_w': (38.60, -9.85, 'Lisbon approach'),
    'stvincent_sw': (36.70, -9.80, 'SW of Cape St Vincent'),
    'gibraltar_w': (35.95, -6.45, 'Gulf of Cadiz / Strait approach'),
}


class Lane:
    def __init__(self, group, name, types, chain, review=False):
        self.group, self.name, self.types, self.chain, self.review = group, name, tuple(types), tuple(chain), review

    def points(self):
        return [WP[k][:2] for k in self.chain]


G_CH, G_NS, G_IS, G_AT = ('English Channel & Dover Strait', 'North Sea & Skagerrak',
                          'Irish Sea & Celtic Sea', 'Atlantic, Biscay & Iberia')

_CH_W = ['dover_ne', 'dover', 'dover_sw', 'chan_e', 'chan_mid', 'chan_w2', 'chan_w']       # Dover Strait -> Channel W entrance
LANES = [
    # ---- English Channel & Dover Strait
    Lane(G_CH, 'Rotterdam - Biscay', ('cargo', 'tanker'), ['maas', 'north_hinder'] + _CH_W + ['ushant_w']),
    Lane(G_CH, 'Rotterdam - Western Approaches', ('cargo', 'tanker'), ['maas', 'north_hinder'] + _CH_W + ['wapp_w', 'atl_w']),
    Lane(G_CH, 'Antwerp-Zeebrugge - Biscay', ('cargo',), ['zeebrugge'] + _CH_W + ['ushant_w']),
    Lane(G_CH, 'Hamburg - Western Approaches', ('cargo',),
         ['elbe', 'germ_bight', 'wadden_n', 'wadden_w', 'ijmuiden', 'north_hinder'] + _CH_W + ['wapp_w', 'atl_w']),
    Lane(G_CH, 'Felixstowe - Biscay', ('cargo',), ['felixstowe'] + _CH_W + ['ushant_w']),
    Lane(G_CH, 'Thames - Western Approaches', ('cargo',), ['thames'] + _CH_W + ['wapp_w', 'atl_w']),
    Lane(G_CH, 'Southampton - Western Approaches', ('cargo', 'tanker'), ['nab', 'chan_mid', 'chan_w2', 'chan_w', 'wapp_w', 'atl_w']),
    Lane(G_CH, 'Southampton - North Sea', ('cargo',), ['nab', 'chan_e', 'dover_sw', 'dover', 'dover_ne', 'north_hinder']),
    Lane(G_CH, 'Le Havre - North Sea', ('cargo',), ['le_havre', 'chan_e', 'dover_sw', 'dover', 'dover_ne', 'north_hinder']),
    Lane(G_CH, 'Le Havre - Biscay', ('cargo',), ['le_havre', 'chan_mid', 'chan_w2', 'chan_w', 'ushant_w']),
    Lane(G_CH, 'Cherbourg - Western Approaches', ('cargo',), ['cherbourg', 'chan_w2', 'chan_w', 'wapp_w', 'atl_w']),
    Lane(G_CH, 'Southampton - Lisbon (cruise)', ('cruise',),
         ['nab', 'chan_mid', 'chan_w2', 'chan_w', 'ushant_w', 'finisterre_w', 'portugal_w', 'lisbon_w']),
    Lane(G_CH, 'Southampton - Bergen (cruise)', ('cruise',),
         ['nab', 'chan_e', 'dover_sw', 'dover', 'dover_ne', 'north_hinder', 'nsea_c', 'stavanger', 'bergen']),
    Lane(G_CH, 'Southampton - Transatlantic (cruise)', ('cruise',),
         ['nab', 'chan_mid', 'chan_w2', 'chan_w', 'wapp_w', 'atl_w', 'atl_far']),
    Lane(G_CH, 'Southampton - Hamburg (cruise)', ('cruise',),
         ['nab', 'chan_e', 'dover_sw', 'dover', 'dover_ne', 'north_hinder', 'ijmuiden', 'wadden_w', 'wadden_n', 'germ_bight', 'elbe']),
    # ---- North Sea & Skagerrak
    Lane(G_NS, 'Rotterdam - Hamburg', ('cargo',), ['maas', 'ijmuiden', 'wadden_w', 'wadden_n', 'germ_bight', 'elbe']),
    Lane(G_NS, 'Humber - Rotterdam', ('cargo', 'tanker'), ['humber', 'north_sea_mid', 'north_hinder', 'maas']),
    Lane(G_NS, 'Tees - Rotterdam', ('cargo', 'tanker'), ['tees', 'flamb', 'humber', 'north_sea_mid', 'north_hinder', 'maas']),
    Lane(G_NS, 'Forth - Rotterdam', ('cargo', 'tanker'),
         ['forth', 'berwick_e', 'tyne', 'tees', 'flamb', 'humber', 'north_sea_mid', 'north_hinder', 'maas']),
    Lane(G_NS, 'Aberdeen - Stavanger', ('tanker',), ['aberdeen', 'stavanger']),
    Lane(G_NS, 'Stavanger - Tees', ('tanker',), ['stavanger', 'tees']),
    Lane(G_NS, 'Bergen - Stavanger', ('tanker',), ['bergen', 'stavanger']),
    Lane(G_NS, 'Esbjerg - Elbe', ('cargo',), ['esbjerg', 'germ_bight', 'elbe']),
    Lane(G_NS, 'Skagerrak - Elbe', ('cargo',), ['skagen', 'skag_w', 'jutland_w', 'esbjerg', 'germ_bight', 'elbe']),
    Lane(G_NS, 'Aberdeen - Forth coastal', ('cargo',), ['aberdeen', 'montrose_e', 'forth']),
    # ---- Irish Sea & Celtic Sea
    Lane(G_IS, 'Liverpool - Celtic Sea', ('cargo', 'tanker'), ['mersey', 'irish_mid', 'stg_n', 'stg_s', 'celtic_mid', 'fastnet_w']),
    Lane(G_IS, 'Dublin - Celtic Sea', ('cargo',), ['dublin', 'stg_n', 'stg_s', 'celtic_mid', 'fastnet_w']),
    Lane(G_IS, 'Cork - Fastnet', ('cargo', 'tanker'), ['cork', 'celtic_mid', 'fastnet_w']),
    Lane(G_IS, 'Milford Haven - Atlantic', ('tanker',), ['milford', 'fastnet_w']),
    Lane(G_IS, 'Bristol Channel - Western Approaches', ('cargo', 'tanker'), ['bristol_w', 'sw_lands', 'wapp_w', 'atl_w']),
    Lane(G_IS, 'Belfast - Atlantic (North Channel)', ('cargo',),
         ['belfast', 'ncp', 'nc_exit', 'rathlin_n', 'malin_nw', 'atl_nw', 'atl_n'], review=True),
    Lane(G_IS, 'Liverpool - Atlantic (North Channel)', ('cargo',),
         ['mersey', 'irish_mid', 'nchan_s', 'belfast', 'ncp', 'nc_exit', 'rathlin_n', 'malin_nw', 'atl_nw', 'atl_n'], review=True),
    # ---- Atlantic, Biscay & Iberia
    Lane(G_AT, 'Western Approaches - Biscay', ('cargo', 'tanker'), ['atl_w', 'wapp_w', 'ushant_w']),
    Lane(G_AT, 'Biscay - Cape Finisterre', ('cargo', 'tanker'), ['ushant_w', 'finisterre_w']),
    Lane(G_AT, 'Finisterre - Lisbon', ('cargo',), ['finisterre_w', 'portugal_w', 'lisbon_w']),
    Lane(G_AT, 'Lisbon - Gibraltar approach', ('cargo', 'tanker'), ['lisbon_w', 'stvincent_sw', 'gibraltar_w']),
    Lane(G_AT, 'Bilbao - Ushant', ('cargo',), ['bilbao', 'biscay_nw', 'ushant_s', 'ushant_w']),
    Lane(G_AT, 'Santander - Ushant', ('cargo',), ['santander', 'biscay_nw', 'ushant_s', 'ushant_w']),
    Lane(G_AT, 'Saint-Nazaire - Ushant', ('cargo', 'tanker'), ['st_nazaire', 'biscay_nw', 'ushant_s', 'ushant_w']),
    Lane(G_AT, 'Bordeaux - Ushant', ('cargo',), ['bordeaux', 'biscay_nw', 'ushant_s', 'ushant_w']),
]
GROUPS = [G_CH, G_NS, G_IS, G_AT]


# ---------------------------------------------------------------------------------------------------------
# Geometry
# ---------------------------------------------------------------------------------------------------------
R_EARTH_KM = 6371.0


def dist_km(a, b):
    la1, lo1, la2, lo2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 2 * R_EARTH_KM * math.asin(min(1.0, math.sqrt(h)))


def length_km(points):
    return sum(dist_km(a, b) for a, b in zip(points, points[1:]))


def densify(points, max_km=40.0):
    """Insert points along each leg so no segment is longer than max_km (straight in lat/lon, like the waypoint chain)."""
    out = [points[0]]
    for a, b in zip(points, points[1:]):
        n = max(1, int(math.ceil(dist_km(a, b) / max_km)))
        for i in range(1, n + 1):
            f = i / float(n)
            out.append((a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f))
    return out


def offset_polyline(points, metres):
    """Shift a polyline sideways (positive = to the right of travel) by `metres`."""
    out = []
    n = len(points)
    for i, p in enumerate(points):
        a, b = points[max(i - 1, 0)], points[min(i + 1, n - 1)]
        coslat = math.cos(math.radians(p[0]))
        dx, dy = (b[1] - a[1]) * coslat, (b[0] - a[0])
        ln = math.hypot(dx, dy) or 1.0
        nx, ny = dy / ln, -dx / ln                      # right-hand normal in (east, north)
        dlat = ny * metres / 111320.0
        dlon = nx * metres / (111320.0 * coslat)
        out.append((p[0] + dlat, p[1] + dlon))
    return out


def lane_routes(lane, types=None, parallel=False, parallel_m=1000.0, max_km=40.0):
    """-> [(type, name, [(lat, lon), ...])]  (one route per vessel type; two parallel offset routes if parallel)"""
    pts = densify(lane.points(), max_km)
    out = []
    for t in (lane.types if types is None else types):
        if parallel:
            out.append((t, '%s [%s] A' % (lane.name, t), offset_polyline(pts, parallel_m)))
            out.append((t, '%s [%s] B' % (lane.name, t), list(reversed(offset_polyline(list(reversed(pts)), parallel_m)))))
        else:
            out.append((t, '%s [%s]' % (lane.name, t), pts))
    return out


# ---------------------------------------------------------------------------------------------------------
# Self-check against well-known coast points (development sanity test) and against map tiles (runtime)
# ---------------------------------------------------------------------------------------------------------
COAST = [
    (51.127, 1.322, 'Dover'), (51.14, 1.37, 'South Foreland'), (50.915, 0.975, 'Dungeness'), (50.737, 0.245, 'Beachy Head'),
    (50.72, -0.79, 'Selsey Bill'), (50.576, -1.297, "St Catherine's Pt"), (50.66, -1.59, 'Needles'), (50.51, -2.456, 'Portland Bill'),
    (50.22, -3.64, 'Start Point'), (50.18, -4.27, 'Eddystone'), (49.96, -5.20, 'Lizard'), (50.07, -5.71, "Land's End"),
    (50.05, -6.07, 'Seven Stones'), (49.87, -6.45, 'Bishop Rock'), (49.92, -6.31, "St Mary's (Scilly)"), (50.55, -5.03, 'Trevose Head'),
    (51.02, -4.53, 'Hartland Pt'), (51.17, -4.67, 'Lundy'), (51.63, -4.70, 'Caldey'), (51.70, -5.28, 'Skokholm'), (51.72, -5.67, 'Smalls'),
    (51.68, -5.18, "St Ann's Head"), (51.90, -5.31, "St David's Head"), (52.03, -5.07, 'Strumble Head'), (52.76, -4.80, 'Bardsey'),
    (53.31, -4.70, 'South Stack'), (53.42, -4.29, 'Point Lynas'), (53.33, -3.87, 'Great Orme'), (53.36, -3.32, 'Point of Ayr'),
    (53.56, -3.10, 'Formby'), (53.82, -3.05, 'Blackpool'), (54.05, -3.25, 'Walney'), (54.50, -3.64, 'St Bees Head'),
    (54.63, -4.85, 'Mull of Galloway'), (54.65, -5.16, 'Corsewall Pt'), (55.26, -5.12, 'Ailsa Craig'), (55.31, -5.80, 'Mull of Kintyre'),
    (55.30, -6.20, 'Rathlin Island'), (55.20, -6.05, 'Torr Head'), (55.59, -6.33, 'Mull of Oa (Islay)'), (55.80, -6.50, 'Islay W'),
    (55.27, -8.25, 'Tory Island'), (55.38, -7.37, 'Malin Head'), (55.43, -7.23, 'Inishtrahull'), (54.77, -5.70, 'Black Head'),
    (54.65, -5.58, 'Orlock Pt'), (54.69, -5.50, 'Copeland Is'), (54.37, -5.55, 'Strangford'), (54.20, -5.80, 'Dundrum'),
    (53.38, -6.06, 'Howth Head'), (52.97, -6.00, 'Wicklow Head'), (52.20, -6.20, 'Tuskar Rock'), (52.17, -6.37, 'Carnsore Pt'),
    (52.12, -6.93, 'Hook Head'), (51.83, -8.00, 'Ballycotton'), (51.79, -8.26, "Roche's Pt"), (51.61, -8.53, 'Old Head of Kinsale'),
    (51.53, -8.95, 'Galley Head'), (51.39, -9.60, 'Fastnet'), (51.45, -9.82, 'Mizen Head'), (51.44, -9.50, 'Cape Clear'),
    (54.06, -4.82, 'Calf of Man'), (54.22, -4.70, 'Peel (IoM)'), (54.42, -4.37, 'Point of Ayre (IoM)'), (54.30, -4.31, 'Maughold'),
    (51.375, 1.445, 'North Foreland'), (51.25, 1.50, 'Goodwin Sands'), (52.08, 1.57, 'Orfordness'), (52.48, 1.76, 'Lowestoft'),
    (52.82, 1.54, 'Happisburgh'), (52.93, 1.30, 'Cromer'), (52.98, 1.00, 'Blakeney Pt'), (53.58, 0.11, 'Spurn Head'),
    (53.73, 0.03, 'Withernsea'), (54.12, -0.08, 'Flamborough Head'), (54.28, -0.40, 'Scarborough'), (54.49, -0.61, 'Whitby'),
    (54.69, -1.18, 'Hartlepool'), (54.92, -1.36, 'Sunderland'), (55.02, -1.42, 'Tynemouth'), (55.34, -1.54, 'Coquet Island'),
    (55.62, -1.65, 'Farne Islands'), (55.67, -1.78, 'Holy Island'), (55.77, -2.00, 'Berwick'), (55.90, -2.13, 'St Abbs Head'),
    (56.00, -2.52, 'Dunbar'), (56.08, -2.64, 'Bass Rock'), (56.19, -2.56, 'Isle of May'), (56.28, -2.59, 'Fife Ness'),
    (56.43, -2.39, 'Bell Rock'), (56.71, -2.45, 'Montrose'), (56.88, -2.20, 'Todhead'), (57.14, -2.04, 'Girdle Ness'),
    (57.50, -1.78, 'Peterhead'), (50.87, 1.585, 'Cap Gris-Nez'), (50.97, 1.85, 'Calais'), (50.73, 1.58, 'Boulogne'),
    (49.92, 0.96, "Pointe d'Ailly"), (49.68, 0.16, "Cap d'Antifer"), (49.51, 0.07, 'Cap de la Heve'), (49.28, -0.25, 'Ouistreham'),
    (49.70, -1.26, 'Pointe de Barfleur'), (49.72, -1.96, 'Cap de la Hague'), (49.72, -2.20, 'Alderney'), (49.73, -2.37, 'Casquets'),
    (49.45, -2.58, 'Guernsey'), (49.20, -2.13, 'Jersey'), (48.85, -3.00, 'Brehat'), (48.47, -5.10, 'Ushant'), (48.40, -4.95, 'Molene'),
    (48.33, -4.77, 'Pointe St-Mathieu'), (48.04, -4.73, 'Pointe du Raz'), (47.80, -4.37, "Penmarc'h"), (47.72, -3.99, 'Glenan'),
    (47.64, -3.45, 'Groix'), (47.33, -3.15, 'Belle-Ile'), (47.30, -2.52, 'Le Croisic'), (47.13, -2.23, 'Pointe de St-Gildas'),
    (47.00, -2.20, 'Noirmoutier'), (46.72, -2.35, "Ile d'Yeu"), (46.49, -1.80, 'Les Sables'), (46.20, -1.40, 'Ile de Re'),
    (45.95, -1.35, 'Oleron'), (45.57, -1.06, 'Pointe de Grave'), (44.65, -1.25, 'Arcachon'), (43.50, -1.55, 'Biarritz'),
    (43.40, -3.05, 'Bilbao coast'), (43.45, -2.75, 'Cabo Machichaco'), (43.47, -3.80, 'Santander'), (43.65, -5.85, 'Cabo Penas'),
    (43.77, -7.87, 'Cabo Ortegal'), (43.38, -8.41, 'A Coruna'), (42.88, -9.27, 'Cape Finisterre'), (42.22, -8.90, 'Cies'),
    (39.36, -9.40, 'Peniche'), (39.41, -9.51, 'Berlengas'), (38.78, -9.50, 'Cabo da Roca'), (38.42, -9.22, 'Cabo Espichel'),
    (37.95, -8.87, 'Sines'), (37.02, -9.00, 'Cabo S. Vicente'), (37.00, -7.90, 'Faro'), (37.20, -6.95, 'Huelva'), (36.53, -6.30, 'Cadiz'),
    (36.18, -6.04, 'Cape Trafalgar'), (36.00, -5.60, 'Tarifa'), (35.79, -5.92, 'Cape Spartel'), (35.46, -6.03, 'Asilah'),
    (51.05, 2.37, 'Dunkirk'), (51.15, 2.70, 'Nieuwpoort'), (51.23, 2.92, 'Ostend'), (51.33, 3.20, 'Zeebrugge'), (51.44, 3.57, 'Vlissingen'),
    (51.98, 4.12, 'Hook of Holland'), (52.37, 4.53, 'Zandvoort'), (52.96, 4.75, 'Den Helder'), (53.19, 4.85, 'Texel N'),
    (53.30, 5.00, 'Vlieland'), (53.40, 5.30, 'Terschelling'), (53.45, 5.80, 'Ameland'), (53.50, 6.20, 'Schiermonnikoog'),
    (53.58, 6.70, 'Borkum'), (53.70, 7.20, 'Norderney'), (53.78, 7.90, 'Wangerooge'), (53.72, 8.00, 'Minsener Oog'),
    (53.87, 8.70, 'Cuxhaven'), (53.97, 8.40, 'Scharhorn'), (54.18, 7.88, 'Helgoland'), (54.90, 8.30, 'Sylt'), (55.10, 8.50, 'Romo'),
    (55.40, 8.40, 'Fano'), (55.56, 8.08, 'Blavands Huk'), (56.70, 8.20, 'Thyboron'), (57.10, 8.60, 'Hanstholm'),
    (57.60, 9.96, 'Hirtshals'), (57.74, 10.63, 'Skagen'), (57.44, 10.55, 'Frederikshavn'), (59.30, 4.90, 'Utsira'),
    (59.07, 5.40, 'Kvitsoy'), (58.45, 6.00, 'Egersund'), (57.98, 7.05, 'Lindesnes'), (59.70, 5.20, 'Bomlo'), (60.77, 4.70, 'Fedje'),
]


def coast_check(min_km=12.0, step_km=10.0, lanes=None, review_km=8.0):
    """Development self-test: densified lane points that come closer than min_km to a known coast point.
    -> [(lane name, lat, lon, coast point name, km)]"""
    bad = []
    for lane in (lanes or LANES):
        for lat, lon in densify(lane.points(), step_km):
            for clat, clon, cname in COAST:
                if abs(clat - lat) > 0.25 or abs(clon - lon) > 0.5:
                    continue
                d = dist_km((lat, lon), (clat, clon))
                if d < (review_km if lane.review else min_km):
                    bad.append((lane.name, round(lat, 3), round(lon, 3), cname, round(d, 1)))
    return bad


OSM_SEA = (170, 211, 223)         # OpenStreetMap standard tile colour for water (#aad3df)


def check_points_on_tiles(points, fetch, zoom=8, tol=14):
    """Sample map tiles at the points. Returns (n_land, n_unknown, land_points[:8]).
    fetch(z, x, y) -> PIL image (OSM standard style) or None. A point is 'land' if the pixel (3x3 majority) is not sea-blue."""
    cache, n_land, n_unknown, samples = {}, 0, 0, []
    n = 256.0 * (2 ** zoom)
    for lat, lon in points:
        lat = max(-85.0511, min(85.0511, lat))
        px = (lon + 180.0) / 360.0 * n
        py = (1.0 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2.0 * n
        tx, ty = int(px // 256), int(py // 256)
        key = (tx, ty)
        if key not in cache:
            cache[key] = fetch(zoom, tx, ty)
        im = cache[key]
        if im is None:
            n_unknown += 1
            continue
        ix, iy = int(px - tx * 256), int(py - ty * 256)
        water = 0
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                x, y = min(255, max(0, ix + dx)), min(255, max(0, iy + dy))
                r, g, b = im.getpixel((x, y))[:3]
                if abs(r - OSM_SEA[0]) <= tol and abs(g - OSM_SEA[1]) <= tol and abs(b - OSM_SEA[2]) <= tol:
                    water += 1
        if water < 5:
            n_land += 1
            if len(samples) < 8:
                samples.append((round(lat, 3), round(lon, 3)))
    return n_land, n_unknown, samples


def check_lane_on_tiles(lane, fetch, zoom=8, step_km=6.0):
    """-> dict(samples, land, unknown, land_points)"""
    pts = densify(lane.points(), step_km)
    land, unknown, where = check_points_on_tiles(pts, fetch, zoom)
    return dict(samples=len(pts), land=land, unknown=unknown, land_points=where)


def tiles_needed(lanes, zoom=8, step_km=6.0):
    """Set of (x, y) map tiles a tile check of these lanes would touch (to tell the user what will be downloaded)."""
    n = 256.0 * (2 ** zoom)
    tiles = set()
    for lane in lanes:
        for lat, lon in densify(lane.points(), step_km):
            lat = max(-85.0511, min(85.0511, lat))
            px = (lon + 180.0) / 360.0 * n
            py = (1.0 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2.0 * n
            tiles.add((int(px // 256), int(py // 256)))
    return tiles
