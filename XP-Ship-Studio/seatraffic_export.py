"""Export static converter OBJ8 components as one SeaTraffic-ready textured OBJ.

Only static triangle records are supported. Repeated source UVs are split
at tile boundaries before atlas mapping; unsupported OBJ commands are rejected.
"""
import argparse
import json
import math
import os
import unicodedata
import re
import shutil
import tempfile
from pathlib import Path
import numpy as np
from PIL import Image

CATEGORIES={'leisure':'Leisure boat','tourist':'Tourist boat','cruise':'Cruise ship',
 'ped/sml':'Small passenger ferry','ped/med':'Medium passenger ferry',
 'veh/sml':'Small vehicle ferry','veh/med':'Medium vehicle ferry','veh/big':'Large vehicle ferry',
 'cargo':'Cargo / container','tanker':'Tanker','fishing':'Fishing vessel','military':'Military / naval vessel',
 'tug':'Tug / harbour towage','service':'Service / workboat'}
def studio_incoming():
    settings=Path(os.environ.get('SEATRAFFIC_STUDIO_SETTINGS',str(Path.home()/'.seatraffic_gui')))/'settings.json'
    try:
        value=json.loads(settings.read_text(encoding='utf-8')).get('incoming_vessels_dir')
        if isinstance(value,str) and value.strip():return Path(value).expanduser()
    except (OSError,ValueError,AttributeError):pass
    return Path.home()/'my_projects/seatraffic_studio/incoming_vessels'

DEFAULT_INCOMING=studio_incoming()
PAD=8
MAX_ATLAS=4096
UV_TOL=0.001

def validate_day_gamma(value):
    gamma = float(value)
    if not math.isfinite(gamma) or not 0.45 <= gamma <= 1.50:
        raise ValueError('Day texture gamma must be between 0.45 and 1.50')
    return gamma

def apply_day_gamma(image, gamma):
    """Adjust diffuse RGB only; retain straight alpha and original dimensions."""
    gamma = validate_day_gamma(gamma)
    rgba = image.convert('RGBA')
    if gamma == 1.0:
        return rgba
    lut = [round(255 * (i / 255) ** gamma) for i in range(256)]
    r, g, b, a = rgba.split()
    return Image.merge('RGBA', (r.point(lut), g.point(lut), b.point(lut), a))

def texture(path,name):
    """Resolve the declared literal path first, then a unique case-insensitive match."""
    root=path.parent.resolve()
    ref=Path(name.strip())
    if ref.is_absolute() or '..' in ref.parts or '\\' in name or ':' in name:
        raise ValueError('Unsafe texture reference: '+name)
    p=root
    for part in ref.parts:
        exact=p/part
        if exact.exists():p=exact;continue
        matches=[q for q in p.iterdir() if q.name.casefold()==part.casefold()]
        if len(matches)!=1:raise ValueError('Missing or ambiguous texture: '+str(ref))
        p=matches[0]
    if not p.is_file() or not p.resolve().is_relative_to(root):raise ValueError('Invalid texture: '+str(ref))
    with Image.open(p) as im:return im.convert('RGBA')

def uv_origin(path, unmarked='top'):
    """OBJ8 uses bottom-origin UV. Legacy converter files are top-origin.
    Explicitly marked files take precedence over the user's fallback choice."""
    if unmarked not in ('top','bottom'):
        raise ValueError('Choose top or bottom UV origin for unmarked input')
    origin=None
    with Path(path).open(encoding='utf-8-sig') as stream:
        for raw in stream:
            line=raw.strip()
            if line.startswith('# SEATRAFFIC_UV '):
                origin=line.split()[-1]
                if origin not in ('top','bottom'):
                    raise ValueError('Invalid UV origin marker: '+line)
                return origin
            if line.startswith('# SEATRAFFIC_EXPORT '):
                origin='bottom'
            if line.startswith('VT '):
                break
    return origin or unmarked

def top_v(v,origin):
    return v if origin=='top' else 1-v

