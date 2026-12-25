"""Local, checksum-backed category relocation. Default CLI operation is audit only."""
import argparse
import csv
import json
import tempfile
from datetime import datetime
from pathlib import Path
import shutil
import seatraffic_core as core
import seatraffic_workspace as ws
import seatraffic_deploy as dep
import seatraffic_wakes as wakes
import seatraffic_catalogue_assets as assets

def checksum(path):
    if path.is_symlink() or any(p.is_symlink() for p in path.parents):
        raise ValueError('Symlink not supported: '+str(path))
    if path.exists() and not path.is_file():
        raise ValueError('Not a regular file: '+str(path))
    return dep.digest(path) if path.is_file() else None

def _write_csv(path,rows):
    keys=list(dict.fromkeys(ws.FIELDS['ships.csv']+[k for r in rows for k in r]))
    with path.open('w',newline='',encoding='utf-8') as stream:
        writer=csv.DictWriter(stream,fieldnames=keys)
        writer.writeheader();writer.writerows(rows)

def _transaction(changes, expected, backup_root, verify=None):
    backup=backup_root/('MacroL5.1b-PRE-ASSETS-'+datetime.now().strftime('%Y%m%d-%H%M%S-%f'))
    backup.mkdir(parents=True)
    record={'status':'protected','files':{}}
    for index,(dst,src) in enumerate(changes.items()):
        before=checksum(dst)
        if before!=expected[dst]:raise ValueError('Local file changed during preparation: '+str(dst))
        local='files/'+str(index)
        if before is not None:
            dest=backup/local;dest.parent.mkdir(exist_ok=True)
            shutil.copy2(dst,dest)
            if checksum(dest)!=before:raise IOError('Backup checksum mismatch: '+str(dst))
        record['files'][str(dst)]={'before':before,'after':checksum(src) if src is not None else None,'backup':local}
    manifest=backup/'manifest.json'
    def save(status):
        record['status']=status
        temp=backup/'manifest.pending';temp.write_text(json.dumps(record,indent=2)+'\n')
        temp.replace(manifest)
    save('protected')
    touched=[]
    try:
        for dst,src in changes.items():
            meta=record['files'][str(dst)]
            if checksum(dst)!=meta['before']:raise ValueError('Local file changed: '+str(dst))
            touched.append(dst)
            if src is None:dst.unlink()
            else:
                dst.parent.mkdir(parents=True,exist_ok=True);dep.atomic_copy(src,dst)
            if checksum(dst)!=meta['after']:raise IOError('Commit verification failed: '+str(dst))
        if verify:verify()
        save('complete')
    except Exception as error:
        try:
            for dst in reversed(touched):
                meta=record['files'][str(dst)]
                if meta['before'] is None:dst.unlink(missing_ok=True)
                else:dep.atomic_copy(backup/meta['backup'],dst)
                if checksum(dst)!=meta['before']:raise IOError('Recovery verification failed: '+str(dst))
            save('restored')
        except Exception as recovery:
            raise RuntimeError(f'Commit and recovery failed: {error}; {recovery}. Backup: {backup}') from recovery
        raise RuntimeError(f'Original files restored: {error}. Backup: {backup}') from error
    return backup

