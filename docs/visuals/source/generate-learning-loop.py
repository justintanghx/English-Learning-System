#!/usr/bin/env python3
"""Generate the README learning-loop illustration. Requires Pillow; no network.

This is a conceptual illustration, not a learner dashboard or progress report.
Run from any working directory. Optional first argument: a TrueType font folder.
The checked-in GIF is the deliverable; Pillow is not a teaching dependency.
"""
from pathlib import Path
import math
import sys
from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parents[1]
FONTS = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("/usr/share/fonts/truetype/dejavu")
SCALE = 2
WIDTH, HEIGHT = 1200, 440
FRAMES = 60
FRAME_MS = 100
NAVY = (8, 23, 37)
CYAN = (94, 229, 217)
ICE = (233, 245, 250)

def font(size, bold=False, mono=False):
    name = "DejaVuSansMono.ttf" if mono else ("DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf")
    return ImageFont.truetype(str(FONTS / name), size * SCALE)

def xy(p):
    return tuple(round(v * SCALE) for v in p)

def text(draw, p, value, size, color, bold=False, mono=False, anchor=None):
    draw.text(xy(p), value, font=font(size, bold, mono), fill=color, anchor=anchor)

def line(draw, points, color, width=1):
    draw.line([xy(p) for p in points], fill=color, width=round(width*SCALE), joint="curve")

def circle(draw, cx, cy, radius, fill=None, outline=None, width=1):
    draw.ellipse(xy((cx-radius,cy-radius,cx+radius,cy+radius)), fill=fill, outline=outline, width=round(width*SCALE))

def rounded(draw, rect, radius, fill, outline=None):
    draw.rounded_rectangle(xy(rect), radius=radius*SCALE, fill=fill, outline=outline, width=SCALE)

def point(angle, radius=141):
    return (888 + radius*math.cos(angle), 224 + radius*math.sin(angle))

def make_frame(k):
    im = Image.new("RGB", (WIDTH*SCALE, HEIGHT*SCALE), NAVY)
    d = ImageDraw.Draw(im)
    # Restrained architectural grid and a fixed, quiet editorial area.
    for y in range(24,HEIGHT,32):
        line(d, [(600,y),(WIDTH-24,y)], (13,33,48))
    for x in range(600,WIDTH,32):
        line(d, [(x,24),(x,HEIGHT-24)], (13,33,48))
    rounded(d, (1,1,1198,438), 20, None, (29,56,72))
    text(d,(56,42),"THE LEARNING LOOP",13,(108,161,184),mono=True)
    text(d,(53,92),"Learn.",52,ICE,bold=True)
    text(d,(53,157),"Recall.",52,ICE,bold=True)
    text(d,(53,222),"Use.",52,CYAN,bold=True)
    line(d,[(58,308),(505,308)],(40,66,83))
    text(d,(57,331),"Every session builds on the last.",20,(162,190,208))
    text(d,(57,385),"CONCEPT VISUAL / NOT LEARNER DATA",10,(91,125,146),mono=True)
    line(d,[(568,53),(568,389)],(28,54,71))
    # Five stable learning stages, connected by an animated signal.
    circle(d,888,224,141,outline=(44,82,101))
    circle(d,888,224,116,outline=(25,55,72))
    circle(d,888,224,76,fill=(12,33,48),outline=(44,83,102))
    circle(d,888,224,66,outline=(28,59,76))
    text(d,(888,211),"CONTINUE",16,ICE,bold=True,anchor="mm")
    text(d,(888,240),"ONE SYSTEM",10,(116,156,177),mono=True,anchor="mm")
    labels=["GOAL","ASSESS","PRACTICE","REVIEW","TRANSFER"]
    angles=[-math.pi/2+i*2*math.pi/5 for i in range(5)]
    phase=-math.pi/2+k*2*math.pi/FRAMES
    for i,a in enumerate(angles):
        px,py=point(a)
        line(d,[(888+78*math.cos(a),224+78*math.sin(a)),(px,py)],(32,64,82))
        distance=abs((phase-a+math.pi)%(2*math.pi)-math.pi)
        intensity=max(0,1-distance/.72)
        border=tuple(round((1-intensity)*a+intensity*b) for a,b in zip((61,106,127),CYAN))
        circle(d,px,py,17,fill=(12,34,49),outline=border,width=1.5)
        circle(d,px,py,4,fill=border)
        lx,ly=point(a,185)
        text(d,(lx,ly),labels[i],12,(176,203,219),mono=True,anchor="mm")
    # Continuous moving point with a soft graduated trail, no flashing.
    for j in range(19,0,-1):
        a=phase-j*.017
        px,py=point(a)
        weight=(20-j)/20
        color=tuple(round(b+(c-b)*weight*.8) for b,c in zip((32,65,83),CYAN))
        circle(d,px,py,1.6+weight*.8,fill=color)
    px,py=point(phase)
    circle(d,px,py,7,fill=(23,78,86))
    circle(d,px,py,4,fill=(174,255,239))
    # Small side ticks make the graphic feel precise without invented metrics.
    for a in range(0,360,15):
        angle=math.radians(a)
        pa=point(angle,164)
        pb=point(angle,168 if a%45==0 else 166)
        line(d,[pa,pb],(43,77,95))
    return im.resize((WIDTH,HEIGHT),Image.Resampling.LANCZOS)

images=[make_frame(i) for i in range(FRAMES)]
images[0].save(HERE / "learning-loop-still.png", optimize=True)
# One palette across the entire loop prevents color flicker and reduces size.
palette=images[0].quantize(colors=96,method=Image.Quantize.MEDIANCUT,dither=Image.Dither.NONE)
indexed=[img.quantize(palette=palette,dither=Image.Dither.NONE) for img in images]
indexed[0].save(HERE / "learning-loop.gif",save_all=True,append_images=indexed[1:],duration=FRAME_MS,loop=0,optimize=True,disposal=1)
with Image.open(HERE / "learning-loop.gif") as result:
    assert result.n_frames == FRAMES
    assert result.info.get("loop") == 0
    print({"frames":result.n_frames,"duration_ms":FRAMES*FRAME_MS,"size":result.size,"bytes":(HERE/"learning-loop.gif").stat().st_size})