def read_component(path, *, allow_tiled=False):
    path=Path(path).resolve()
    vertices=[];indices=[];runs=[];refs={};header=[];counts=None
    for raw in path.read_text(encoding='utf-8-sig').splitlines():
        line=raw.split('#',1)[0].strip()
        if not line:continue
        parts=line.split()
        if len(header)<3:header.append(line);continue
        cmd=parts[0]
        if cmd in ('TEXTURE','TEXTURE_LIT'):
            if cmd in refs or len(parts)<2:raise ValueError(f'{path.name}: invalid texture declaration')
            refs[cmd]=line.split(maxsplit=1)[1]
        elif cmd=='POINT_COUNTS':
            if len(parts)!=5:raise ValueError('Invalid POINT_COUNTS')
            counts=tuple(map(int,parts[1:]))
        elif cmd=='VT':
            if len(parts)!=9:raise ValueError('Invalid vertex')
            vertices.append(tuple(map(float,parts[1:])))
        elif cmd in ('IDX','IDX10'):
            if len(parts)!=(2 if cmd=='IDX' else 11):raise ValueError('Invalid index record')
            indices.extend(map(int,parts[1:]))
        elif cmd=='TRIS':
            if len(parts)!=3:raise ValueError('Invalid TRIS')
            runs.append(tuple(map(int,parts[1:])))
        else:raise ValueError(f'{path.name}: unsupported OBJ8 command {cmd}; static converter geometry only')
    if header not in (['A','800','OBJ'],['I','800','OBJ']):raise ValueError('Expected OBJ8: '+path.name)
    v=np.asarray(vertices,dtype=float);idx=np.asarray(indices,dtype=np.int64)
    if not len(v) or not np.isfinite(v).all() or not len(idx) or not runs or idx.min()<0 or idx.max()>=len(v):
        raise ValueError('Invalid geometry: '+path.name)
    if counts!=(len(v),0,0,len(idx)):raise ValueError('POINT_COUNTS mismatch: '+path.name)
    if any(a<0 or n<=0 or n%3 or a+n>len(idx) for a,n in runs):raise ValueError('Invalid triangle range')
    tris=np.concatenate([idx[a:a+n].reshape(-1,3) for a,n in runs])
    if v[:,6:].min() < -UV_TOL or v[:,6:].max()>1+UV_TOL:
        if not allow_tiled:
            raise ValueError(path.name+': UV outside [0,1]')
    else:
        v[:,6:]=np.clip(v[:,6:],0,1)
    if not refs.get('TEXTURE'):raise ValueError('No diffuse texture: '+path.name)
    day=texture(path,refs['TEXTURE'])
    night=texture(path,refs['TEXTURE_LIT']) if refs.get('TEXTURE_LIT') else None
    if night is not None and night.size!=day.size:night=night.resize(day.size,Image.Resampling.BILINEAR)
    return path,v,tris,day,night

# Limits protect against malformed coordinates or explosive tessellation.
MAX_UV_TILES_PER_FACE=256
MAX_TILED_TRIANGLES=2_000_000

def _clip_tile(poly, axis, edge, keep_above):
    """Sutherland-Hodgman in UV space, interpolating all eight vertex fields."""
    if not poly:return []
    result=[]
    prev=poly[-1]
    inside=lambda p: p[axis]>=edge if keep_above else p[axis]<=edge
    prev_in=inside(prev)
    for curr in poly:
        curr_in=inside(curr)
        if curr_in!=prev_in:
            ratio=(edge-prev[axis])/(curr[axis]-prev[axis])
            point=prev+(curr-prev)*ratio
            point[axis]=edge
            result.append(point)
        if curr_in:result.append(curr)
        prev,prev_in=curr,curr_in
    return result

