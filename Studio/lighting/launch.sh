#!/usr/bin/env bash
set -e
cd "$(dirname "$0")"
python -c 'import tkinter, PIL, numpy'
python manager.py --catalogue "$HOME/X-Plane 12/Resources/plugins/SeaTraffic"
