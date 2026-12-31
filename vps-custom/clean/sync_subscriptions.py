#!/usr/bin/env python3
"""Sync subscription files from measured slot egress.

Node names are generated from each slot's measured exit country
(flag emoji pinned to that country), slot entrances/ports stay fixed,
and the coordinator runs this after every watchdog inspection round.
Implementation lives in gen-clean-sub.py (kept for compatibility).
"""
import os, subprocess, sys
try:
    sys.exit(subprocess.run([sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), "gen-clean-sub.py")], timeout=120).returncode)
except subprocess.TimeoutExpired:
    print("gen-clean-sub timeout", file=sys.stderr); sys.exit(1)