def split_repeated_uv(vertices, triangles, *, texture_size=None):
    """Partition each source face into unit UV tiles.

    The three spatial coordinates, normals and UVs are interpolated together.
    This preserves repeat count, winding, and the surface even for collinear
    UVs (where clipping using UV area alone would drop real geometry).
    Whole-tile triangles share vertices by original index and tile.
    """
    v=np.asarray(vertices,dtype=np.float64)
    t=np.asarray(triangles,dtype=np.int64)
    if np.abs(v[:,6:]).max()>1_000_000:
        raise ValueError('Repeated UV coordinates exceed safe conversion limits')
    uv=v[t,6:]
    lo=np.floor(uv.min(axis=1)).astype(np.int64)
    hi=np.maximum(lo,np.ceil(uv.max(axis=1)).astype(np.int64)-1)
    tiles=np.prod(hi-lo+1,axis=1)
    if np.any(tiles>MAX_UV_TILES_PER_FACE):
        raise ValueError('A source triangle crosses too many UV tiles; simplify its UVs first')
    if len(t)>MAX_TILED_TRIANGLES or int(tiles.sum())>MAX_TILED_TRIANGLES:
        raise ValueError('Repeated UV geometry exceeds safe conversion limits')
    # In top-origin UV space an integer is the first texel of a repeat.
    # Constant-coordinate faces (e.g. rigging using one flat colour) must
    # sample that texel stably after OBJ decimal rounding and interpolation.
    minima=uv.min(axis=1);maxima=uv.max(axis=1)
    pinned=(minima==maxima)&(minima==np.floor(minima)) if texture_size else np.zeros_like(minima,dtype=bool)
    centres=0.5/np.asarray(texture_size,dtype=float) if texture_size else np.zeros(2)
    result=[];faces=[];shared={}
    for i,tri in enumerate(t):
        pin=pinned[i]

        if tiles[i]==1:
            u,w=map(int,lo[i])
            face=[]
            for k in tri:
                key=(int(k),u,w,bool(pin[0]),bool(pin[1]))
                idx=shared.get(key)
                if idx is None:
                    point=v[k].copy();point[6:]-=(u,w)
                    point[6:][pin]=centres[pin]
                    idx=len(result);shared[key]=idx;result.append(point)
                face.append(idx)
            faces.append(face)
            continue
        original=list(v[tri])
        for u in range(lo[i,0],hi[i,0]+1):
            poly=_clip_tile(original,6,u,True)
            poly=_clip_tile(poly,6,u+1,False)
            for w in range(lo[i,1],hi[i,1]+1):
                clipped=_clip_tile(poly,7,w,True)
                clipped=_clip_tile(clipped,7,w+1,False)
                for j in range(1,len(clipped)-1):
                    piece=np.asarray([clipped[0],clipped[j],clipped[j+1]])
                    ab=piece[1,:3]-piece[0,:3];ac=piece[2,:3]-piece[0,:3]
                    # Boundary-only polygons add no surface.
                    if np.linalg.norm(np.cross(ab,ac))<=1e-14:continue
                    piece[:,6:]-=(u,w)
                    piece[:,6:][:,pin]=centres[pin]
                    start=len(result);result.extend(piece);faces.append([start,start+1,start+2])
                    if len(faces)>MAX_TILED_TRIANGLES:
                        raise ValueError('Repeated UV triangulation exceeds safe conversion limits')
    if not faces:raise ValueError('Repeated UV conversion produced no geometry')
    out=np.asarray(result,dtype=np.float64)
    out[:,6:]=np.clip(out[:,6:],0,1)
    return out,np.asarray(faces,dtype=np.int64)

def winding_dots(vertices, triangles):
    """Right-handed cross product dotted with outward vertex normals.
    Positive = CCW (software preview); negative = clockwise (X-Plane).
    """
    v=np.asarray(vertices,dtype=np.float64)
    t=np.asarray(triangles,dtype=np.int64).reshape(-1,3)
    if not len(t):return np.empty(0),np.empty(0,dtype=bool)
    if t.min()<0 or t.max()>=len(v):raise ValueError('Invalid triangle index')
    xyz=v[t,:3];normal=v[t,3:6].mean(axis=1)
    cross=np.cross(xyz[:,1]-xyz[:,0],xyz[:,2]-xyz[:,0])
    dot=np.einsum('ij,ij->i',cross,normal)
    scale=np.linalg.norm(cross,axis=1)*np.linalg.norm(normal,axis=1)
    # Scale-relative test: small triangles are still classified reliably.
    known=(scale>0)&(np.abs(dot)>scale*1e-8)&np.isfinite(dot)
    return dot,known

def orient_triangles(vertices, triangles, *, clockwise=True):
    """Reorder only the two last indices of inconsistent faces.
    Leave positions, normals, UVs, and face membership unchanged.
    Faces whose normals do not establish orientation are retained and reported.
    """
    t=np.asarray(triangles,dtype=np.int64).reshape(-1,3).copy()
    dot,known=winding_dots(vertices,t)
    reverse=known & ((dot>0) if clockwise else (dot<0))
    t[reverse]=t[reverse][:,[0,2,1]]
    stats={'triangles':len(t),'reversed':int(reverse.sum()),
           'already_correct':int(known.sum()-reverse.sum()),
           'ambiguous':int((~known).sum())}
    return t,stats

def pow2(n):return 1<<(max(1,n)-1).bit_length()

def layout(images):
    # Smallest power-of-two shelf layout, no resolution reduction.
    order=sorted(range(len(images)),key=lambda i:images[i].height,reverse=True)
    sizes=[(im.width+2*PAD,im.height+2*PAD) for im in images]
    options=[]
    for W in (256,512,1024,2048,4096):
        if any(w>W for w,h in sizes):continue
        slots={};x=y=row_h=0
        for i in order:
            w,h=sizes[i]
            if x+w>W:y+=row_h;x=0;row_h=0
            slots[i]=(x+PAD,y+PAD);x+=w;row_h=max(row_h,h)
        H=pow2(y+row_h)
        if H<=MAX_ATLAS:options.append((W*H,max(W,H),W,H,slots))
    if not options:raise ValueError('Texture atlas would exceed 4096×4096; reduce/prepare textures before export')
    _,_,W,H,slots=min(options,key=lambda a:a[:4])
    return W,H,slots

