#!/usr/bin/env python3
"""SLAM 지도를 시험장(arena.json) 좌표에 맞춘다.
지도를 만들기 시작할 때 핑키가 시험장 (sx, sy)에서 +x 방향을 보고 있었다면,
지도 yaml 의 origin 에 (sx, sy)를 더하면 지도 좌표 = 시험장 좌표가 된다.
  python3 align_map.py ~/pinky_demo/arena_map.yaml 0.64 0.89
"""
import re
import sys

path, sx, sy = sys.argv[1], float(sys.argv[2]), float(sys.argv[3])
text = open(path).read()
m = re.search(r'origin:\s*\[\s*([-\d.eE]+)\s*,\s*([-\d.eE]+)\s*,\s*([-\d.eE]+)\s*\]', text)
ox, oy, oz = (float(v) for v in m.groups())
new = f'origin: [{ox + sx:.3f}, {oy + sy:.3f}, {oz}]'
open(path, 'w').write(text[:m.start()] + new + text[m.end():])
print(f'origin [{ox:.3f}, {oy:.3f}] -> [{ox + sx:.3f}, {oy + sy:.3f}]  (시작 위치 {sx}, {sy})')
