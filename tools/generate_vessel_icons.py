#!/usr/bin/env python3
"""Build SeaTraffic's original, standard 15-category vessel icon atlas."""
from pathlib import Path
from PIL import Image, ImageDraw
import argparse
import os
import tempfile

CELL=64
COLS=ROWS=4
SCALE=4
TYPES=(
    ('leisure','#aa83d3',((32,9),(40,31),(39,48),(25,48),(24,31)),'leisure'),
    ('tourist','#efad52',((32,7),(40,13),(43,28),(42,49),(38,54),(26,54),(22,49),(21,28),(24,13)),'tourist'),
    ('cruise','#f18ab5',((32,4),(43,11),(46,25),(46,50),(41,58),(23,58),(18,50),(18,25),(21,11)),'cruise'),
    ('ped/sml','#70b4df',((32,11),(41,22),(41,47),(36,51),(28,51),(23,47),(23,22)),'ferry'),
    ('ped/med','#70b4df',((32,5),(43,18),(43,53),(37,57),(27,57),(21,53),(21,18)),'ferry'),
    ('veh/sml','#f18c70',((32,13),(45,22),(45,46),(19,46),(19,22)),'vehicle'),
    ('veh/med','#f18c70',((32,7),(47,17),(47,53),(17,53),(17,17)),'vehicle'),
    ('veh/big','#f18c70',((32,4),(49,15),(49,58),(15,58),(15,15)),'vehicle'),
    ('cargo','#e6c34f',((32,4),(45,15),(45,57),(19,57),(19,15)),'cargo'),
    ('tanker','#a7bbc9',((32,4),(42,9),(47,21),(47,49),(43,55),(32,58),(21,55),(17,49),(17,21),(22,9)),'tanker'),
    ('fishing','#65c3bf',((32,10),(42,25),(40,47),(36,51),(28,51),(24,47),(22,25)),'fishing'),
    ('military','#93b87c',((32,3),(40,16),(43,26),(40,52),(32,57),(24,52),(21,26),(24,16)),'military'),
    ('tug','#bd9b73',((32,15),(42,18),(46,29),(46,42),(40,50),(24,50),(18,42),(18,29),(22,18)),'tug'),
    ('service','#79accb',((32,8),(44,19),(46,43),(42,53),(22,53),(18,43),(20,19)),'service'),
    ('sail','#e9e6d2',((32,4),(42,22),(43,38),(38,54),(26,54),(21,38),(22,22)),'sail'),
)
def draw_icon(item):
    token,color,coords,kind=item
    im=Image.new('RGBA',(CELL*SCALE,CELL*SCALE))
    d=ImageDraw.Draw(im)
    def points(seq):return [(round(x*SCALE),round(y*SCALE)) for x,y in seq]
    def rect(xy,fill,outline=None,width=1):
        d.rectangle(tuple(round(v*SCALE) for v in xy),fill=fill,outline=outline,width=width*SCALE)
    def line(seq,fill,width=1):
        d.line(points(seq),fill=fill,width=width*SCALE,joint='curve')
    hull=points(coords)
    # Dark outline over pale chart and a light interior stroke over dark water.
    d.polygon(hull,fill=color)
    d.line(hull+[hull[0]],fill='#233746',width=3*SCALE,joint='curve')
    d.line(hull+[hull[0]],fill='#eaf2f6',width=SCALE,joint='curve')
    dark='#314958'; light='#edf5fa'
    if kind=='cargo':
        for y in (17,26,35,44):rect((23,y,41,y+6),dark)
        rect((24,52,40,55),light)
    elif kind=='tanker':
        for x in (26,38):line(((x,18),(x,42)),dark,3)
        for y in (23,33,43):line(((23,y),(41,y)),dark,2)
        rect((24,49,40,54),light)
    elif kind=='cruise':
        rect((23,22,41,46),light)
        rect((27,27,37,42),'#b34e7f')
        rect((25,49,39,53),dark)
    elif kind=='military':
        rect((27,18,37,25),light)
        rect((25,29,39,36),dark)
        rect((28,43,36,50),light)
    elif kind=='vehicle':
        # Stylised cabin and open vehicle deck. Narrow inner tracks.
        rect((25,24,39,29),light)
        line(((27,34),(27,43)),dark,2);line(((37,34),(37,43)),dark,2)
    elif kind=='ferry':
        rect((27,26,37,41),light)
        line(((28,32),(36,32)),dark,2)
    elif kind=='leisure':
        rect((29,29,35,40),light)
    elif kind=='tourist':
        rect((26,24,38,43),light);line(((27,30),(37,30)),dark,2)
    elif kind=='fishing':
        rect((27,27,37,34),light);line(((27,42),(37,42)),dark,3)
    elif kind=='tug':
        rect((27,24,37,32),light);line(((26,40),(38,40)),dark,3)
    elif kind=='service':
        rect((26,25,38,32),light);rect((26,38,38,46),dark)
    elif kind=='sail':
        # Heading-up hull with two contrasting triangular sails and a mast.
        d.polygon(points(((31,15),(25,29),(31,29))),fill=light,outline=dark,width=SCALE)
        d.polygon(points(((33,19),(40,40),(33,40))),fill=light,outline=dark,width=SCALE)
        line(((32,14),(32,46)),dark,2)
        rect((28,47,36,50),dark)
    # Transparent padding keeps adjacent atlas cells clear at texture edges.
    fitted=im.resize((CELL-8,CELL-8),Image.Resampling.LANCZOS)
    cell=Image.new("RGBA",(CELL,CELL),(0,0,0,0))
    cell.paste(fitted,(4,4))
    return cell
