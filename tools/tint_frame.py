"""Recolour the whole frame art with a colour ramp by brightness (PoE1's steel-blue).

    py tools/tint_frame.py <source assets dir> <output dir> blue
"""
import sys, os, numpy as np
from PIL import Image
src, dst, name = sys.argv[1], sys.argv[2], sys.argv[3]
RAMPS = {
 "blue": [(0,(0,0,0)),(0.18,(12,24,36)),(0.45,(44,86,120)),(0.75,(128,172,204)),(1,(222,236,246))],
 "redgold": [(0,(0,0,0)),(0.2,(48,10,10)),(0.42,(128,34,24)),(0.7,(208,150,62)),(1,(246,226,160))],
}
ramp = RAMPS[name]
xs = np.array([p for p,_ in ramp]); cs = np.array([c for _,c in ramp], float)
os.makedirs(dst, exist_ok=True)
for f in os.listdir(src):
    p = os.path.join(src, f)
    if not f.endswith(".png"):
        if os.path.isfile(p): open(os.path.join(dst,f),"wb").write(open(p,"rb").read())
        continue
    a = np.array(Image.open(p).convert("RGBA")).astype(float)
    lum = (0.299*a[...,0]+0.587*a[...,1]+0.114*a[...,2])/255
    lum = np.clip(lum*1.15, 0, 1)
    out = np.stack([np.interp(lum, xs, cs[:,i]) for i in range(3)], -1)
    o = np.concatenate([out, a[...,3:]], -1).round().astype(np.uint8)
    key = (o[...,:3]==[3,2,1]).all(-1) & (o[...,3]>0); o[key,:3]=[4,3,2]
    Image.fromarray(o).save(os.path.join(dst,f))
