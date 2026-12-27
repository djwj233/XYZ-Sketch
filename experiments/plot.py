"""Draw compact SVG charts from the included CSVs using Python's standard library."""
import argparse
import csv
import math
from html import escape
from pathlib import Path

HERE = Path(__file__).resolve().parent
COLORS = ["#113E43", "#2470B5", "#C44D10", "#007F64", "#A23877", "#78551E"]
DASH = ["", "9 4", "5 4 1 4", "2 4", "10 3 2 3", "3 3"]
METHODS = ["XYZ", "IBLT", "IBLT+SC", "MiniSketch", "CPISync", "Rateless IBLT"]


def rows(name):
    with (HERE / "data" / (name + ".csv")).open(encoding="utf8") as f:
        return list(csv.DictReader(f))


def text(x, y, s, size=14, anchor="middle", bold=False, fill="#354858"):
    return (f'<text x="{x:g}" y="{y:g}" text-anchor="{anchor}" font-size="{size}" '
            f'font-weight="{600 if bold else 400}" fill="{fill}">{escape(str(s))}</text>')


def line(x1,y1,x2,y2,color="#D9E4E9",weight=1,dash=""):
    return (f'<line x1="{x1:g}" y1="{y1:g}" x2="{x2:g}" y2="{y2:g}" '
            f'stroke="{color}" stroke-width="{weight}" stroke-dasharray="{dash or "none"}"/>')


def marker(i, x, y, label="", rad=4):
    r = rad
    shapes = [f'<circle r="{r:g}"', f'<rect x="{-r:g}" y="{-r:g}" width="{2*r:g}" height="{2*r:g}"',
              f'<path d="M0 {-r*1.3:g} L{r*1.2:g} {r:g} H{-r*1.2:g} Z"',
              f'<path d="M0 {r*1.3:g} L{r*1.2:g} {-r:g} H{-r*1.2:g} Z"',
              f'<path d="M0 {-1.4*r:g} L{r:g} 0 L0 {1.4*r:g} L{-r:g} 0 Z"',
              f'<path d="M{-r:g} {-r:g} L{r:g} {r:g} M{-r:g} {r:g} L{r:g} {-r:g}"']
    style = 'fill="none" stroke-width="2"' if i == 5 else f'fill="{COLORS[i]}"'
    return (f'{shapes[i]} transform="translate({x:g} {y:g})" {style} stroke="{COLORS[i]}">'
            f'<title>{escape(label)}</title>' + ("</circle>" if i==0 else "</rect>" if i==1 else "</path>"))


def canvas(title, width, height, body):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
            f'viewBox="0 0 {width} {height}" role="img" font-family="Arial, Helvetica, sans-serif">'
            f'<title>{escape(title)}</title><rect width="100%" height="100%" fill="#fff"/>\n'
            + "\n".join(body) + "\n</svg>\n")


def plots(name, records, groups, series_key, xfield, xlabel, xticks, panels, xmode="linear"):
    width = 1200
    parts = []
    gap = 172
    for i, label in enumerate(groups):
        x = (width - len(groups)*gap)/2 + i*gap
        parts += [line(x,28,x+32,28,COLORS[i],2.8,DASH[i]),marker(i,x+16,28),text(x+41,34,label,17,"start")]
    for j, (label, field, yticks, scale, ymode) in enumerate(panels):
        stride = width / len(panels)
        left, right = stride*j+62, stride*(j+1)-32
        top, bottom = 95, 329
        tf = math.log10 if ymode == "log" else float
        ymin, ymax = tf(yticks[0]), tf(yticks[-1])
        def y(value):
            return bottom - (tf(value)-ymin)/(ymax-ymin)*(bottom-top)
        def x(value):
            g = xticks.index if xmode == "category" else math.log10 if xmode == "log" else float
            return left + (g(value)-g(xticks[0]))/(g(xticks[-1])-g(xticks[0]))*(right-left)
        def tick(v):
            if v >= 1000:
                return f"{v/1000:g}k" if v < 1000000 else f"{v/1000000:g}M"
            return str(v)
        parts.append(text(left,73,label,18,"start",True,"#132E45"))
        for val in yticks:
            parts += [line(left,y(val),right,y(val)),text(left-9,y(val)+5,tick(val),14,"end")]
        for val in xticks:
            parts += [line(x(val),bottom,x(val),bottom+5,"#718594"),
                      text(x(val),bottom+24,tick(val))]
        parts += [line(left,top,left,bottom,"#718594"),line(left,bottom,right,bottom,"#718594"),
                  text((left+right)/2,384,xlabel,16)]
        for i, (label, key) in reversed(list(enumerate(groups.items()))):
            rr = sorted([q for q in records if q[series_key] == key],key=lambda q: float(q[xfield]))
            pts = [(x(float(q[xfield])),y(float(q[field])*scale),q) for q in rr]
            point_string = " ".join(f"{a:.3f},{b:.3f}" for a,b,q in pts)
            parts.append(f'<polyline points="{point_string}" fill="none" stroke="{COLORS[i]}" '
                         f'stroke-width="2.8" stroke-dasharray="{DASH[i] or "none"}"/>')
            for a,b,q in pts:
                if ymode == "range":
                    for suffix in ("_min", "_max"):
                        edge = y(float(q[field+suffix])*scale)
                        parts += [line(a,b,a,edge,COLORS[i],1.2),line(a-3,edge,a+3,edge,COLORS[i],1.2)]
                tip = f'{label}, {xfield} = {q[xfield]}, {field} = {float(q[field]):.6g}'
                parts.append(marker(i,a,b,tip,2.9 if len(rr)>15 else 4))
    return canvas(name, width, 405, parts)


