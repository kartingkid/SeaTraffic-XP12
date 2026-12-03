#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
seatraffic_shipgen.py - procedural ships with liveries for SeaTraffic (X-Plane OBJ8 + PNG texture).

Conventions follow SeaTraffic's own models (checked against Damen_2006_*.obj):
  * metres, +Y up, waterline at y = 0, bow toward -Z (ship extends toward +Z, origin at the bow by default)
  * triangles are wound CLOCKWISE when seen from outside (X-Plane's front-face rule)
  * one 1024x1024 PNG atlas: flat-colour swatches + a few painted panels (hull lettering, windows, funnel logo)

Needs Pillow only.  Public presets use generic liveries. Users are responsible for permissions relating to any third-party branding they add.
"""
import math
import os
import random
import re
from dataclasses import dataclass, field, replace

ATLAS = 1024


# ---------------------------------------------------------------------------------------------------------
# Liveries
# ---------------------------------------------------------------------------------------------------------
@dataclass
class Livery:
    name: str = 'Generic'
    hull: str = '#23395d'          # topside (above the waterline)
    bottom: str = '#8c1d1d'        # below the waterline / boot-top stripe
    deck: str = '#7a4b3a'          # weather deck
    superstructure: str = '#f4f4f2'
    funnel: str = '#23395d'
    funnel_band: str = '#f4f4f2'
    text: str = '#ffffff'          # hull lettering
    tanks: str = '#f0f0f0'         # LNG spheres / tank domes
    company: str = ''              # large lettering on the hull
    ship_name: str = ''            # small lettering near the bow
    logo: str = 'none'             # funnel logo: 'star7' | 'text' | 'none'
    logo_text: str = ''
    logo_fg: str = '#ffffff'
    containers: list = field(default_factory=lambda: ['#c0392b', '#2e6fb5', '#e0a526', '#3d8b4f', '#9aa5b1', '#e8e8e8'])
    design: str = ''               # named ship design (cruise ships): proportions of a specific class
    default_length: float = 0.0    # length the preset suggests [m]; 0 = use the ship type's default
    text_scale: float = 1.0        # size of the hull lettering


def _L(**k):
    return Livery(**k)


PRESETS = {
    'container': {
        'Ocean Trader': _L(**{'bottom': '#8e2a25',
 'company': '',
 'containers': ['#c0392b', '#2e6fb5', '#e0a526', '#3d8b4f', '#9aa5b1', '#e8e8e8'],
 'deck': '#6d7480',
 'default_length': 0.0,
 'design': '',
 'funnel': '#315c85',
 'funnel_band': '#f4f4f2',
 'hull': '#315c85',
 'logo': 'none',
 'logo_fg': '#ffffff',
 'logo_text': '',
 'name': 'Ocean Trader',
 'ship_name': 'OCEAN TRADER',
 'superstructure': '#f4f4f2',
 'tanks': '#f0f0f0',
 'text': '#ffffff',
 'text_scale': 1.0}),
        'Atlantic Trader': _L(**{'bottom': '#8e2a25',
 'company': '',
 'containers': ['#c0392b', '#2e6fb5', '#e0a526', '#3d8b4f', '#9aa5b1', '#e8e8e8'],
 'deck': '#5a5f66',
 'default_length': 0.0,
 'design': '',
 'funnel': '#394d59',
 'funnel_band': '#f4f4f2',
 'hull': '#394d59',
 'logo': 'none',
 'logo_fg': '#1d1d1f',
 'logo_text': '',
 'name': 'Atlantic Trader',
 'ship_name': 'ATLANTIC TRADER',
 'superstructure': '#f4f4f2',
 'tanks': '#f0f0f0',
 'text': '#f2c200',
 'text_scale': 1.0}),
        'Ocean Enterprise': _L(**{'bottom': '#8e2a25',
 'company': '',
 'containers': ['#c0392b', '#2e6fb5', '#e0a526', '#3d8b4f', '#9aa5b1', '#e8e8e8'],
 'deck': '#5a5f66',
 'default_length': 0.0,
 'design': '',
 'funnel': '#285e58',
 'funnel_band': '#f4f4f2',
 'hull': '#285e58',
 'logo': 'none',
 'logo_fg': '#ffffff',
 'logo_text': '',
 'name': 'Ocean Enterprise',
 'ship_name': 'OCEAN ENTERPRISE',
 'superstructure': '#f4f4f2',
 'tanks': '#f0f0f0',
 'text': '#ffffff',
 'text_scale': 1.0}),
        'Ocean Voyager': _L(**{'bottom': '#7a1f3a',
 'company': '',
 'containers': ['#c0392b', '#2e6fb5', '#e0a526', '#3d8b4f', '#9aa5b1', '#e8e8e8'],
 'deck': '#5a5f66',
 'default_length': 0.0,
 'design': '',
 'funnel': '#824d65',
 'funnel_band': '#f4f4f2',
 'hull': '#824d65',
 'logo': 'none',
 'logo_fg': '#ffffff',
 'logo_text': '',
 'name': 'Ocean Voyager',
 'ship_name': 'OCEAN VOYAGER',
 'superstructure': '#f4f4f2',
 'tanks': '#f0f0f0',
 'text': '#ffffff',
 'text_scale': 1.0}),
        'Ocean Navigator': _L(**{'bottom': '#8e2a25',
 'company': '',
 'containers': ['#c0392b', '#2e6fb5', '#e0a526', '#3d8b4f', '#9aa5b1', '#e8e8e8'],
 'deck': '#5a5f66',
 'default_length': 0.0,
 'design': '',
 'funnel': '#334d78',
 'funnel_band': '#f4f4f2',
 'hull': '#334d78',
 'logo': 'none',
 'logo_fg': '#ffffff',
 'logo_text': '',
 'name': 'Ocean Navigator',
 'ship_name': 'OCEAN NAVIGATOR',
 'superstructure': '#f4f4f2',
 'tanks': '#f0f0f0',
 'text': '#ffffff',
 'text_scale': 1.0}),
    },
    'tanker': {
        'Atlantic Pioneer': _L(**{'bottom': '#8e2a25',
 'company': '',
 'containers': ['#c0392b', '#2e6fb5', '#e0a526', '#3d8b4f', '#9aa5b1', '#e8e8e8'],
 'deck': '#9b3d2f',
 'default_length': 0.0,
 'design': '',
 'funnel': '#526c80',
 'funnel_band': '#f4f4f2',
 'hull': '#526c80',
 'logo': 'none',
 'logo_fg': '#ffffff',
 'logo_text': '',
 'name': 'Atlantic Pioneer',
 'ship_name': 'ATLANTIC PIONEER',
 'superstructure': '#f4f4f2',
 'tanks': '#f0f0f0',
 'text': '#ffffff',
 'text_scale': 1.0}),
        'Crude tanker (black / red)': _L(**{'bottom': '#8e2a25',
 'company': '',
 'containers': ['#c0392b', '#2e6fb5', '#e0a526', '#3d8b4f', '#9aa5b1', '#e8e8e8'],
 'deck': '#7d3a2c',
 'default_length': 0.0,
 'design': '',
 'funnel': '#c0392b',
 'funnel_band': '#1d1d1f',
 'hull': '#1d1d1f',
 'logo': 'none',
 'logo_fg': '#ffffff',
 'logo_text': '',
 'name': 'Crude',
 'ship_name': 'PACIFIC SPIRIT',
 'superstructure': '#e9e9e6',
 'tanks': '#f0f0f0',
 'text': '#f4f4f2',
 'text_scale': 1.0}),
        'Product tanker (grey / white)': _L(**{'bottom': '#8e2a25',
 'company': '',
 'containers': ['#c0392b', '#2e6fb5', '#e0a526', '#3d8b4f', '#9aa5b1', '#e8e8e8'],
 'deck': '#4f6b5a',
 'default_length': 0.0,
 'design': '',
 'funnel': '#f4f4f2',
 'funnel_band': '#2e6fb5',
 'hull': '#5d6d7e',
 'logo': 'none',
 'logo_fg': '#ffffff',
 'logo_text': '',
 'name': 'Product',
 'ship_name': 'NORDIC STAR',
 'superstructure': '#f4f4f2',
 'tanks': '#f0f0f0',
 'text': '#ffffff',
 'text_scale': 1.0}),
        'Aframax (blue hull)': _L(**{'bottom': '#8e2a25',
 'company': '',
 'containers': ['#c0392b', '#2e6fb5', '#e0a526', '#3d8b4f', '#9aa5b1', '#e8e8e8'],
 'deck': '#8a3a2e',
 'default_length': 0.0,
 'design': '',
 'funnel': '#1f4e8c',
 'funnel_band': '#f4f4f2',
 'hull': '#1f4e8c',
 'logo': 'none',
 'logo_fg': '#ffffff',
 'logo_text': '',
 'name': 'Aframax',
 'ship_name': 'BLUE HORIZON',
 'superstructure': '#f4f4f2',
 'tanks': '#f0f0f0',
 'text': '#ffffff',
 'text_scale': 1.0}),
    },
    'lng': {
        'LNG carrier (blue hull, white spheres)': _L(**{'bottom': '#8e2a25',
 'company': 'LNG',
 'containers': ['#c0392b', '#2e6fb5', '#e0a526', '#3d8b4f', '#9aa5b1', '#e8e8e8'],
 'deck': '#5a6b75',
 'default_length': 0.0,
 'design': '',
 'funnel': '#1b3b6f',
 'funnel_band': '#f4f4f2',
 'hull': '#1b3b6f',
 'logo': 'none',
 'logo_fg': '#ffffff',
 'logo_text': '',
 'name': 'LNG Blue',
 'ship_name': 'GAS ENERGY',
 'superstructure': '#f4f4f2',
 'tanks': '#f2f2f0',
 'text': '#ffffff',
 'text_scale': 1.0}),
        'LNG carrier (red hull)': _L(**{'bottom': '#5e1c1c',
 'company': 'LNG',
 'containers': ['#c0392b', '#2e6fb5', '#e0a526', '#3d8b4f', '#9aa5b1', '#e8e8e8'],
 'deck': '#5a6b75',
 'default_length': 0.0,
 'design': '',
 'funnel': '#b02a2a',
 'funnel_band': '#f4f4f2',
 'hull': '#b02a2a',
 'logo': 'none',
 'logo_fg': '#ffffff',
 'logo_text': '',
 'name': 'LNG Red',
 'ship_name': 'GAS PIONEER',
 'superstructure': '#f4f4f2',
 'tanks': '#f2f2f0',
 'text': '#ffffff',
 'text_scale': 1.0}),
        'LNG carrier (grey hull, silver spheres)': _L(**{'bottom': '#8e2a25',
 'company': 'LNG',
 'containers': ['#c0392b', '#2e6fb5', '#e0a526', '#3d8b4f', '#9aa5b1', '#e8e8e8'],
 'deck': '#4f5d66',
 'default_length': 0.0,
 'design': '',
 'funnel': '#f4f4f2',
 'funnel_band': '#c8102e',
 'hull': '#6d7a86',
 'logo': 'none',
 'logo_fg': '#ffffff',
 'logo_text': '',
 'name': 'LNG Grey',
 'ship_name': 'ARCTIC GAS',
 'superstructure': '#f4f4f2',
 'tanks': '#c9d0d6',
 'text': '#ffffff',
 'text_scale': 1.0}),
    },
    'ropax': {
        'Channel Spirit': _L(**{'bottom': '#8e2a25',
 'company': '',
 'containers': ['#c0392b', '#2e6fb5', '#e0a526', '#3d8b4f', '#9aa5b1', '#e8e8e8'],
 'deck': '#5a5f66',
 'default_length': 0.0,
 'design': '',
 'funnel': '#284b70',
 'funnel_band': '#f4f4f2',
 'hull': '#284b70',
 'logo': 'none',
 'logo_fg': '#ffffff',
 'logo_text': '',
 'name': 'Channel Spirit',
 'ship_name': 'CHANNEL SPIRIT',
 'superstructure': '#f6f6f4',
 'tanks': '#f0f0f0',
 'text': '#ffffff',
 'text_scale': 1.0}),
        'Generic ferry (blue / white)': _L(**{'bottom': '#8e2a25',
 'company': 'FERRIES',
 'containers': ['#c0392b', '#2e6fb5', '#e0a526', '#3d8b4f', '#9aa5b1', '#e8e8e8'],
 'deck': '#5a5f66',
 'default_length': 0.0,
 'design': '',
 'funnel': '#f6f6f4',
 'funnel_band': '#1f5fa8',
 'hull': '#1f5fa8',
 'logo': 'none',
 'logo_fg': '#ffffff',
 'logo_text': '',
 'name': 'Ferry_Blue',
 'ship_name': 'CHANNEL STAR',
 'superstructure': '#f6f6f4',
 'tanks': '#f0f0f0',
 'text': '#ffffff',
 'text_scale': 1.0}),
        'Generic ferry (red / white)': _L(**{'bottom': '#5e1c1c',
 'company': 'LINES',
 'containers': ['#c0392b', '#2e6fb5', '#e0a526', '#3d8b4f', '#9aa5b1', '#e8e8e8'],
 'deck': '#5a5f66',
 'default_length': 0.0,
 'design': '',
 'funnel': '#b3202a',
 'funnel_band': '#f6f6f4',
 'hull': '#b3202a',
 'logo': 'none',
 'logo_fg': '#ffffff',
 'logo_text': '',
 'name': 'Ferry_Red',
 'ship_name': 'ISLAND QUEEN',
 'superstructure': '#f6f6f4',
 'tanks': '#f0f0f0',
 'text': '#ffffff',
 'text_scale': 1.0}),
    },
    'cruise': {
        'Ocean Liner - 345 m': _L(**{'bottom': '#a3191d',
 'company': '',
 'containers': ['#c0392b', '#2e6fb5', '#e0a526', '#3d8b4f', '#9aa5b1', '#e8e8e8'],
 'deck': '#8b7d6b',
 'default_length': 345,
 'design': 'ocean_liner_345',
 'funnel': '#334b60',
 'funnel_band': '#f4f4f2',
 'hull': '#334b60',
 'logo': 'none',
 'logo_fg': '#ffffff',
 'logo_text': '',
 'name': 'Ocean Liner - 345 m',
 'ship_name': 'OCEAN MAJESTY',
 'superstructure': '#f4f4f2',
 'tanks': '#f0f0f0',
 'text': '#f4f4f2',
 'text_scale': 0.62}),
        'Classic Cruise - 294 m': _L(**{'bottom': '#a3191d',
 'company': '',
 'containers': ['#c0392b', '#2e6fb5', '#e0a526', '#3d8b4f', '#9aa5b1', '#e8e8e8'],
 'deck': '#8b7d6b',
 'default_length': 294,
 'design': 'classic_cruise_294',
 'funnel': '#42576a',
 'funnel_band': '#f4f4f2',
 'hull': '#42576a',
 'logo': 'none',
 'logo_fg': '#ffffff',
 'logo_text': '',
 'name': 'Classic Cruise - 294 m',
 'ship_name': 'OCEAN PEARL',
 'superstructure': '#f4f4f2',
 'tanks': '#f0f0f0',
 'text': '#f4f4f2',
 'text_scale': 0.62}),
        'Modern Cruise - 323 m': _L(**{'bottom': '#a3191d',
 'company': '',
 'containers': ['#c0392b', '#2e6fb5', '#e0a526', '#3d8b4f', '#9aa5b1', '#e8e8e8'],
 'deck': '#8b7d6b',
 'default_length': 323,
 'design': 'modern_cruise_323',
 'funnel': '#536a80',
 'funnel_band': '#f4f4f2',
 'hull': '#536a80',
 'logo': 'none',
 'logo_fg': '#ffffff',
 'logo_text': '',
 'name': 'Modern Cruise - 323 m',
 'ship_name': 'OCEAN CROWN',
 'superstructure': '#f4f4f2',
 'tanks': '#f0f0f0',
 'text': '#f4f4f2',
 'text_scale': 0.62}),
        'Generic cruise ship (white hull, blue funnel)': _L(**{'bottom': '#2a4a7f',
 'company': 'OCEAN LINES',
 'containers': ['#c0392b', '#2e6fb5', '#e0a526', '#3d8b4f', '#9aa5b1', '#e8e8e8'],
 'deck': '#8b7d6b',
 'default_length': 0.0,
 'design': '',
 'funnel': '#1f4e8c',
 'funnel_band': '#f4f4f2',
 'hull': '#f2f2f0',
 'logo': 'none',
 'logo_fg': '#ffffff',
 'logo_text': '',
 'name': 'Cruise',
 'ship_name': 'OCEAN DREAM',
 'superstructure': '#f4f4f2',
 'tanks': '#f0f0f0',
 'text': '#1f4e8c',
 'text_scale': 0.6}),
    },
}

KINDS = {   # label, default length [m], SeaTraffic type, freeboard/beam/draught as fraction of length
    'container': dict(label='Container ship', length=210, st_type='cargo', beam=0.152, free=0.056, draught=0.045),
    'tanker':    dict(label='Oil tanker', length=245, st_type='tanker', beam=0.180, free=0.040, draught=0.052),
    'lng':       dict(label='LNG / gas carrier', length=260, st_type='tanker', beam=0.180, free=0.060, draught=0.045),
    'ropax':     dict(label='Ro-Pax ferry', length=180, st_type='veh/big', beam=0.150, free=0.044, draught=0.034),
    'cruise':    dict(label='Cruise ship / ocean liner', length=300, st_type='cruise', beam=0.112, free=0.042, draught=0.028),
}

# Named designs: real dimensions [m] and a stepped-deck layout (fractions of the length). Sizes scale with the length chosen.
DESIGNS = {
    'ocean_liner_345': dict(length=345.0, beam=41.0, free=15.5, draught=10.0, decks=10, w0=0.97, w1=0.50, fwd0=0.17, fwd1=0.285,
                         aft0=0.95, aft1=0.70, funnel_s=0.60, funnel_w=13.0, funnel_l=22.0, funnel_top=62.0, bridge_deck=6),
    'classic_cruise_294': dict(length=294.0, beam=32.3, free=12.5, draught=8.0, decks=9, w0=0.97, w1=0.55, fwd0=0.18, fwd1=0.29,
                           aft0=0.945, aft1=0.72, funnel_s=0.62, funnel_w=10.5, funnel_l=18.0, funnel_top=52.0, bridge_deck=5),
    'modern_cruise_323': dict(length=323.0, beam=35.2, free=13.5, draught=8.2, decks=9, w0=0.97, w1=0.52, fwd0=0.17, fwd1=0.28,
                       aft0=0.945, aft1=0.70, funnel_s=0.585, funnel_w=11.5, funnel_l=20.0, funnel_top=54.0, bridge_deck=5),
}


def rgb(h):
    h = h.lstrip('#')
    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))


def shade(c, f):
    return tuple(max(0, min(255, int(v * f))) for v in c)


# ---------------------------------------------------------------------------------------------------------
# Texture atlas
# ---------------------------------------------------------------------------------------------------------
class Panel:
    def __init__(self, x, y, w, h):
        self.x, self.y, self.w, self.h = x, y, w, h

    def uv(self, u, v):            # u: 0..1 left->right, v: 0..1 bottom->top  ->  atlas (s, t); t=1 is the top row
        u = min(max(u, 0.0005), 0.9995)
        v = min(max(v, 0.0005), 0.9995)
        return ((self.x + u * self.w) / ATLAS, 1.0 - (self.y + (1.0 - v) * self.h) / ATLAS)


def find_font(size, bold=True):
    from PIL import ImageFont
    names = (['DejaVuSans-Bold.ttf', 'arialbd.ttf', 'Arial Bold.ttf', 'Helvetica-Bold.ttf', 'LiberationSans-Bold.ttf',
              'NotoSans-Bold.ttf', 'FreeSansBold.ttf'] if bold else ['DejaVuSans.ttf', 'arial.ttf', 'LiberationSans-Regular.ttf'])
    for n in names:
        try:
            return ImageFont.truetype(n, size)
        except OSError:
            continue
    try:
        return ImageFont.load_default(size=size)
    except TypeError:
        return ImageFont.load_default()


class Atlas:
    def __init__(self, liv, hull_h):
        from PIL import Image, ImageDraw
        self.liv = liv
        self.im = Image.new('RGBA', (ATLAS, ATLAS), (255, 255, 255, 255))
        self.d = ImageDraw.Draw(self.im)
        self.sw = {}
        self.n = 0
        self.hull_h = hull_h
        self.p_star = Panel(0, 130, ATLAS, hull_h)                         # starboard hull side
        self.p_port = Panel(0, 130 + hull_h + 4, ATLAS, hull_h)            # port hull side
        base = 130 + 2 * hull_h + 12
        self.p_win = Panel(0, base, 512, 32)
        self.p_glass = Panel(512, base, 512, 32)
        self.p_logo = Panel(0, base + 40, 256, 256)
        self.p_ribbon = Panel(256, base + 160, 512, 32)
        self.p_tiles = [Panel(256 + (i % 6) * 128, base + 40 + (i // 6) * 52, 128, 48) for i in range(12)]
        self.base = base

    def swatch(self, name, colour):
        if name in self.sw:
            return self.sw[name]
        i = self.n
        self.n += 1
        x, y = (i % 32) * 32, (i // 32) * 32
        self.d.rectangle([x, y, x + 31, y + 31], fill=rgb(colour) + (255,) if isinstance(colour, str) else colour + (255,))
        self.sw[name] = ((x + 16) / ATLAS, 1.0 - (y + 16) / ATLAS)
        return self.sw[name]

    # ---- painted panels
    def paint_hull(self):
        liv = self.liv
        from PIL import Image, ImageDraw
        for panel, port in ((self.p_star, False), (self.p_port, True)):
            im = Image.new('RGB', (ATLAS, self.hull_h), rgb(liv.hull))
            d = ImageDraw.Draw(im)
            stripe = max(2, int(self.hull_h * 0.07))
            d.rectangle([0, self.hull_h - stripe, ATLAS, self.hull_h], fill=rgb(liv.bottom))       # boot-top stripe
            th = int(self.hull_h * 0.52 * liv.text_scale)
            if liv.company:
                f = find_font(th)
                tw = d.textlength(liv.company, font=f)
                while tw > ATLAS * 0.62 and th > 10:
                    th -= 2
                    f = find_font(th)
                    tw = d.textlength(liv.company, font=f)
                d.text((ATLAS * 0.46 - tw / 2, self.hull_h * 0.42 - th * 0.55), liv.company, font=f, fill=rgb(liv.text))
            if liv.ship_name:
                f2 = find_font(max(8, int(self.hull_h * 0.2 * max(0.8, liv.text_scale))))
                tw2 = d.textlength(liv.ship_name, font=f2)
                x = (ATLAS * 0.05) if port else (ATLAS * 0.95 - tw2)          # near the bow on either side
                d.text((x, self.hull_h * 0.28), liv.ship_name, font=f2, fill=rgb(liv.text))
            self.im.paste(im, (panel.x, panel.y))

    def paint_windows(self):
        from PIL import ImageDraw
        d = self.d
        # wall + windows (28 windows across 512 px, 18 px each)
        d.rectangle([self.p_win.x, self.p_win.y, self.p_win.x + 511, self.p_win.y + 31], fill=rgb(self.liv.superstructure))
        for i in range(28):
            x = self.p_win.x + i * 18 + 3
            d.rectangle([x, self.p_win.y + 8, x + 11, self.p_win.y + 22], fill=(34, 45, 60))
        # calm 'ribbon' windows for big passenger ships: white wall with one continuous grey-blue band
        pr = self.p_ribbon
        d.rectangle([pr.x, pr.y, pr.x + 511, pr.y + 31], fill=rgb(self.liv.superstructure))
        d.rectangle([pr.x, pr.y + 9, pr.x + 511, pr.y + 22], fill=(88, 108, 132))
        for i in range(29):
            d.rectangle([pr.x + i * 18, pr.y + 9, pr.x + i * 18, pr.y + 22], fill=(150, 165, 185))
        # continuous bridge glass with mullions
        d.rectangle([self.p_glass.x, self.p_glass.y, self.p_glass.x + 511, self.p_glass.y + 31], fill=rgb(self.liv.superstructure))
        d.rectangle([self.p_glass.x, self.p_glass.y + 6, self.p_glass.x + 511, self.p_glass.y + 25], fill=(30, 42, 58))
        for i in range(29):
            x = self.p_glass.x + i * 18
            d.rectangle([x, self.p_glass.y + 6, x + 1, self.p_glass.y + 25], fill=rgb(self.liv.superstructure))

    def paint_logo(self):
        from PIL import ImageDraw
        liv, p = self.liv, self.p_logo
        d = self.d
        d.rectangle([p.x, p.y, p.x + p.w - 1, p.y + p.h - 1], fill=rgb(liv.funnel))
        band = int(p.h * 0.16)
        d.rectangle([p.x, p.y, p.x + p.w - 1, p.y + band], fill=rgb(liv.funnel_band))          # top band
        cx, cy = p.x + p.w / 2, p.y + p.h * 0.58
        if liv.logo == 'star7':
            R, r = p.w * 0.36, p.w * 0.14
            pts = []
            for i in range(14):
                a = -math.pi / 2 + i * math.pi / 7
                rad = R if i % 2 == 0 else r
                pts.append((cx + rad * math.cos(a), cy + rad * math.sin(a)))
            d.polygon(pts, fill=rgb(liv.logo_fg))
        elif liv.logo == 'text' and liv.logo_text:
            size = int(p.w * 0.42)
            f = find_font(size)
            while d.textlength(liv.logo_text, font=f) > p.w * 0.86 and size > 8:
                size -= 2
                f = find_font(size)
            tw = d.textlength(liv.logo_text, font=f)
            d.text((cx - tw / 2, cy - size * 0.6), liv.logo_text, font=f, fill=rgb(liv.logo_fg))

    def paint_tiles(self):
        d = self.d
        for i, col in enumerate(self.liv.containers[:12]):
            p = self.p_tiles[i]
            c = rgb(col)
            d.rectangle([p.x, p.y, p.x + p.w - 1, p.y + p.h - 1], fill=c)
            for x in range(p.x + 2, p.x + p.w, 6):                                  # corrugation ribs
                d.line([x, p.y + 4, x, p.y + p.h - 5], fill=shade(c, 0.82), width=2)
            d.rectangle([p.x, p.y, p.x + p.w - 1, p.y + 3], fill=shade(c, 1.12))
            d.rectangle([p.x, p.y + p.h - 4, p.x + p.w - 1, p.y + p.h - 1], fill=shade(c, 0.7))

    def finish(self):
        self.paint_hull()
        self.paint_windows()
        self.paint_logo()
        self.paint_tiles()
        return self.im


# ---------------------------------------------------------------------------------------------------------
# Mesh builder
# ---------------------------------------------------------------------------------------------------------
def _sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def _dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _norm(v):
    l = math.sqrt(_dot(v, v))
    return (v[0] / l, v[1] / l, v[2] / l) if l > 1e-9 else (0.0, 1.0, 0.0)


class MB:
    def __init__(self):
        self.v = []          # (pos, normal, uv)
        self.idx = []

    def vert(self, p, n, uv):
        self.v.append((tuple(p), tuple(n), tuple(uv)))
        return len(self.v) - 1

    def tri_cw(self, a, b, c, n=None):
        """Emit a triangle wound clockwise as seen from outside (X-Plane front face), whatever order is given."""
        pa, pb, pc = self.v[a][0], self.v[b][0], self.v[c][0]
        g = _cross(_sub(pb, pa), _sub(pc, pa))
        ref = n if n is not None else tuple(sum(self.v[i][1][k] for i in (a, b, c)) for k in range(3))
        if _dot(g, ref) > 0:                  # counter-clockwise from outside -> flip
            b, c = c, b
        if _dot(g, g) > 1e-12:
            self.idx += [a, b, c]

    def quad_cw(self, a, b, c, d, n=None):
        self.tri_cw(a, b, c, n)
        self.tri_cw(a, c, d, n)

    def face(self, pts, n, uvs):
        """pts in visual order BL, BR, TR, TL as seen from outside; uvs matching."""
        ids = [self.vert(p, n, uv) for p, uv in zip(pts, uvs)]
        self.quad_cw(*ids, n=n)

    def box(self, x0, x1, y0, y1, z0, z1, side=None, top=None, ends=None, bottom=False):
        """side/top/ends: callable(width_m, height_m) -> 4 uvs [BL, BR, TR, TL], or a (s, t) swatch tuple."""
        def uvs_for(spec, w, h):
            if spec is None:
                return [(0.5, 0.5)] * 4
            if callable(spec):
                return spec(w, h)
            return [spec] * 4
        L, H, W = z1 - z0, y1 - y0, x1 - x0
        self.face([(x1, y0, z1), (x1, y0, z0), (x1, y1, z0), (x1, y1, z1)], (1, 0, 0), uvs_for(side, L, H))        # +X starboard
        self.face([(x0, y0, z0), (x0, y0, z1), (x0, y1, z1), (x0, y1, z0)], (-1, 0, 0), uvs_for(side, L, H))      # -X port
        self.face([(x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)], (0, 0, 1), uvs_for(ends, W, H))       # +Z aft
        self.face([(x1, y0, z0), (x0, y0, z0), (x0, y1, z0), (x1, y1, z0)], (0, 0, -1), uvs_for(ends, W, H))      # -Z bow
        self.face([(x0, y1, z1), (x1, y1, z1), (x1, y1, z0), (x0, y1, z0)], (0, 1, 0), uvs_for(top, W, L))        # +Y top

    def sphere_cap(self, cx, cy, cz, r, uv, lat0=-0.25, nlon=18, nlat=9):
        """Upper part of a sphere (latitudes from lat0*pi/2.. pi/2) in a flat colour."""
        rows = []
        for i in range(nlat + 1):
            lat = (lat0 + (1 - lat0) * i / nlat) * math.pi / 2
            ring = []
            for j in range(nlon):
                lon = 2 * math.pi * j / nlon
                nrm = (math.cos(lat) * math.cos(lon), math.sin(lat), math.cos(lat) * math.sin(lon))
                ring.append(self.vert((cx + r * nrm[0], cy + r * nrm[1], cz + r * nrm[2]), nrm, uv))
            rows.append(ring)
        for i in range(nlat):
            for j in range(nlon):
                a, b = rows[i][j], rows[i][(j + 1) % nlon]
                c, d = rows[i + 1][(j + 1) % nlon], rows[i + 1][j]
                self.quad_cw(a, b, c, d)

    def to_obj(self, texture, comments=()):
        lines = ['I', '800', 'OBJ', ''] + ['# ' + c for c in comments] + ['', 'TEXTURE ' + texture, '',
                 'POINT_COUNTS %d 0 0 %d' % (len(self.v), len(self.idx)), '']
        for p, n, uv in self.v:
            lines.append('VT\t%.4f\t%.4f\t%.4f\t%.4f\t%.4f\t%.4f\t%.4f\t%.4f' % (p + n + uv))
        lines.append('')
        for i in range(0, len(self.idx), 10):
            chunk = self.idx[i:i + 10]
            lines.append(('IDX10\t' + '\t'.join(map(str, chunk))) if len(chunk) == 10 else '\n'.join('IDX\t%d' % k for k in chunk))
        lines += ['', 'ATTR_shiny_rat 0.3', 'TRIS 0 %d' % len(self.idx), '']
        return '\n'.join(lines)


# ---------------------------------------------------------------------------------------------------------
# Hull
# ---------------------------------------------------------------------------------------------------------
HULL_PARAMS = {   # bow length fraction, bow sharpness exponent, bow rake (m per 100m L), flare, stern fraction, stern taper
    'container': (0.14, 0.85, 3.0, 0.10, 0.10, 0.30),
    'tanker':    (0.07, 0.55, 1.6, 0.04, 0.07, 0.18),
    'lng':       (0.09, 0.62, 2.0, 0.05, 0.08, 0.22),
    'ropax':     (0.17, 0.95, 3.8, 0.12, 0.08, 0.20),
    'cruise':    (0.16, 0.90, 4.5, 0.14, 0.09, 0.22),
}


class Hull:
    def __init__(self, kind, L, B, D, T, z0):
        self.kind, self.L, self.B, self.D, self.T, self.z0 = kind, L, B, D, T, z0
        self.sb, self.bp, self.rake, self.flare, self.ss, self.st = HULL_PARAMS[kind]
        self.rake = self.rake * L / 100.0

    def plan(self, s):
        """half-beam factor at fraction s (0 = bow, 1 = stern)"""
        if s < self.sb:
            x = s / self.sb
            return max(0.015, math.sin(math.pi / 2 * x) ** self.bp)
        if s > 1 - self.ss:
            x = (s - (1 - self.ss)) / self.ss
            return 1.0 - self.st * x * x
        return 1.0

    def deck_half(self, s):
        """half width of the weather deck at fraction s"""
        bowf = max(0.0, 1 - s / self.sb) if s < self.sb else 0.0
        return self.B / 2 * self.plan(s) * (1 + self.flare * bowf)

    def zpos(self, s):
        return self.z0 + s * self.L

    def build(self, mb, atlas):
        L, B, D, T = self.L, self.B, self.D, self.T
        n = 34
        S = [(1 - math.cos(math.pi * i / (n - 1))) / 2 for i in range(n)]
        prof = [(1.0, D), (1.0, 0.0), (0.97, -0.30 * T), (0.84, -0.72 * T), (0.46, -T), (0.0, -T)]
        ring_k = [0, 1, 2, 3, 4, 5, 4, 3, 2, 1, 0]
        side = [+1] * 6 + [-1] * 5
        P = []
        for s in S:
            f = self.plan(s)
            bowf = max(0.0, 1 - s / self.sb) if s < self.sb else 0.0
            row = []
            for k, sg in zip(ring_k, side):
                fx, y = prof[k]
                w = B / 2 * f * fx
                if k == 0:
                    w = self.deck_half(s)                        # flared deck edge
                lift = 0.0 if k == 0 else (1 + 0.5 * (-y / T if y < 0 else 0))
                dz = self.rake * (bowf ** 1.5) * (1 - (y + T) / (D + T)) if bowf > 0 else 0.0
                x = sg * w if k < 5 else 0.0
                row.append((x, y, self.zpos(s) + dz))
            P.append(row)
        m = len(ring_k)
        # smooth outward normals from the grid
        N = []
        cy = (D - T) / 2
        for i in range(n):
            row = []
            for k in range(m):
                a = P[min(i + 1, n - 1)][k]
                b = P[max(i - 1, 0)][k]
                c = P[i][min(k + 1, m - 1)]
                d = P[i][max(k - 1, 0)]
                nv = _cross(_sub(a, b), _sub(c, d))
                p = P[i][k]
                out = (p[0], p[1] - cy, 0.0)
                nv = _norm(nv) if _dot(nv, nv) > 1e-10 else _norm(out)
                if _dot(nv, out) < 0:
                    nv = (-nv[0], -nv[1], -nv[2])
                row.append(nv)
            N.append(row)
        # bands: starboard topside k0-1, bottom k1..k5..k9, port topside k9-10
        sw = atlas.swatch('bottom', atlas.liv.bottom)
        bot_uv = lambda: sw
        for i in range(n - 1):
            s0, s1 = S[i], S[i + 1]
            for k in range(m - 1):
                topside = k in (0, 9)
                ids = []
                for ii, s in ((i, s0), (i + 1, s1), (i + 1, s1), (i, s0)):
                    pass
                corners = [(i, k), (i + 1, k), (i + 1, k + 1), (i, k + 1)]
                vids = []
                for (ci, ck) in corners:
                    p, nrm = P[ci][ck], N[ci][ck]
                    if topside:
                        s = S[ci]
                        starb = (k == 0)
                        u = (1 - s) if starb else s
                        vv = 1.0 if ck in (0, 10) else 0.0
                        panel = atlas.p_star if starb else atlas.p_port
                        uv = panel.uv(u, vv)
                    else:
                        uv = bot_uv()
                    vids.append(mb.vert(p, nrm, uv))
                mb.quad_cw(*vids)
        # weather deck
        dk = atlas.swatch('deck', atlas.liv.deck)
        for i in range(n - 1):
            a, b = P[i][0], P[i][10]
            c, d = P[i + 1][10], P[i + 1][0]
            ids = [mb.vert(q, (0, 1, 0), dk) for q in (a, b, c, d)]
            mb.quad_cw(*ids, n=(0, 1, 0))
        # transom
        ctr = (0.0, (D - T) / 2, P[-1][0][2])
        hull_sw = atlas.swatch('hullflat', atlas.liv.hull)
        cid = mb.vert(ctr, (0, 0, 1), hull_sw)
        ring = [mb.vert(P[-1][k], (0, 0, 1), hull_sw) for k in range(m)]
        for k in range(m - 1):
            mb.tri_cw(cid, ring[k], ring[k + 1], n=(0, 0, 1))
        mb.tri_cw(cid, ring[-1], ring[0], n=(0, 0, 1))


# ---------------------------------------------------------------------------------------------------------
# Superstructure helpers
# ---------------------------------------------------------------------------------------------------------
def win_uv(atlas, glass=False, ribbon=False):
    panel = atlas.p_glass if glass else (atlas.p_ribbon if ribbon else atlas.p_win)

    def f(w, h):
        n = max(2, min(28, int(round(w / 1.9))))
        u1 = n / 28.0
        return [panel.uv(0, 0), panel.uv(u1, 0), panel.uv(u1, 1), panel.uv(0, 1)]
    return f


def accommodation(mb, atlas, x0, x1, z0, z1, y0, decks, deck_h=3.0, step=0.0, glass_top=True):
    """Stack of window decks; each deck inset by `step` metres per side as you go up."""
    roof_sw = atlas.swatch('roof', '#d8d8d4')
    y = y0
    for d in range(decks):
        inset = step * d
        top_glass = glass_top and d == decks - 1 and decks > 1
        wu = win_uv(atlas, glass=top_glass)
        mb.box(x0 + inset, x1 - inset, y, y + deck_h, z0 + inset, z1 - inset, side=wu, ends=wu,
               top=roof_sw)
        y += deck_h
    return y


def funnel(mb, atlas, cx, cz, w, l, y0, h):
    """Funnel = plain body in the funnel colour + a square logo section at the top (logo not stretched)."""
    funnel_sw = atlas.swatch('funnel', atlas.liv.funnel)
    dark = atlas.swatch('dark', '#2a2a2e')
    p = atlas.p_logo
    logo = lambda ww, hh: [p.uv(0, 0), p.uv(1, 0), p.uv(1, 1), p.uv(0, 1)]
    ls = min(h, l * 1.05)                                   # logo section is about square on the side faces
    if h - ls > 0.3:
        mb.box(cx - w / 2, cx + w / 2, y0, y0 + h - ls, cz - l / 2, cz + l / 2, side=funnel_sw, ends=funnel_sw, top=funnel_sw)
    mb.box(cx - w / 2, cx + w / 2, y0 + h - ls, y0 + h, cz - l / 2, cz + l / 2, side=logo, ends=funnel_sw, top=dark)


def mast(mb, atlas, x, z, y0, h, w=0.5, col='#cfcfcf'):
    sw = atlas.swatch('mast_' + col, col)
    mb.box(x - w / 2, x + w / 2, y0, y0 + h, z - w / 2, z + w / 2, side=sw, ends=sw, top=sw)


def lifeboat(mb, atlas, x, z, y0, l=8.0, w=2.4, h=2.4):
    sw = atlas.swatch('orange', '#f26b1d')
    mb.box(x - w / 2, x + w / 2, y0, y0 + h, z - l / 2, z + l / 2, side=sw, ends=sw, top=sw)


# ---------------------------------------------------------------------------------------------------------
# Ship kinds
# ---------------------------------------------------------------------------------------------------------
def build_container(mb, atlas, hull, rnd):
    L, B, D = hull.L, hull.B, hull.D
    liv = atlas.liv
    zc = hull.zpos
    # accommodation + funnel aft of the stacks
    sa0, sa1 = 0.715, 0.775
    ax = B * 0.40
    top = accommodation(mb, atlas, -ax / 2, ax / 2, zc(sa0), zc(sa1), D, 7, deck_h=3.0, step=0.0)
    mb.box(-ax / 2 - 1.5, ax / 2 + 1.5, top - 3.0, top, zc(sa0) + 1.0, zc(sa1) - 1.0,   # bridge wings
           side=win_uv(atlas, True), ends=win_uv(atlas, True), top=atlas.swatch('roof', '#d8d8d4'))
    funnel(mb, atlas, 0, zc(0.812), B * 0.17, L * 0.040, D, top - D - 1.0)
    mast(mb, atlas, 0, zc(sa0) + 3, top, 9)
    # container stacks
    rows = max(5, int((B * 0.80) / 2.62))
    bay = 12.9
    z_start, z_end = zc(0.12), zc(0.695)
    nbays = int((z_end - z_start) / bay)
    tiles = len(liv.containers[:12])
    w = 2.46
    for b in range(nbays):
        za = z_start + b * bay + 0.35
        zb = za + 12.2
        # stack hight profile: higher mid-ship, lower toward the bow (so the bridge keeps a line of sight)
        base_h = 5 if b > 1 else 3
        for r in range(rows):
            x0 = (r - rows / 2.0) * 2.62 + 0.08
            avail = hull.deck_half((za - hull.z0) / L)
            if abs(x0) + w > avail - 0.8:
                continue
            h = base_h + rnd.choice([-1, 0, 0, 1])
            if abs(x0) > B * 0.30:
                h -= 1
            h = max(2, h)
            t = rnd.randrange(tiles)
            p = atlas.p_tiles[t]
            side = (lambda ww, hh, p=p: [p.uv(0, 0), p.uv(1, 0), p.uv(1, 1), p.uv(0, 1)])
            top_sw = atlas.swatch('tile%d' % t, liv.containers[t])
            mb.box(x0, x0 + w, D, D + h * 2.6, za, zb, side=side, ends=side, top=top_sw)
    # forward mast / deck gear
    mast(mb, atlas, 0, zc(0.07), D, 8, 0.6)


def build_tanker(mb, atlas, hull, rnd):
    L, B, D = hull.L, hull.B, hull.D
    zc = hull.zpos
    sa0, sa1 = 0.865, 0.935
    ax = B * 0.62
    top = accommodation(mb, atlas, -ax / 2, ax / 2, zc(sa0), zc(sa1), D, 5, deck_h=3.0, step=0.0)
    mb.box(-ax / 2 - 1.2, ax / 2 + 1.2, top - 3.0, top, zc(sa0) + 0.8, zc(sa1) - 0.8,
           side=win_uv(atlas, True), ends=win_uv(atlas, True), top=atlas.swatch('roof', '#d8d8d4'))
    funnel(mb, atlas, 0, zc(sa1) - 1.0, B * 0.15, L * 0.03, top, 9)
    mast(mb, atlas, 0, zc(sa0) + 2, top, 8)
    pipe = atlas.swatch('pipe', '#9aa0a6')
    hatch = atlas.swatch('hatch', '#6f4b3f')
    walk = atlas.swatch('walk', '#c9c9c4')
    # centre pipe rack + walkway from forecastle to the accommodation
    zr0, zr1 = zc(0.12), zc(0.84)
    mb.box(-0.9, 0.9, D, D + 1.4, zr0, zr1, side=pipe, ends=pipe, top=walk)
    # cargo manifold (cross pipes) and tank hatches
    ntank = 5
    for i in range(ntank):
        zz = zr0 + (i + 0.5) * (zr1 - zr0) / ntank
        mb.box(-B * 0.30, B * 0.30, D, D + 0.9, zz - 0.5, zz + 0.5, side=pipe, ends=pipe, top=pipe)
        for sx in (-1, 1):
            mb.box(sx * B * 0.22 - 1.1, sx * B * 0.22 + 1.1, D, D + 1.0, zz - 3.0, zz + 3.0, side=hatch, ends=hatch, top=hatch)
    # forecastle gear + bow mast
    mb.box(-3, 3, D, D + 2.0, zc(0.03), zc(0.07), side=pipe, ends=pipe, top=pipe)
    mast(mb, atlas, 0, zc(0.09), D, 9)
    # manifold cranes
    for sx in (-1, 1):
        mast(mb, atlas, sx * B * 0.34, zc(0.52), D, 5, 0.6, '#dd9b2a')


def build_lng(mb, atlas, hull, rnd):
    L, B, D = hull.L, hull.B, hull.D
    zc = hull.zpos
    sa0, sa1 = 0.885, 0.945
    ax = B * 0.55
    top = accommodation(mb, atlas, -ax / 2, ax / 2, zc(sa0), zc(sa1), D, 6, deck_h=3.0, step=0.0)
    mb.box(-ax / 2 - 1.2, ax / 2 + 1.2, top - 3.0, top, zc(sa0) + 0.8, zc(sa1) - 0.8,
           side=win_uv(atlas, True), ends=win_uv(atlas, True), top=atlas.swatch('roof', '#d8d8d4'))
    funnel(mb, atlas, 0, zc(sa1) - 1.2, B * 0.15, L * 0.03, top, 9)
    mast(mb, atlas, 0, zc(sa0) + 2, top, 8)
    tank = atlas.swatch('tank', atlas.liv.tanks)
    pipe = atlas.swatch('pipe', '#9aa0a6')
    walk = atlas.swatch('walk', '#c9c9c4')
    ntank = 4
    r = B * 0.43
    z_first, z_last = zc(0.12) + r, zc(0.86) - r
    zs = [z_first + i * (z_last - z_first) / (ntank - 1) for i in range(ntank)]
    mb.box(-0.8, 0.8, D, D + 1.6, zc(0.08), zc(0.87), side=pipe, ends=pipe, top=walk)          # pipe rack / walkway
    for z in zs:
        mb.sphere_cap(0, D + 0.15 * r, z, r, tank, lat0=-0.15)
        mb.box(-2.0, 2.0, D + 1.13 * r, D + 1.13 * r + 1.0, z - 2.0, z + 2.0, side=pipe, ends=pipe, top=pipe)  # dome cap
    mast(mb, atlas, 0, zc(0.07), D, 9)


def build_ropax(mb, atlas, hull, rnd):
    L, B, D = hull.L, hull.B, hull.D
    zc = hull.zpos
    roof = atlas.swatch('roof', '#d8d8d4')
    wu, gu = win_uv(atlas), win_uv(atlas, True)
    deckh = 3.1
    # vehicle deck sides continue the hull; passenger decks above
    y = D
    hull_sw = atlas.swatch('hullflat', atlas.liv.hull)
    spec = [(0.200, 0.935, 0.95, 'garage'), (0.215, 0.925, 0.92, 'pax'), (0.30, 0.880, 0.80, 'pax')]
    for (a, b, wf, kind_) in spec:
        half = B / 2 * wf
        if kind_ == 'garage':          # vehicle deck: continues the hull side, no passenger windows
            mb.box(-half, half, y, y + deckh + 0.8, zc(a), zc(b), side=hull_sw, ends=hull_sw, top=roof)
            y += deckh + 0.8
        else:
            mb.box(-half, half, y, y + deckh, zc(a), zc(b), side=wu, ends=wu, top=roof)
            y += deckh
    top_pass = y
    # wheelhouse at the forward end of the top deck
    wh = B * 0.82 / 2
    mb.box(-wh, wh, top_pass, top_pass + 3.0, zc(0.285), zc(0.335), side=gu, ends=gu, top=roof)
    # forward superstructure block
    mb.box(-B * 0.32, B * 0.32, top_pass, top_pass + 3.0, zc(0.335), zc(0.55), side=wu, ends=wu, top=roof)
    funnel(mb, atlas, 0, zc(0.70), B * 0.20, L * 0.07, top_pass, 9)
    funnel(mb, atlas, 0, zc(0.80), B * 0.20, L * 0.07, top_pass, 7)
    mast(mb, atlas, 0, zc(0.31), top_pass + 3.0, 8)
    for sx in (-1, 1):                                              # lifeboats along the second deck
        for zz in (0.40, 0.52, 0.64, 0.76):
            lifeboat(mb, atlas, sx * (B * 0.46 + 1.0), zc(zz), D + deckh + 1.0)
    mast(mb, atlas, 0, zc(0.10), D, 7, 0.6)


def funnel_banded(mb, atlas, cx, cz, w, l, y0, h, cap=0.24):
    """Funnel in the company colour with a contrasting cap (contrasting funnel cap)."""
    body = atlas.swatch('funnel', atlas.liv.funnel)
    band = atlas.swatch('funnel_band', atlas.liv.funnel_band)
    dark = atlas.swatch('dark', '#2a2a2e')
    hc = h * cap
    mb.box(cx - w / 2, cx + w / 2, y0, y0 + h - hc, cz - l / 2, cz + l / 2, side=body, ends=body, top=body)
    mb.box(cx - w / 2 * 0.97, cx + w / 2 * 0.97, y0 + h - hc, y0 + h, cz - l / 2 * 0.97, cz + l / 2 * 0.97,
           side=band, ends=band, top=dark)


def build_cruise(mb, atlas, hull, rnd):
    L, B, D = hull.L, hull.B, hull.D
    zc = hull.zpos
    dz = DESIGNS.get(atlas.liv.design)
    k = (L / dz['length']) if dz else 1.0
    if dz:
        n, w0, w1 = dz['decks'], dz['w0'], dz['w1']
        fwd0, fwd1, aft0, aft1 = dz['fwd0'], dz['fwd1'], dz['aft0'], dz['aft1']
        f_s, f_w, f_l, f_top, bdeck = dz['funnel_s'], dz['funnel_w'] * k, dz['funnel_l'] * k, dz['funnel_top'] * k, dz['bridge_deck']
    else:
        n = int(max(7, min(11, L / 30)))
        w0, w1, fwd0, fwd1, aft0, aft1 = 0.97, 0.52, 0.18, 0.285, 0.945, 0.71
        f_s, f_w, f_l, f_top, bdeck = 0.60, B * 0.30, L * 0.060, D + 3.1 * n + 14, max(3, n - 4)
    roof = atlas.swatch('roof', '#d8d8d4')
    wu, gu = win_uv(atlas, ribbon=True), win_uv(atlas, True)
    dh = 3.1
    slabs = []
    for i in range(n):
        t = i / float(max(1, n - 1))
        s0 = fwd0 + (fwd1 - fwd0) * (t ** 1.7)
        s1 = aft0 + (aft1 - aft0) * (t ** 2.1)
        w = w0 + (w1 - w0) * (t ** 2.2)
        w = min(w, hull.plan(min(1.0, s1)) * 0.98)
        half = B / 2 * w
        y = D + i * dh
        mb.box(-half, half, y, y + dh, zc(s0), zc(s1), side=wu, ends=wu, top=roof)
        slabs.append((s0, s1, half, y))
    # bridge with wings (glass) across the front of one deck
    s0, s1, half, y = slabs[min(bdeck, n - 1)]
    mb.box(-(half + 1.6), half + 1.6, y, y + dh, zc(s0) - L * 0.006, zc(s0) + L * 0.028, side=gu, ends=gu, top=roof)
    # lifeboats / tenders along both sides of the fourth deck
    bs0, bs1, bhalf, by = slabs[min(3, n - 1)]
    zz = zc(max(bs0 + 0.05, 0.30))
    count = int((zc(min(bs1 - 0.08, 0.84)) - zz) / (L * 0.048))
    for sx in (-1, 1):
        for j in range(max(2, count)):
            lifeboat(mb, atlas, sx * (bhalf + 0.9), zz + j * L * 0.048, by + 0.25, l=min(9.0, L * 0.026), w=2.4, h=2.5)
    # funnel (contrasting funnel cap) standing on the upper decks
    fb = max(0, n - 4)
    fy = slabs[fb][3]
    fh = max(8.0, f_top - fy)
    visible = max(4.0, f_top - (D + n * dh))                      # funnel height showing above the top deck
    funnel_banded(mb, atlas, 0, zc(f_s), f_w, f_l, fy, fh, cap=min(0.4, max(0.08, 0.30 * visible / fh)))
    # masts: forward mast on the bridge deck, radar mast on the top deck
    top_s0, top_s1, top_half, top_y = slabs[-1]
    mast(mb, atlas, 0, zc(slabs[min(bdeck, n - 1)][0]) + L * 0.012, slabs[min(bdeck, n - 1)][3] + dh, 12, 0.7)
    mast(mb, atlas, 0, zc((top_s0 + top_s1) / 2 - 0.05), top_y + dh, 9, 0.6)
    mast(mb, atlas, 0, zc(0.07), D, 8, 0.6)                                  # forecastle mast


BUILDERS = {'container': build_container, 'tanker': build_tanker, 'lng': build_lng, 'ropax': build_ropax,
            'cruise': build_cruise}


# ---------------------------------------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------------------------------------
def default_spec(kind, preset=None):
    k = KINDS[kind]
    liv = PRESETS[kind][preset] if preset else list(PRESETS[kind].values())[0]
    return dict(kind=kind, length=float(k['length']), livery=replace(liv, containers=list(liv.containers)),
                origin='bow', seed=1)


def generate(kind, length, livery, origin='bow', seed=1, texture_name='ship.png', st_type=None):
    """-> (obj_text, atlas PIL image, info dict)"""
    k = KINDS[kind]
    L = float(length)
    B, D, T = L * k['beam'], L * k['free'], L * k['draught']
    dz = DESIGNS.get(livery.design)
    if dz:                                                  # real dimensions of the named class, scaled to the length
        sc = L / dz['length']
        B, D, T = dz['beam'] * sc, dz['free'] * sc, dz['draught'] * sc
    hull_h = int(max(44, min(150, round(ATLAS * D / L))))
    atlas = Atlas(livery, hull_h)
    mb = MB()
    z0 = 0.0 if origin == 'bow' else -L / 2
    hull = Hull(kind, L, B, D, T, z0)
    rnd = random.Random(seed)
    hull.build(mb, atlas)
    BUILDERS[kind](mb, atlas, hull, rnd)
    img = atlas.finish()
    obj = mb.to_obj(texture_name, ['Generated by SeaTraffic Route Studio', 'SEATRAFFIC_TYPE %s' % (st_type or k['st_type'])])
    info = dict(length=L, beam=B, freeboard=D, draught=T, triangles=len(mb.idx) // 3, vertices=len(mb.v),
                st_type=k['st_type'])
    return obj, img, info


def safe(text):
    return re.sub(r'[^\w\-]+', '_', text).strip('_') or 'ship'


def write(kind, length, livery, folder, origin='bow', seed=1, basename=None, st_type=None):
    """Write <base>.obj and <base>.png into folder. -> (obj_path, png_path, info)"""
    os.makedirs(folder, exist_ok=True)
    base = basename or safe('_'.join(p for p in (livery.name, kind, livery.ship_name) if p))
    obj, img, info = generate(kind, length, livery, origin, seed, base + '.png', st_type)
    op, pp = os.path.join(folder, base + '.obj'), os.path.join(folder, base + '.png')
    with open(op, 'w', encoding='utf-8', newline='\n') as f:
        f.write(obj)
    img.save(pp, 'PNG')
    return op, pp, info
