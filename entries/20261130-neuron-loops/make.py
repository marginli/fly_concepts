#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""神經元迴路畫板：產生第一批畫面（門檻 150、含感覺神經元、8 節點的全部 6 個迴路）。之後要畫別的迴路用 draw_loop.py（說明見其開頭）。"""
import os, subprocess, sys
HERE = os.path.dirname(os.path.abspath(__file__))
subprocess.run([sys.executable, os.path.join(HERE, "draw_loop.py"), "--thr", "150", "--k", "8", "--sensory", "--kmax", "10", "--all"], check=True)
