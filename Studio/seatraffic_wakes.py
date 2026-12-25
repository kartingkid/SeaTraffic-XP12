"""Mandatory wake coverage and transaction-local geometry wake generation.

Shared wakes are required for every category, even if wake visibility is off:
route Auto/explicit size overrides and legacy fallback can select any of them.
The original SeaTraffic wake generators are reused for new catalogue entries.
"""
import contextlib
import io
import math
import shutil
import tempfile
from pathlib import Path

import seatraffic_core as core

SIZES = ('small', 'medium', 'large')
TEXTURES = {'TEXTURE', 'TEXTURE_LIT', 'TEXTURE_NORMAL', 'TEXTURE_DRAPED',
            'TEXTURE_DRAPED_NORMAL'}
PNG_MAGIC = b'\x89PNG\r\n\x1a\n'


def size_for(length_m, setting='auto'):
    """Match WAKE_MED and WAKE_BIG (20 m and 40 m *half-length*)."""
    length = float(length_m)
    if not math.isfinite(length) or length <= 0:
        raise ValueError('Invalid vessel length')
    if setting in SIZES:
        return setting
    if setting != 'auto':
        raise ValueError('Invalid wake size: ' + str(setting))
    return 'small' if length < 40 else 'medium' if length < 80 else 'large'


def category_defaults():
    return [(t.token, 2*t.semilen, t.speed*core.MS_TO_KNOTS,
             size_for(2*t.semilen)) for t in core.SHIP_TYPES]


def shared_objects():
    for i in range(3):
        yield Path(f'st_wake_bow_{i}.obj')
        yield Path(f'st_wake_side_{i}.obj')
        for fade in range(3):
            yield Path(f'st_wake_{i}_{fade}.obj')


def _file(root, rel):
    # Use the same containment and symlink rules as the deployment transaction.
    import seatraffic_deploy as dep
    path = dep.managed(root, rel)
    if not path.is_file() or path.stat().st_size == 0:
        raise ValueError('Missing or empty wake resource: ' + str(rel))
    return path


def _png(root, rel):
    path = _file(root, rel)
    with path.open('rb') as stream:
        if stream.read(8) != PNG_MAGIC:
            raise ValueError('Invalid wake PNG: ' + str(rel))
    # Unlike the runtime's signature check, verify the entire PNG when staging.
    try:
        from PIL import Image
    except ImportError as exc:
        raise ValueError('Wake validation requires Pillow in the Studio environment') from exc
    try:
        with Image.open(path) as img:
            if img.format != 'PNG':
                raise ValueError('Expected PNG')
            img.verify()
        with Image.open(path) as img:
            img.load()
    except Exception as exc:
        raise ValueError('Unreadable wake PNG: ' + str(rel)) from exc
    return path


def object_resources(root, rel, expected_png=None):
    """Verify a wake OBJ8, its triangle references and referenced textures."""
    root, rel = Path(root), Path(rel)
    obj = _file(root, rel)
    files = {rel}
    header, indices, runs = [], [], []
    nvertices = 0
    has_texture = False
    for line in obj.read_text(encoding='utf-8-sig').splitlines():
        parts = line.strip().split()
        if not parts or parts[0].startswith('#'):
            continue
        if len(header) < 3:
            header.append(parts[0])
            continue
        cmd = parts[0]
        if cmd in TEXTURES:
            ref = line.strip().split(maxsplit=1)[1].strip() if len(parts)>1 else ''
            if not ref or ref.casefold() == 'none':
                continue
            # Keep OBJ-relative paths as actual Linux paths, not guessed alternatives.
            texture = rel.parent / ref
            if texture.suffix.lower() == '.png':
                _png(root, texture)
            else:
                _file(root, texture)
            files.add(texture)
            if cmd == 'TEXTURE':
                has_texture = True
                if expected_png is not None and texture != expected_png:
                    raise ValueError(f'{rel}: expected TEXTURE {expected_png.name}')
        elif cmd == 'VT':
            if len(parts) != 9 or not all(math.isfinite(float(v)) for v in parts[1:9]):
                raise ValueError('Invalid wake vertex: '+str(rel))
            nvertices += 1
        elif cmd in ('IDX', 'IDX10'):
            if len(parts) != (2 if cmd == 'IDX' else 11):
                raise ValueError('Invalid wake index declaration: '+str(rel))
            indices.extend(map(int,parts[1:]))
        elif cmd == 'TRIS':
            if len(parts) < 3:
                raise ValueError('Invalid wake TRIS: '+str(rel))
            runs.append(tuple(map(int,parts[1:3])))
    if header not in (['I','800','OBJ'], ['A','800','OBJ']):
        raise ValueError('Invalid wake OBJ8 header: '+str(rel))
    if not has_texture:
        raise ValueError('Wake has no base texture: '+str(rel))
    if not nvertices or not runs or not indices or min(indices)<0 or max(indices)>=nvertices:
        raise ValueError('Invalid wake triangle geometry: '+str(rel))
    if any(start<0 or count<=0 or count%3 or start+count>len(indices) for start,count in runs):
        raise ValueError('Invalid wake triangle range: '+str(rel))
    return files


