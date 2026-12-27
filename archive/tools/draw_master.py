"""master.png -> code -> video.  pip install pycairo  (ffmpeg needed)
python draw_master.py             -> master_code.mp4
python draw_master.py still 3.0   -> still.png
"""
import math, random, subprocess, sys
import cairo

W, H, FPS, SEC = 1080, 1920, 30, 8
BW, BH = 819, 1456          # coordinates measured on master.png
INK = "#232033"

def rgb(h, a=1.0):
    return tuple(int(h[i:i+2], 16) / 255 for i in (1, 3, 5)) + (a,)

def grad(c, x0, y0, x1, y1, stops):
    g = cairo.LinearGradient(x0, y0, x1, y1)
    for p, col in stops:
        g.add_color_stop_rgba(p, *rgb(col))
    c.set_source(g)

def poly(c, pts):
    c.move_to(*pts[0])
    for p in pts[1:]:
        c.line_to(*p)

def blob(c, x, y, rx, ry, seed):
    r = random.Random(seed)
    p = [(x + math.cos(i*math.tau/8)*rx*r.uniform(.9, 1.08),
          y + math.sin(i*math.tau/8)*ry*r.uniform(.9, 1.08)) for i in range(8)]
    c.move_to(*p[0])
    for i in range(8):
        a, b, d, e = p[i-1], p[i], p[(i+1) % 8], p[(i+2) % 8]
        c.curve_to(b[0]+(d[0]-a[0])/6, b[1]+(d[1]-a[1])/6,
                   d[0]-(e[0]-b[0])/6, d[1]-(e[1]-b[1])/6, *d)
    c.close_path()

def outlined(c, color, line=3):
    c.set_source_rgba(*rgb(color)); c.fill_preserve()
    c.set_source_rgba(*rgb(INK)); c.set_line_width(line); c.stroke()

def limb(c, pts, width, fill):
    c.set_line_cap(cairo.LINE_CAP_ROUND); c.set_line_join(cairo.LINE_JOIN_ROUND)
    for col, w in ((INK, width+6), (fill, width)):
        poly(c, pts); c.set_source_rgba(*rgb(col)); c.set_line_width(w); c.stroke()

def sky(c, t):
    grad(c, 0, 0, 0, 915, [(0, "#475f9c"), (.3, "#809fd0"), (.55, "#b9c6e4"),
                           (.72, "#e8d5da"), (1, "#f6e9c6")])
    c.rectangle(0, 0, BW, 920); c.fill()
    sun = cairo.RadialGradient(610, 760, 20, 610, 760, 220)
    for p, a in ((0, 1), (.4, .75 + .05*math.sin(t*1.5)), (1, 0)):
        sun.add_color_stop_rgba(p, 1, .99, .93, a)
    c.set_source(sun); c.rectangle(0, 500, BW, 420); c.fill()
    for x, y, rx, ry, v in ((302, 227, 260, 18, 9), (410, 331, 420, 20, -6), (150, 570, 235, 13, 12)):
        c.save(); c.translate(x + v*t, y); c.scale(rx, ry)
        c.arc(0, 0, 1, 0, math.tau); c.restore()
        c.set_source_rgba(1, 1, 1, .2); c.fill()
    c.set_source_rgba(1, 1, 1, .35); c.set_line_width(2)
    x = 258 + 14*t
    c.move_to(x+80, 118); c.curve_to(x+20, 135, x-15, 120, x-4, 98)
    c.curve_to(x+5, 82, x+35, 95, x+15, 108); c.stroke()
    for base, col in ((0, "#9ca0c2"), (14, "#8489ae")):
        poly(c, [(0, 915), (0, 905+base/2), (90, 885+base), (200, 898), (250, 875+base),
                 (300, 890), (370, 868+base), (450, 888+base), (560, 908), (640, 893+base),
                 (720, 915), (800, 898+base/2), (BW, 902), (BW, 915)])
        c.set_source_rgba(*rgb(col, .75)); c.fill()