def padded_paste(atlas,im,x,y, *, repeat=False):
    if repeat:
        # Periodic gutters: bilinear/mip sampling across a repeat seam sees
        # the opposite edge, not a neighbouring vessel texture.
        pixels=np.pad(np.asarray(im.convert('RGBA')),((PAD,PAD),(PAD,PAD),(0,0)),mode='wrap')
        atlas.paste(Image.fromarray(pixels),(x-PAD,y-PAD))
        return
    # Extrude edges/corners to reduce mip-map cross-bleed.
    w,h=im.size
    tile=Image.new('RGBA',(w+2*PAD,h+2*PAD))
    tile.paste(im,(PAD,PAD))
    tile.paste(im.crop((0,0,1,h)).resize((PAD,h)),(0,PAD))
    tile.paste(im.crop((w-1,0,w,h)).resize((PAD,h)),(PAD+w,PAD))
    tile.paste(tile.crop((0,PAD,w+2*PAD,PAD+1)).resize((w+2*PAD,PAD)),(0,0))
    tile.paste(tile.crop((0,PAD+h-1,w+2*PAD,PAD+h)).resize((w+2*PAD,PAD)),(0,PAD+h))
    atlas.paste(tile,(x-PAD,y-PAD))

def waterline_bounds(v,tris):
    t=v[tris,:3];points=[]
    for i,j in ((0,1),(1,2),(2,0)):
        a=t[:,i];b=t[:,j]
        eq=np.abs(a[:,1])<=1e-7
        points.extend(a[eq])
        mask=a[:,1]*b[:,1]<0
        if np.any(mask):
            aa=a[mask];bb=b[mask];f=-aa[:,1]/(bb[:,1]-aa[:,1])
            points.extend(aa+(bb-aa)*f[:,None])
    if not points:raise ValueError('Selected waterline does not intersect the vessel')
    pts=np.asarray(points)
    if np.ptp(pts[:,0])<.1 or np.ptp(pts[:,2])<1:raise ValueError('Invalid waterline dimensions')
    return pts.min(axis=0),pts.max(axis=0)

