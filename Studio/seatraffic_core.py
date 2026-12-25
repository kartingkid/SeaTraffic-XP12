#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
seatraffic_core.py - data model and file formats for SeaTraffic Route Studio.
No GUI dependencies, so everything here can be unit-tested headless.

  * Route model, routes.txt reader/writer (SeaTraffic's own format)
  * KML / KMZ reader and writer (Google Earth)
  * OBJ8 mesh loader + simple projector (vessel preview)
  * Vessel catalogue, library.txt generator, settings store

Ship kinds, speeds and half-lengths come from Marginal's SeaTraffic source (src/seatraffic.c);
the default model list comes from src/models.c.
"""
import csv
import uuid
import tempfile
import itertools
import json
import math
import os
import re
import zipfile
import xml.etree.ElementTree as ET
from collections import OrderedDict, namedtuple
from dataclasses import dataclass, field
from pathlib import Path

EARTH_RADIUS = 6378145.0   # same value buildroutes.py / SeaTraffic use [m]
APP_DIR = Path(os.environ.get('SEATRAFFIC_STUDIO_SETTINGS', str(Path.home() / '.seatraffic_gui')))

# ---------------------------------------------------------------------------------------------------------
# Ship kinds
# ---------------------------------------------------------------------------------------------------------
ShipType = namedtuple('ShipType', 'token label speed semilen colour')   # speed [m/s], semilen [m]

SHIP_TYPES = [
    ShipType('leisure', 'Leisure boat',           2,   8, '#9b59b6'),
    ShipType('tourist', 'Tourist boat',           3,  15, '#e67e22'),
    ShipType('cruise',  'Cruise ship',           12,  80, '#e84393'),
    ShipType('ped/sml', 'Passenger ferry, small', 11,  11, '#27ae60'),
    ShipType('ped/med', 'Passenger ferry, medium', 16, 21, '#16a085'),
    ShipType('veh/sml', 'Vehicle ferry, small',    5,  11, '#3498db'),
    ShipType('veh/med', 'Vehicle ferry, medium',   6,  30, '#1f5fbf'),
    ShipType('veh/big', 'Vehicle ferry, large',   10,  76, '#e74c3c'),
    ShipType('cargo',   'Cargo / container',       8,  95, '#d4ac0d'),
    ShipType('tanker',  'Tanker',                  8, 125, '#7f8c8d'),
    ShipType('fishing', 'Fishing vessel',          5,  15, '#00897b'),
    ShipType('military','Military / naval vessel',10,  65, '#596b80'),
    ShipType('tug',     'Tug / harbour towage',    5,  15, '#a56a43'),
    ShipType('service', 'Service / workboat',      6,  20, '#7957b5'),
]
TYPE_BY_TOKEN = OrderedDict((t.token, t) for t in SHIP_TYPES)
TYPE_TOKENS = list(TYPE_BY_TOKEN)
MS_TO_KNOTS = 1.943844


def type_colour(token):
    t = TYPE_BY_TOKEN.get(token)
    return t.colour if t else '#555555'


def guess_type(text):
    """Find a SeaTraffic type token inside free text such as 'ped_sml', 'Ped/Sml' or 'My cargo lanes'."""
    if not text:
        return None
    s = re.sub(r'[\s/_\-]+', '_', text.strip().lower())
    for tok in TYPE_TOKENS:
        token=tok.replace('/', '_')
        # Preserve historical route/KML token detection for the original ten kinds.
        if (tok in TYPE_TOKENS[:10] and token in s) or re.search(r'(?<![a-z0-9])'+re.escape(token)+r'(?![a-z0-9])',s):
            return tok
    return None


# ---------------------------------------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------------------------------------
def haversine(p, q):
    la1, lo1, la2, lo2 = map(math.radians, (p[0], p[1], q[0], q[1]))
    a = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 2 * EARTH_RADIUS * math.asin(min(1.0, math.sqrt(a)))


_uids = itertools.count(1)


@dataclass
class Route:
    type: str
    name: str
    points: list                      # [(lat, lon), ...]
    uid: int = field(default_factory=lambda: next(_uids))
    _length: float = field(default=None, repr=False, compare=False)

    route_id: str = ""

    def length_m(self):
        if self._length is None:
            self._length = sum(haversine(a, b) for a, b in zip(self.points, self.points[1:]))
        return self._length

    def invalidate(self):
        self._length = None

    def reverse(self):
        self.points.reverse()

    def bounds(self):
        """(south, west, north, east)"""
        lats = [p[0] for p in self.points]
        lons = [p[1] for p in self.points]
        return min(lats), min(lons), max(lats), max(lons)

    def duration_s(self):
        t = TYPE_BY_TOKEN.get(self.type)
        return self.length_m() / t.speed if t else None

    def key(self):
        """Identity used to skip duplicates when merging: same name and same two end points (either direction)."""
        a = (round(self.points[0][0], 3), round(self.points[0][1], 3))
        b = (round(self.points[-1][0], 3), round(self.points[-1][1], 3))
        return (self.name.strip().lower(), tuple(sorted((a, b))))


def merge_routes(existing, new, skip_duplicates=True):
    """Append `new` to `existing` (in place). Returns (added_routes, skipped_count)."""
    seen = {r.key() for r in existing if len(r.points) >= 2}
    added, skipped = [], 0
    for r in new:
        if len(r.points) < 2:
            skipped += 1
            continue
        if skip_duplicates:
            k = r.key()
            if k in seen:
                skipped += 1
                continue
            seen.add(k)
        existing.append(r)
        added.append(r)
    return added, skipped


# ---------------------------------------------------------------------------------------------------------
# routes.txt
# ---------------------------------------------------------------------------------------------------------
DEFAULT_HEADER = [
    '# SeaTraffic routes - edited with SeaTraffic Route Studio',
    '# Ferry data \u00A9 OpenStreetMap contributors - http://www.openstreetmap.org/, licensed under ODbL - http://opendatacommons.org/licenses/odbl/',
]


def parse_routes_txt(text):
    """-> (header_lines, routes, warnings)"""
    header, routes, warnings = [], [], []
    cur = None
    for n, raw in enumerate(text.lstrip('\ufeff').splitlines(), 1):
        line = raw.strip()
        if not line:
            cur = None
            continue
        if line.startswith('#'):
            if line.startswith('# route_id=') and cur is not None:
                if cur.route_id:
                    raise ValueError('Repeated route ID at line %d' % n)
                cur.route_id = line.split('=', 1)[1].strip()
            elif not routes and cur is None:
                header.append(raw.rstrip())
            continue
        if cur is not None:
            parts = line.split()
            if len(parts) >= 2:
                try:
                    cur.points.append((float(parts[0]), float(parts[1])))
                    continue
                except ValueError:
                    pass
        if '\t' in raw:
            typ, _, name = raw.partition('\t')
        else:
            typ, _, name = line.partition(' ')
        typ = typ.strip()
        if typ not in TYPE_BY_TOKEN:
            warnings.append('line %d: unknown route type %r' % (n, typ))
        cur = Route(typ, name.strip() or 'Unnamed', [])
        routes.append(cur)
    good = [r for r in routes if len(r.points) >= 2]
    if len(good) != len(routes):
        warnings.append('%d route(s) with fewer than two points were ignored' % (len(routes) - len(good)))
    validate_ids(good)
    return header, good, warnings


def validate_ids(routes):
    seen = set()
    for r in routes:
        if not r.route_id:
            continue
        if not re.fullmatch(r'RT[0-9]{6}', r.route_id) or r.route_id == 'RT000000' or r.route_id in seen:
            raise ValueError('Invalid or duplicate route ID: ' + r.route_id)
        seen.add(r.route_id)


def metadata(header, key):
    values = [h.strip().split('=', 1)[1].strip() for h in (header or [])
              if h.strip().startswith('# ' + key + '=')]
    if len(values) > 1:
        raise ValueError('Duplicate database metadata: ' + key)
    return values[0] if values else ''


def ensure_ids(routes, header):
    validate_ids(routes)
    header = list(header or DEFAULT_HEADER)
    db = metadata(header, 'database_id') or str(uuid.uuid4())
    uuid.UUID(db)
    high = max((int(r.route_id[2:]) for r in routes if r.route_id), default=0)
    nxt = max(high + 1, int(metadata(header, 'next_route_id') or 1))
    if nxt < 1 or nxt + sum(not r.route_id for r in routes) > 1000000:
        raise ValueError('Route ID space exhausted')
    for r in routes:
        if not r.route_id:
            r.route_id = 'RT%06d' % nxt
            nxt += 1
    header = [h for h in header if not h.strip().startswith(('# database_id=', '# next_route_id='))]
    return ['# database_id=' + db, '# next_route_id=' + str(nxt)] + header


CONFIG_KEYS = {
    'route_terminals.csv': ('database_id', 'route_id', 'waypoint_index'),
    'route_settings.csv': ('database_id', 'route_id'),
    'ships.csv': ('ship_id',),
    'route_assignments.csv': ('database_id', 'route_id', 'ship_id'),
}


def inspect_config(folder, routes, header):
    """Read sidecars without modifying them; report identity/reference errors."""
    tables, errors = {}, []
    db = metadata(header, 'database_id')
    by_id = {r.route_id: r for r in routes if r.route_id}
    for name, keys in CONFIG_KEYS.items():
        path = Path(folder) / name
        if not path.exists():
            continue
        with path.open(encoding='utf-8-sig', newline='') as f:
            reader = csv.DictReader(f)
            if not set(keys).issubset(reader.fieldnames or []):
                errors.append(name + ': missing required columns')
                continue
            rows = tables[name] = list(reader)
        seen = set()
        for i, row in enumerate(rows, 2):
            prefix = '%s:%d: ' % (name, i)
            key = tuple(row.get(k) for k in keys)
            if None in key or '' in key or key in seen or None in row:
                errors.append(prefix + 'invalid or duplicate key')
            seen.add(key)
            if 'database_id' in keys and row.get('database_id') != db:
                errors.append(prefix + 'database ID mismatch')
            if 'route_id' in keys and row.get('route_id') not in by_id:
                errors.append(prefix + 'unknown route ID')
            if name == 'route_settings.csv':
                from seatraffic_schedule import validate
                try: validate(row)
                except (ValueError, TypeError) as exc: errors.append(prefix + str(exc))
            if name == 'route_terminals.csv':
                try:
                    if not 1 <= int(row['waypoint_index']) <= len(by_id[row['route_id']].points):
                        raise ValueError()
                except (ValueError, TypeError, KeyError):
                    errors.append(prefix + 'invalid waypoint index')
    ships = {r['ship_id'] for r in tables.get('ships.csv', [])}
    for row in tables.get('route_assignments.csv', []):
        if row.get('ship_id') not in ships:
            errors.append('Assignment: unknown ship ' + str(row.get('ship_id')))
    return tables, errors


def format_routes_txt(routes, header=None):
    header = ensure_ids(routes, header)
    out = ['\ufeff']      # BOM marks the file as UTF-8 for SeaTraffic
    for h in (header if header else DEFAULT_HEADER):
        out.append(h.rstrip() + '\n')
    out.append('\n')
    for r in routes:
        name = re.sub(r'[\t\r\n]+', ' ', r.name).strip() or 'Unnamed'
        out.append('%s\t%s\n' % (r.type, name))
        out.append('# route_id=%s\n' % r.route_id)
        for lat, lon in r.points:
            out.append('%11.7f %12.7f\n' % (lat, lon))
        out.append('\n')
    return ''.join(out)


# ---------------------------------------------------------------------------------------------------------
# KML / KMZ
# ---------------------------------------------------------------------------------------------------------
KML_NS = 'http://www.opengis.net/kml/2.2'


def _kml_colour(hexcol, alpha='ff'):
    h = hexcol.lstrip('#')
    return alpha + h[4:6] + h[2:4] + h[0:2]      # KML is aabbggrr


def _style_id(token):
    return 'st_' + re.sub(r'\W', '_', token)


def routes_to_kml(routes, title='SeaTraffic routes'):
    kml = ET.Element('kml', {'xmlns': KML_NS})
    doc = ET.SubElement(kml, 'Document')
    ET.SubElement(doc, 'name').text = title
    tokens = list(TYPE_TOKENS) + sorted({r.type for r in routes} - set(TYPE_TOKENS))
    for tok in tokens:
        st = ET.SubElement(doc, 'Style', {'id': _style_id(tok)})
        ls = ET.SubElement(st, 'LineStyle')
        ET.SubElement(ls, 'color').text = _kml_colour(type_colour(tok))
        ET.SubElement(ls, 'width').text = '3'
    for tok in tokens:
        group = [r for r in routes if r.type == tok]
        if not group:
            continue
        folder = ET.SubElement(doc, 'Folder')
        label = TYPE_BY_TOKEN[tok].label if tok in TYPE_BY_TOKEN else tok
        ET.SubElement(folder, 'name').text = '%s (%s)' % (tok, label)
        for r in group:
            pm = ET.SubElement(folder, 'Placemark')
            ET.SubElement(pm, 'name').text = r.name
            ET.SubElement(pm, 'description').text = '%s - %.1f km' % (tok, r.length_m() / 1000.0)
            ET.SubElement(pm, 'styleUrl').text = '#' + _style_id(tok)
            ed = ET.SubElement(pm, 'ExtendedData')
            d = ET.SubElement(ed, 'Data', {'name': 'seatraffic_type'})
            ET.SubElement(d, 'value').text = tok
            line = ET.SubElement(pm, 'LineString')
            ET.SubElement(line, 'tessellate').text = '1'
            ET.SubElement(line, 'coordinates').text = ' '.join('%.7f,%.7f,0' % (lon, lat) for lat, lon in r.points)
    ET.indent(kml)
    return '<?xml version="1.0" encoding="UTF-8"?>\n' + ET.tostring(kml, encoding='unicode') + '\n'


def write_kmz(routes, path, title='SeaTraffic routes'):
    with zipfile.ZipFile(path, 'w', zipfile.ZIP_DEFLATED) as z:
        z.writestr('doc.kml', routes_to_kml(routes, title))


def write_kml(routes, path, title='SeaTraffic routes'):
    with open(path, 'w', encoding='utf-8') as f:
        f.write(routes_to_kml(routes, title))


def _parse_coords(text):
    text = re.sub(r'\s*,\s*', ',', (text or '').strip())
    pts = []
    for tok in text.split():
        bits = tok.split(',')
        if len(bits) >= 2:
            try:
                pts.append((float(bits[1]), float(bits[0])))     # KML is lon,lat -> (lat, lon)
            except ValueError:
                pass
    return pts


def parse_kml(data, default_type='ped/sml'):
    """data: bytes or str of a KML document. -> (routes, warnings)"""
    root = ET.fromstring(data)
    for el in root.iter():
        el.tag = el.tag.rsplit('}', 1)[-1]
    routes, warnings = [], []
    skipped = {'points': 0, 'areas': 0, 'untyped': 0}

    def handle(pm, folders):
        name = (pm.findtext('name') or '').strip() or (folders[-1] if folders and folders[-1] else 'Unnamed')
        typ = None
        for d in list(pm.iter('Data')) + list(pm.iter('SimpleData')):
            if d.get('name') in ('seatraffic_type', 'type'):
                typ = guess_type(d.findtext('value') or d.text)
        if not typ:
            for cand in [pm.findtext('styleUrl')] + list(reversed(folders)):
                typ = guess_type(cand)
                if typ:
                    break
        if not typ:
            typ = default_type
            skipped['untyped'] += 1
        lines = [_parse_coords(ls.findtext('coordinates')) for ls in pm.iter('LineString')]
        for tr in pm.iter('Track'):          # gx:Track
            pts = []
            for c in tr.findall('coord'):
                bits = (c.text or '').split()
                if len(bits) >= 2:
                    pts.append((float(bits[1]), float(bits[0])))
            lines.append(pts)
        lines = [p for p in lines if len(p) >= 2]
        if not lines:
            if pm.find('.//Point') is not None:
                skipped['points'] += 1
            elif pm.find('.//Polygon') is not None:
                skipped['areas'] += 1
            return
        for i, pts in enumerate(lines, 1):
            routes.append(Route(typ, name if len(lines) == 1 else '%s (%d)' % (name, i), pts))

    def walk(el, folders):
        for ch in el:
            if ch.tag in ('Folder', 'Document'):
                walk(ch, folders + [(ch.findtext('name') or '').strip()])
            elif ch.tag == 'Placemark':
                handle(ch, folders)

    walk(root, [])
    if skipped['points']:
        warnings.append('%d point placemark(s) ignored (only lines become routes)' % skipped['points'])
    if skipped['areas']:
        warnings.append('%d polygon placemark(s) ignored' % skipped['areas'])
    if skipped['untyped']:
        warnings.append('%d route(s) had no recognisable type and were set to %r' % (skipped['untyped'], default_type))
    return routes, warnings


def read_kmz_or_kml(path, default_type='ped/sml'):
    if zipfile.is_zipfile(path):
        with zipfile.ZipFile(path) as z:
            names = [n for n in z.namelist() if n.lower().endswith('.kml')]
            if not names:
                raise ValueError('No .kml file inside %s' % os.path.basename(path))
            names.sort(key=lambda n: (n.lower() != 'doc.kml', n))
            data = z.read(names[0])
    else:
        with open(path, 'rb') as f:
            data = f.read()
    return parse_kml(data, default_type)


def read_routes_file(path, default_type='ped/sml'):
    """Dispatch on extension. -> (header_lines, routes, warnings); header is [] for KML/KMZ."""
    ext = os.path.splitext(path)[1].lower()
    if ext in ('.kmz', '.kml'):
        routes, warnings = read_kmz_or_kml(path, default_type)
        return [], routes, warnings
    with open(path, 'r', encoding='utf-8-sig', errors='replace') as f:
        return parse_routes_txt(f.read())


def write_routes_file(routes, path, header=None):
    ext = os.path.splitext(path)[1].lower()
    if ext == '.kmz':
        write_kmz(routes, path)
    elif ext == '.kml':
        write_kml(routes, path)
    else:
        data = format_routes_txt(routes, header)
        fd, tmp = tempfile.mkstemp(dir=os.path.dirname(os.path.abspath(path)))
        try:
            with os.fdopen(fd, 'w', encoding='utf-8', newline='\n') as f:
                f.write(data)
            os.replace(tmp, path)
        finally:
            if os.path.exists(tmp):
                os.unlink(tmp)


# ---------------------------------------------------------------------------------------------------------
# OBJ8 meshes (vessel preview)
# ---------------------------------------------------------------------------------------------------------
WHITE_MAT = ((1.0, 1.0, 1.0), (0.0, 0.0, 0.0))


class Mesh:
    def __init__(self, verts, faces, total_faces, uvs=None, normals=None, cuts=None, tex_name=None, mats=None):
        self.verts, self.faces, self.total_faces = verts, faces, total_faces
        self.uvs = uvs or [(0.0, 0.0)] * len(verts)
        self.cuts = cuts or [None] * len(faces)          # per-face alpha cut-off (0..1) or None = opaque
        self.mats = mats or [WHITE_MAT] * len(faces)     # per-face (diffuse rgb tint, emission rgb), from ATTR_diffuse_rgb / ATTR_emission_rgb
        self.tex_name = tex_name                         # as written in the .obj, e.g. 'Aframax.png'
        self.tex_path = None                             # resolved file on disk
        self.normals = normals if normals is not None else compute_normals(verts, faces)
        xs, ys, zs = zip(*verts)
        self.lo = (min(xs), min(ys), min(zs))
        self.hi = (max(xs), max(ys), max(zs))
        self.centre = tuple((a + b) / 2 for a, b in zip(self.lo, self.hi))
        self.dims = tuple(b - a for a, b in zip(self.lo, self.hi))        # width, height, length [m]
        self.radius = max(0.5 * math.sqrt(sum(d * d for d in self.dims)), 1e-6)


def compute_normals(verts, faces):
    """Smooth vertex normals from the triangles (used when the model has none)."""
    acc = [[0.0, 0.0, 0.0] for _ in verts]
    for a, b, c in faces:
        pa, pb, pc = verts[a], verts[b], verts[c]
        ux, uy, uz = pb[0] - pa[0], pb[1] - pa[1], pb[2] - pa[2]
        vx, vy, vz = pc[0] - pa[0], pc[1] - pa[1], pc[2] - pa[2]
        n = (uy * vz - uz * vy, uz * vx - ux * vz, ux * vy - uy * vx)
        for i in (a, b, c):
            acc[i][0] += n[0]
            acc[i][1] += n[1]
            acc[i][2] += n[2]
    out = []
    for x, y, z in acc:
        ln = math.sqrt(x * x + y * y + z * z) or 1.0
        out.append((x / ln, y / ln, z / ln))
    # triangle winding differs between exporters: orient the normals away from the model's centre
    cx = sum(v[0] for v in verts) / len(verts)
    cy = sum(v[1] for v in verts) / len(verts)
    cz = sum(v[2] for v in verts) / len(verts)
    outward = sum(n[0] * (v[0] - cx) + n[1] * (v[1] - cy) + n[2] * (v[2] - cz) for n, v in zip(out, verts))
    if outward < 0:
        out = [(-x, -y, -z) for x, y, z in out]
    return out


def load_obj8(path, max_faces=None):
    """Read complete geometry; legacy max_faces is accepted but never subsamples."""
    verts, uvs, normals, idx, runs = [], [], [], [], []
    tex_name = None
    cut = gcut = None                # current alpha cut-off state (see ATTR_no_blend / ATTR_blend / ATTR_shadow_blend)
    mat = WHITE_MAT                  # current material: (diffuse tint, emission)
    with open(path, 'r', encoding='utf-8', errors='replace') as f:
        head = []
        for line in f:
            p = line.split()
            if not p:
                continue
            c = p[0]
            if len(head) < 3 and c not in ('VT',):
                head.append(c)
            if c == 'VT' and len(p) >= 4:
                verts.append((float(p[1]), float(p[2]), float(p[3])))
                normals.append((float(p[4]), float(p[5]), float(p[6])) if len(p) >= 7 else (0.0, 0.0, 0.0))
                uvs.append((float(p[7]), float(p[8])) if len(p) >= 9 else (0.0, 0.0))
            elif c == 'IDX' and len(p) >= 2:
                idx.append(int(p[1]))
            elif c == 'IDX10':
                idx.extend(int(x) for x in p[1:11])
            elif c == 'TRIS' and len(p) >= 3:
                runs.append((int(p[1]), int(p[2]), cut, mat))
            elif c == 'TEXTURE' and tex_name is None:
                rest = line.split(None, 1)
                tex_name = rest[1].strip() if len(rest) > 1 else None
            elif c in ('ATTR_no_blend', 'ATTR_shadow_blend'):
                cut = float(p[1]) if len(p) > 1 else 0.5
            elif c in ('GLOBAL_no_blend', 'GLOBAL_shadow_blend'):
                cut = gcut = float(p[1]) if len(p) > 1 else 0.5
            elif c == 'ATTR_blend':
                cut = 0.35               # real blending needs sorting; approximate with a soft cut-off
            elif c == 'ATTR_diffuse_rgb' and len(p) >= 4:
                mat = (tuple(float(x) for x in p[1:4]), mat[1])
            elif c == 'ATTR_emission_rgb' and len(p) >= 4:
                mat = (mat[0], tuple(float(x) for x in p[1:4]))
            elif c == 'ATTR_reset':
                cut, mat = gcut, WHITE_MAT
    if len(head) >= 2 and head[1] not in ('800',):
        raise ValueError('Only OBJ8 (version 800) files can be previewed (found %r)' % head[1])
    faces, cuts, mats = [], [], []
    n = len(verts)
    for off, cnt, ct, mt in runs:
        for k in range(off, min(off + cnt, len(idx)) - 2, 3):
            a, b, c = idx[k:k + 3]
            if 0 <= a < n and 0 <= b < n and 0 <= c < n:
                faces.append((a, b, c))
                cuts.append(ct)
                mats.append(mt)
    if not verts or not faces:
        raise ValueError('No triangles found in %s' % os.path.basename(path))
    total = len(faces)
    if all(nx == 0 and ny == 0 and nz == 0 for nx, ny, nz in normals):
        normals = None
    mesh = Mesh(verts, faces, total, uvs, normals, cuts, tex_name, mats)
    if tex_name:
        mesh.tex_path = find_texture(path, tex_name)
    return mesh


def _ci_resolve(full):
    """Resolve a path case-insensitively (X-Plane objects are often authored on Windows; Linux is case-sensitive)."""
    full = os.path.normpath(full)
    if os.path.exists(full):
        return full
    parts = full.split(os.sep)
    cur = parts[0] + os.sep if (parts[0] == '' or parts[0].endswith(':')) else parts[0]
    for comp in parts[1:]:
        if not comp:
            continue
        nxt = os.path.join(cur, comp)
        if not os.path.exists(nxt):
            try:
                match = next((e for e in os.listdir(cur or '.') if e.lower() == comp.lower()), None)
            except OSError:
                return None
            if match is None:
                return None
            nxt = os.path.join(cur, match)
        cur = nxt
    return cur if os.path.exists(cur) else None


def find_texture(obj_path, name):
    """Locate an object's texture. X-Plane accepts .png or .dds for either spelling, so try both."""
    base = os.path.dirname(os.path.abspath(obj_path))
    rel = name.replace('\\', '/').replace(':', '/') if ':' in name and '/' not in name else name.replace('\\', '/')
    stem, ext = os.path.splitext(rel)
    for cand in (stem + '.png', rel, stem + '.dds'):         # PNG first: its orientation is unambiguous
        hit = _ci_resolve(os.path.join(base, cand))
        if hit and os.path.isfile(hit):
            return hit
    return None


class Texture:
    def __init__(self, pixels, flip):
        import numpy as np
        self.pixels = pixels            # numpy uint8 array, H x W x 4 (RGBA)
        self.flip = flip                # True for PNG (row 0 is the top); False for X-Plane DDS (row 0 is the bottom)
        self.mips = [pixels]            # successively halved copies, so small on-screen triangles are filtered, not aliased
        p = pixels
        while min(p.shape[:2]) > 1 and len(self.mips) < 11:
            h, w = p.shape[0] // 2 * 2, p.shape[1] // 2 * 2
            q = p[:h, :w].astype(np.uint16)
            p = ((q[0::2, 0::2] + q[1::2, 0::2] + q[0::2, 1::2] + q[1::2, 1::2] + 2) // 4).astype(np.uint8)
            self.mips.append(p)


def load_texture(path, max_size=1024):
    """-> Texture. Needs Pillow + numpy. DDS (DXT1/3/5) is read by Pillow."""
    import numpy as np
    from PIL import Image
    im = Image.open(path)
    im.load()
    im = im.convert('RGBA')
    if max(im.size) > max_size:
        k = max_size / float(max(im.size))
        im = im.resize((max(1, int(im.width * k)), max(1, int(im.height * k))), Image.LANCZOS)
    return Texture(np.asarray(im, dtype=np.uint8), flip=not path.lower().endswith('.dds'))


def guess_dds_flip(mesh, tex):
    """DDS row order is ambiguous (X-Plane tools store them bottom-first, others top-first), so for DDS files
    sample the texture at the model's own UV coordinates both ways up and keep the orientation that lands on
    more colour. Returns the `flip` value to use (True = row 0 is the top, like a PNG). Falls back to the
    X-Plane convention (False) when the two are too close to call."""
    import numpy as np
    used = sorted({i for f in mesh.faces for i in f})
    if len(used) > 4000:
        used = used[::len(used) // 4000 + 1]
    uv = np.array([mesh.uvs[i] for i in used], np.float64) % 1.0
    H, W = tex.pixels.shape[:2]
    ix = np.clip((uv[:, 0] * W).astype(int), 0, W - 1)

    def colourfulness(flip):
        iy = np.clip((((1.0 - uv[:, 1]) if flip else uv[:, 1]) * H).astype(int), 0, H - 1)
        px = tex.pixels[iy, ix, :3].astype(np.float32)
        return float(((px.max(1) - px.min(1)) / (px.max(1) + 8.0)).mean())

    a, b = colourfulness(False), colourfulness(True)
    if b > a * 1.25 + 0.01:
        return True
    return False


_LIGHT = (-0.4, 0.75, 0.55)
_LL = math.sqrt(sum(c * c for c in _LIGHT))
_LIGHT = tuple(c / _LL for c in _LIGHT)


def project_mesh(mesh, yaw, pitch, width, height, zoom=1.0, limit=None):
    """Orthographic projection (flat-shaded polygons; the no-numpy fallback).
    -> list of (shade 0..1, [x1,y1,x2,y2,x3,y3]) sorted far-to-near."""
    cy, sy, cp, sp = math.cos(yaw), math.sin(yaw), math.cos(pitch), math.sin(pitch)
    cx0, cy0, cz0 = mesh.centre
    pts, nrm = [], []
    for (x, y, z), (nx_, ny_, nz_) in zip(mesh.verts, mesh.normals):
        x -= cx0
        y -= cy0
        z -= cz0
        x1 = x * cy + z * sy
        z1 = -x * sy + z * cy
        pts.append((x1, y * cp - z1 * sp, y * sp + z1 * cp))
        a1 = nx_ * cy + nz_ * sy
        a2 = -nx_ * sy + nz_ * cy
        nrm.append((a1, ny_ * cp - a2 * sp, ny_ * sp + a2 * cp))
    scale = zoom * 0.45 * min(width, height) / mesh.radius
    hx, hy = width / 2.0, height / 2.0
    out = []
    for a, b, c in mesh.faces:
        pa, pb, pc = pts[a], pts[b], pts[c]
        ux, uy, uz = pb[0] - pa[0], pb[1] - pa[1], pb[2] - pa[2]
        vx, vy, vz = pc[0] - pa[0], pc[1] - pa[1], pc[2] - pa[2]
        nx, ny, nz = uy * vz - uz * vy, uz * vx - ux * vz, ux * vy - uy * vx
        ln = math.sqrt(nx * nx + ny * ny + nz * nz)
        if ln == 0:
            continue
        # use the model's own vertex normals (reliable) rather than triangle winding (varies between exporters)
        nx = nrm[a][0] + nrm[b][0] + nrm[c][0]
        ny = nrm[a][1] + nrm[b][1] + nrm[c][1]
        nz = nrm[a][2] + nrm[b][2] + nrm[c][2]
        ln = math.sqrt(nx * nx + ny * ny + nz * nz) or 1.0
        nx, ny, nz = nx / ln, ny / ln, nz / ln
        back = nz < 0
        if back:
            nx, ny, nz = -nx, -ny, -nz
        shade = 0.45 + 0.55 * max(0.0, nx * _LIGHT[0] + ny * _LIGHT[1] + nz * _LIGHT[2])
        if back:
            shade *= 0.8
        depth = pa[2] + pb[2] + pc[2]
        out.append((depth, shade, [hx + pa[0] * scale, hy - pa[1] * scale,
                                   hx + pb[0] * scale, hy - pb[1] * scale,
                                   hx + pc[0] * scale, hy - pc[1] * scale]))
    out.sort(key=lambda t: t[0])
    return [(s, p) for _, s, p in out]


BG_TOP, BG_BOTTOM = (226, 235, 246), (168, 190, 216)
UNTEXTURED = (205, 214, 226)


def render_image(mesh, tex, yaw, pitch, width, height, zoom=1.0, scale=1.0, limit=None, flip=None, transparent=False):
    """Complete-mesh orthographic rasterisation with a per-pixel depth buffer.

    The legacy limit argument is accepted for compatibility, but never drops
    geometry. Interactive rendering reduces pixel resolution only. Candidate
    pixels are processed in bounded batches, even for a single large triangle.
    Alpha cut-outs, mip filtering, per-face materials and texture flip retain
    their established Studio behaviour.
    """
    import numpy as np
    from PIL import Image
    W, H = max(8, int(width * scale)), max(8, int(height * scale))
    t = np.linspace(0.0, 1.0, H, dtype=np.float32)[:, None, None]
    top, bot = np.array(BG_TOP, np.float32), np.array(BG_BOTTOM, np.float32)
    img = np.broadcast_to(top * (1 - t) + bot * t, (H, W, 3)).copy().reshape(-1, 3)
    zbuf = np.full(W * H, -1e30, np.float32)
    V = np.asarray(mesh.verts, dtype=np.float64) - np.asarray(mesh.centre)
    N = np.asarray(mesh.normals, dtype=np.float64)
    cy, sy, cp, sp = math.cos(yaw), math.sin(yaw), math.cos(pitch), math.sin(pitch)

    def rot(A):
        x1 = A[:, 0] * cy + A[:, 2] * sy
        z1 = -A[:, 0] * sy + A[:, 2] * cy
        return np.stack([x1, A[:, 1] * cp - z1 * sp, A[:, 1] * sp + z1 * cp], axis=1)

    P, Nr = rot(V), rot(N)
    sc = zoom * 0.45 * min(W, H) / mesh.radius
    SX = W / 2.0 + P[:, 0] * sc
    SY = H / 2.0 - P[:, 1] * sc
    SZ = P[:, 2]
    F = np.asarray(mesh.faces, dtype=np.int64)
    if F.size:
        x, y = SX[F], SY[F]
        det = (y[:, 1]-y[:, 2])*(x[:, 0]-x[:, 2])+(x[:, 2]-x[:, 1])*(y[:, 0]-y[:, 2])
        # Bounds of each projected face, clipped before calculating pixel counts.
        left = np.maximum(np.floor(x.min(axis=1)), 0)
        right = np.minimum(np.ceil(x.max(axis=1)), W-1)
        top_y = np.maximum(np.floor(y.min(axis=1)), 0)
        bottom = np.minimum(np.ceil(y.max(axis=1)), H-1)
        visible = np.flatnonzero((np.abs(det)>1e-9)&(left<=right)&(top_y<=bottom))
        x, y, det = x[visible], y[visible], det[visible]
        F = F[visible]
        left, right = left[visible].astype(np.int64), right[visible].astype(np.int64)
        top_y, bottom = top_y[visible].astype(np.int64), bottom[visible].astype(np.int64)
        bw = right-left+1
        ends = np.cumsum(bw*(bottom-top_y+1), dtype=np.int64)
        starts = np.r_[0, ends[:-1]]
        if len(visible):
            mats = np.asarray(mesh.mats, dtype=np.float64)[visible]
            cuts = np.asarray([-1.0 if c is None else c for c in mesh.cuts], dtype=np.float64)[visible]
            n = Nr[F]
            back = n[:, :, 2].sum(axis=1)<0
            light = np.maximum(0.0, n @ np.asarray(_LIGHT))
            light[back] = np.maximum(0.0, -(n[back] @ np.asarray(_LIGHT)))
            factor = np.where(back, .8, 1.)
            if tex is not None:
                UV = np.asarray(mesh.uvs, dtype=np.float64)[F]
                TH, TW = tex.pixels.shape[:2]
                tflip = tex.flip if flip is None else flip
                d1, d2 = UV[:, 1]-UV[:, 0], UV[:, 2]-UV[:, 0]
                uvarea = np.abs(d1[:, 0]*d2[:, 1]-d1[:, 1]*d2[:, 0])*TW*TH
                ratio = uvarea/(np.abs(det)+1e-9)
                levels = np.clip(np.rint(.5*np.log2(np.maximum(ratio, 1.0))), 0, len(tex.mips)-1).astype(np.int64)
            # The flattened bounding boxes form a continuous candidate stream.
            # Sampling every pixel centre (not every Nth triangle) preserves surfaces.
            batch = 262144
            for offset in range(0, int(ends[-1]), batch):
                q = np.arange(offset, min(offset+batch, int(ends[-1])), dtype=np.int64)
                fi = np.searchsorted(ends, q, side='right')
                local = q-starts[fi]
                px = left[fi]+local%bw[fi]
                py = top_y[fi]+local//bw[fi]
                xx, yy = px+.5, py+.5
                a = ((y[fi, 1]-y[fi, 2])*(xx-x[fi, 2])+(x[fi, 2]-x[fi, 1])*(yy-y[fi, 2]))/det[fi]
                b = ((y[fi, 2]-y[fi, 0])*(xx-x[fi, 2])+(x[fi, 0]-x[fi, 2])*(yy-y[fi, 2]))/det[fi]
                c = 1.-a-b
                inside = (a>=-1e-4)&(b>=-1e-4)&(c>=-1e-4)
                if not inside.any(): continue
                fi = fi[inside]
                pixel = (py[inside]*W+px[inside])
                weights = np.stack((a[inside], b[inside], c[inside]), axis=1)
                depth = np.sum(weights*SZ[F[fi]], axis=1).astype(np.float32)
                nearer = depth>zbuf[pixel]
                if not nearer.any(): continue
                fi, pixel, weights, depth = fi[nearer], pixel[nearer], weights[nearer], depth[nearer]
                if tex is not None:
                    uv = np.sum(weights[:, :, None]*UV[fi], axis=1)
                    mip = levels[fi]
                    rgba = np.empty((len(fi), 4), dtype=np.uint8)
                    for lev in np.unique(mip):
                        m = mip==lev
                        pixels = tex.mips[int(lev)]
                        th, tw = pixels.shape[:2]
                        u, v = uv[m, 0]%1., uv[m, 1]%1.
                        ix = np.clip((u*tw).astype(np.int64), 0, tw-1)
                        iy = np.clip(((1.-v if tflip else v)*th).astype(np.int64), 0, th-1)
                        rgba[m] = pixels[iy, ix]
                    opaque = rgba[:, 3]>=cuts[fi]*255.
                    fi, pixel, weights, depth, rgba = fi[opaque], pixel[opaque], weights[opaque], depth[opaque], rgba[opaque]
                if not len(fi): continue
                # For pixels hit by multiple faces choose nearest; equal depth
                # retains the first face, matching the original strict z test.
                order = np.lexsort((-fi, depth, pixel))
                sorted_pixels = pixel[order]
                last = np.r_[sorted_pixels[1:]!=sorted_pixels[:-1], True]
                hit = order[last]
                fi, pixel, weights, depth = fi[hit], pixel[hit], weights[hit], depth[hit]
                illumination = (.62+.50*np.sum(weights*light[fi], axis=1))*factor[fi]
                rgb = rgba[hit, :3].astype(np.float64) if tex is not None else np.asarray(UNTEXTURED, dtype=np.float64)
                img[pixel] = np.clip(rgb*(illumination[:, None]*mats[fi, 0]+mats[fi, 1]), 0, 255)
                zbuf[pixel] = depth
    out = img.reshape(H, W, 3).astype(np.uint8)
    if transparent:
        alpha = ((zbuf.reshape(H,W)>-1e29)*255).astype(np.uint8)
        result = Image.fromarray(np.dstack([out, alpha]), 'RGBA')
    else:
        result = Image.fromarray(out, 'RGB')
    if (W,H)!=(int(width),int(height)):
        if transparent:
            result = result.convert('RGBa').resize((int(width),int(height)), Image.BILINEAR).convert('RGBA')
        else:
            result = result.resize((int(width),int(height)), Image.BILINEAR)
    return result


def render_hq(mesh, tex, yaw, pitch, width, height, zoom=1.0, flip=None, transparent=False):
    """Presentation-quality render for saving: supersampled for smooth edges, optional transparent background."""
    from PIL import Image
    width, height = int(width), int(height)
    ss = 2 if width * height * 4 <= 8e6 else 1
    big = render_image(mesh, tex, yaw, pitch, width * ss, height * ss, zoom, flip=flip, transparent=transparent)
    if ss == 1:
        return big
    if transparent:                                    # premultiplied resize avoids dark fringes at the edges
        return big.convert('RGBa').resize((width, height), Image.LANCZOS).convert('RGBA')
    return big.resize((width, height), Image.LANCZOS)


# ---------------------------------------------------------------------------------------------------------
# Map export (routes over OpenStreetMap / satellite tiles -> PNG)
# ---------------------------------------------------------------------------------------------------------
TILE_USER_AGENT = 'SeaTrafficRouteStudio/1.0 (personal tool; tile cache on disk)'


def make_tile_fetcher(url_template, provider):
    """-> fetch(z, x, y) returning a PIL image or None. Tiles are cached under ~/.seatraffic_gui/tiles so repeated
    exports do not hit the tile server again (OSM's tile usage policy asks clients to cache and identify themselves)."""
    import urllib.request
    from PIL import Image
    cache = APP_DIR / 'tiles' / provider

    def fetch(z, x, y):
        p = cache / str(z) / str(x) / ('%d.tile' % y)
        try:
            if p.exists():
                return Image.open(p).convert('RGB')
            req = urllib.request.Request(url_template.format(z=z, x=x, y=y), headers={'User-Agent': TILE_USER_AGENT})
            with urllib.request.urlopen(req, timeout=20) as r:
                data = r.read()
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(data)
            import io
            return Image.open(io.BytesIO(data)).convert('RGB')
        except Exception:
            return None
    return fetch


def _world_px(lat, lon, z):
    n = 256.0 * (2 ** z)
    lat = max(-85.0511, min(85.0511, lat))
    x = (lon + 180.0) / 360.0 * n
    y = (1.0 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2.0 * n
    return x, y


def _font(size):
    from PIL import ImageFont
    try:
        return ImageFont.load_default(size=size)
    except TypeError:                                  # older Pillow: fixed-size bitmap font
        return ImageFont.load_default()


def render_map_png(routes, centre, zoom, width, height, fetch, credit='', scale=1, legend=True, labels=True,
                   max_tiles=160, progress=None):
    """Re-create the map preview as an image. centre=(lat, lon); zoom/width/height describe the view in the window
    (zoom may be fractional); scale=2 gives a sharper image from higher-zoom tiles. -> PIL RGB image."""
    from PIL import Image, ImageDraw
    OW, OH = int(width * scale), int(height * scale)
    zt = int(max(0, min(19, math.ceil(zoom + math.log2(scale) - 1e-9))))
    k = 2.0 ** (zt - zoom)                             # tile pixels per window pixel
    cx, cy = _world_px(centre[0], centre[1], zt)
    RW, RH = width * k, height * k
    x0, y0 = cx - RW / 2.0, cy - RH / 2.0
    ntile = 2 ** zt
    tx0, tx1 = int(math.floor(x0 / 256.0)), int(math.floor((x0 + RW) / 256.0))
    ty0, ty1 = int(math.floor(y0 / 256.0)), int(math.floor((y0 + RH) / 256.0))
    count = (tx1 - tx0 + 1) * (ty1 - ty0 + 1)
    if count > max_tiles:
        raise ValueError('That view needs %d map tiles (limit %d). Zoom out or use the smaller size.' % (count, max_tiles))
    mosaic = Image.new('RGB', ((tx1 - tx0 + 1) * 256, (ty1 - ty0 + 1) * 256), (221, 226, 234))
    done = 0
    for ty in range(ty0, ty1 + 1):
        for tx in range(tx0, tx1 + 1):
            if 0 <= ty < ntile:
                t = fetch(zt, tx % ntile, ty)
                if t is not None:
                    mosaic.paste(t.resize((256, 256)) if t.size != (256, 256) else t, ((tx - tx0) * 256, (ty - ty0) * 256))
            done += 1
            if progress:
                progress(done, count)
    view = mosaic.crop((int(round(x0 - tx0 * 256)), int(round(y0 - ty0 * 256)),
                        int(round(x0 - tx0 * 256 + RW)), int(round(y0 - ty0 * 256 + RH)))).resize((OW, OH), Image.LANCZOS)

    ss = 2                                             # draw lines supersampled for smooth edges
    ov = Image.new('RGBA', (OW * ss, OH * ss), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)

    def to_px(p):
        wx, wy = _world_px(p[0], p[1], zt)
        return ((wx - x0) / RW * OW * ss, (wy - y0) / RH * OH * ss)

    lw = max(2, int(round((4 if len(routes) <= 12 else 3) * scale)))
    paths = [(r, [to_px(p) for p in r.points]) for r in routes]
    for r, pts in paths:                               # white casing first so routes read on any background
        if len(pts) >= 2:
            d.line(pts, fill=(255, 255, 255, 200), width=(lw + 3) * ss, joint='curve')
    for r, pts in paths:
        if len(pts) >= 2:
            d.line(pts, fill=_hex_rgba(type_colour(r.type)), width=lw * ss, joint='curve')
    if len(routes) <= 40:                              # start / end dots
        rad = max(4, int(round(5 * scale))) * ss
        for r, pts in paths:
            for p, col in ((pts[0], (46, 160, 67, 255)), (pts[-1], (210, 50, 50, 255))):
                d.ellipse([p[0] - rad, p[1] - rad, p[0] + rad, p[1] + rad], fill=col, outline=(255, 255, 255, 255), width=2 * ss)
    ov = ov.resize((OW, OH), Image.LANCZOS)
    out = Image.alpha_composite(view.convert('RGBA'), ov)

    d2 = ImageDraw.Draw(out)
    fs = max(12, int(round(13 * scale)))
    f = _font(fs)
    if labels and len(routes) <= 8:                    # route names beside the midpoint
        for r, pts in paths:
            mid = pts[len(pts) // 2]
            mx, my = mid[0] / ss + 8 * scale, mid[1] / ss - fs - 4
            tw = d2.textlength(r.name, font=f) if hasattr(d2, 'textlength') else len(r.name) * fs * 0.6
            d2.rectangle([mx - 4, my - 2, mx + tw + 4, my + fs + 4], fill=(255, 255, 255, 215))
            d2.text((mx, my), r.name, fill=(20, 30, 50, 255), font=f)
    if legend:
        used = [t for t in TYPE_TOKENS if any(r.type == t for r in routes)]
        if used:
            row = fs + 8
            bw = int(max(d2.textlength('%s  %s' % (t, TYPE_BY_TOKEN[t].label), font=f) if hasattr(d2, 'textlength') else 160
                         for t in used)) + 46
            bh = row * len(used) + 12
            lx, ly = 12, OH - bh - 12
            d2.rectangle([lx, ly, lx + bw, ly + bh], fill=(255, 255, 255, 225), outline=(150, 160, 175, 255))
            for i, t in enumerate(used):
                yy = ly + 8 + i * row
                d2.rectangle([lx + 10, yy + 3, lx + 32, yy + fs - 1], fill=_hex_rgba(type_colour(t)))
                d2.text((lx + 40, yy), '%s  %s' % (t, TYPE_BY_TOKEN[t].label), fill=(20, 30, 50, 255), font=f)
    if credit:
        fc = _font(max(10, int(round(11 * scale))))
        tw = d2.textlength(credit, font=fc) if hasattr(d2, 'textlength') else len(credit) * 7
        th = max(10, int(round(11 * scale)))
        d2.rectangle([OW - tw - 14, OH - th - 10, OW, OH], fill=(255, 255, 255, 215))
        d2.text((OW - tw - 8, OH - th - 6), credit, fill=(40, 50, 70, 255), font=fc)
    return out.convert('RGB')


def _hex_rgba(hexcol, a=255):
    h = hexcol.lstrip('#')
    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16), a)


def shade_colour(hexcol, shade):
    h = hexcol.lstrip('#')
    r, g, b = (int(h[i:i + 2], 16) for i in (0, 2, 4))
    f = max(0.0, min(1.0, shade))
    return '#%02x%02x%02x' % (int(r * f), int(g * f), int(b * f))


# ---------------------------------------------------------------------------------------------------------
# Vessels
# ---------------------------------------------------------------------------------------------------------
@dataclass
class Vessel:
    type: str
    ref: str                  # name as SeaTraffic refers to it (file name or library path)
    source: str               # 'SeaTraffic' | 'OpenSceneryX' | 'User'
    path: str = None          # resolved .obj on disk, if found
    uid: int = field(default_factory=lambda: next(_uids))
    variant_of: int = None    # uid of the vessel this is an extra variant of (library paths with several models)
    dups: int = 0             # other copies of the same model file found on disk (informational)


_OSX = 'opensceneryx/objects/vehicles/boats_ships/'


def default_vessels():
    """Models SeaTraffic ships with / expects (src/models.c)."""
    v = []

    def add(t, ref, src):
        v.append(Vessel(t, ref, src))

    add('leisure', _OSX + 'power.obj', 'OpenSceneryX')
    add('tourist', _OSX + 'tour.obj', 'OpenSceneryX')
    add('cruise', _OSX + 'cruise.obj', 'OpenSceneryX')
    for c in ('Green', 'Red', 'Sky', 'White'):
        add('ped/sml', 'Damen_2006_%s.obj' % c, 'SeaTraffic')
    for c in ('Blue', 'Green', 'Orange', 'Sky'):
        add('ped/med', 'Damen_4212_%s.obj' % c, 'SeaTraffic')
    add('veh/sml', 'Damen_2010.obj', 'SeaTraffic')
    add('veh/med', 'River_crossing.obj', 'SeaTraffic')
    add('veh/big', _OSX + 'ferries.obj', 'OpenSceneryX')
    add('cargo', _OSX + 'container.obj', 'OpenSceneryX')
    for c in ('Black', 'Blue', 'Grey', 'Sky'):
        add('tanker', 'Aframax_tanker_%s.obj' % c, 'SeaTraffic')
    return v


def index_objects(folders, skip_dirs=('.git', '__pycache__')):
    """Walk folders; -> {lowercase basename: [absolute paths]}"""
    return scan_folders(folders, skip_dirs)[0]


def parse_libraries(paths):
    """Read X-Plane library.txt files. -> {virtual path (lowercase): [absolute real .obj paths]}
    OpenSceneryX, for example, maps  opensceneryx/objects/vehicles/boats_ships/ferries/1.obj
    to                               <OpenSceneryX>/objects/vehicles/boats_ships/ferries/1/object.obj"""
    m = {}
    for lp in paths:
        base = os.path.dirname(lp)
        try:
            f = open(lp, 'r', encoding='utf-8', errors='replace')
        except OSError:
            continue
        with f:
            for line in f:
                p = line.split()
                if len(p) < 3:
                    continue
                if p[0] in ('EXPORT', 'EXPORT_EXTEND', 'EXPORT_BACKUP'):
                    virt, real = p[1], ' '.join(p[2:])
                elif p[0] == 'EXPORT_RATIO' and len(p) >= 4:
                    virt, real = p[2], ' '.join(p[3:])
                else:
                    continue
                path = os.path.normpath(os.path.join(base, real.replace('/', os.sep)))
                lst = m.setdefault(virt.lower(), [])
                if path not in lst:
                    lst.append(path)
    return m


def is_wake_resource(path):
    """Recognise SeaTraffic wake geometry, not vessel hull models."""
    stem = Path(path).stem.lower()
    return stem.startswith('st_wake_') or bool(re.search(
        r'_(?:bow_wake|stern_wake|side_wake|ripple_(?:port|starboard)_\d+)$', stem))


def scan_folders(folders, skip_dirs=('.git', '__pycache__')):
    """Walk folders once. -> (idx, libmap, library_files)
    idx: {lowercase basename: [abs .obj paths]}; libmap: see parse_libraries.
    A library.txt is picked up if it is inside a folder OR in one of its parent folders (so choosing
    .../OpenSceneryX/objects/vehicles/boats_ships still finds .../OpenSceneryX/library.txt)."""
    idx, libs = {}, []
    for top in folders:
        d = os.path.abspath(top)
        for _ in range(8):                                  # nearest library.txt above the chosen folder
            lp = os.path.join(d, 'library.txt')
            if os.path.isfile(lp):
                if lp not in libs:
                    libs.append(lp)
                break
            parent = os.path.dirname(d)
            if parent == d:
                break
            d = parent
        for dp, dn, fn in os.walk(top):
            dn[:] = [x for x in dn if x not in skip_dirs]
            for f in fn:
                low = f.lower()
                if low.endswith('.obj') and not is_wake_resource(f):
                    idx.setdefault(low, []).append(os.path.join(dp, f))
                elif low == 'library.txt':
                    lp = os.path.join(dp, f)
                    if lp not in libs:
                        libs.append(lp)
    return idx, parse_libraries(libs), libs


def find_candidates(vessel, idx, libmap=None):
    """All model files on disk that could be used for this vessel's reference, best first.
    Library references (opensceneryx/...) are looked up in library.txt, then as a group of numbered models
    (cruise.obj -> cruise/1.obj, cruise/2.obj ...), then by folder structure (.../cruise/1/object.obj)."""
    if vessel.path and os.path.isfile(vessel.path) and vessel.source == 'User' and not is_wake_resource(vessel.path):
        return [vessel.path]
    ref = vessel.ref.replace('\\', '/').lower()
    out = []
    if '/' not in ref:
        out = list(idx.get(ref, []))
    else:
        stem = ref[:-4] if ref.endswith('.obj') else ref
        if libmap:
            out += [p for p in libmap.get(ref, []) if os.path.isfile(p)]
            if not out:
                out += [p for k in sorted(libmap) if k.startswith(stem + '/') for p in libmap[k] if os.path.isfile(p)]
        if not out:
            tail = ref.split('opensceneryx/', 1)[-1]
            tstem = tail[:-4] if tail.endswith('.obj') else tail
            needle = '/' + tstem + '/'
            exact = '/' + tail
            found = []
            for paths in idx.values():
                for p in paths:
                    n = p.replace('\\', '/').lower()
                    if needle in n or n.endswith(exact):
                        found.append(p)
            out = sorted(found)
    seen, res = set(), []
    for p in out:
        if p not in seen and not is_wake_resource(p):
            seen.add(p)
            res.append(p)
    return res


def resolve_vessel(vessel, idx, libmap=None):
    c = find_candidates(vessel, idx, libmap)
    vessel.path = c[0] if c else None
    return vessel.path


GEN_NAME = re.compile(r'_(container|tanker|lng|ropax|cruise)(?:_|\.obj$)', re.I)
KIND_TYPE = {'container': 'cargo', 'tanker': 'tanker', 'lng': 'tanker', 'ropax': 'veh/big', 'cruise': 'cruise'}


def guess_type_from_name(name):
    """Recognise category tokens and unambiguous vessel-kind words, not arbitrary substrings."""
    base = Path(name).stem.casefold()
    m = GEN_NAME.search(base + '.obj')
    if m:
        return KIND_TYPE[m.group(1).lower()]
    normalized=re.sub(r'[^a-z0-9]+','_',base)
    explicit=next((tok for tok in TYPE_TOKENS if re.search(r'(?<![a-z0-9])'+re.escape(tok.replace('/','_'))+r'(?![a-z0-9])',normalized)),None)
    if explicit:
        return explicit
    for words, typ in (
        (('fishing', 'fisher', 'trawler', 'seiner', 'longliner'), 'fishing'),
        (('military', 'mil', 'naval', 'navy', 'warship', 'frigate', 'destroyer', 'corvette', 'submarine'), 'military'),
        (('tug', 'tugboat', 'towboat'), 'tug'),
        (('service', 'workboat', 'pilotboat', 'patrolboat', 'offshore_supply', 'supply_vessel', 'rescueboat'), 'service'),
        (('container', 'cargo', 'freighter'), 'cargo'), (('tanker', 'lng'), 'tanker'),
        (('cruise', 'liner'), 'cruise'), (('ropax', 'ro_pax'), 'veh/big'),
        (('ferry',), 'veh/med'), (('yacht', 'sailboat'), 'leisure')):
        normal = re.sub(r'[^a-z0-9]+', '_', base)
        if any(re.search(r'(?<![a-z0-9])'+re.escape(w)+r'(?![a-z0-9])',normal) for w in words):
            return typ
    return None


def guess_model_type(path):
    """Prefer a valid explicit OBJ8 category comment; otherwise infer from the filename.
    Unknown/unsupported explicit metadata requires review, rather than a silent guess.
    """
    try:
        with open(path, 'r', encoding='utf-8-sig', errors='replace') as f:
            head = f.read(8192)
    except OSError:
        return guess_type_from_name(path)
    matches = re.findall(r'^\s*#\s*SEATRAFFIC_TYPE\s+(\S+)', head, re.M | re.I)
    if matches:
        tokens = {t.lower() for t in matches}
        return next(iter(tokens)) if len(tokens) == 1 and tokens <= set(TYPE_TOKENS) else None
    return guess_type_from_name(path)


def adopt_generated(idx):
    """Find ships made by the ship builder inside a scan index. They carry a '# SEATRAFFIC_TYPE x' comment, or follow
    the <livery>_<kind>_<name>.obj naming. -> [(path, type)]"""
    out, seen = [], set()
    for name, paths in sorted(idx.items()):
        if is_wake_resource(name):
            continue
        by_name = GEN_NAME.search(name)
        for p in paths:
            if p in seen:
                continue
            try:
                with open(p, 'r', encoding='utf-8', errors='replace') as f:
                    head = f.read(800)
            except OSError:
                continue
            mm = re.search(r'#\s*SEATRAFFIC_TYPE\s+(\S+)', head)
            typ = guess_model_type(p) if mm or by_name else None
            if typ:
                seen.add(p)
                out.append((p, typ))
    return out


def make_library_txt(entries, libdir, region=None):
    """entries: [(type_token, absolute .obj path)]; region: (west, south, east, north) or None.
    Produces EXPORT_EXTEND lines, the documented way to add models to SeaTraffic."""
    lines = ['A', '800', 'LIBRARY', '', '# SeaTraffic vessels - generated by SeaTraffic Route Studio', '']
    if region:
        w, s, e, n = region
        lines += ['REGION_DEFINE SeaTrafficUserRegion', 'REGION_RECT %g %g %g %g' % (w, s, e, n),
                  'REGION SeaTrafficUserRegion', '']
    for tok, p in entries:
        try:
            rel = os.path.relpath(p, libdir).replace(os.sep, '/')
        except ValueError:       # different drive on Windows
            rel = os.path.basename(p)
        lines.append('EXPORT_EXTEND marginal/seatraffic/%s.obj %s' % (tok, rel))
    return '\n'.join(lines) + '\n'


# ---------------------------------------------------------------------------------------------------------
# Settings
# ---------------------------------------------------------------------------------------------------------
def load_settings():
    try:
        with open(APP_DIR / 'settings.json', encoding='utf-8') as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def save_settings(d):
    try:
        APP_DIR.mkdir(parents=True, exist_ok=True)
        with open(APP_DIR / 'settings.json', 'w', encoding='utf-8') as f:
            json.dump(d, f, indent=2)
    except OSError:
        pass