def shared_resources(root):
    """Require 15 valid shared OBJ files and every referenced texture."""
    files = set()
    failures = []
    for rel in shared_objects():
        try:
            files.update(object_resources(root, rel))
        except (OSError, ValueError, IndexError) as exc:
            failures.append(f'{rel.name}: {exc}')
    if failures:
        raise ValueError('Shared wake assets incomplete or invalid. Import the complete SeaTraffic resources first.\n'+'\n'.join(failures))
    return files


def groups(model):
    """Exact filenames expected by vessels.c; one indivisible set per component."""
    model = Path(model)
    base = model.parent / model.stem
    for component in ('bow', 'side', 'stern'):
        png = Path(str(base)+f'_{component}_wake.png')
        yield component, [(Path(str(base)+f'_{component}_wake.obj'),png)]
    yield 'ripple', [(Path(str(base)+f'_ripple_{side}_{i}.obj'),
                       Path(str(base)+f'_ripple_{i}.png'))
                      for i in range(3) for side in ('port','starboard')]


def _group_resources(root, pairs):
    files = set()
    for obj, png in pairs:
        _png(root, png)
        files.update(object_resources(root, obj, expected_png=png))
    return files


def existing_resources(root,row):
    """All *present* hull-specific groups must be usable. A wholly absent group
    is allowed for existing catalogue entries, because shared fallback is valid.
    """
    import seatraffic_deploy as dep
    root=Path(root)
    result=set()
    for component,pairs in groups(row['model']):
        expected={p for pair in pairs for p in pair}
        if any(dep.managed(root,p).exists() for p in expected):
            try:
                result.update(_group_resources(root,pairs))
            except (OSError, ValueError, IndexError) as exc:
                raise ValueError(f'{row.get("name",row["model"])}: incomplete or invalid {component} wake group: {exc}') from exc
    return result


def individual_status(root, row):
    """Report complete, partial or absent individual wake groups without changing them."""
    import seatraffic_deploy as dep
    result={}
    for component, pairs in groups(row['model']):
        expected={p for pair in pairs for p in pair}
        paths=[dep.managed(Path(root),p) for p in expected]
        if not any(p.exists() for p in paths):
            result[component]='Shared fallback'
        else:
            try:
                _group_resources(root,pairs)
                result[component]='Ready'
            except (OSError, ValueError, IndexError):
                result[component]='Incomplete / invalid'
    return result


def ensure_individual(stage, row):
    """Create missing groups in a private stage. Never replace any supplied assets.

    This operation only touches the temporary stage; the caller commits all files
    together with ships.csv after checking that live resources will not be overwritten.
    """
    import seatraffic_deploy as dep
    stage = Path(stage).resolve()
    model = dep.managed(stage,row['model'])
    complete = set()
    for component, pairs in groups(row['model']):
        expected={p for pair in pairs for p in pair}
        paths=[dep.managed(stage,p) for p in expected]
        if any(p.exists() for p in paths):
            try:
                complete.update(_group_resources(stage,pairs))
            except (OSError, ValueError, IndexError) as exc:
                raise ValueError(f'{row["name"]}: incomplete or invalid supplied {component} wake. Repair or remove that entire wake group before importing. {exc}') from exc
            continue
        try:
            from wake_generators import generate_vessel_bow_wakes as bow
            from wake_generators import generate_vessel_side_wakes as side
            from wake_generators import generate_vessel_stern_wakes as stern
            from wake_generators import generate_vessel_ripple_wakes as ripple
        except ImportError as exc:
            raise ValueError('Automatic wake generation requires NumPy and Pillow in the Studio environment: '+str(exc)) from exc
        # Absolute model path overrides each original generator's default resource root.
        spec = dict(row,model=str(model))
        with tempfile.TemporaryDirectory(prefix='WakeGeneration-',dir=stage) as tmp:
            scratch=Path(tmp)
            try:
                with contextlib.redirect_stdout(io.StringIO()):
                    if component=='side':
                        side.generate(spec,scratch,False)
                    else:
                        {'bow':bow,'stern':stern,'ripple':ripple}[component].generate(spec,scratch)
                for rel in sorted(expected):
                    dst=dep.managed(stage,rel)
                    dst.parent.mkdir(parents=True,exist_ok=True)
                    shutil.copy2(scratch/rel.name,dst)
                complete.update(_group_resources(stage,pairs))
            except Exception as exc:
                raise ValueError(f'{row["name"]}: {component} wake generation failed: {exc}. Compatible models must use a bow-based origin (Z=0), stern aft in +Z and waterline Y=0. Supply a valid complete wake group or correct the model. Nothing has been imported.') from exc
    return complete