def export_vessel(paths,incoming,name,category,bow,waterline=0.0,lit_overrides=None,day_gamma=1.0,source_uv="top",thumbnail=False):
    day_gamma=validate_day_gamma(day_gamma)
    if category not in CATEGORIES:raise ValueError('Choose a vessel category')
    if bow not in ('negative','positive'):raise ValueError('Confirm whether the bow is at negative or positive Z')
    if not math.isfinite(float(waterline)):raise ValueError('Invalid waterline')
    name=name.strip()
    if not name or any(c in name for c in ',"\r\n'):raise ValueError('Enter a valid vessel name')
    slug=re.sub(r'[^a-z0-9_-]+','_',unicodedata.normalize('NFKD',name.casefold()).encode('ascii','ignore').decode('ascii')).strip('_-')
    if not slug:raise ValueError('Vessel name must contain letters or numbers')
    if not paths or len(set(map(lambda p:Path(p).resolve(),paths)))!=len(paths):raise ValueError('Select unique components of one vessel')
    components=[read_component(p,allow_tiled=True) for p in paths]
    # One texture region per component; original dimensions preserved.
    W,H,slots=layout([c[3] for c in components])
    day=Image.new('RGBA',(W,H),(0,0,0,0));night=Image.new('RGBA',(W,H),(0,0,0,255))
    has_lit=False;vv=[];tt=[];n=0;winding=[];repeat_report=[]
    for i,(p,v,tris,d,l) in enumerate(components):
        override=(lit_overrides or {}).get(str(p))
        if override is not None:
            l=Image.fromarray(np.asarray(override,dtype=np.uint8)).convert('RGBA')
            if l.size!=d.size:l=l.resize(d.size,Image.Resampling.BILINEAR)
        x,y=slots[i];w,h=d.size
        repeated=bool(v[:,6:].min() < 0 or v[:,6:].max() > 1)
        origin=uv_origin(p,source_uv)
        if repeated:
            original_faces=len(tris)
            v[:,7]=top_v(v[:,7],origin)
            v,tris=split_repeated_uv(v,tris,texture_size=(w,h))
            repeat_report.append(dict(component=p.name,source_triangles=original_faces,atlas_triangles=len(tris)))
            origin='top'
        padded_paste(day,apply_day_gamma(d,day_gamma),x,y,repeat=repeated)
        if l is not None:padded_paste(night,l,x,y,repeat=repeated);has_lit=True
        v[:,6]=(x+w*v[:,6])/W
        v[:,7]=1-(y+h*top_v(v[:,7],origin))/H
        v[:,1]-=float(waterline)
        if bow=='positive':
            v[:,[0,2,3,5]]*=-1  # proper 180° Y rotation, no winding change
        tris,stats=orient_triangles(v,tris,clockwise=True)
        winding.append(dict(component=p.name,**stats))
        vv.append(v);tt.append(tris+n);n+=len(v)
    v=np.concatenate(vv);tris=np.concatenate(tt)
    lo,hi=waterline_bounds(v,tris)
    v[:,0]-=(lo[0]+hi[0])/2
    v[:,2]-=float(v[:,2].min())
    length=float(np.ptp(v[:,2]));beam=float(np.ptp(v[:,0]))
    if not 1<=length<=1000 or not .1<=beam<=min(300,length):raise ValueError('Implausible vessel dimensions')
    root=Path(incoming).expanduser().resolve()
    folder=root/category.replace('/','_')/slug
    if folder.exists():raise ValueError('Export folder already exists; use a distinct vessel/variant name: '+str(folder))
    folder.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.Export-',dir=folder.parent) as tmp:
        stage=Path(tmp);name_obj=slug+'.obj';day_name=slug+'.png';lit_name=slug+'_LIT.png'
        day.save(stage/day_name)
        if has_lit:night.save(stage/lit_name)
        with (stage/name_obj).open('w',encoding='utf-8',newline='\n') as stream:
            stream.write(f'A\n800\nOBJ\n\n# SEATRAFFIC_TYPE {category}\n# SEATRAFFIC_EXPORT 3\n# SEATRAFFIC_WINDING clockwise\n# SEATRAFFIC_UV bottom\nTEXTURE {day_name}\n')
            if has_lit:stream.write(f'TEXTURE_LIT {lit_name}\n')
            stream.write(f'\nPOINT_COUNTS {len(v)} 0 0 {tris.size}\n\n')
            for row in v:stream.write('VT '+' '.join(f'{x:.6f}' for x in row)+'\n')
            flat=tris.ravel();limit=len(flat)//10*10
            for i in range(0,limit,10):stream.write('IDX10 '+' '.join(map(str,flat[i:i+10]))+'\n')
            for i in flat[limit:]:stream.write(f'IDX {i}\n')
            stream.write(f'TRIS 0 {len(flat)}\n')
        manifest=dict(schema=1,name=name,category=category,model=name_obj,source_objects=[p.name for p,*_ in components],
                      triangles=len(tris),length_m=length,beam_m=beam,waterline_source_y=float(waterline),source_bow=bow,atlas=[W,H],winding=winding,day_gamma=day_gamma,uv_origin="bottom",source_uv_origins=[uv_origin(c[0],source_uv) for c in components])
        if repeat_report:manifest['repeated_uv_components']=repeat_report
        if thumbnail:
            try:
                from xp_ship_studio import save_vessel_thumbnail
                manifest['thumbnail']=save_vessel_thumbnail(stage/name_obj).name
            except Exception as exc:
                # A preview is optional; do not lose an otherwise valid export.
                manifest['thumbnail_warning']=str(exc)
        (stage/'vessel.json').write_text(json.dumps(manifest,indent=2)+'\n',encoding='utf-8')
        if folder.exists():raise ValueError('Export destination changed; choose a different name')
        # Publish the complete folder as one filesystem operation, never replace a previous export.
        stage.rename(folder)
    return folder/name_obj,manifest

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('objects',nargs='+',type=Path);p.add_argument('--incoming',type=Path,default=DEFAULT_INCOMING)
    p.add_argument('--name',required=True);p.add_argument('--category',choices=CATEGORIES,required=True)
    p.add_argument('--bow',choices=('negative','positive'),required=True);p.add_argument('--waterline',type=float,default=0)
    p.add_argument('--day-gamma',type=float,default=1.0,help='Diffuse texture gamma (lower is lighter; 1.0 original)')
    p.add_argument('--source-uv',choices=('top','bottom'),default='top',help='UV origin of unmarked inputs; legacy converter=top, standard OBJ8=bottom')
    p.add_argument('--no-thumbnail',action='store_true',help='Skip the optional folder preview PNG')
    a=p.parse_args()
    model,manifest=export_vessel(a.objects,a.incoming,a.name,a.category,a.bow,a.waterline,day_gamma=a.day_gamma,source_uv=a.source_uv,thumbnail=not a.no_thumbnail)
    print('Exported:',model);print(json.dumps(manifest,indent=2))

if __name__=='__main__':main()