def migrate(*, apply=False, rows=None, original=None, only_ids=None, backup_root=None,
            lighting_file=None, settings_file=None):
    """Relocate registered resources without changing a vessel ID or its OBJ.
    Optional desired rows support editing category or replacing a selected model.
    The latter is kept distinct from a pure relocation (no implicit identity change).
    """
    import seatraffic_lighting as lighting
    from seatraffic_vessel_picker import vessel_files
    root=ws.ROOT.resolve()
    if not (root/'ships.csv').is_file():raise ValueError('Missing workspace catalogue')
    original=ws.rows('ships.csv') if original is None else original
    rows=[dict(r) for r in (original if rows is None else rows)]
    if ws.rows('ships.csv')!=original:raise ValueError('Catalogue changed; reopen editor')
    if [r['ship_id'] for r in rows]!=[r['ship_id'] for r in original] or len({r['ship_id'] for r in rows})!=len(rows):
        raise ValueError('Migration must preserve the existing vessel IDs and order')
    backup_root=Path(backup_root or root.parent/'backups').resolve()
    lighting_file=Path(lighting_file or lighting.ROOT/'enabled.json').absolute()
    settings_file=Path(settings_file or core.APP_DIR/'settings.json').absolute()
    shared=wakes.shared_resources(root)
    with tempfile.TemporaryDirectory(prefix='MacroL-Relocate-',dir=root.parent) as tmp:
        stage=Path(tmp)
        changes={};expected={};source_hashes={};remove=set();retained=set();moves={};replacements=[]
        def add(dst,src):
            dst=Path(dst);old=checksum(dst)
            if dst in changes and changes[dst] is not None and checksum(changes[dst])!=checksum(src):
                raise ValueError('Conflicting destination: '+str(dst))
            changes[dst]=src;expected[dst]=old
        for old,row in zip(original,rows):
            dep.check_ship(row)
            src_model=dep.managed(root,row['model'])
            files=dep.resources(root,row)|dep.individual_files(root,row['model'])
            thumbnail=assets.thumbnail_path(src_model)
            if thumbnail is not None:files.add(thumbnail)
            source_hashes.update({p:checksum(p) for p in files})
            target=assets.proposed_model(row)
            if only_ids is not None and row['ship_id'] not in only_ids:
                retained.update(files);continue
            replaced=row['model']!=old['model']
            if Path(row['model'])==target and not replaced:
                retained.update(files);continue
            if replaced:replacements.append(row)
            source_rel=row['model'];row['model']=str(target)
            if not replaced:moves[old['model']]=str(target)
            for src in files:
                rel=target.parent/src.relative_to(src_model.parent)
                dst=dep.managed(root,rel);staged=dep.managed(stage,rel)
                if dst.exists() and checksum(dst)!=checksum(src):
                    raise ValueError('Destination resource already exists and differs: '+str(dst))
                staged.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(src,staged)
                if checksum(staged)!=source_hashes[src]:raise IOError('Staged checksum mismatch: '+str(src))
                add(dst,staged)
                if src!=dst and src.is_relative_to(root/'ships') and not replaced:remove.add(src)
            if replaced:
                for rel in wakes.ensure_individual(stage,row):
                    dst=dep.managed(root,rel)
                    if dst.exists() and checksum(dst)!=checksum(stage/rel):raise ValueError('Existing wake differs: '+str(dst))
                    add(dst,stage/rel)
            dep.resources(stage,row)
        # Never remove an old asset needed by an unregistered model or a row
        # that is not being moved. Incomplete unknown models retain all originals.
        known={dep.managed(root,r['model']).resolve() for r in original}
        known.update(dep.managed(root,r['model']).resolve() for r in rows)
        for model in vessel_files(root/'ships'):
            if model.resolve() in known:continue
            try:retained.update(dep.resources(root,{'model':str(model.relative_to(root))}))
            except (OSError,ValueError):retained.update(remove)
        for src in remove-retained:
            if src not in changes:changes[src]=None;expected[src]=checksum(src)
        if rows!=original:
            _write_csv(stage/'ships.csv',rows);add(root/'ships.csv',stage/'ships.csv')
        if lighting_file.exists():
            source_hashes[lighting_file]=checksum(lighting_file)
            enabled=json.loads(lighting_file.read_text())
            if not isinstance(enabled,dict):raise ValueError('Invalid lighting enable file')
            for old in original:
                if old['model'] in enabled and any(r['ship_id']==old['ship_id'] for r in replacements):
                    raise ValueError('Disable/review lighting before replacing this vessel model')
            updated=dict(enabled)
            for old,new in moves.items():
                if old not in enabled:continue
                if new in updated and updated[new]!=updated[old]:raise ValueError('Lighting selection conflict: '+new)
                if enabled[old]!=source_hashes.get(root/old):raise ValueError('Lighting model hash differs: '+old)
                updated[new]=updated.pop(old)
            if updated!=enabled:
                p=stage/'lighting-enabled.json';p.write_text(json.dumps(updated,indent=2)+'\n');add(lighting_file,p)
        if settings_file.exists() and moves:
            source_hashes[settings_file]=checksum(settings_file)
            settings=json.loads(settings_file.read_text())
            changed=False
            mapping={str(root/k):str(root/v) for k,v in moves.items()}
            for user in settings.get('user_vessels',[]):
                value=user.get('path','')
                if value in mapping:user['path']=mapping[value];changed=True
            if changed:
                p=stage/'studio-settings.json';p.write_text(json.dumps(settings,indent=2)+'\n');add(settings_file,p)
        if replacements:
            import seatraffic_smoke as smoke
            import seatraffic_fleet as fleet
            smoke_path=root/'vessel_smoke.csv'
            source_hashes[smoke_path]=checksum(smoke_path)
            previous=smoke.load(smoke_path)
            if any(r['vessel_id'] in {a['ship_id'] for a in replacements} for r in previous):
                raise ValueError('Existing smoke geometry must be reviewed before changing model')
            defaults=smoke.read_templates(smoke.template_library(smoke_path))
            auto,_=fleet.missing_defaults(replacements,stage,previous,defaults)
            if auto:
                if any(not (root/p).is_file() for p in dep.SMOKE_ASSETS):raise ValueError('Incomplete smoke resources')
                smoke.save(stage/'vessel_smoke.csv',previous+auto);add(smoke_path,stage/'vessel_smoke.csv')
        # All unchanged source assets and catalogue are verified again before committing.
        for p,h in source_hashes.items():
            if checksum(p)!=h:raise ValueError('Source changed during migration: '+str(p))
        if ws.rows('ships.csv')!=original:raise ValueError('Catalogue changed')
        wakes.shared_resources(root)
        # Check all category directory paths before a commit.
        directories=[root/'ships'/assets.category_directory(t) for t in core.TYPE_TOKENS]
        for d in directories:
            if d.is_symlink() or (d.exists() and not d.is_dir()):raise ValueError('Invalid category folder: '+str(d))
        result={'moves':moves,'writes':sum(v is not None for v in changes.values()),
                'removals':sum(v is None for v in changes.values()),'backup':None,'rows':rows}
        if apply:
            for d in directories:d.mkdir(parents=True,exist_ok=True)
            def verify():
                if ws.rows('ships.csv')!=rows:raise IOError('Catalogue verification failed')
                wakes.shared_resources(root)
                for row in rows:dep.resources(root,row)
            if changes:result['backup']=_transaction(changes,expected,backup_root,verify)
            else:verify()
        return result

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--apply',action='store_true',help='Apply the verified local migration after closing Studio.')
    parser.add_argument('--backup-root',type=Path,default=Path.home()/'my_projects/seatraffic/archive/backups')
    opt=parser.parse_args()
    result=migrate(apply=opt.apply,backup_root=opt.backup_root)
    for before,after in result['moves'].items():print(f'{before} -> {after}')
    print(f'PASS: {len(result["moves"])} relocated catalogue paths; {result["writes"]} writes; {result["removals"]} old files.')
    print('BACKUP:',result['backup']) if result['backup'] else None
    print('Local migration complete.' if opt.apply else 'Audit only. Run with --apply after closing Studio.')
    print('SeaTraffic master and X-Plane installation untouched.')

if __name__=='__main__':
    try:main()
    except Exception as e:raise SystemExit('STOP: '+str(e))
