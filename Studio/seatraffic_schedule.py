"""Studio scheduling validation and advisory calculations (UTC)."""
import math
import re
from datetime import date

FIELDS = 'schedule_mode departure_interval_min operating_start operating_end season_start season_end'.split()
INTERVALS = (15, 30, 45, 60, 90, 120, 180, 240, 360, 480, 720, 1440)

def integer(value, lo, hi, label):
    if not re.fullmatch(r'[0-9]+', value) or not lo <= int(value) <= hi:
        raise ValueError(f'{label}: enter an integer from {lo} to {hi}')
    return int(value)

def validate(row):
    mode = row.get('schedule_mode') or 'continuous'
    if mode not in ('continuous', 'scheduled'):
        raise ValueError('Invalid schedule mode')
    if mode == 'continuous':
        return
    integer(row.get('vessel_count') or '1', 1, 64, 'Vessel count')
    integer(row.get('departure_interval_min') or '', 1, 1440, 'Departure interval (minutes)')
    for a,b,sep in [('operating_start','operating_end',':'), ('season_start','season_end','-')]:
        values = [row.get(k) or '' for k in (a,b)]
        if bool(values[0]) != bool(values[1]):
            raise ValueError('Enter both '+a+' and '+b+', or leave both blank')
        for value in values:
            if not value: continue
            if not re.fullmatch(r'[0-9]{2}'+sep+r'[0-9]{2}',value):
                raise ValueError('Use HH:MM for hours and MM-DD for seasons')
            x,y=map(int,value.split(sep))
            if sep==':':
                if x>23 or y>59: raise ValueError('Invalid UTC time')
            else:
                try: date(2000,x,y)
                except ValueError as exc: raise ValueError('Invalid seasonal date') from exc

def advice(row, cycle_seconds):
    validate(row)
    if not math.isfinite(cycle_seconds) or cycle_seconds<=0: raise ValueError('Invalid journey cycle')
    count=int(row.get('vessel_count') or '1')
    interval=int(row['departure_interval_min'])*60
    return math.ceil(cycle_seconds/interval), max(interval,math.ceil(cycle_seconds/count))
