#!/usr/bin/env python3
"""Build and reversibly test one native-lit OBJ8; no catalogue or runtime edits."""
import argparse, hashlib, json, math, os, shutil, tempfile
from pathlib import Path
from PIL import Image
NAMES=dict(port='ship_nav_left',starboard='ship_nav_right',forward_masthead='ship_mast_powered',aft_masthead='ship_mast_powered',stern='ship_nav_tail',all_round_white='ship_mast_powered_omni')
def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def require(ok,msg):
    if not ok: raise ValueError(msg)
def geometry(s): return '\n'.join(' '.join(l.split()) for l in s.splitlines() if l.split() and l.split()[0] in ('VT','IDX','IDX10','TRIS'))
def build(model, config, out):
    d=json.loads(config.read_text()); s=model.read_text(); lines=s.splitlines(); lit=config.parent/d['lit']
    require(d['schema_version']==1 and d['status']=='PROVISIONAL_H3_INPUT','Unsupported configuration')
    require(sha(model)==d['model_sha256'],'Model checksum mismatch')
    require(not any(x.get('severity')=='ERROR' for x in d['findings']),'Navigation errors')
    require(lines[:3]==['I','800','OBJ'],'Unsupported OBJ header')
    require(not any(l.strip().startswith(('LIGHT_','TEXTURE_LIT','ANIM_')) for l in lines),'Already lit or animated model')
    tex=[l.split(maxsplit=1)[1] for l in lines if l.split() and l.split()[0]=='TEXTURE']; require(len(tex)==1,'Expected one texture')
    require(Path(tex[0]).name==tex[0] and Path(d['lit']).name==d['lit'],'Only local texture names supported')
    day=model.parent/tex[0]; require(sha(day)==d['texture_sha256'] and sha(lit)==d['lit_sha256'],'Texture checksum mismatch')
    with Image.open(day) as a, Image.open(lit) as b:
        require(a.size==b.size and b.mode=='RGB' and b.getbbox() is not None,'Invalid night texture'); b.load()
    lights=d['lights']; require(set(lights)==set(NAMES),'Unexpected light keys')
    require(all(lights[k] is not None for k in list(NAMES)[:5]),'Missing required lights')
    records=[]
    for k,n in NAMES.items():
        p=lights[k]
        if p is None: continue
        require(len(p)==3 and all(isinstance(v,(int,float)) and math.isfinite(v) for v in p),'Invalid coordinates')
        records.append('LIGHT_NAMED '+n+' '+' '.join(f'{v:.6f}' for v in p))
    name=model.stem+'_H3_LIT.png'; require(name!=day.name,'Texture collision')
    idx=next(i for i,l in enumerate(lines) if l.split() and l.split()[0]=='TEXTURE'); lines.insert(idx+1,'TEXTURE_LIT '+name)
    result='\n'.join(lines+['']+records)+'\n'; require(geometry(result)==geometry(s),'Geometry changed')
    out.mkdir(parents=True,exist_ok=False); (out/model.name).write_text(result); shutil.copy2(lit,out/name); shutil.copy2(day,out/day.name)
    manifest=dict(model=model.name,original_sha256=sha(model),day=day.name,day_sha256=sha(day),lit=name,lit_sha256=sha(out/name),derived_sha256=sha(out/model.name),lights=records)
    (out/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n'); print('PASS: Derived OBJ8, unchanged geometry,',len(records),'native lights')
def atomic(src,dst):
    fd,tmp=tempfile.mkstemp(dir=dst.parent); os.close(fd)
    try: shutil.copy2(src,tmp); os.replace(tmp,dst)
    finally: Path(tmp).unlink(missing_ok=True)
def deploy(out,model,backup,rollback=False):
    d=json.loads((out/'manifest.json').read_text()); lit=model.parent/d['lit']; original=backup/model.name
    require(model.name==d['model'],'Wrong vessel'); require(sha(model.parent/d['day'])==d['day_sha256'],'Day texture changed')
    if rollback:
        require(sha(original)==d['original_sha256'],'Invalid original backup')
        require(sha(model) in (d['derived_sha256'],d['original_sha256']),'Unexpected live model; stop')
        if lit.exists(): require(sha(lit)==d['lit_sha256'],'Unexpected live LIT; stop')
        atomic(original,model); lit.unlink(missing_ok=True); print('PASS: Original restored'); return
    require(sha(model)==d['original_sha256'] and not lit.exists(),'Live assets changed or test already deployed')
    require(sha(out/model.name)==d['derived_sha256'] and sha(out/d['lit'])==d['lit_sha256'],'Build checksum mismatch')
    backup.mkdir(parents=True,exist_ok=False); shutil.copy2(model,original)
    try: atomic(out/d['lit'],lit); atomic(out/model.name,model)
    except BaseException:
        atomic(original,model); lit.unlink(missing_ok=True); raise
    print('PASS: Test deployed; original preserved at',original)
if __name__=='__main__':
    p=argparse.ArgumentParser(); p.add_argument('action',choices=['build','deploy','rollback']); p.add_argument('--model',type=Path,required=True); p.add_argument('--out',type=Path,required=True); p.add_argument('--config',type=Path); p.add_argument('--backup',type=Path); a=p.parse_args()
    if a.action=='build': build(a.model,a.config,a.out)
    else: deploy(a.out,a.model,a.backup,a.action=='rollback')
