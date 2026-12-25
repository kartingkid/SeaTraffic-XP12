"""Category paths and content-based vessel identity (independent of filenames)."""
from dataclasses import dataclass,field
from pathlib import Path
import hashlib
import json
import seatraffic_core as core

TEXTURES={'TEXTURE','TEXTURE_LIT','TEXTURE_NORMAL','TEXTURE_DRAPED','TEXTURE_DRAPED_NORMAL'}
DEFAULT_INCOMING=Path.home()/'my_projects/seatraffic_studio/incoming_vessels'

def category_directory(category):
    if category not in core.TYPE_TOKENS:raise ValueError('Unknown vessel category: '+str(category))
    return category.replace('/','_')

def model_directory(category,ship_id):
    import re
    if not re.fullmatch(r'[A-Za-z0-9_-]{1,63}',ship_id):raise ValueError('Invalid vessel ID')
    return Path('ships')/category_directory(category)/ship_id

def proposed_model(row):
    return model_directory(row['category'],row['ship_id'])/Path(row['model']).name

def incoming_directory(app):
    return Path(app.settings.get('incoming_vessels_dir') or DEFAULT_INCOMING).expanduser().resolve()

def manifest_name(path):
    path=Path(path);manifest=path.parent/'vessel.json'
    if manifest.is_file():
        try:
            data=json.loads(manifest.read_text(encoding='utf-8'))
            if data.get('schema')==1 and data.get('model')==path.name and isinstance(data.get('name'),str):
                return data['name']
        except (OSError,ValueError,TypeError,AttributeError):pass
    return None

def thumbnail_path(model):
    """Optional converter PNG; malformed, unrelated and symlink files are ignored."""
    from PIL import Image
    model=Path(model)
    thumb=model.with_name(model.stem+'_thumbnail.png')
    try:
        if not thumb.is_file() or thumb.is_symlink() or thumb.stat().st_size>8*1024*1024:return None
        with Image.open(thumb) as image:
            if (image.format!='PNG' or image.info.get('SeaTraffic_thumbnail')!=model.name
                or not 1<=image.width<=2048 or not 1<=image.height<=2048):return None
            image.load()
        return thumb
    except (OSError,ValueError,TypeError,Image.DecompressionBombError):return None


def is_preview_resource(path):
    """Exclude only marked, model-matched previews from full runtime deployment."""
    path=Path(path)
    if not path.name.endswith('_thumbnail.png'):return False
    model=path.with_name(path.name[:-len('_thumbnail.png')]+'.obj')
    return model.is_file() and thumbnail_path(model)==path


def _digest(path):
    h=hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda:f.read(1024*1024),b''):h.update(chunk)
    return h.hexdigest()

def signatures(path,*,ignore_lighting=False):
    """Asset identity: normalized OBJ records with texture bytes in place of
    texture filenames. Geometry includes VT/IDX/TRIS records. Distinct texture
    bytes on the same geometry are potential variants, not duplicate filenames.
    """
    path=Path(path).resolve();root=path.parent
    render=hashlib.sha256();geometry=hashlib.sha256();day=None
    for raw in path.read_text(encoding='utf-8-sig').splitlines():
        line=raw.split('#',1)[0].strip()
        if not line:continue
        parts=line.split()
        cmd=parts[0]
        if cmd in TEXTURES:
            ref=line.split(maxsplit=1)[1] if len(parts)>1 else ''
            if ref.lower() not in ('','none'):
                relative=Path(ref)
                tex=(root/relative).resolve()
                if relative.is_absolute() or '..' in relative.parts or not tex.is_relative_to(root) or not tex.is_file():
                    raise ValueError('Missing or unsafe texture: '+str(tex))
                checksum=_digest(tex)
                if cmd=='TEXTURE':day=checksum
                if ignore_lighting and cmd=='TEXTURE_LIT':continue
                line=cmd+' '+checksum
        elif cmd in ('VT','IDX','IDX10','TRIS'):
            geometry.update((' '.join(parts)+'\n').encode())
        render.update((' '.join(line.split())+'\n').encode())
    return render.hexdigest(),geometry.hexdigest(),day

@dataclass
class AssetIndex:
    paths:dict=field(default_factory=dict)
    assets:dict=field(default_factory=dict)
    geometries:dict=field(default_factory=dict)
    _cache:dict=field(default_factory=dict)

    def fingerprint(self,path):
        p=Path(path).resolve()
        if p not in self._cache:
            try:self._cache[p]=signatures(p)
            except (OSError,ValueError,UnicodeError):self._cache[p]=None
        return self._cache[p]

def catalogue_index(rows,workspace):
    result=AssetIndex();root=Path(workspace).resolve()
    for r in rows:
        p=(root/r['model']).resolve()
        result.paths[p]=r
        key=result.fingerprint(p)
        if key is not None:
            result.assets.setdefault(key[0],[]).append(r)
            result.geometries.setdefault(key[1],[]).append(r)
    return result

def recorded_category(path,index):
    p=Path(path).resolve()
    if p in index.paths:return index.paths[p]['category']
    key=index.fingerprint(p)
    if key and key[0] in index.assets:
        categories={r['category'] for r in index.assets[key[0]]}
        if len(categories)==1:return next(iter(categories))
    return None

def verified_relocation(oldroot,old,newroot,new):
    """Allow only deterministic category/ID path migration of an assigned
    vessel. Installed lighting overlays may change LIT commands; geometry and
    diffuse texture bytes must still agree.
    """
    if old['category']!=new['category'] or old['ship_id']!=new['ship_id']:return False
    if Path(new['model'])!=proposed_model(old):return False
    try:
        import seatraffic_deploy as dep
        before=signatures(dep.managed(Path(oldroot),old['model']),ignore_lighting=True)
        after=signatures(dep.managed(Path(newroot),new['model']),ignore_lighting=True)
        return before[1]==after[1] and before[2] is not None and before[2]==after[2]
    except (ValueError,OSError,KeyError,UnicodeError):return False