def ground(c):
    grad(c, 0, 940, 0, BH, [(0, "#70493f"), (1, "#2f232f")])
    c.rectangle(0, 915, BW, BH-915); c.fill()
    c.set_source_rgba(*rgb("#2e1f2a", .6)); c.set_line_width(3)
    for y in (1000, 1195, 1420):
        c.move_to(0, y)
        c.curve_to(200, y-30, 450, y+45, 620, y+5)
        c.curve_to(700, y-12, 770, y, BW, y+8); c.stroke()
    rocks = [(62,1088,39,29),(206,1181,49,36),(437,1060,30,20),(551,1154,65,44),(792,1105,42,40),
             (383,1303,73,52),(700,1335,88,64),(55,1392,48,37),(270,1462,70,20),(47,965,9,7),
             (133,1014,14,11),(276,965,7,6),(203,1088,9,7),(687,973,15,11),(716,990,12,10),
             (727,1009,13,10),(382,1296,10,8),(606,1364,9,7),(24,1089,9,8),(22,1381,9,8)]
    for i, (x, y, rx, ry) in enumerate(rocks):
        blob(c, x, y, rx, ry, i)
        grad(c, x+rx, y-ry, x-rx, y+ry, [(0, "#6b6173"), (1, "#3d3547")])
        c.fill_preserve(); c.set_source_rgba(*rgb(INK)); c.set_line_width(2.5); c.stroke()
    r = random.Random(7)
    poly(c, [(0, 915), (BW, 915)] + [(x, 942 + r.uniform(-6, 6)) for x in range(BW, -20, -20)])
    c.close_path()
    grad(c, 0, 915, 0, 945, [(0, "#4f9a55"), (1, "#24613a")])
    c.fill_preserve(); c.set_source_rgba(*rgb(INK)); c.set_line_width(3); c.stroke()

def foliage(c, x, y, rx, ry, seed, dark, light, sway):
    r = random.Random(seed)
    for i in range(520):
        a, d = r.uniform(0, math.tau), math.sqrt(r.random())
        px = x + math.cos(a)*d*rx + sway*(1 - math.sin(a)*d)
        py = y + math.sin(a)*d*ry
        mix = max(0, min(1, .5 - math.sin(a)*d*.6 + r.uniform(-.3, .3)))
        lo, hi = rgb(dark), rgb(light)
        c.save(); c.translate(px, py); c.rotate(r.uniform(0, math.pi)); c.scale(9, 5)
        c.arc(0, 0, 1, 0, math.tau); c.restore()
        c.set_source_rgb(*[lo[k] + (hi[k]-lo[k])*mix for k in range(3)]); c.fill()

def pampered(c, t):
    for end in ((118, 964), (132, 956), (152, 966), (165, 958)):
        limb(c, [(141, 932), ((141+end[0])/2, 946), end], 4, "#b9a28c")
    limb(c, [(141, 930), (141, 850)], 11, "#c49a78")
    foliage(c, 142, 812, 46, 70, 3, "#3f8a45", "#a9d879", 1.5*math.sin(t*1.3))

def dome(c, t):
    def shape():
        c.move_to(75, 920); c.line_to(75, 800)
        c.curve_to(75, 704, 208, 704, 208, 800); c.line_to(208, 920)
    shape(); c.set_source_rgba(1, 1, 1, .13); c.fill_preserve()
    c.set_source_rgba(1, 1, 1, .85); c.set_line_width(3); c.stroke()
    c.set_line_width(6); c.set_source_rgba(1, 1, 1, .45)
    c.move_to(86, 900); c.line_to(86, 800); c.curve_to(88, 765, 100, 750, 118, 740); c.stroke()
    for w, col in ((9, INK), (5, "#d9b766")):
        c.save(); c.translate(141, 920); c.scale(68, 16); c.arc(0, 0, 1, 0, math.tau); c.restore()
        c.set_source_rgba(*rgb(col)); c.set_line_width(w); c.stroke()
    c.arc(141, 716, 12, 0, math.tau); outlined(c, "#d3ac55")
    k = max(0, math.sin(t*3))
    c.set_source_rgba(1, 1, 1, k); c.set_line_width(2.5)
    for dx, dy in ((20, 0), (0, 22)):
        c.move_to(116-dx*k, 776-dy*k); c.line_to(116+dx*k, 776+dy*k); c.stroke()