def heatmaps():
    body = []
    data = rows("peeling")
    for j, cells in enumerate([596, 621, 1948, 18155, 18940]):
        col, row = ((j, 0) if j < 3 else (j-3, 1))
        x0, y0 = 59+388*col, 66+354*row
        rr = [p for p in data if int(p["M"]) == cells]
        az = sorted({float(p["a"]) for p in rr})
        zz = sorted({int(p["z"]) for p in rr}, reverse=True)
        body.append(text(x0,y0-25,f'd = {int(rr[0]["d"]):,}   /   M = {cells:,}',18,'start',True))
        for l, av in enumerate(az):
            body.append(text(x0+44*l+21, y0+265, f"{av:.2f}",14))
        for l, zv in enumerate(zz):
            body.append(text(x0-12, y0+35*l+22, zv,14,"end"))
        for p in rr:
            px, py = x0+44*az.index(float(p["a"])), y0+35*zz.index(int(p["z"]))
            t = float(p["success_rate"])
            color = "#" + "".join(f"{round(v*(1-t)+u*t):02x}" for v,u in zip((242,247,250),(15,77,106)))
            body.append(f'<rect x="{px}" y="{py}" width="43" height="34" fill="{color}"/>')
            body.append(text(px+21,py+22,p["successes"],15,fill="white" if t>.56 else "#223654"))
            if p["heuristic"] == "1":
                body.append(f'<rect x="{px+1}" y="{py+1}" width="41" height="32" '
                            'fill="none" stroke="#E48210" stroke-width="3"/>')
    body.extend([text(849,480,"Peeling success",21,"start",True),
                 text(849,522,"Each cell shows successes in 100 trials.",16,"start"),
                 text(849,558,"Columns vary a. Rows vary z.",16,"start"),
                 text(849,594,"The box marks the heuristic setting.",16,"start")])
    return canvas("Idealized peeling at five table sizes",1200,710,body)


def breakdown():
    body = []
    parts = [("Data", "data_bits"), ("Counter + metadata", "counter_bits"), ("Checksum", "checksum_bits")]
    for i,(key,_) in enumerate(parts):
        body.extend([line(208+290*i,27,235+290*i,27,COLORS[i],12), text(246+290*i,33,key,17,"start")])
    for i,row in enumerate(rows("breakdown")):
        y = 73 + 67*i
        x = 145
        body.append(text(x-18, y+25,row["method"],18,"end",True))
        for k,(_,name) in enumerate(parts):
            value = float(row[name]) + (float(row["other_bits"]) if k==1 else 0)
            w = 300 * value / (30 * int(row["d"]))
            body.append(f'<rect x="{x:g}" y="{y}" width="{w:g}" height="38" fill="{COLORS[k]}"/>')
            x += w
        body.append(text(x+12,y+25,f'{float(row["R"]):.3f}',18,"start",True))
    return canvas("Communication ratio by field at d = 100,000",1200,276,body)


def charts():
    fixed = {name:name for name in METHODS[:3]}
    yield "comparison", plots("Six-method comparison",rows("comparison"),{m:m for m in METHODS},
        "method","d","Difference size d · log scale",[100,1000,10000,100000,1000000],[
        ("Communication ratio", "R", [0,1,2,3,4,5,6],1,"linear"),
        ("Update · ns/item · log scale","update_ns",[10,100,1000,10000,100000],1,"log"),
        ("Decode · µs/diff · log scale","decode_us",[0.1,1,10,100,1000,10000,100000,1000000],1,"log")],"log")
    yield "routes", plots("RouteViews, known difference size", rows("routeviews"),fixed,
        "method","hours","Interval · hours",[2,6,12,24,168],[
        ("Sent · kB", "wire_bytes",[0,30,60,90,120,150],.001,"range"),
        ("Build · ms","build_ms",[0,60,120,180,240,300],1,"range"),
        ("Decode · ms","decode_ms",[0,2,4,6,8,10,12],1,"range")],"category")
    yield "capacity", plots("Capacity sweep", rows("parameters"), {"k = 2":"2","k = 3":"3"},
        "k","ell","Cell capacity ℓ",[2,3,4,6,8,10],[
        ("Communication ratio","R",[1.08,1.12,1.16,1.20,1.24],1,"linear"),
        ("Update · ns/item","update_ns",[20,30,40,50,60,70,80],1,"linear"),
        ("Decode · µs/diff","decode_ms",[0,.5,1,1.5,2],.01,"linear")])
    yield "checksums", checksum_plot()
    yield "threshold", plots("Threshold",rows("threshold"),{"Uniform":"iid","Standard SC":"standard","Circular SC":"circular"},
        "placement","R","Communication ratio",[1,1.05,1.10,1.15,1.20,1.25,1.30,1.35],[
        ("Recovery probability","success_rate",[0,.2,.4,.6,.8,1],1,"linear")])
    yield "heatmaps", heatmaps()
    yield "breakdown", breakdown()


def checksum_plot():
    points = {}
    for row in rows("rehashing"):
        point = points.setdefault((row["d"],row["bits"]), dict(row))
        point[row["rehash"]] = row["success_rate"]
    return plots("Checksum sweep", list(points.values()), {"d = 100,000":"100000","d = 1,000,000":"1000000"},
                 "d","bits","Checksum length · bits",[0,4,8,12,16,20,24,28,32],[
                 ("Recovery · no rehashing", "0",[0,.2,.4,.6,.8,1],1,"linear"),
                 ("Recovery · with rehashing","1",[0,.2,.4,.6,.8,1],1,"linear")])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="a new directory for seven SVG files")
    destination = parser.parse_args().output
    destination.mkdir(parents=True, exist_ok=False)
    for name, svg in charts():
        (destination / (name+".svg")).write_bytes(svg.encode("utf-8"))
    print(f"Saved seven charts in {destination}")
