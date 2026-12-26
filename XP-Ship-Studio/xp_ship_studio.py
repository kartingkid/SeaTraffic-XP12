#!/usr/bin/env python3
"""
xp_ship_studio.py - FSX ship (.mdl) -> X-Plane 12 OBJ8: convert + preview + night-texture cleanup.

    python3 xp_ship_studio.py

One Tkinter window:
  1. Convert  - pick an FSX .mdl (textures are looked up next to it, in a "texture" folder,
                or in folders/files you choose), pick an output folder, press Convert.
                Writes OBJ8 file(s) + copies the textures it found, then jumps to the preview.
  2. Preview  - source components or saved final OBJ8 (read-only), shared camera and
                lighting controls, plus source-only texture adjustments.

Needs: Python 3 with tkinter, Pillow, numpy.  (Linux: apt install python3-tk)
Mouse: left-drag = orbit | right-drag = pan | wheel = zoom

Command line (no window):
    python3 xp_ship_studio.py --mdl ship.mdl --out outdir [--textures dir] [--flip-v] [--lod INDEX (default: auto)]
                              [--render out.png [--night|--litonly] [--clean] [--yaw 135 --pitch 20]]
    python3 xp_ship_studio.py folder_with_obj8 --render out.png
Handles FSX MDLX files (static geometry).  FS2004 MDLs and animated/skinned parts are not supported.

Tools > Generate sample fleet - builds original low-poly Isle of Man Steam Packet ships (Manxman, Ben-my-Chree,
                Manannan, Arrow) at their real dimensions, with generated livery + night textures.
    python3 xp_ship_studio.py --generate [--ships manxman,arrow] --out dir     (also writes preview PNGs)
3. Export to SeaTraffic - combine corrected geometry and texture atlases.
"""
from pathlib import Path
import os, sys, math, time, glob, shutil, struct, argparse
from collections import OrderedDict
import numpy as np
from PIL import Image
from seatraffic_export import orient_triangles, validate_day_gamma, uv_origin, top_v, read_component, winding_dots

# ----------------------------------------------------------------- OBJ8 -----
def read_obj8(path):
    verts, idx, tex, lit = [], [], None, None
    with open(path, 'r', errors='replace') as f:
        for line in f:
            t = line.split()
            if not t:
                continue
            c = t[0]
            if c == 'VT':
                verts.append([float(x) for x in t[1:9]])
            elif c == 'IDX10':
                idx.extend(int(x) for x in t[1:11])
            elif c == 'IDX':
                idx.append(int(t[1]))
            elif c == 'TEXTURE' and len(t) > 1:
                tex = t[1]
            elif c == 'TEXTURE_LIT' and len(t) > 1:
                lit = t[1]
    n = len(idx) // 3 * 3
    return (np.array(verts, np.float32), np.array(idx[:n], np.int64).reshape(-1, 3), tex, lit)

def find_texture(folder, name):
    """Case-insensitive lookup; also tries the same stem with .dds/.png."""
    if not name or not os.path.isdir(folder):
        return None
    stem = os.path.splitext(name)[0].lower()
    exts = [os.path.splitext(name)[1].lower(), '.dds', '.png', '.bmp']
    files = {f.lower(): f for f in os.listdir(folder)}
    for e in exts:
        if stem + e in files:
            return os.path.join(folder, files[stem + e])
    return None