def stickman(c, t):
    rub = math.sin(t*4.2); bob = 3*math.sin(t*4.2 - .8)
    hip = (283, 800 + bob*.4); neck = (228 + rub*2, 718 + bob)
    hand1 = (162 + 5*rub, 731 + 6*math.cos(t*4.2))
    hand2 = (193 + 5*rub, 785 - 4*rub)
    white = "#eceefa"
    limb(c, [hip, (241, 857), (254, 908)], 14, "#c9cce6")
    limb(c, [neck, (205, 760+bob), hand1], 14, "#c9cce6")
    limb(c, [(250, 912), (274, 912)], 14, "#c9cce6")
    limb(c, [neck, (262, 752+bob*.7), hip], 20, white)
    limb(c, [hip, (271, 860), (295, 908)], 15, white)
    limb(c, [(295, 912), (316, 912)], 15, white)
    c.save(); c.translate(198, 791); c.rotate(.12*rub)
    c.rectangle(-17, -13, 34, 26); outlined(c, "#8d5b3d"); c.restore()
    limb(c, [neck, (246, 776+bob), hand2], 14, white)
    c.arc(210 + rub*3, 691 + bob, 26, 0, math.tau)
    grad(c, 195, 670, 232, 715, [(0, "#ffffff"), (1, "#cdd2ee")])
    c.fill_preserve(); c.set_source_rgba(*rgb(INK)); c.set_line_width(3.5); c.stroke()

def wild_tree(c, t):
    grow = min(1, .3 + t/6)
    wind = 5*math.sin(t*2.2) + 2*math.sin(t*5.1)
    roots = [[(640,915),(605,918),(560,926)], [(648,920),(672,945),(702,956)],
             [(636,935),(628,1000),(600,1042)], [(643,940),(645,1010),(647,1082)],
             [(652,935),(668,990),(688,1042)]]
    for pts in roots:
        a, b, d = pts
        ease = lambda p, q, k: (p[0]+(q[0]-p[0])*k, p[1]+(q[1]-p[1])*k)
        path = [ease(ease(a, b, u), ease(b, d, u), u) for u in [grow*i/12 for i in range(13)]]
        limb(c, path, 8, "#9a6d57")
    limb(c, [(641,935),(648,905),(643,880),(627+wind*.6,855),(612+wind,835)], 19, "#9a6d57")
    foliage(c, 600, 855, 45, 35, 11, "#24594a", "#62a56a", wind)
    foliage(c, 625, 828, 40, 30, 12, "#24594a", "#6fb574", wind)

def render(t):
    surf = cairo.ImageSurface(cairo.FORMAT_RGB24, W, H)
    c = cairo.Context(surf)
    c.scale(W/BW, H/BH)
    for f in (sky,):
        f(c, t)
    ground(c); pampered(c, t); stickman(c, t); dome(c, t); wild_tree(c, t)
    r = random.Random(5)
    for _ in range(14):     # drifting leaves
        x = (r.uniform(0, BW) + t*r.uniform(40, 100)) % (BW+40) - 20
        y = r.uniform(500, 880) + 14*math.sin(t*2 + r.random()*6)
        c.save(); c.translate(x, y); c.rotate(t*r.uniform(1, 3)); c.scale(7, 3.5)
        c.arc(0, 0, 1, 0, math.tau); c.restore()
        c.set_source_rgba(*rgb("#6da85e", .8)); c.fill()
    surf.flush()
    return surf

def main():
    if sys.argv[1:2] == ["still"]:
        render(float(sys.argv[2])).write_to_png("still.png"); return
    p = subprocess.Popen(["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "bgr0",
        "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-crf", "18",
        "-pix_fmt", "yuv420p", "master_code.mp4"], stdin=subprocess.PIPE)
    for n in range(FPS*SEC):
        p.stdin.write(bytes(render(n/FPS).get_data()))
    p.stdin.close(); p.wait()

if __name__ == "__main__":
    main()