def build_atlas():
    atlas=Image.new('RGBA',(COLS*CELL,ROWS*CELL),(0,0,0,0))
    for i,item in enumerate(TYPES):
        atlas.paste(draw_icon(item),((i%COLS)*CELL,(i//COLS)*CELL))
    return atlas

def generate(path, *, force=False):
    path=Path(path).absolute()
    if any(p.is_symlink() for p in (path,*path.parents)):
        raise ValueError('Symlink output not accepted: '+str(path))
    atlas=build_atlas()
    if path.exists():
        if not path.is_file():
            raise ValueError('Output is not a regular file: '+str(path))
        try:
            with Image.open(path) as current:
                if (current.format=='PNG' and current.mode=='RGBA' and
                        current.size==atlas.size and current.tobytes()==atlas.tobytes()):
                    return path,False
        except OSError:
            pass
        if not force:
            raise ValueError('Existing file differs; choose another output or explicitly use --force: '+str(path))
    path.parent.mkdir(parents=True,exist_ok=True)
    fd,name=tempfile.mkstemp(prefix='.vessel-types-',suffix='.png',dir=path.parent)
    os.close(fd)
    tmp=Path(name)
    try:
        atlas.save(tmp,format='PNG',optimize=True)
        with Image.open(tmp) as check:
            if check.mode!='RGBA' or check.tobytes()!=atlas.tobytes():
                raise ValueError('Generated atlas failed verification')
        tmp.chmod(0o644)
        if force:
            os.replace(tmp,path)
        else:
            os.link(tmp,path)
    finally:
        tmp.unlink(missing_ok=True)
    return path,True

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('output',nargs='?',type=Path,help='Optional PNG output path')
    p.add_argument('--output-dir',type=Path,help='Write vessel_types.png to this directory')
    p.add_argument('--force',action='store_true',help='Allow replacing a different existing atlas')
    args=p.parse_args()
    if args.output is not None and args.output_dir is not None:
        p.error('Choose either output or --output-dir')
    default=Path(__file__).resolve().parent.parent/'SeaTraffic/map_icons/vessel_types.png'
    path=args.output or (args.output_dir/'vessel_types.png' if args.output_dir else default)
    result,changed=generate(path,force=args.force)
    print(('Generated: ' if changed else 'Already identical; unchanged: ')+str(result))

if __name__=='__main__':
    try:
        main()
    except (ValueError,OSError) as exc:
        raise SystemExit('STOP: '+str(exc))