# ------------------------------------------------------------- textures -----
def build_mips(arr):
    levels = [arr]
    im = Image.fromarray(arr)
    while min(im.size) > 1:
        im = im.resize((max(1, im.width // 2), max(1, im.height // 2)), Image.BOX)
        levels.append(np.asarray(im))
    return levels

def estimate_k(lit, diff):
    """Median(lit/diffuse) over reasonably bright diffuse pixels = the 'ghost' factor."""
    if diff.shape[:2] != lit.shape[:2]:
        diff=np.asarray(Image.fromarray(diff).resize(lit.shape[1::-1],Image.Resampling.BOX))
    ld = diff[::4, ::4].astype(np.float32).mean(2)
    ll = lit[::4, ::4].astype(np.float32).mean(2)
    m = ld > 40
    return float(np.median(ll[m] / ld[m])) if m.any() else 0.0

def clean_lm(lit, diff, k, kscale=1.0, thresh=10.0, gain=1.6, cap=255.0):
    if diff.shape[:2] != lit.shape[:2]:
        diff = np.asarray(Image.fromarray(diff).resize(lit.shape[1::-1], Image.BOX))
    out = (lit.astype(np.float32) - k * kscale * diff.astype(np.float32) - thresh) * gain
    return np.clip(out, 0, cap).astype(np.uint8)

# ---- DXT1 (BC1) encoder + DDS writer (range-fit encoder, vectorised) ----
def _p565(c):
    r = np.clip(np.round(c[:, 0] / 255 * 31), 0, 31).astype(np.uint32)
    g = np.clip(np.round(c[:, 1] / 255 * 63), 0, 63).astype(np.uint32)
    b = np.clip(np.round(c[:, 2] / 255 * 31), 0, 31).astype(np.uint32)
    return (r << 11) | (g << 5) | b

def _u565(v):
    r = ((v >> 11) & 31) * 255 / 31; g = ((v >> 5) & 63) * 255 / 63; b = (v & 31) * 255 / 31
    return np.stack([r, g, b], 1).astype(np.float32)

def dxt1_encode(rgb):
    h, w = rgb.shape[:2]
    ph, pw = (-h) % 4, (-w) % 4
    if ph or pw:
        rgb = np.pad(rgb, ((0, ph), (0, pw), (0, 0)), mode='edge')
        h, w = rgb.shape[:2]
    blocks = rgb.reshape(h // 4, 4, w // 4, 4, 3).transpose(0, 2, 1, 3, 4).reshape(-1, 16, 3)
    out = np.zeros((len(blocks), 2), np.uint32)  # [colors, indices]
    for s in range(0, len(blocks), 16384):
        b = blocks[s:s + 16384].astype(np.float32)
        mn, mx = b.min(1), b.max(1)
        inset = (mx - mn) / 16.0
        c0 = _p565(mx - inset); c1 = _p565(mn + inset)
        sw = c0 < c1
        c0, c1 = np.where(sw, c1, c0), np.where(sw, c0, c1)       # c0 >= c1 -> 4-colour mode
        p0, p1 = _u565(c0), _u565(c1)
        pal = np.stack([p0, p1, (2 * p0 + p1) / 3, (p0 + 2 * p1) / 3], 1)   # (n,4,3)
        d = ((b[:, :, None, :] - pal[:, None, :, :]) ** 2).sum(3)           # (n,16,4)
        ix = d.argmin(2).astype(np.uint32)
        ix[c0 == c1] = 0
        bits = np.zeros(len(b), np.uint32)
        for k in range(16):
            bits |= ix[:, k] << (2 * k)
        out[s:s + 16384, 0] = c0 | (c1 << 16)
        out[s:s + 16384, 1] = bits
    return out.astype('<u4').tobytes()

def write_dds_dxt1(path, rgb):
    """Write DXT1 DDS with a full mip chain (down to 1x1)."""
    levels = build_mips(np.ascontiguousarray(rgb))
    h, w = rgb.shape[:2]
    hdr = bytearray(b'DDS ')
    lin = max(1, (w + 3) // 4) * max(1, (h + 3) // 4) * 8
    flds = [124, 0xA1007, h, w, lin, 0, len(levels)] + [0] * 11 + [32, 4, 0x31545844, 0, 0, 0, 0, 0] \
           + [0x401008, 0, 0, 0, 0]
    for v in flds:
        hdr += int(v).to_bytes(4, 'little')
    with open(path, 'wb') as f:
        f.write(bytes(hdr))
        for lv in levels:
            f.write(dxt1_encode(lv))


# ------------------------------------------------------- FSX MDL converter ---
def _U(d, o):
    return struct.unpack_from('<I', d, o)[0]

def _chunks(d, s, e):
    p = s
    while p + 8 <= e:
        yield d[p:p+4].decode('latin1'), p + 8, _U(d, p + 4)
        p += 8 + _U(d, p + 4)

def parse_mdl(path):
    d = Path(path).read_bytes()
    if d[:4] != b'RIFF' or d[8:12] != b'MDLX':
        raise ValueError('Not an FSX MDLX file (FS2004 and other formats are not supported).')
    mdld = [(s, n) for t, s, n in _chunks(d, 12, len(d)) if t == 'MDLD']
    if not mdld:
        raise ValueError('MDLD chunk not found.')
    sub = {}
    for t, s, n in _chunks(d, mdld[0][0], mdld[0][0] + mdld[0][1]):
        sub.setdefault(t, (s, n))
    for need in ('TEXT', 'MATE', 'INDE', 'VERB', 'LODT'):
        if need not in sub:
            raise ValueError('Unsupported MDL layout (missing %s chunk).' % need)
    s, n = sub['TEXT']
    textures = [d[s+i:s+i+64].split(b'\0')[0].decode('latin1') for i in range(0, n, 64)]
    s, n = sub['MATE']
    mats = []
    for i in range(n // 120):
        ints = struct.unpack_from('<30I', d, s + i * 120)
        mats.append({'diffuse': ints[2], 'lit': ints[6]})
    s, n = sub['INDE']
    indices = struct.unpack_from('<%dH' % (n // 2), d, s)
    vbs = []
    s, n = sub['VERB']
    for t, ss, nn in _chunks(d, s, s + n):
        if t == 'VERT':
            vbs.append(struct.unpack_from('<%df' % (nn // 32 * 8), d, ss))
    s, n = sub['LODT']
    lods = []
    for t, ss, nn in _chunks(d, s, s + n):
        if t != 'LODE':
            continue
        parts, p, end = [], ss + 4, ss + nn
        while p + 8 <= end:
            tag, sz = d[p:p+4], _U(d, p + 4)
            if tag == b'PART' and sz == 36:
                w = struct.unpack_from('<9i', d, p + 8)
                parts.append({'material': w[2], 'vb': w[3], 'start_vertex': w[4], 'vertex_count': w[5],
                              'start_index': w[6], 'index_count': w[7]})
            p += 8 + sz
        lods.append({'distance': _U(d, ss), 'parts': parts})
    return textures, mats, indices, vbs, lods

def build_object(parts, indices, vbs):
    """Triangles for the given parts in X-Plane space (Z negated)."""
    vmap, verts, tris = {}, [], []
    for p in parts:
        vb = vbs[p['vb']]
        idx = indices[p['start_index']: p['start_index'] + p['index_count']]
        for i in range(0, len(idx) - 2, 3):
            tri = []
            for k in idx[i:i+3]:
                k += p['start_vertex']                  # indices are relative to the part's start vertex
                key = (p['vb'], k)
                if key not in vmap:
                    x, y, z, nx, ny, nz, u, v = vb[k*8:k*8+8]
                    vmap[key] = len(verts)
                    verts.append([x, y, -z, nx, ny, -nz, u, v])
                tri.append(vmap[key])
            if len(set(tri)) == 3:
                tris.append(tri)
    return verts, tris

def winding_score(verts, tris):
    good = bad = 0
    for a, b, c in tris[::7]:
        A, B, C = verts[a], verts[b], verts[c]
        e1 = [B[i] - A[i] for i in range(3)]; e2 = [C[i] - A[i] for i in range(3)]
        n = [e1[1]*e2[2]-e1[2]*e2[1], e1[2]*e2[0]-e1[0]*e2[2], e1[0]*e2[1]-e1[1]*e2[0]]
        dot = sum(n[i] * (A[3+i] + B[3+i] + C[3+i]) for i in range(3))
        good += dot > 0; bad += dot < 0
    return good, bad

def write_obj8(path, verts, tris, tex, lit, flip_v=False):
    # OBJ8 requires clockwise face order, irrespective of the preview convention.
    tris,_=orient_triangles(verts,tris,clockwise=True)
    with open(path, 'w', newline='\n') as f:
        f.write('A\n800\nOBJ\n\n# SEATRAFFIC_UV bottom\nTEXTURE %s\n' % tex)
        if lit:
            f.write('TEXTURE_LIT %s\n' % lit)
        f.write('\nPOINT_COUNTS %d 0 0 %d\n\n' % (len(verts), len(tris) * 3))
        for v in verts:
            f.write('VT %.5f %.5f %.5f %.5f %.5f %.5f %.5f %.5f\n'
                    % (v[0], v[1], v[2], v[3], v[4], v[5], v[6], v[7] if flip_v else (1.0 - v[7])))
        f.write('\n')
        flat = [i for t in tris for i in t]
        n10 = len(flat) // 10 * 10
        for i in range(0, n10, 10):
            f.write('IDX10 ' + ' '.join(map(str, flat[i:i+10])) + '\n')
        for i in range(n10, len(flat)):
            f.write('IDX %d\n' % flat[i])
        f.write('\nTRIS 0 %d\n' % len(flat))

def default_tex_dirs(mdl):
    base=Path(mdl).expanduser().absolute().parent
    parent=base.parent
    # FSX variants are often model.15 / Texture.15. Never guess a different
    # numbered livery: resolve the matching sibling first, case-insensitively.
    variant=base.name.split('.',1)[1] if base.name.lower().startswith('model.') else ''
    dirs=[]
    if variant:
        dirs.extend(p for p in sorted(parent.iterdir()) if p.is_dir() and p.name.casefold()==('texture.'+variant).casefold())
    dirs.append(base)
    for root in (base,parent):
        dirs.extend(p for p in sorted(root.iterdir()) if p.is_dir() and p.name.casefold() in ('texture','textures'))
    return list(dict.fromkeys(str(p) for p in dirs))

def lod_details(lods,indices,vbs):
    result=[]
    for i,level in enumerate(lods):
        verts,tris=build_object(level['parts'],indices,vbs)
        span=float(np.ptp(np.asarray(verts)[:,:3],axis=0).max()) if verts else 0.0
        usable=len(tris)>=2 and math.isfinite(span) and span>=1.0
        result.append(dict(index=i,threshold=level['distance'],parts=len(level['parts']),triangles=len(tris),
                           span=span,usable=usable))
    return result

def select_lod(details,lod=None):
    if lod is None:
        usable=[r for r in details if r['usable']]
        if not usable:raise ValueError('No usable vessel LOD: only empty or placeholder geometry found.')
        return max(usable,key=lambda r:(r['triangles'],r['threshold'],-r['index']))['index']
    if not isinstance(lod,int) or lod<0 or lod>=len(details):
        raise ValueError('Invalid LOD index: '+str(lod))
    if not details[lod]['usable']:
        raise ValueError('LOD %d contains only empty or placeholder geometry; choose Auto or a usable LOD.' % lod)
    return lod

def convert_mdl(src, outdir, tex_dirs=(), tex_files=(), flip_v=False, lod=None, log=print):
    textures, mats, indices, vbs, lods = parse_mdl(src)
    details=lod_details(lods,indices,vbs)
    lod=select_lod(details,lod)
    log('Selected LOD #%d (%s triangles, %.2f m maximum span)' % (lod,format(details[lod]['triangles'],','),details[lod]['span']))
    groups = {}
    for p in lods[lod]['parts']:
        m = mats[p['material']] if p['material'] < len(mats) else {'diffuse': 0, 'lit': 0}
        g = groups.setdefault(m['diffuse'], {'lit': None, 'parts': []})
        if m['lit'] and m['lit'] != m['diffuse'] and m['lit'] < len(textures):
            g['lit'] = m['lit']
        g['parts'].append(p)
    built = {k: build_object(g['parts'], indices, vbs) for k, g in groups.items()}
    log('OBJ8 winding: correct each supported triangle to clockwise against its normals')
    os.makedirs(outdir, exist_ok=True)
    search = list(dict.fromkeys(list(tex_dirs) + default_tex_dirs(src)))

    sources={}
    def source_texture(name):
        if name is None:return None
        if name in sources:return sources[name]
        stem=os.path.splitext(name)[0].lower()
        found=next((p for p in tex_files if os.path.splitext(os.path.basename(p))[0].lower()==stem and os.path.isfile(p)),None)
        for dname in search:
            if found:break
            found=find_texture(dname,name)
        if not found:raise ValueError('Texture not found: '+name+' (select the matching FSX Texture folder)')
        sources[name]=found
        return found

    for dif,g in groups.items():
        if not 0<=dif<len(textures):raise ValueError('Unsupported diffuse material index: '+str(dif))
        source_texture(textures[dif])
        if g['lit'] is not None:source_texture(textures[g['lit']])
    # Decode all requested textures before writing any OBJ8 files.
    converted={}
    for name,found in sources.items():
        dest=os.path.join(outdir,os.path.splitext(os.path.basename(found))[0]+'_xp12.png')
        if os.path.abspath(found)==os.path.abspath(dest):
            raise ValueError('Choose a separate conversion output folder')
        with Image.open(found) as im:
            converted[name]=(dest,im.convert('RGBA'))
    for name,(dest,image) in converted.items():
        image.save(dest)
        log('texture: %s -> %s' % (os.path.basename(sources[name]),os.path.basename(dest)))
    def resolve(name):
        return os.path.basename(converted[name][0]) if name is not None else None

    base = os.path.splitext(os.path.basename(src))[0].lower()
    out = []
    for dif, (verts, tris) in built.items():
        tex = textures[dif] if dif < len(textures) else None
        lit = groups[dif]['lit']
        name = '%s_%s.obj' % (base, os.path.splitext(tex or 'untextured')[0].lower())
        write_obj8(os.path.join(outdir, name), verts, tris, resolve(tex) or 'missing.dds',
                   resolve(textures[lit]) if lit is not None else None, flip_v)
        log('wrote %s  (%d verts, %d tris)' % (name, len(verts), len(tris)))
        out.append(os.path.join(outdir, name))
    return out

# ---------------------------------------------------------------- scene -----
class Obj:
    def __init__(self, path, unmarked_origin="top"):
        self.path = path
        self.name = os.path.basename(path)
        self.verts, self.tris, self.tex_name, self.lit_name = read_obj8(path)
        self.original_v = self.verts[:,7].copy()
        self.set_uv_origin(unmarked_origin)
        # Software rasterizer uses CCW culling. Normalize its private index array;
        # legacy FSX exports and valid clockwise OBJ8 now preview the same way.
        self.tris,_=orient_triangles(self.verts,self.tris,clockwise=False)
        folder = os.path.dirname(os.path.abspath(path))
        dp = find_texture(folder, self.tex_name)
        lp = find_texture(folder, self.lit_name)
        self.diff_path, self.lit_path = dp, lp
        self.diff = np.asarray(Image.open(dp).convert('RGB')) if dp else None
        self.lit = np.asarray(Image.open(lp).convert('RGB')) if lp else None
        self.diff_mips = build_mips(self.diff) if self.diff is not None else None
        self.lit_mips = None
        self.k_auto = estimate_k(self.lit, self.diff) if (self.lit is not None and self.diff is not None) else 0.0
        self.visible = True
        self.cleaned = None

    def set_uv_origin(self, unmarked):
        self.verts[:,7] = top_v(self.original_v,uv_origin(self.path,unmarked))

    def refresh_lit(self, mode, p):
        if self.lit is None:
            self.lit_mips = None
        elif mode == 'orig' or self.diff is None:
            self.lit_mips = build_mips(self.lit)
        else:
            self.cleaned = clean_lm(self.lit, self.diff, self.k_auto, p['kscale'], p['thresh'], p['gain'], p['cap'])
            self.lit_mips = build_mips(self.cleaned)

class Scene:
    def __init__(self):
        self.objs = []
        self.mode = 'orig'
        self.day_gamma = 1.0
        self.unmarked_origin = "top"
        self.params = dict(kscale=1.0, thresh=10.0, gain=1.6, cap=255.0)

    def add(self, path):
        o = Obj(path,self.unmarked_origin)
        o.refresh_lit(self.mode, self.params)
        self.objs.append(o)
        return o

    def refresh_lit(self):
        for o in self.objs:
            o.refresh_lit(self.mode, self.params)

    def pack(self):
        objs = [o for o in self.objs if o.visible and len(o.tris)]
        self.vobjs = objs
        if not objs:
            self.P = np.zeros((0, 3), np.float32); self.T = np.zeros((0, 3), np.int64); return
        Vs, Ts, Os, off = [], [], [], 0
        for i, o in enumerate(objs):
            Vs.append(o.verts); Ts.append(o.tris + off); Os.append(np.full(len(o.tris), i)); off += len(o.verts)
        V = np.concatenate(Vs); self.T = np.concatenate(Ts); self.OBJ = np.concatenate(Os)
        self.P = V[:, :3].copy()
        n = V[:, 3:6]; self.N = n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-6)
        self.UV = V[:, 6:8].copy()
        a = self.UV[self.T[:, 1]] - self.UV[self.T[:, 0]]; b = self.UV[self.T[:, 2]] - self.UV[self.T[:, 0]]
        self.uv_area = 0.5 * np.abs(a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0])
        self.texsz = np.array([(o.diff_mips[0].shape[1] * o.diff_mips[0].shape[0]) if o.diff_mips else 256 * 256
                               for o in objs], np.float64)

    def bounds(self):
        self.pack()
        if len(self.P) == 0:
            return np.zeros(3), 100.0
        lo, hi = self.P.min(0), self.P.max(0)
        return (lo + hi) / 2, float(np.linalg.norm(hi - lo))

class FinalObject:
    """Preview-only geometry and textures decoded from one saved OBJ8 export."""
    def __init__(self,path,v,tris,day,night,refs,paths):
        self.path=str(path); self.name=path.name
        self.verts=v.astype(np.float32)
        self.verts[:,7]=1-self.verts[:,7]
        # Translate OBJ8's clockwise face order to the rasterizer's CCW order.
        # This is unconditional; do not repair per-face orientation.
        self.tris=tris[:,[0,2,1]].copy()
        self.tex_name=refs['TEXTURE']; self.lit_name=refs.get('TEXTURE_LIT')
        self.diff_path=str(paths['TEXTURE'])
        self.lit_path=str(paths['TEXTURE_LIT']) if 'TEXTURE_LIT' in paths else None
        self.diff=np.asarray(day.convert('RGB'))
        self.lit=np.asarray(night.convert('RGB')) if night is not None else None
        self.diff_mips=build_mips(self.diff)
        self.lit_mips=build_mips(self.lit) if self.lit is not None else None
        self.visible=True

def load_final_preview(path):
    """Load the actual version-3 SeaTraffic OBJ8 and its literal PNG references.

    Never substitute a same-stem file, regenerate normals, repair face order,
    reapply day gamma, or clean the already-exported night texture.
    """
    path = Path(path).expanduser().resolve()
    refs = {}
    version = origin = None
    with path.open(encoding='utf-8-sig') as stream:
        for raw in stream:
            line = raw.strip()
            if line.startswith('# SEATRAFFIC_EXPORT '):
                version = line.split()[-1]
            elif line.startswith('# SEATRAFFIC_UV '):
                origin = line.split()[-1]
            elif line.startswith('VT '):
                # Check the exact UV values before read_component's legacy tolerance.
                fields = line.split()
                if len(fields) != 9 or any(not 0 <= float(q) <= 1 for q in fields[-2:]):
                    raise ValueError('Final OBJ has a UV outside [0,1]')
            else:
                fields = line.split(maxsplit=1)
                if len(fields) == 2 and fields[0] in ('TEXTURE','TEXTURE_LIT'):
                    if fields[0] in refs:
                        raise ValueError('Duplicate texture reference: '+fields[0])
                    refs[fields[0]] = fields[1].strip()
    if version != '3' or origin != 'bottom':
        raise ValueError('Select a combined SeaTraffic version-3 export (bottom-origin UV). Re-export older assets from source first.')
    if 'TEXTURE' not in refs:
        raise ValueError('Missing diffuse texture declaration')
    paths, sizes = {}, {}
    for cmd, ref in refs.items():
        rel = Path(ref)
        if rel.is_absolute() or '..' in rel.parts or '\\' in ref or ':' in ref:
            raise ValueError('Unsafe texture reference: '+ref)
        tex = path.parent / rel
        if not tex.is_file() or not tex.resolve().is_relative_to(path.parent):
            raise ValueError('Missing exact exported texture: '+ref)
        with Image.open(tex) as im:
            if im.format != 'PNG':
                raise ValueError('Expected exported PNG texture: '+ref)
            sizes[cmd] = im.size
        paths[cmd] = tex
    if 'TEXTURE_LIT' in sizes and sizes['TEXTURE_LIT'] != sizes['TEXTURE']:
        raise ValueError('Final day and night atlas sizes do not match')
    _, v, tris, day, night = read_component(path)
    dots, classified = winding_dots(v,tris)
    obj = FinalObject(path,v,tris,day,night,refs,paths)
    scene = Scene()
    scene.mode = 'orig'; scene.day_gamma = 1.0; scene.unmarked_origin = 'bottom'
    scene.objs.append(obj)
    extent = np.ptp(v[:,:3],axis=0)
    info = dict(path=str(path), vertices=len(v), triangles=len(tris),
                length_m=float(extent[2]), beam_m=float(extent[0]),
                height_m=float(extent[1]), atlas=sizes['TEXTURE'],
                day_texture=obj.tex_name, lit_texture=obj.lit_name,
                counterclockwise=int((dots[classified]>0).sum()),
                ambiguous=int((~classified).sum()), bow_z=float(v[:,2].min()))
    return scene, info

class Camera:
    def __init__(self):
        self.target = np.zeros(3); self.yaw = 135.0; self.pitch = 20.0; self.dist = 250.0; self.fov = 35.0

    def basis(self):
        y, p = math.radians(self.yaw), math.radians(self.pitch)
        off = np.array([math.sin(y) * math.cos(p), math.sin(p), math.cos(y) * math.cos(p)])
        pos = self.target + off * self.dist
        f = -off
        r = np.cross(f, [0, 1, 0]); r /= np.linalg.norm(r)
        return pos, f, r, np.cross(r, f)

# -------------------------------------------------------------- renderer ----
def _sample(mips_list, obj_ids, lev, uv, default=0.6):
    out = np.empty((len(obj_ids), 3), np.float32)
    for o in np.unique(obj_ids):
        mo = obj_ids == o
        mips = mips_list[o]
        if mips is None:
            out[mo] = default if default is not None else 0.0
            continue
        for L in np.unique(lev[mo]):
            sel = np.nonzero(mo & (lev == L))[0]
            tex = mips[min(int(L), len(mips) - 1)]
            h, w = tex.shape[:2]
            x = ((uv[sel, 0] % 1.0) * w).astype(np.int64) % w
            y = ((uv[sel, 1] % 1.0) * h).astype(np.int64) % h   # private preview coordinates: top origin
            out[sel] = tex[y, x] / 255.0
    return out

def _background(W, H, pos, f, r, u, focal, night, water):
    xs = (np.arange(W, dtype=np.float32) + 0.5 - W / 2) / focal
    ys = -(np.arange(H, dtype=np.float32) + 0.5 - H / 2) / focal
    d = f[None, None, :] + xs[None, :, None] * r[None, None, :] + ys[:, None, None] * u[None, None, :]
    d /= np.linalg.norm(d, axis=2, keepdims=True)
    dy = d[..., 1]
    t = (np.clip(dy, 0, 1) ** 0.55)[..., None]
    if night:
        hor, zen, deep, haze = (0.06, 0.08, 0.14), (0.01, 0.015, 0.045), (0.012, 0.025, 0.05), (0.04, 0.055, 0.09)
    else:
        hor, zen, deep, haze = (0.78, 0.86, 0.94), (0.25, 0.50, 0.85), (0.05, 0.19, 0.31), (0.58, 0.70, 0.80)
    img = np.array(hor, np.float32) * (1 - t) + np.array(zen, np.float32) * t
    wpl = max(water, 0)
    sea = (dy < -1e-3) & (pos[1] > water)
    if sea.any():
        tt = (water - pos[1]) / np.where(sea, dy, -1.0)
        hx = pos[0] + d[..., 0] * tt; hz = pos[2] + d[..., 2] * tt
        fade = np.clip(1 - np.exp(-tt / 700.0), 0, 1)[..., None]
        wave = 1 + 0.06 * (np.sin(0.45 * hx + 0.2 * hz) * np.sin(0.31 * hz - 0.17 * hx))[..., None] * (1 - fade) ** 3
        s = (np.array(deep, np.float32) * (1 - fade) + np.array(haze, np.float32) * fade) * wave
        img = np.where(sea[..., None], s, img)
    return img

def render(scene, cam, W, H, mode='day', water=0.0, glow=1.0, cull=True, dens=1.3, budget=7_000_000):
    t0_ = time.time()
    scene.pack()
    night = mode not in ('day','texture')
    pos, f, r, u = cam.basis()
    pos, f, r, u = [a.astype(np.float32) for a in (pos, f, r, u)]
    focal = (H * 0.5) / math.tan(math.radians(cam.fov) * 0.5)
    img = _background(W, H, pos, f, r, u, focal, night, water)
    stats = dict(tris=0, samples=0, ms=0)
    if len(scene.P) == 0:
        return (np.clip(img, 0, 1) * 255).astype(np.uint8), stats
    P, T = scene.P, scene.T
    near = 0.5
    rel = P - pos
    xc, yc, zc = rel @ r, rel @ u, rel @ f
    zcl = np.maximum(zc, near)
    sx = W * 0.5 + xc / zcl * focal; sy = H * 0.5 - yc / zcl * focal
    t0, t1, t2 = T[:, 0], T[:, 1], T[:, 2]
    A, B, C = P[t0], P[t1], P[t2]
    keep = np.ones(len(T), bool)
    if cull:
        keep &= np.einsum('ij,ij->i', np.cross(B - A, C - A), pos - A) > 0
    keep &= (zc[t0] > near) | (zc[t1] > near) | (zc[t2] > near)
    mnx = np.minimum(np.minimum(sx[t0], sx[t1]), sx[t2]); mxx = np.maximum(np.maximum(sx[t0], sx[t1]), sx[t2])
    mny = np.minimum(np.minimum(sy[t0], sy[t1]), sy[t2]); mxy = np.maximum(np.maximum(sy[t0], sy[t1]), sy[t2])
    keep &= (mxx >= 0) & (mnx < W) & (mxy >= 0) & (mny < H)
    ids = np.nonzero(keep)[0]
    stats['tris'] = len(ids)
    if len(ids) == 0:
        return (np.clip(img, 0, 1) * 255).astype(np.uint8), stats
    a_, b_, c_ = t0[ids], t1[ids], t2[ids]
    la = np.hypot(sx[b_] - sx[a_], sy[b_] - sy[a_]); lb = np.hypot(sx[c_] - sx[a_], sy[c_] - sy[a_])
    cross_px = 0.5 * np.abs((sx[b_] - sx[a_]) * (sy[c_] - sy[a_]) - (sx[c_] - sx[a_]) * (sy[b_] - sy[a_]))
    scr_area = np.zeros(len(T), np.float32); scr_area[ids] = cross_px
    for _ in range(4):
        na = np.clip(np.ceil(la * dens), 1, 2500).astype(np.int64)
        nb = np.clip(np.ceil(lb * dens), 1, 2500).astype(np.int64)
        counts = na * nb; tot = int(counts.sum())
        if tot <= budget:
            break
        dens *= math.sqrt(budget / tot) * 0.95
    stats['samples'] = tot
    starts = np.cumsum(counts) - counts
    rep = np.repeat(np.arange(len(ids)), counts)
    local = np.arange(tot, dtype=np.int64) - starts[rep]
    ar, br = na[rep], nb[rep]
    uu = ((local % ar) + 0.5) / ar; vv = ((local // ar) + 0.5) / br
    del local, ar, br
    fold = (uu + vv) > 1
    uu = np.where(fold, 1 - uu, uu).astype(np.float32); vv = np.where(fold, 1 - vv, vv).astype(np.float32)
    w0 = 1 - uu - vv
    zs = w0 * zc[a_][rep] + uu * zc[b_][rep] + vv * zc[c_][rep]
    xs_ = w0 * xc[a_][rep] + uu * xc[b_][rep] + vv * xc[c_][rep]
    ys_ = w0 * yc[a_][rep] + uu * yc[b_][rep] + vv * yc[c_][rep]
    wy = w0 * P[a_, 1][rep] + uu * P[b_, 1][rep] + vv * P[c_, 1][rep]
    del w0
    zsafe = np.maximum(zs, near)
    px = np.floor(W * 0.5 + xs_ / zsafe * focal).astype(np.int64)
    py = np.floor(H * 0.5 - ys_ / zsafe * focal).astype(np.int64)
    ok = (zs > near) & (px >= 0) & (px < W) & (py >= 0) & (py < H) & (wy >= water)
    sel = np.nonzero(ok)[0]
    del xs_, ys_, wy, zsafe
    if len(sel) == 0:
        return (np.clip(img, 0, 1) * 255).astype(np.uint8), stats
    pix = py[sel] * W + px[sel]; zv = zs[sel]
    order = np.argsort(zv)[::-1]                    # far -> near, nearest written last
    buf = np.full(W * H, -1, np.int64)
    buf[pix[order]] = order
    hp = np.nonzero(buf >= 0)[0]
    s = buf[hp]
    k = rep[sel[s]]; tri = ids[k]
    bu, bv = uu[sel[s]], vv[sel[s]]; bw = 1 - bu - bv
    i0, i1, i2 = T[tri, 0], T[tri, 1], T[tri, 2]
    uv = scene.UV[i0] * bw[:, None] + scene.UV[i1] * bu[:, None] + scene.UV[i2] * bv[:, None]
    nrm = scene.N[i0] * bw[:, None] + scene.N[i1] * bu[:, None] + scene.N[i2] * bv[:, None]
    nrm /= np.maximum(np.linalg.norm(nrm, axis=1, keepdims=True), 1e-6)
    oid = scene.OBJ[tri]
    texel = scene.uv_area[tri] * scene.texsz[oid]
    lod = 0.5 * np.log2(np.maximum(texel, 1e-6) / np.maximum(scr_area[tri], 1e-3)) - 0.25
    lev = np.clip(np.rint(lod), 0, 12).astype(np.int32)
    G = 2.2
    if mode == 'texture':
        # Decoded diffuse RGB, with the same texture sampling but no lighting.
        flat=img.reshape(-1,3)
        flat[hp]=_sample([o.diff_mips for o in scene.vobjs],oid,lev,uv) ** scene.day_gamma
        stats['ms']=int((time.time()-t0_)*1000)
        return np.rint(np.clip(flat.reshape(H,W,3),0,1)*255).astype(np.uint8),stats
    d_lin = _sample([o.diff_mips for o in scene.vobjs], oid, lev, uv) ** (G * scene.day_gamma)
    if mode == 'day':
        sun = np.array([0.5, 0.75, 0.45], np.float32); sun /= np.linalg.norm(sun)
        amb = 0.25 + 0.32 * (nrm[:, 1] * 0.5 + 0.5)
        lin = d_lin * (amb + 0.85 * np.maximum(nrm @ sun, 0))[:, None]
    else:
        lit = _sample([o.lit_mips for o in scene.vobjs], oid, lev, uv, default=0.0) ** G * glow
        if mode == 'litonly':
            lin = lit
        else:
            moon = np.array([-0.4, 0.6, 0.5], np.float32); moon /= np.linalg.norm(moon)
            lin = d_lin * (0.012 + 0.025 * np.maximum(nrm @ moon, 0))[:, None] + lit
    col = np.clip(lin, 0, 1) ** (1 / G)
    flat = img.reshape(-1, 3); flat[hp] = col
    stats['ms'] = int((time.time() - t0_) * 1000)
    return (np.clip(flat.reshape(H, W, 3), 0, 1) * 255).astype(np.uint8), stats

def save_vessel_thumbnail(model, *, overwrite=False):
    """Generate an optional, named still from the exact saved final export.

    This is a folder/catalogue preview, not a texture or runtime map icon.
    A fixed day camera leaves the user's active preview and settings alone.
    """
    import tempfile
    from PIL import PngImagePlugin
    model=Path(model).expanduser().resolve()
    target=model.with_name(model.stem+'_thumbnail.png')
    scene,info=load_final_preview(model)
    for ref in (info['day_texture'],info['lit_texture']):
        if ref and (model.parent/ref).resolve()==target.resolve():
            raise ValueError('Thumbnail filename is already used by a model texture')
    if target.is_symlink():
        raise ValueError('Thumbnail destination is a symlink')
    if target.exists():
        if not overwrite:raise FileExistsError(str(target))
        # Do not overwrite user textures or unrelated images.
        with Image.open(target) as im:
            if im.format!='PNG' or im.info.get('SeaTraffic_thumbnail')!=model.name:
                raise ValueError('Existing image is not a generated thumbnail for this vessel')
    cam=Camera(); cam.yaw=135.0;cam.pitch=25.0
    cam.target,size=scene.bounds()
    cam.target=np.asarray(cam.target,dtype=np.float64)
    cam.dist=max(15.0,size*1.25)
    W,H=640,400
    focal=(H*.5)/math.tan(math.radians(cam.fov)*.5)
    # Fit actual projected geometry within an 8% border in both axes.
    points=scene.objs[0].verts[:,:3]
    for _ in range(15):
        pos,f,r,u=cam.basis()
        rel=points-pos;depth=rel@f
        if depth.min()>.5:
            x=np.abs(rel@r/depth*focal); y=np.abs(rel@u/depth*focal)
            if x.max()<=W*.42 and y.max()<=H*.42:break
        cam.dist*=1.12
    arr,stats=render(scene,cam,W,H,mode='day',water=0.0,glow=1.0,cull=True)
    if stats['tris']<=0 or stats['samples']<=0:raise ValueError('No visible vessel geometry for thumbnail')
    metadata=PngImagePlugin.PngInfo()
    metadata.add_text('SeaTraffic_thumbnail',model.name)
    fd,tmp=tempfile.mkstemp(prefix='.thumbnail-',suffix='.png',dir=model.parent)
    os.close(fd)
    try:
        Image.fromarray(arr).save(tmp,format='PNG',pnginfo=metadata,optimize=True)
        if overwrite and target.exists():
            os.replace(tmp,target)
        else:
            # Atomic no-clobber publication for a new file.
            os.link(tmp,target)
    finally:
        Path(tmp).unlink(missing_ok=True)
    return target


# ----------------------------------------------------------------- export ---
def export_cleaned(scene, outdir, log=print):
    os.makedirs(outdir, exist_ok=True)
    done = set()
    for o in scene.objs:
        if o.lit is None or o.diff is None:
            continue
        stem = os.path.splitext(os.path.basename(o.lit_path))[0]
        new_lit = stem + '_clean.png'
        c = clean_lm(o.lit, o.diff, o.k_auto, **scene.params)
        Image.fromarray(c).save(os.path.join(outdir, new_lit))
        log('wrote ' + new_lit)
        for p in (o.diff_path,):
            if p and p not in done:
                if os.path.abspath(os.path.dirname(p)) != os.path.abspath(outdir):
                    shutil.copy2(p, outdir)
                done.add(p)
        txt = open(o.path, 'r', errors='replace').read().replace('\r', '')
        out = []
        for ln in txt.split('\n'):
            out.append('TEXTURE_LIT ' + new_lit if ln.startswith('TEXTURE_LIT') else ln)
        with open(os.path.join(outdir, o.name), 'w', newline='\n') as f:
            f.write('\n'.join(out))
        log('wrote ' + o.name)


# ------------------------------------------------ procedural fleet generator ---
# Original low-poly ship models built from code (X-Plane space: +Y up, bow toward -Z,
# starboard = +X, origin at waterline amidships).  Dimensions are the real ships' published
# values; shapes and liveries are stylised approximations, not copies of anyone's model.
ATLAS = 1024
CELLS = dict(HULL=(0, 0, 4, 1), WIN=(0, 1), WALL=(1, 1), BRIDGE=(2, 1), DECK=(3, 1),
             BLACK=(0, 2), RED=(1, 2), FUNNEL=(2, 2), ANTI=(3, 2),
             WIN2=(0, 3), GREY=(1, 3), WHITE=(2, 3), ORANGE=(3, 3))

def cell_uv(name, flipu=False):
    c = CELLS[name]; col, row = c[0], c[1]
    w = c[2] if len(c) > 2 else 1; h = c[3] if len(c) > 3 else 1
    m = 2.0 / ATLAS
    u0, u1 = col / 4 + m, (col + w) / 4 - m
    v0, v1 = row / 4 + m, (row + h) / 4 - m
    if flipu:
        u0, u1 = u1, u0
    return [(u0, v1), (u1, v1), (u1, v0), (u0, v0)]          # bl, br, tr, tl  (v=0 is the top row)

def cell_center(name):
    uv = cell_uv(name)
    return ((uv[0][0] + uv[1][0]) / 2, (uv[0][1] + uv[3][1]) / 2)

def _font(px):
    from PIL import ImageFont
    for n in ('DejaVuSans-Bold.ttf', 'arialbd.ttf', 'Arial Bold.ttf', 'LiberationSans-Bold.ttf', 'Helvetica.ttc'):
        try:
            return ImageFont.truetype(n, px)
        except Exception:
            pass
    try:
        return ImageFont.load_default(size=px)
    except Exception:
        return ImageFont.load_default()

def make_atlas(name, L, fb, url='STEAM-PACKET.COM'):
    """Return (diffuse, lit) PIL images, 1024x1024, 4x4 cells of 256 px."""
    from PIL import Image, ImageDraw
    A = Image.new('RGB', (ATLAS, ATLAS), (255, 255, 255)); Lt = Image.new('RGB', (ATLAS, ATLAS), (0, 0, 0))
    d, dl = ImageDraw.Draw(A), ImageDraw.Draw(Lt)
    # --- hull side strip (row 0): drawn at true proportions, then squeezed into 1024x256
    k = 20.0
    Wp, Hp = int(L * k), int(max(fb, 3.0) * k)
    strip = Image.new('RGB', (Wp, Hp), (14, 14, 16)); sd = ImageDraw.Draw(strip)
    sd.rectangle([0, Hp - int(0.45 * k), Wp, Hp], fill=(150, 22, 26))               # red boot-topping band
    def text(txt, cx, hm):
        f = _font(max(8, int(hm * k)))
        bb = sd.textbbox((0, 0), txt, font=f)
        sd.text((cx * Wp - (bb[2] - bb[0]) / 2 - bb[0], Hp * 0.42 - (bb[3] - bb[1]) / 2 - bb[1]), txt, font=f, fill=(245, 245, 245))
    text(url, 0.47, min(2.3, fb * 0.26))
    text(name.upper(), 0.88, min(3.0, fb * 0.34)); text(name.upper(), 0.10, min(3.0, fb * 0.34))
    A.paste(strip.resize((1024, 256), Image.LANCZOS), (0, 0))
    # --- cells
    def rect(cell, box, fill, draw=d):
        col, row = CELLS[cell][0], CELLS[cell][1]
        x, y = col * 256, row * 256
        draw.rectangle([x + box[0] * 256, y + box[1] * 256, x + box[2] * 256 - 1, y + box[3] * 256 - 1], fill=fill)
    def solid(cell, rgb):
        rect(cell, (0, 0, 1, 1), rgb)
    solid('WIN', (240, 240, 243)); solid('WALL', (238, 238, 241)); solid('BRIDGE', (240, 240, 243)); solid('WIN2', (240, 240, 243))
    solid('DECK', (92, 96, 99)); solid('BLACK', (14, 14, 16)); solid('RED', (172, 26, 32)); solid('ANTI', (92, 20, 22))
    solid('GREY', (128, 132, 137)); solid('WHITE', (246, 246, 246)); solid('ORANGE', (232, 112, 30))
    solid('FUNNEL', (172, 26, 32)); rect('FUNNEL', (0, 0, 1, 0.22), (16, 16, 18))
    for x0, x1 in ((0.10, 0.45), (0.55, 0.90)):                                          # 2 cabin windows per 3 m bay
        rect('WIN', (x0, 0.30, x1, 0.62), (28, 38, 54)); rect('WIN', (x0, 0.30, x1, 0.62), (255, 214, 140), dl)
    rect('BRIDGE', (0, 0.22, 1, 0.70), (22, 30, 44)); rect('BRIDGE', (0, 0.22, 1, 0.70), (120, 105, 70), dl)
    for i in range(4):
        rect('BRIDGE', (i * 0.25 - 0.012 + 0.0, 0.22, i * 0.25 + 0.012, 0.70), (238, 238, 241))
        rect('BRIDGE', (i * 0.25 - 0.012 + 0.0, 0.22, i * 0.25 + 0.012, 0.70), (0, 0, 0), dl)
    rect('WIN2', (0, 0.36, 1, 0.62), (28, 38, 54)); rect('WIN2', (0, 0.36, 1, 0.62), (255, 214, 140), dl)
    for i in range(1, 4):
        rect('WIN2', (i * 0.25 - 0.01, 0.36, i * 0.25 + 0.01, 0.62), (238, 238, 241))
        rect('WIN2', (i * 0.25 - 0.01, 0.36, i * 0.25 + 0.01, 0.62), (0, 0, 0), dl)
    for i in range(0, 5):                                                                   # deck marking lines
        rect('DECK', (0.04 + i * 0.22, 0.0, 0.06 + i * 0.22, 1.0), (205, 205, 205))
    return A, Lt

class Mesh:
    def __init__(self):
        self.v, self.t = [], []

    def _add(self, p, n, uv):
        self.v.append([float(p[0]), float(p[1]), float(p[2]), float(n[0]), float(n[1]), float(n[2]), uv[0], uv[1]])
        return len(self.v) - 1

    def quad(self, pts, uvs, nh):
        p = [np.array(x, float) for x in pts]; uvs = list(uvs)
        n = np.cross(p[2] - p[0], p[3] - p[1]); ln = np.linalg.norm(n)
        if ln < 1e-9:
            return
        n /= ln
        if np.dot(n, nh) < 0:
            p, uvs, n = p[::-1], uvs[::-1], -n
        i = [self._add(p[k], n, uvs[k]) for k in range(4)]
        self.t += [[i[0], i[1], i[2]], [i[0], i[2], i[3]]]

    def tri(self, pts, uvs, nh):
        p = [np.array(x, float) for x in pts]; uvs = list(uvs)
        n = np.cross(p[1] - p[0], p[2] - p[0]); ln = np.linalg.norm(n)
        if ln < 1e-9:
            return
        n /= ln
        if np.dot(n, nh) < 0:
            p, uvs, n = p[::-1], uvs[::-1], -n
        i = [self._add(p[k], n, uvs[k]) for k in range(3)]
        self.t.append(i)

    def grid(self, P, UV, hints, skipj=()):
        ni, nj = len(P), len(P[0]); base = len(self.v)
        for i in range(ni):
            for j in range(nj):
                self.v.append([*map(float, P[i][j]), 0.0, 0.0, 0.0, *UV[i][j]])
        acc = np.zeros((ni * nj, 3)); tris = []
        for i in range(ni - 1):
            for j in range(nj - 1):
                if j in skipj:
                    continue
                a, b, c, d = (base + i * nj + j, base + i * nj + j + 1, base + (i + 1) * nj + j + 1, base + (i + 1) * nj + j)
                for tr in ((a, b, c), (a, c, d)):
                    p0, p1, p2 = [np.array(self.v[k][:3]) for k in tr]
                    n = np.cross(p1 - p0, p2 - p0)
                    if np.linalg.norm(n) < 1e-9:
                        continue
                    if np.dot(n, hints[i][j]) < 0:
                        tr = (tr[0], tr[2], tr[1]); n = -n
                    tris.append(list(tr))
                    for k in tr:
                        acc[k - base] += n
        for q in range(ni * nj):
            ln = np.linalg.norm(acc[q])
            nn = acc[q] / ln if ln > 1e-9 else np.array([0, 1.0, 0])
            self.v[base + q][3:6] = [float(x) for x in nn]
        self.t += tris

    def finish(self):
        keep = []
        for t in self.t:
            p = [np.array(self.v[k][:3]) for k in t]
            if np.linalg.norm(np.cross(p[1] - p[0], p[2] - p[0])) > 1e-7:
                keep.append(t)
        return self.v, keep

def _lerp(a, b, t):
    return (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t)

def _strip(m, pl, pr, tl, tr, cell, nh, n):
    uv = cell_uv(cell)
    for k in range(n):
        a, b = k / n, (k + 1) / n
        m.quad([_lerp(pl, pr, a), _lerp(pl, pr, b), _lerp(tl, tr, b), _lerp(tl, tr, a)], uv, nh)

def prism(m, y0, y1, bot, top, cells, seg=3.0):
    """bot/top = (x0, x1, z0(bow side), z1(stern side)); cells = (side, bow, stern, roof)."""
    side, front, back, roof = cells
    bx0, bx1, bz0, bz1 = bot; tx0, tx1, tz0, tz1 = top
    ns = max(1, int(round((bz1 - bz0) / seg))); nf = max(1, int(round((bx1 - bx0) / seg)))
    _strip(m, (bx1, y0, bz1), (bx1, y0, bz0), (tx1, y1, tz1), (tx1, y1, tz0), side, (1, 0, 0), ns)     # starboard
    _strip(m, (bx0, y0, bz0), (bx0, y0, bz1), (tx0, y1, tz0), (tx0, y1, tz1), side, (-1, 0, 0), ns)    # port
    _strip(m, (bx1, y0, bz0), (bx0, y0, bz0), (tx1, y1, tz0), (tx0, y1, tz0), front, (0, 0, -1), nf)   # bow face
    _strip(m, (bx0, y0, bz1), (bx1, y0, bz1), (tx0, y1, tz1), (tx1, y1, tz1), back, (0, 0, 1), nf)     # stern face
    m.quad([(tx0, y1, tz1), (tx1, y1, tz1), (tx1, y1, tz0), (tx0, y1, tz0)], cell_uv(roof), (0, 1, 0))

def box(m, cx, y0, cz, sx, h, sz, cell='GREY', top=None):
    prism(m, y0, y0 + h, (cx - sx / 2, cx + sx / 2, cz - sz / 2, cz + sz / 2),
          (cx - sx / 2, cx + sx / 2, cz - sz / 2, cz + sz / 2), (cell, cell, cell, top or cell), seg=99)

def build_hull(m, L, B, draft, fb, xoff=0.0, zc=0.0, sheer=0.10, ns=40, bow_pow=1.8, tex_name=None):
    S = [0.5 - 0.5 * math.cos(math.pi * i / (ns - 1)) for i in range(ns)]
    sm = lambda x: (lambda t: t * t * (3 - 2 * t))(min(max(x, 0.0), 1.0))
    def hw(s):
        if s < 0.10: w = 0.80 + 0.20 * math.sqrt(s / 0.10)
        elif s < 0.70: w = 1.0
        else: w = max(0.0, 1 - ((s - 0.70) / 0.30) ** bow_pow)
        return w * B / 2
    keel = lambda s: -draft * (1 - 0.80 * sm((s - 0.55) / 0.45))
    deck = lambda s: fb * (1 + sheer * sm((s - 0.78) / 0.22))
    zf = lambda s: zc + L / 2 - s * L
    R = [(0.0, 'k', 0.0), (0.4, 'k', 0.0), (0.70, 'k', 0.15), (0.86, 'k', 0.5), (0.94, 'wl_lo', 0), (0.94, 'wl_hi', 0),
         (0.97, 'mid', 0), (1.0, 'deck', 0)]
    ring = [('p', r) for r in reversed(R[1:])] + [('c', R[0])] + [('s', r) for r in R[1:]]
    def yv(kind, f, s):
        if kind == 'k': return keel(s) * (1 - f)
        if kind in ('wl_lo', 'wl_hi'): return 0.0
        if kind == 'mid': return deck(s) * 0.5
        return deck(s)
    skip = {j for j in range(len(ring) - 1) if ring[j][1][1] in ('wl_lo', 'wl_hi') and ring[j + 1][1][1] in ('wl_lo', 'wl_hi')}
    P, UV, H = [], [], []
    anti = cell_center('ANTI'); mg = 2.0 / ATLAS
    for s in S:
        rowP, rowU, rowH = [], [], []
        for side, (xf, kind, f) in ring:
            x = (0.0 if side == 'c' else (-1 if side == 'p' else 1) * xf * hw(s)); y = yv(kind, f, s)
            rowP.append((xoff + x, y, zf(s)))
            if kind in ('wl_lo', 'k') or side == 'c':
                rowU.append(anti)
            else:
                uu = (s if side != 'p' else 1 - s) * (1 - 2 * mg) + mg
                vv = mg + (1 - min(max(y / max(deck(s), 1e-6), 0), 1)) * (0.25 - 2 * mg)
                rowU.append((uu, vv))
            yc = (deck(s) + keel(s)) / 2
            rowH.append(np.array([x, y - yc * 0.6, 0.0]) if not (side == 'c') else np.array([0, -1.0, 0]))
        P.append(rowP); UV.append(rowU); H.append(rowH)
    m.grid(P, UV, H, skipj=skip)
    # deck plate
    dc = cell_uv('DECK')
    for i in range(len(S) - 1):
        a, b = S[i], S[i + 1]
        if hw(a) < 1e-4 and hw(b) < 1e-4:
            continue
        u = lambda x, B_=B: dc[0][0] + ((x - xoff) / B_ + 0.5) * (dc[1][0] - dc[0][0])
        vA = dc[0][1] + a * (dc[3][1] - dc[0][1]); vB = dc[0][1] + b * (dc[3][1] - dc[0][1])
        m.quad([(xoff - hw(a), deck(a), zf(a)), (xoff + hw(a), deck(a), zf(a)), (xoff + hw(b), deck(b), zf(b)), (xoff - hw(b), deck(b), zf(b))],
               [(u(xoff - hw(a)), vA), (u(xoff + hw(a)), vA), (u(xoff + hw(b)), vB), (u(xoff - hw(b)), vB)], (0, 1, 0))
    # stern transom (fan)
    bc = cell_center('BLACK'); ctr = (xoff, (deck(0) + keel(0)) / 2, zf(0))
    for j in range(len(ring) - 1):
        if j in skip:
            continue
        m.tri([ctr, P[0][j], P[0][j + 1]], [bc, bc, bc], (0, 0, 1))
    return dict(hw=hw, deck=deck, keel=keel, z=zf, L=L, B=B)

def _stack(m, hull, y, blocks, cells=('WIN', 'BRIDGE', 'WALL', 'GREY'), hgt=3.0):
    """blocks: list of (s_aft, s_fwd, width_fraction, n_decks). Returns y of the final roof."""
    for sa, sb, wf, nd in blocks:
        smid = (sa + sb) / 2; hwid = hull['hw'](smid) * wf
        z1, z0 = hull['z'](sa), hull['z'](sb)
        for _ in range(nd):
            prism(m, y, y + hgt, (-hwid, hwid, z0, z1), (-hwid, hwid, z0, z1), cells)
            y += hgt
    return y

def _bridge(m, hull, y, sa, sb, wf=0.55, wing=1.0):
    smid = (sa + sb) / 2; hwid = hull['hw'](smid) * wf
    z1, z0 = hull['z'](sa), hull['z'](sb)
    prism(m, y, y + 3.0, (-hwid, hwid, z0, z1), (-hwid, hwid, z0 + 1.4, z1), ('BRIDGE', 'BRIDGE', 'WALL', 'WHITE'))
    ww = hull['hw'](smid) * wing
    prism(m, y + 0.6, y + 2.4, (-ww, ww, z0 + 1.5, z0 + 4.8), (-ww, ww, z0 + 1.5, z0 + 4.8), ('WALL', 'BRIDGE', 'WALL', 'WHITE'))
    return y + 3.0

def _funnel(m, y, cx, cz, sx, sz, h):
    prism(m, y, y + h, (cx - sx / 2, cx + sx / 2, cz - sz / 2, cz + sz / 2),
          (cx - sx * 0.40, cx + sx * 0.40, cz - sz * 0.40 + 0.6, cz + sz * 0.40), ('FUNNEL', 'FUNNEL', 'FUNNEL', 'BLACK'), seg=99)

def _mast(m, y, cz, h=11.0):
    box(m, 0, y, cz, 0.7, h, 0.7, 'GREY'); box(m, 0, y + h * 0.62, cz, 7.0, 0.35, 0.5, 'GREY'); box(m, 0, y + h, cz, 2.6, 0.7, 0.7, 'GREY')

def _boats(m, y, hwid, cz, n=2):
    for k in range(n):
        for sgn in (-1, 1):
            box(m, sgn * (hwid - 1.3), y, cz + k * 9.0, 2.4, 2.3, 7.5, 'ORANGE')

def build_ropax(m, sp):
    h = build_hull(m, sp['L'], sp['B'], sp['draft'], sp['fb'])
    L = sp['L']; y0 = h['deck']((sp['decks'][0][0] + sp['decks'][0][1]) / 2)
    y1 = _stack(m, h, y0, sp['decks'])
    _boats(m, y0 + sp['decks'][0][3] * 3.0, h['hw'](0.5) * sp['decks'][0][2], h['z'](sp['boats_s']), 2)
    yb = _bridge(m, h, y1, *sp['bridge'])
    fs, fw, fl, fh = sp['funnel']
    _funnel(m, y1, 0.0, h['z'](fs), fw, fl, fh)
    _mast(m, yb, h['z'](sp['mast_s']))
    box(m, 0, h['deck'](0.90), h['z'](0.90), 5.0, 2.0, 4.0, 'GREY')            # forward mooring winch house
    return h

def build_arrow(m, sp):
    h = build_hull(m, sp['L'], sp['B'], sp['draft'], sp['fb'], sheer=0.04)
    y0 = h['deck'](0.85)
    y1 = _stack(m, h, y0, sp['decks'])
    yb = _bridge(m, h, y1, *sp['bridge'], wf=0.9, wing=1.0)
    fs, fw, fl, fh = sp['funnel']
    _funnel(m, y0 + 6.0, 0.0, h['z'](fs), fw, fl, fh)
    _mast(m, yb, h['z'](sp['mast_s']), 8.0)
    for k in range(3):                                                           # deck cranes / lashing posts
        for sgn in (-1, 1):
            box(m, sgn * (sp['B'] / 2 - 1.0), h['deck'](0.5), h['z'](0.18 + k * 0.2), 0.8, 4.0, 0.8, 'GREY')
    return h

def build_cat(m, sp):
    L = sp['L']; B = sp['B']; dx = sp['demi_off']
    for sgn in (-1, 1):
        build_hull(m, L * 0.97, 4.6, sp['draft'], sp['wetdeck'], xoff=sgn * dx, zc=-0.015 * L, sheer=0.0, bow_pow=1.5)
    cb = 3.2                                                                      # centre bow (wave-piercer)
    build_hull(m, 36.0, 3.4, 1.0, 6.5, xoff=0.0, zc=-L / 2 + 18.0, sheer=0.0, bow_pow=1.4)
    zb, zs_ = -L / 2 + 12.0, L / 2
    yw = sp['wetdeck']
    prism(m, yw, yw + 5.4, (-B / 2 + 0.2, B / 2 - 0.2, zb, zs_), (-B / 2 + 0.2, B / 2 - 0.2, zb + 9.0, zs_), ('BLACK', 'BLACK', 'BLACK', 'DECK'), seg=99)
    y = yw + 5.4
    za, zf_ = L / 2 - 0.14 * L, L / 2 - 0.80 * L
    prism(m, y, y + 3.0, (-B / 2 + 1.0, B / 2 - 1.0, zf_, za), (-B / 2 + 1.0, B / 2 - 1.0, zf_, za), ('WIN', 'BRIDGE', 'WALL', 'GREY'))
    y += 3.0
    prism(m, y, y + 3.0, (-9.5, 9.5, L / 2 - 0.72 * L, L / 2 - 0.20 * L), (-9.5, 9.5, L / 2 - 0.72 * L, L / 2 - 0.20 * L), ('WIN', 'BRIDGE', 'WALL', 'GREY'))
    y += 3.0
    prism(m, y, y + 3.0, (-5.2, 5.2, L / 2 - 0.80 * L, L / 2 - 0.64 * L), (-5.2, 5.2, L / 2 - 0.80 * L + 1.5, L / 2 - 0.64 * L), ('BRIDGE', 'BRIDGE', 'WALL', 'WHITE'))
    box(m, 0, y + 0.6, L / 2 - 0.80 * L + 3.0, 15.5, 1.8, 3.2, 'WALL')
    for sgn in (-1, 1):
        _funnel(m, yw + 8.4, sgn * 8.5, L / 2 - 0.22 * L, 3.0, 5.0, 4.2)
    _mast(m, y + 3.0, L / 2 - 0.70 * L, 10.0)
    return None

FLEET = OrderedDict([
    ('manxman', dict(label='Manxman', kind='ropax', L=133.0, B=26.0, draft=5.2, fb=9.5,
                     decks=[(0.10, 0.80, 0.88, 2), (0.18, 0.70, 0.66, 1)], bridge=(0.60, 0.68), funnel=(0.36, 9.0, 8.0, 7.0),
                     boats_s=0.42, mast_s=0.66,
                     note='24,161 GT ro-pax, 2023, 133 x 26 x 5.2 m')),
    ('ben_my_chree', dict(label='Ben-my-Chree', kind='ropax', L=125.2, B=23.4, draft=5.0, fb=8.8,
                          decks=[(0.12, 0.76, 0.90, 2), (0.22, 0.66, 0.68, 1)], bridge=(0.57, 0.65), funnel=(0.40, 8.0, 9.0, 6.5),
                          boats_s=0.40, mast_s=0.62,
                          note='12,747 GT ro-pax, 1998, 125.2 x 23.4 x 5.0 m')),
    ('manannan', dict(label='Manannan', kind='cat', L=95.47, B=26.16, draft=3.2, wetdeck=4.6, demi_off=10.9,
                      note='5,743 GT Incat wave-piercing catamaran, 1998, 95.5 x 26.2 x 3.7 m')),
    ('arrow', dict(label='Arrow', kind='freight', L=122.32, B=19.8, draft=6.2, fb=11.0,
                   decks=[(0.78, 0.93, 0.92, 3)], bridge=(0.80, 0.91), funnel=(0.77, 5.0, 4.5, 5.0), mast_s=0.85,
                   note='Ro-ro freight ship, 122.3 x 19.8 x 6.2 m')),
])

def generate_ship(key, outdir, log=print):
    sp = FLEET[key]; os.makedirs(outdir, exist_ok=True)
    m = Mesh()
    {'ropax': build_ropax, 'cat': build_cat, 'freight': build_arrow}[sp['kind']](m, sp)
    verts, tris = m.finish()
    fbn = sp.get('fb', sp.get('wetdeck', 5.0))
    A, Lt = make_atlas(sp['label'], sp['L'], fbn)
    A.save(os.path.join(outdir, key + '.png'))
    Lt.save(os.path.join(outdir, key + '_lit.png'))
    path = os.path.join(outdir, key + '.obj')
    write_obj8(path, verts, tris, key + '.png', key + '_lit.png')
    ys = [v[1] for v in verts]; zs = [v[2] for v in verts]; xs = [v[0] for v in verts]
    log('%s: %d verts, %d tris | length %.1f m, beam %.1f m, height %.1f m' % (
        sp['label'], len(verts), len(tris), max(zs) - min(zs), max(xs) - min(xs), max(ys) - min(ys)))
    return path

def generate_fleet(keys, outdir, log=print):
    return [generate_ship(k, outdir, log) for k in keys]


# --------------------------------------------------------------------- UI ---
def run_gui(paths):
    import tkinter as tk
    from tkinter import ttk, filedialog, messagebox

    def to_photo(arr):
        h, w = arr.shape[:2]
        return tk.PhotoImage(width=w, height=h, data=b'P6 %d %d 255\n' % (w, h) + arr.tobytes(), format='PPM')

    scene, cam = Scene(), Camera()
    final_cam = Camera()
    root = tk.Tk(); root.title('X-Plane ship studio: FSX MDL -> OBJ8')
    root.geometry('1340x820')
    state = dict(job=None, drag=None, img=None, photo=None, insp=None, final_scene=None, final_path=None)
    v_mode = tk.StringVar(value='day'); v_lm = tk.StringVar(value='orig')
    v_glow = tk.DoubleVar(value=1.0); v_water = tk.DoubleVar(value=0.0)
    v_day_gamma = tk.DoubleVar(value=1.0)
    v_uv_origin = tk.StringVar(value="Legacy FSX (top)")
    v_k = tk.DoubleVar(value=1.0); v_th = tk.DoubleVar(value=10.0); v_gain = tk.DoubleVar(value=1.6); v_cap = tk.DoubleVar(value=255.0)
    v_cull = tk.BooleanVar(value=True)
    status = tk.StringVar(value='')
    v_preview = tk.StringVar(value='source')

    main = ttk.Frame(root); main.pack(fill='both', expand=True)
    canvas = tk.Canvas(main, bg='#222', highlightthickness=0); canvas.pack(side='left', fill='both', expand=True)
    outer = ttk.Frame(main, width=300); outer.pack(side='right', fill='y')
    nb = ttk.Notebook(outer); nb.pack(fill='both', expand=True)
    tab_conv = ttk.Frame(nb, padding=8); tab_prev = ttk.Frame(nb, padding=8)
    tab_export=ttk.Frame(nb,padding=8)
    nb.add(tab_conv, text='1. Convert'); nb.add(tab_prev, text='2. Preview'); nb.add(tab_export,text='3. Export to SeaTraffic')
    # One scrollable preview sidebar. Shared controls appear once, above the
    # active source-editing or read-only final inspection panel.
    preview_scroll=tk.Canvas(tab_prev,width=400,highlightthickness=0,borderwidth=0)
    preview_bar=ttk.Scrollbar(tab_prev,orient='vertical',command=preview_scroll.yview)
    preview_bar.pack(side='right',fill='y')
    preview_scroll.pack(side='left',fill='both',expand=True)
    preview_scroll.configure(yscrollcommand=preview_bar.set)
    side=ttk.Frame(preview_scroll,padding=(0,0,5,0))
    side_window=preview_scroll.create_window((0,0),window=side,anchor='nw')
    side.bind('<Configure>',lambda e:preview_scroll.configure(scrollregion=preview_scroll.bbox('all')))
    preview_scroll.bind('<Configure>',lambda e:preview_scroll.itemconfigure(side_window,width=e.width))
    def viewing_final():
        return nb.select()==str(tab_prev) and v_preview.get()=='final' 

    def active_camera():
        return final_cam if viewing_final() else cam

    def draw(low=False):
        state['job'] = None
        W, H = max(canvas.winfo_width(), 64), max(canvas.winfo_height(), 64)
        sc = 2 if low else 1
        final = viewing_final()
        if final:
            actual = state['final_scene']
            if actual is None:
                canvas.delete('all')
                canvas.create_text(W//2,H//2,text='Open or export a final SeaTraffic OBJ8 to inspect it.',fill='white',width=max(50,W-50))
                status.set('')
                return
            # No source preview controls participate in the final render.
            arr, st = render(actual, final_cam, W // sc, H // sc, mode=v_mode.get(),
                             water=0.0, glow=1.0, cull=True, dens=1.0 if low else 1.3)
        else:
            if not scene.objs:
                canvas.delete('all');state['photo']=None;status.set('')
                return
            scene.params.update(kscale=v_k.get(), thresh=v_th.get(), gain=v_gain.get(), cap=v_cap.get())
            scene.day_gamma = validate_day_gamma(round(v_day_gamma.get(), 2))
            arr, st = render(scene, cam, W // sc, H // sc, mode=v_mode.get(), water=v_water.get(),
                             glow=v_glow.get(), cull=v_cull.get(), dens=1.0 if low else 1.3)
        ph = to_photo(arr)
        if sc > 1:
            ph = ph.zoom(sc, sc)
        state['photo'] = ph
        canvas.delete('all'); canvas.create_image(0, 0, image=ph, anchor='nw')
        status.set('%d tris drawn, %d samples, %d ms%s' % (st['tris'], st['samples'], st['ms'], ' (preview quality)' if low else ''))

    def schedule(low=False, delay=None):
        if state['job']:
            root.after_cancel(state['job'])
        state['job'] = root.after(delay if delay is not None else (10 if low else 180), lambda: draw(low))

    def quick_then_full():
        schedule(low=True, delay=5)
        state['job2'] = root.after(450, lambda: schedule(False, 5))

    def recompute_lm(*_):
        scene.params.update(kscale=v_k.get(), thresh=v_th.get(), gain=v_gain.get(), cap=v_cap.get())
        scene.mode = v_lm.get(); scene.refresh_lit(); update_inspector(); schedule(False, 20)

    def fit():
        c, size = scene.bounds()
        cam.target = c.astype(np.float64); cam.dist = size * 1.25

    def view(yaw, pitch):
        active=active_camera()
        active.yaw, active.pitch = yaw, pitch
        schedule(False,5)

    def load(paths_):
        if not paths_:return False
        files=[]
        for p in paths_:
            files += sorted(glob.glob(os.path.join(p,'*.obj'))) if os.path.isdir(p) else [p]
        pending=[]
        try:
            if not files:raise ValueError('No OBJ8 files selected.')
            for p in files:
                o=Obj(p,scene.unmarked_origin)
                miss=[n for n,fp in ((o.tex_name,o.diff_path),(o.lit_name,o.lit_path)) if n and not fp]
                if miss:raise ValueError('%s: missing %s (place textures next to the OBJ)' % (o.name,', '.join(miss)))
                if not len(o.tris):raise ValueError(o.name+': no triangles')
                o.refresh_lit(scene.mode,scene.params);pending.append(o)
        except Exception as exc:
            messagebox.showerror('Load failed',str(exc),parent=root);return False
        scene.objs[:]=pending
        choose_preview('source');v_day_gamma.set(1.0)
        rebuild_list();fit();schedule(False,20)
        return True

    selector=ttk.LabelFrame(side,text='Preview model')
    selector.pack(fill='x',pady=(0,4))
    ttk.Radiobutton(selector,text='Source components',value='source',variable=v_preview,
                    command=lambda:choose_preview()).pack(side='left',padx=(3,6))
    ttk.Radiobutton(selector,text='Final OBJ8',value='final',variable=v_preview,
                    command=lambda:choose_preview()).pack(side='left',padx=3)
    ttk.Button(selector,text='Open final...',command=lambda:pick_final()).pack(side='right',padx=3)
    lf = ttk.LabelFrame(side, text='Lighting / texture view'); lf.pack(fill='x',pady=4)
    for i,(label,value) in enumerate((('Day','day'),('Night','night'),
                                      ('Diffuse only (unlit)','texture'),('Night texture only','litonly'))):
        ttk.Radiobutton(lf,text=label,value=value,variable=v_mode,
                        command=lambda:schedule(False,5)).grid(row=i//2,column=i%2,sticky='w',padx=4,pady=1)
    vf = ttk.LabelFrame(side, text='Views'); vf.pack(fill='x',pady=4)
    for i,(label,y,p) in enumerate((('Starboard',90,8),('Port',270,8),('Bow',180,8),('Stern',0,8),
                                    ('Top',90,88),('3/4 view',135,20))):
        ttk.Button(vf,text=label,width=9,command=lambda y=y,p=p:view(y,p)).grid(row=i//3,column=i%3,padx=1,pady=1)
    def fit_current():
        if viewing_final():
            fit_final()
        else:
            fit(); schedule(False,5)
    ttk.Button(vf,text='Fit',width=9,command=fit_current).grid(row=2,column=0,padx=1,pady=1)
    ttk.Label(side,textvariable=status,wraplength=390,foreground='#444').pack(anchor='w',pady=(1,4))

    # Only the active panel is mapped. Editing widgets retain source values
    # while hidden, so reading a final export never re-applies source settings.
    mode_panel=ttk.Frame(side);mode_panel.pack(fill='x',expand=True)
    source_panel=ttk.Frame(mode_panel);source_panel.pack(fill='x')
    final_panel=ttk.Frame(mode_panel)
    objlist = ttk.LabelFrame(source_panel, text='Objects'); objlist.pack(fill='x')
    def rebuild_list():
        for w in objlist.winfo_children():
            w.destroy()
        for o in scene.objs:
            var = tk.BooleanVar(value=o.visible)
            def cb(o=o, var=var):
                o.visible = var.get(); schedule(False, 20)
            ttk.Checkbutton(objlist, text='%s (%d tris)' % (o.name, len(o.tris)), variable=var, command=cb).pack(anchor='w')
        names = [o.name for o in scene.objs]
        insp_combo['values'] = names
        if names and insp_combo.get() not in names:
            insp_combo.set(names[0])
        elif not names:
            insp_combo.set('')

    def mk_scale(parent, text, var, lo, hi, cb, release=False):
        fr = ttk.Frame(parent); fr.pack(fill='x', pady=1)
        ttk.Label(fr, text=text, width=13).pack(side='left')
        sc = ttk.Scale(fr, from_=lo, to=hi, variable=var, command=(lambda _=None: None) if release else (lambda _=None: cb()))
        sc.pack(side='left', fill='x', expand=True)
        val = ttk.Label(fr, width=5); val.pack(side='left')
        def upd(*_): val.config(text='%.2f' % var.get())
        var.trace_add('write', upd); upd()
        if release:
            sc.bind('<ButtonRelease-1>', lambda e: cb())
        return sc

    uvf=ttk.Frame(source_panel);uvf.pack(fill='x',pady=(3,0))
    ttk.Label(uvf,text='Unmarked OBJ UV:').pack(side='left')
    uvcombo=ttk.Combobox(uvf,textvariable=v_uv_origin,state='readonly',values=('Legacy FSX (top)','Standard OBJ8 (bottom)'),width=22)
    uvcombo.pack(side='left',fill='x',expand=True)
    def update_uv_origin(_=None):
        scene.unmarked_origin='top' if v_uv_origin.get().startswith('Legacy') else 'bottom'
        for obj in scene.objs:obj.set_uv_origin(scene.unmarked_origin)
        schedule(False,20)
    uvcombo.bind('<<ComboboxSelected>>',update_uv_origin)
    source_lf=ttk.LabelFrame(source_panel,text='Source preview settings');source_lf.pack(fill='x',pady=4)
    mk_scale(source_lf,'Glow strength',v_glow,0,3,lambda:schedule(False,150))
    mk_scale(source_lf,'Water level (Y)',v_water,-8,8,lambda:schedule(False,150))
    ttk.Checkbutton(source_lf,text='Back-face culling',variable=v_cull,command=lambda:schedule(False,10)).pack(anchor='w')

    df = ttk.LabelFrame(source_panel, text='Day texture — export brightness'); df.pack(fill='x', pady=4)
    mk_scale(df, 'Gamma', v_day_gamma, 0.45, 1.50, lambda: schedule(False, 150))
    dr = ttk.Frame(df); dr.pack(fill='x')
    ttk.Label(dr, text='Lower = lighter; 1.00 = original').pack(side='left')
    ttk.Button(dr, text='Reset', command=lambda: (v_day_gamma.set(1.0), schedule(False, 10))).pack(side='right')
    nf = ttk.LabelFrame(source_panel, text='Night texture (_LM)'); nf.pack(fill='x', pady=6)
    ttk.Radiobutton(nf, text='Original', value='orig', variable=v_lm, command=recompute_lm).pack(anchor='w')
    ttk.Radiobutton(nf, text='Cleaned (lights only)', value='clean', variable=v_lm, command=recompute_lm).pack(anchor='w')
    mk_scale(nf, 'Ghost factor x', v_k, 0.5, 1.5, recompute_lm, True)
    mk_scale(nf, 'Threshold', v_th, 0, 60, recompute_lm, True)
    mk_scale(nf, 'Gain', v_gain, 0.5, 4, recompute_lm, True)
    mk_scale(nf, 'Max brightness', v_cap, 20, 255, recompute_lm, True)
    k_label = ttk.Label(nf, text='', foreground='#555'); k_label.pack(anchor='w')

    def update_inspector():
        if not state['insp'] or not state['insp'].winfo_exists():
            return
        o = next((x for x in scene.objs if x.name == insp_combo.get()), None)
        if o is None or o.diff is None:
            return
        def thumb(a):
            return np.asarray(Image.fromarray(a).resize((340, 340), Image.BOX)) if a is not None else np.zeros((340, 340, 3), np.uint8)
        cl = clean_lm(o.lit, o.diff, o.k_auto, **scene.params) if o.lit is not None else None
        row = np.concatenate([thumb(o.diff), thumb(o.lit), thumb(cl)], 1)
        state['insp_photo'] = to_photo(row); state['insp_lbl'].config(image=state['insp_photo'])
        k_label.config(text='auto ghost factor k = %.3f' % o.k_auto)

    def open_inspector():
        if state['insp'] and state['insp'].winfo_exists():
            state['insp'].lift(); update_inspector(); return
        w = tk.Toplevel(root); w.title('Textures: diffuse | original _LM | cleaned _LM')
        state['insp'] = w; state['insp_lbl'] = ttk.Label(w); state['insp_lbl'].pack()
        update_inspector()

    pf = ttk.LabelFrame(source_panel, text='Textures / files'); pf.pack(fill='x', pady=6)
    insp_combo = ttk.Combobox(pf, state='readonly'); insp_combo.pack(fill='x')
    insp_combo.bind('<<ComboboxSelected>>', lambda e: update_inspector())
    ttk.Button(pf, text='Texture inspector...', command=open_inspector).pack(fill='x', pady=1)
    ttk.Button(pf, text='Open OBJ8 files...', command=lambda:open_source_files()).pack(fill='x', pady=1)
    def do_export():
        d = filedialog.askdirectory(title='Export folder for cleaned textures + patched OBJ8 files')
        if d:
            scene.params.update(kscale=v_k.get(), thresh=v_th.get(), gain=v_gain.get(), cap=v_cap.get())
            lines = []
            export_cleaned(scene, d, log=lines.append)
            messagebox.showinfo('Export done', '\n'.join(lines) or 'Nothing to export (no _LM textures found).')
    ttk.Button(pf, text='Export cleaned night textures...', command=do_export).pack(fill='x', pady=1)


    # ---------------- Convert tab ----------------
    v_mdl = tk.StringVar(); v_texdir = tk.StringVar(); v_out = tk.StringVar()
    v_flip = tk.BooleanVar(value=False); v_lod = tk.StringVar(value='Auto (highest usable detail)')
    extra_tex = []
    logbox = tk.Text(tab_conv, height=14, width=38, wrap='word', font=('TkFixedFont', 8))

    def log(msg):
        logbox.insert('end', msg + '\n'); logbox.see('end'); root.update_idletasks()

    def row(parent, label, var, browse):
        ttk.Label(parent, text=label).pack(anchor='w', pady=(6, 0))
        fr = ttk.Frame(parent); fr.pack(fill='x')
        ttk.Entry(fr, textvariable=var).pack(side='left', fill='x', expand=True)
        ttk.Button(fr, text='Browse...', width=9, command=browse).pack(side='left', padx=(3, 0))

    auto_lod='Auto (highest usable detail)'
    def describe(path):
        v_lod.set(auto_lod);lod_combo['values']=(auto_lod,)
        try:
            textures, mats, indices, vbs, lods=parse_mdl(path)
            details=lod_details(lods,indices,vbs)
            best=select_lod(details)
            log('%s: %d texture(s) %s' % (os.path.basename(path),len(textures),textures))
            labels=[]
            for r in details:
                label='#%d — %s triangles, %d parts' % (r['index'],format(r['triangles'],','),r['parts'])
                log('LOD '+label+(' [placeholder — skipped]' if not r['usable'] else ''))
                if r['usable']:labels.append(label)
            lod_combo['values']=(auto_lod,*labels)
            log('Auto recommends LOD #%d.' % best)
        except Exception as e:
            log('! %s' % e)

    def pick_mdl():
        p=filedialog.askopenfilename(title='Select FSX .mdl file',filetypes=[('FSX model','*.mdl *.MDL'),('All files','*.*')])
        if not p:return
        reset_vessel()
        logbox.delete('1.0','end')
        v_mdl.set(p)
        candidates=default_tex_dirs(p)
        v_texdir.set(candidates[0] if candidates else os.path.dirname(p))
        v_out.set(os.path.join(os.path.dirname(p),'xplane_'+os.path.splitext(os.path.basename(p))[0].lower()))
        v_flip.set(False);extra_tex.clear();describe(p)

    def pick_texdir():
        d = filedialog.askdirectory(title='Folder containing the ship textures')
        if d:
            v_texdir.set(d)

    def pick_texfiles():
        fs = filedialog.askopenfilenames(title='Select texture files (DDS/PNG)', filetypes=[('Textures', '*.dds *.DDS *.png *.PNG'), ('All', '*.*')])
        if fs:
            extra_tex[:] = list(fs); log('using %d chosen texture file(s)' % len(fs))

    def pick_out():
        d = filedialog.askdirectory(title='Output folder for the X-Plane files')
        if d:
            v_out.set(d)

    def do_convert():
        mdl, out = v_mdl.get().strip(), v_out.get().strip()
        if not mdl or not os.path.isfile(mdl):
            messagebox.showwarning('Select a file', 'Choose an FSX .mdl file first.'); return
        if not out:
            messagebox.showwarning('Output folder', 'Choose an output folder.'); return
        try:
            lod=None if v_lod.get()==auto_lod else int(v_lod.get().split()[0].strip('#'))
        except ValueError:
            messagebox.showwarning('LOD selection','Choose Auto or a usable LOD.');return
        reset_vessel()
        log('--- converting ---')
        try:
            paths = convert_mdl(mdl, out, [v_texdir.get()] if v_texdir.get() else [], extra_tex, v_flip.get(), lod, log)
        except Exception as e:
            log('! FAILED: %s' % e); messagebox.showerror('Conversion failed', str(e)); return
        if load(paths):
            nb.select(tab_prev);log('done -> %s' % out)
        else:log('! Converted files saved, but preview could not be loaded.')

    ttk.Label(tab_conv, text='FSX ship -> X-Plane 12 OBJ8', font=('TkDefaultFont', 10, 'bold')).pack(anchor='w')
    row(tab_conv, 'FSX model (.mdl)', v_mdl, pick_mdl)
    row(tab_conv, 'Texture folder', v_texdir, pick_texdir)
    ttk.Button(tab_conv, text='...or pick individual texture files', command=pick_texfiles).pack(anchor='w', pady=2)
    row(tab_conv, 'Output folder', v_out, pick_out)
    of = ttk.Frame(tab_conv); of.pack(fill='x', pady=6)
    ttk.Checkbutton(of, text='Reverse source V (only if preview is upside down)', variable=v_flip).pack(anchor='w')
    lf2 = ttk.Frame(of); lf2.pack(anchor='w')
    ttk.Label(lf2, text='LOD to convert:').pack(side='left')
    lod_combo=ttk.Combobox(lf2,textvariable=v_lod,state='readonly',values=(auto_lod,),width=32)
    lod_combo.pack(side='left',padx=4)
    ttk.Button(tab_conv, text='Convert  >', command=do_convert).pack(fill='x', pady=4)
    def open_source_files():
        selected=filedialog.askopenfilenames(filetypes=[('OBJ8','*.obj')],parent=root)
        if selected:
            reset_vessel()
            if load(selected):nb.select(tab_prev)
    ttk.Button(tab_conv,text='...or open existing OBJ8 files',command=open_source_files).pack(fill='x')
    logbox.pack(fill='both', expand=True, pady=6)


    # ---------------- Optional fleet-generation utility ----------------
    # Keep the generator out of the main conversion workflow. Merely opening
    # this tool, or generating sample files, never replaces the source preview.
    state['fleet_window']=None
    state['fleet_folder']=os.path.join(os.path.dirname(os.path.abspath(__file__)),'steam_packet_fleet')
    state['fleet_selection']=list(FLEET)

    def open_fleet_dialog():
        existing_window=state['fleet_window']
        if existing_window is not None and existing_window.winfo_exists():
            existing_window.lift()
            return
        dlg=tk.Toplevel(root)
        state['fleet_window']=dlg
        dlg.title('Generate sample fleet')
        dlg.transient(root)
        dlg.geometry('550x550')
        panel=ttk.Frame(dlg,padding=12);panel.pack(fill='both',expand=True)
        v_gout=tk.StringVar(value=state['fleet_folder'])
        v_ships={k:tk.BooleanVar(value=k in state['fleet_selection']) for k in FLEET}
        v_show=tk.StringVar()
        available={}
        ttk.Label(panel,text='Isle of Man Steam Packet fleet',font=('TkDefaultFont',10,'bold')).pack(anchor='w')
        ttk.Label(panel,text='Original low-poly sample vessels at real dimensions. Shapes and livery are stylised, not exact.',wraplength=510,justify='left').pack(anchor='w',pady=(0,5))
        for k,sp in FLEET.items():
            ttk.Checkbutton(panel,text='%s  (%s)' % (sp['label'],sp['note']),variable=v_ships[k]).pack(anchor='w')
        ttk.Label(panel,text='Output folder').pack(anchor='w',pady=(10,0))
        gf=ttk.Frame(panel);gf.pack(fill='x')
        ttk.Entry(gf,textvariable=v_gout).pack(side='left',fill='x',expand=True)
        def pick_gout():
            d=filedialog.askdirectory(title='Sample vessel output folder',parent=dlg)
            if d:
                v_gout.set(d)
        ttk.Button(gf,text='Browse...',command=pick_gout).pack(side='left',padx=(3,0))
        action_row=ttk.Frame(panel);action_row.pack(fill='x',pady=8)

        def folder():
            value=v_gout.get().strip()
            if not value:
                raise ValueError('Choose an output folder first.')
            return Path(value).expanduser()

        def refresh_available(*_):
            available.clear()
            try:
                destination=folder()
                for key,sp in FLEET.items():
                    path=destination/(key+'.obj')
                    if path.is_file():
                        available[sp['label']]=path
            except (OSError,ValueError):
                pass
            labels=list(available)
            show_combo['values']=labels
            if v_show.get() not in available:
                v_show.set(labels[0] if labels else '')
            open_btn.configure(state='normal' if labels else 'disabled')

        def glogf(msg):
            glog.insert('end',msg+'\n');glog.see('end')
            root.update_idletasks()

        def do_generate():
            keys=[k for k in FLEET if v_ships[k].get()]
            if not keys:
                messagebox.showwarning('Generate','Tick at least one ship.',parent=dlg);return
            try:
                destination=folder()
                targets=[destination/name for k in keys for name in (k+'.obj',k+'.png',k+'_lit.png')]
                if any(p.is_symlink() or (p.exists() and not p.is_file()) for p in targets):
                    raise ValueError('Output contains a symlink or a non-file target. Choose another folder.')
                collisions=[p.name for p in targets if p.exists()]
                if collisions and not messagebox.askyesno('Existing sample files',
                    'Regenerate and replace these existing files?\n\n'+'\n'.join(collisions)+
                    '\n\nChoose No to keep them unchanged.',parent=dlg,default='no'):
                    return
                generate_fleet(keys,str(destination),glogf)
                glogf('Generated in '+str(destination))
                refresh_available()
                first=FLEET[keys[0]]['label']
                if first in available:v_show.set(first)
            except Exception as exc:
                glogf('! FAILED: '+str(exc))
                messagebox.showerror('Generate failed',str(exc),parent=dlg)
                refresh_available()

        ttk.Button(action_row,text='Generate selected',command=do_generate).pack(side='left',fill='x',expand=True)
        ttk.Button(action_row,text='Refresh list',command=refresh_available).pack(side='left',padx=(5,0))
        ttk.Label(panel,text='Available sample models in this folder').pack(anchor='w')
        show_combo=ttk.Combobox(panel,textvariable=v_show,state='readonly')
        show_combo.pack(fill='x')
        def close_fleet():
            state['fleet_folder']=v_gout.get()
            state['fleet_selection']=[k for k in FLEET if v_ships[k].get()]
            state['fleet_window']=None
            dlg.destroy()

        def preview_selected():
            path=available.get(v_show.get())
            if path is None:
                messagebox.showwarning('Sample fleet','Choose an available model.',parent=dlg);return
            # Load and validate before replacing the active source scene.
            # Opening an existing sample does not regenerate any assets.
            try:
                read_component(path)
                obj=Obj(str(path.resolve()),scene.unmarked_origin)
                if not obj.diff_path or (obj.lit_name and not obj.lit_path):
                    raise ValueError('Sample texture files are missing.')
                obj.refresh_lit('orig',scene.params)
            except Exception as exc:
                messagebox.showerror('Open sample vessel',str(exc),parent=dlg);return
            if scene.objs and not messagebox.askyesno('Open sample vessel',
                'Replace the current source preview with '+v_show.get()+'?\n\nExisting files and the final OBJ8 preview are not modified.',
                parent=dlg,default='no'):
                return
            scene.objs[:]=[obj];v_lm.set('orig');scene.mode='orig'
            v_day_gamma.set(1.0);v_water.set(0.0)
            choose_preview('source');rebuild_list();fit()
            nb.select(tab_prev);schedule(False,20)
            close_fleet()

        open_btn=ttk.Button(panel,text='Open selected in Preview',command=preview_selected)
        open_btn.pack(fill='x',pady=(4,6))
        glog=tk.Text(panel,height=7,width=45,wrap='word',font=('TkFixedFont',8))
        glog.pack(fill='both',expand=True,pady=4)
        ttk.Button(panel,text='Close',command=close_fleet).pack(anchor='e',pady=(4,0))
        dlg.protocol('WM_DELETE_WINDOW',close_fleet)
        v_gout.trace_add('write',refresh_available)
        refresh_available()

    menu=tk.Menu(root,tearoff=False)
    tools_menu=tk.Menu(menu,tearoff=False)
    tools_menu.add_command(label='Generate sample fleet...',command=open_fleet_dialog)
    menu.add_cascade(label='Tools',menu=tools_menu)
    root.configure(menu=menu)

    # ---------------- Final OBJ8 inspection ----------------
    final_info = tk.StringVar(value='No final export loaded.')
    final_notice = tk.StringVar(value='')
    ttk.Label(final_panel,text='Saved final OBJ8 (read-only)',font=('TkDefaultFont',10,'bold')).pack(anchor='w')
    ttk.Label(final_panel,textvariable=final_info,wraplength=420,justify='left').pack(anchor='w',pady=6)
    ttk.Label(final_panel,textvariable=final_notice,wraplength=420,justify='left').pack(anchor='w',pady=(0,6))

    def fit_final():
        actual=state['final_scene']
        if actual is not None:
            c,size=actual.bounds()
            final_cam.target=c.astype(np.float64)
            final_cam.dist=max(15.0,size*1.25)
        schedule(False,5)

    def show_final(path,reset_view=True):
        # Load fresh files from disk; on failure do not leave a stale model
        # displayed with the newly selected path or an old success status.
        state['final_path']=str(path)
        state['final_scene']=None
        final_notice.set('')
        final_info.set('Loading '+str(path))
        root.configure(cursor='watch')
        choose_preview('final')
        nb.select(tab_prev)
        root.update_idletasks()
        try:
            actual,info=load_final_preview(path)
            state['final_scene']=actual
            W,H=info['atlas']
            final_info.set(
                f'{Path(info["path"]).name}\n{info["triangles"]:,} triangles | {info["vertices"]:,} vertices\n'
                f'Length {info["length_m"]:.2f} m | beam {info["beam_m"]:.2f} m\n'
                f'Height {info["height_m"]:.2f} m | atlas {W} × {H}\n'
                f'Waterline Y=0 | bow Z={info["bow_z"]:.3f}\n'
                f'Day: {info["day_texture"]}\nNight: {info["lit_texture"] or "not supplied"}\n'
                f'{Path(info["path"]).parent}')
            warnings=[]
            if info['counterclockwise']:
                warnings.append(f'WARNING: {info["counterclockwise"]:,} faces have reversed winding.')
            if info['ambiguous']:
                warnings.append(f'Note: {info["ambiguous"]:,} faces have ambiguous/degenerate orientation.')
            if abs(info['bow_z'])>0.001:
                warnings.append('WARNING: bow is not at Z=0.')
            final_notice.set('\n'.join(warnings) if warnings else 'Geometry and exact texture references loaded.')
            if reset_view:
                final_cam.yaw,final_cam.pitch=135.0,20.0
                fit_final()
            else:
                schedule(False,5)
            return True
        except Exception as exc:
            final_info.set('Could not load final export:\n'+str(path))
            final_notice.set(str(exc))
            schedule(False,5)
            messagebox.showerror('Final OBJ8 inspection',str(exc),parent=root)
            return False
        finally:
            root.configure(cursor='')

    def pick_final():
        p=filedialog.askopenfilename(title='Open combined SeaTraffic OBJ8',parent=root,
            initialdir=e_folder.get() or str(DEFAULT_INCOMING),filetypes=[('OBJ8 model','*.obj')])
        if p:
            show_final(p)

    def reload_final():
        if state['final_path']:
            show_final(state['final_path'],reset_view=False)
        else:
            pick_final()

    def save_final_thumbnail():
        if state['final_scene'] is None or not state['final_path']:
            messagebox.showwarning('Vessel thumbnail','Open a valid final OBJ8 first.',parent=root);return
        path=Path(state['final_path'])
        target=path.with_name(path.stem+'_thumbnail.png')
        if target.exists() and not messagebox.askyesno('Vessel thumbnail',
            'Replace the existing generated thumbnail?',parent=root,default='no'):return
        try:
            root.configure(cursor='watch');root.update_idletasks()
            result=save_vessel_thumbnail(path,overwrite=target.exists())
            messagebox.showinfo('Vessel thumbnail','Saved '+str(result),parent=root)
        except Exception as exc:
            messagebox.showerror('Vessel thumbnail',str(exc),parent=root)
        finally:root.configure(cursor='')
    ttk.Button(final_panel,text='Save thumbnail...',command=save_final_thumbnail).pack(fill='x',pady=4)

    frow=ttk.Frame(final_panel);frow.pack(fill='x',pady=4)
    ttk.Button(frow,text='Reload from disk',command=reload_final).pack(side='left',fill='x',expand=True)
    ttk.Button(frow,text='Export settings',command=lambda:nb.select(tab_export)).pack(side='left',fill='x',expand=True,padx=(5,0))
    ttk.Label(final_panel,text='Saved brightness and night textures are displayed without a second adjustment. Inspect day and night before importing into Studio.',wraplength=390,justify='left').pack(anchor='w',pady=4)
    ttk.Label(final_panel,text='X-Plane lighting, transparency, shadows and reflections may differ from this software preview.',wraplength=390,justify='left').pack(anchor='w',pady=4)

    def choose_preview(mode=None):
        if mode is not None:
            v_preview.set(mode)
        state['drag']=None
        # An open source texture inspector would otherwise be misleading
        # while the main canvas shows a different (final) asset.
        if v_preview.get()=='final':
            source_panel.pack_forget()
            final_panel.pack(fill='x')
            if state['insp'] and state['insp'].winfo_exists():
                state['insp'].destroy()
                state['insp']=None
        else:
            final_panel.pack_forget()
            source_panel.pack(fill='x')
        preview_scroll.yview_moveto(0)
        status.set('')
        schedule(False,5)

    # Switch the shared canvas between independent source and final scenes.
    def switch_canvas(_=None):
        state['drag']=None
        schedule(False,5)
    nb.bind('<<NotebookTabChanged>>',switch_canvas,add='+')

    # ---------------- SeaTraffic export tab ----------------
    from seatraffic_export import CATEGORIES, DEFAULT_INCOMING, export_vessel
    export_labels={label:token for token,label in CATEGORIES.items()}
    e_name=tk.StringVar(); e_type=tk.StringVar()
    e_folder=tk.StringVar(value=str(DEFAULT_INCOMING))
    e_bow=tk.StringVar(value='');e_clean=tk.BooleanVar(value=False);e_thumbnail=tk.BooleanVar(value=True)
    e_info=tk.StringVar(value='Select visible components of a single vessel in Preview.')
    ttk.Label(tab_export,text='Prepare one vessel for SeaTraffic',font=('TkDefaultFont',10,'bold')).pack(anchor='w')
    ttk.Label(tab_export,textvariable=e_info,wraplength=430,justify='left').pack(anchor='w',pady=5)
    for label,var in [('Vessel name',e_name),('Vessel category',e_type)]:
        ttk.Label(tab_export,text=label).pack(anchor='w',pady=(5,0))
        if var is e_type:
            ttk.Combobox(tab_export,textvariable=var,values=list(export_labels),state='readonly').pack(fill='x')
        else:ttk.Entry(tab_export,textvariable=var).pack(fill='x')
    ttk.Label(tab_export,text='Confirm source bow direction').pack(anchor='w',pady=(8,0))
    ttk.Radiobutton(tab_export,text='Bow at negative Z (facing -Z)',variable=e_bow,value='negative').pack(anchor='w')
    ttk.Radiobutton(tab_export,text='Bow at positive Z (rotate 180°)',variable=e_bow,value='positive').pack(anchor='w')
    ttk.Label(tab_export,text='Select the correct bow using your Preview views. Export uses the current Preview water level, then places the bow at Z=0 and waterline at Y=0.',wraplength=430,justify='left').pack(anchor='w',pady=5)
    ttk.Checkbutton(tab_export,text='Use cleaned night textures (if preview cleaned)',variable=e_clean).pack(anchor='w')
    ttk.Checkbutton(tab_export,text='Save vessel thumbnail (day preview)',variable=e_thumbnail).pack(anchor='w')
    e_gamma_label=tk.StringVar()
    def update_gamma_label(*_):
        e_gamma_label.set(f'Day texture gamma: {v_day_gamma.get():.2f} (adjust in Preview)')
    v_day_gamma.trace_add('write',update_gamma_label); update_gamma_label()
    ttk.Label(tab_export,textvariable=e_gamma_label).pack(anchor='w',pady=(4,0))
    ttk.Label(tab_export,text='Incoming vessels folder').pack(anchor='w',pady=(8,0))
    ef=ttk.Frame(tab_export);ef.pack(fill='x')
    ttk.Entry(ef,textvariable=e_folder).pack(side='left',fill='x',expand=True)
    def pick_export():
        pth=filedialog.askdirectory(title='Select incoming vessel folder',parent=root,initialdir=e_folder.get())
        if pth:e_folder.set(pth)
    ttk.Button(ef,text='Browse...',command=pick_export).pack(side='left',padx=4)
    elog=tk.Text(tab_export,height=7,wrap='word',font=('TkFixedFont',8))
    def update_export_tab(_=None):
        if nb.select()!=str(tab_export):return
        visible=[o for o in scene.objs if o.visible]
        e_info.set(f'{len(visible)} visible source component(s); waterline Y={v_water.get():.2f} m.\n'+
                   ', '.join(o.name for o in visible))
        # A generated fleet has one known active vessel; otherwise require review.
        if len(visible)==1:
            known=FLEET.get(os.path.splitext(visible[0].name)[0])
            if known and not e_name.get():e_name.set(known['label'])
    nb.bind('<<NotebookTabChanged>>',update_export_tab,add='+')
    def do_seatraffic_export():
        visible=[o for o in scene.objs if o.visible]
        if not e_name.get().strip() or e_type.get() not in export_labels or not e_bow.get() or not visible:
            messagebox.showwarning('SeaTraffic export','Select the components of one vessel, enter its name, choose its category and confirm bow direction.',parent=root);return
        if not e_folder.get().strip():
            messagebox.showwarning('SeaTraffic export','Choose the incoming vessel folder.',parent=root);return
        if not messagebox.askyesno('SeaTraffic export','Export the '+str(len(visible))+' visible component(s) as ONE vessel?\n\n'+
                                   '\n'.join(o.name for o in visible)+'\n\nOriginal files remain unchanged.',parent=root):return
        try:
            clean={}
            if e_clean.get():
                if v_lm.get()=='orig':raise ValueError('Select cleaned lights-only night mode in Preview first.')
                for o in visible:
                    if o.lit is not None:
                        if o.cleaned is None:raise ValueError('Clean the preview night textures first.')
                        clean[str(Path(o.path).resolve())]=o.cleaned
            root.configure(cursor='watch');root.update_idletasks()
            model,meta=export_vessel([o.path for o in visible],e_folder.get(),e_name.get(),export_labels[e_type.get()],e_bow.get(),v_water.get(),clean,day_gamma=round(v_day_gamma.get(), 2),source_uv=scene.unmarked_origin,thumbnail=e_thumbnail.get())
            elog.delete('1.0','end');elog.insert('end',f'Exported {meta["triangles"]:,} triangles\nLength {meta["length_m"]:.2f} m | beam {meta["beam_m"]:.2f} m\n{model}\n\nDay gamma: {meta["day_gamma"]:.2f}\nImport this OBJ in SeaTraffic Studio.')
            if meta.get('repeated_uv_components'):
                elog.insert('end','\nRepeated textures preserved in %d component(s).' % len(meta['repeated_uv_components']))
            if meta.get('thumbnail'):
                elog.insert('end','\nThumbnail: '+meta['thumbnail'])
            if meta.get('thumbnail_warning'):
                elog.insert('end','\nOptional thumbnail not saved: '+meta['thumbnail_warning'])
                messagebox.showwarning('Vessel thumbnail',meta['thumbnail_warning']+'\n\nThe OBJ8 export is valid and saved.',parent=root)
            # The export is already saved even if subsequent preview loading fails.
            if show_final(model):
                elog.insert('end','\n\nFinal OBJ8 loaded from the saved export. Inspect it before import.')
            else:
                elog.insert('end','\n\nExport saved, but final preview failed. Review the error before import.')
        except Exception as exc:messagebox.showerror('SeaTraffic export',str(exc),parent=root)
        finally:root.configure(cursor='')
    ttk.Button(tab_export,text='Export complete vessel',command=do_seatraffic_export).pack(fill='x',pady=8)
    ttk.Button(tab_export,text='Preview final OBJ8...',command=reload_final).pack(fill='x',pady=(0,5))
    elog.pack(fill='both',expand=True)

    def reset_vessel():
        # Clear all vessel-specific state before opening another model. The
        # user's incoming folder and application-level choices stay intact.
        scene.objs.clear();scene.mode='orig'
        state['final_scene']=None;state['final_path']=None;state['drag']=None
        final_info.set('No final export loaded.');final_notice.set('')
        if state['insp'] and state['insp'].winfo_exists():state['insp'].destroy()
        state['insp']=None
        v_lm.set('orig');v_day_gamma.set(1.0);v_water.set(0.0);v_glow.set(1.0)
        v_k.set(1.0);v_th.set(10.0);v_gain.set(1.6);v_cap.set(255.0)
        v_mode.set('day');v_cull.set(True);v_uv_origin.set('Legacy FSX (top)');scene.unmarked_origin='top'
        e_name.set('');e_type.set('');e_bow.set('');e_clean.set(False)
        e_info.set('Select visible components of a single vessel in Preview.')
        elog.delete('1.0','end')
        cam.yaw,cam.pitch=135.0,20.0
        state['photo']=None;canvas.delete('all')
        choose_preview('source');rebuild_list();status.set('')
        schedule(False,5)

    # mouse
    def press(e): state['drag'] = (e.x, e.y, e.num)
    def motion(e):
        if not state['drag']:
            return
        x0, y0, btn = state['drag']; dx, dy = e.x - x0, e.y - y0; state['drag'] = (e.x, e.y, btn)
        active=active_camera()
        if btn == 1:
            active.yaw = (active.yaw - dx * 0.4) % 360; active.pitch = max(-2, min(88, active.pitch + dy * 0.4))
        else:
            _, _, r, u = active.basis(); s = active.dist * 0.0015
            active.target = active.target - r * dx * s + u * dy * s
        schedule(True)
    def release(e):
        state['drag'] = None; schedule(False, 250)
    def wheel(e):
        up = (getattr(e, 'delta', 0) > 0) or e.num == 4
        active=active_camera()
        active.dist = max(15.0, active.dist * (0.88 if up else 1 / 0.88)); schedule(True); schedule_full()
    def schedule_full():
        if state.get('fj'):
            root.after_cancel(state['fj'])
        state['fj'] = root.after(300, lambda: schedule(False, 5))
    canvas.bind('<ButtonPress-1>', press); canvas.bind('<ButtonPress-3>', press); canvas.bind('<ButtonPress-2>', press)
    canvas.bind('<B1-Motion>', motion); canvas.bind('<B3-Motion>', motion); canvas.bind('<B2-Motion>', motion)
    canvas.bind('<ButtonRelease-1>', release); canvas.bind('<ButtonRelease-3>', release); canvas.bind('<ButtonRelease-2>', release)
    canvas.bind('<MouseWheel>', wheel); canvas.bind('<Button-4>', wheel); canvas.bind('<Button-5>', wheel)
    canvas.bind('<Configure>', lambda e: schedule(False, 200))

    if paths and load(paths):
        nb.select(tab_prev)
    else:
        nb.select(tab_conv);log('Step 1: choose an FSX .mdl file with Browse...')
    root.mainloop()

# ------------------------------------------------------------------- main ---
def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('paths', nargs='*')
    ap.add_argument('--mdl'); ap.add_argument('--out'); ap.add_argument('--textures'); ap.add_argument('--flip-v', action='store_true')
    ap.add_argument('--lod', type=int, default=None, help='Explicit LOD index (default: automatic highest usable detail)')
    ap.add_argument('--render'); ap.add_argument('--night', action='store_true'); ap.add_argument('--litonly', action='store_true')
    ap.add_argument('--clean', action='store_true'); ap.add_argument('--yaw', type=float, default=135)
    ap.add_argument('--pitch', type=float, default=20); ap.add_argument('--size', default='1100x620')
    ap.add_argument('--dist', type=float, default=None); ap.add_argument('--water', type=float, default=0.0)
    ap.add_argument('--export'); ap.add_argument('--generate', action='store_true'); ap.add_argument('--ships')
    a = ap.parse_args()
    files = []
    if a.generate:
        keys = [k.strip() for k in a.ships.split(',')] if a.ships else list(FLEET)
        bad = [k for k in keys if k not in FLEET]
        if bad:
            raise SystemExit('Unknown ship(s) %s. Choose from: %s' % (bad, ', '.join(FLEET)))
        out = a.out or os.path.join(os.getcwd(), 'steam_packet_fleet')
        files = generate_fleet(keys, out)
        if not a.render and not a.export and '--gui' not in sys.argv:
            for p in files:                       # headless: one preview PNG per ship
                sc = Scene(); sc.add(p); cam = Camera(); c, size = sc.bounds()
                cam.target = c.astype(np.float64); cam.dist = size * 1.25; cam.yaw, cam.pitch = a.yaw, a.pitch
                arr, st = render(sc, cam, 1000, 560, mode='night' if a.night else 'day')
                Image.fromarray(arr).save(p[:-4] + '_preview.png')
            print('wrote %d ship(s) + previews to %s' % (len(files), out)); return
    if a.mdl:
        out = a.out or os.path.join(os.path.dirname(os.path.abspath(a.mdl)), 'xplane_' + os.path.splitext(os.path.basename(a.mdl))[0].lower())
        files = convert_mdl(a.mdl, out, [a.textures] if a.textures else [], [], a.flip_v, a.lod)
    if not a.render and not a.export:
        return run_gui(files or a.paths)
    sc = Scene(); sc.mode = 'clean' if a.clean else 'orig'
    todo = []
    for p in (files or a.paths or ['.']):
        todo += sorted(glob.glob(os.path.join(p, '*.obj'))) if os.path.isdir(p) else [p]
    for p in dict.fromkeys(todo):
        sc.add(p)
    if a.export:
        export_cleaned(sc, a.export); return
    cam = Camera(); c, size = sc.bounds(); cam.target = c.astype(np.float64); cam.dist = a.dist or size * 1.25
    cam.yaw, cam.pitch = a.yaw, a.pitch
    W, H = [int(x) for x in a.size.split('x')]
    arr, st = render(sc, cam, W, H, mode='litonly' if a.litonly else ('night' if a.night else 'day'), water=a.water)
    Image.fromarray(arr).save(a.render); print(a.render, st)

if __name__ == '__main__':
    main()
