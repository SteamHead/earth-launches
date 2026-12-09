"""Render Farcaster images for Launches from Earth from the globe's own data.

Usage (from the repo root):
  python3 -I scripts/render-farcaster-images.py index.html farcaster
Needs rsvg-convert, ImageMagick and the Gelasio font (OFL, Google Fonts) installed.
Draws the same orthographic globe the page draws (GEO coastlines + SITES pins,
same palette) as SVG, then rasterises with rsvg-convert.
"""
import json, math, re, subprocess, sys, pathlib

src = pathlib.Path(sys.argv[1]).read_text(encoding="utf-8")
out = pathlib.Path(sys.argv[2]); out.mkdir(parents=True, exist_ok=True)

geo = json.loads(re.search(r"^const GEO = (\{.*?\});\s*$", src, re.M).group(1))
sites = [(float(a), float(b)) for a, b in
         re.findall(r"lat:\s*(-?[\d.]+),\s*lon:\s*(-?[\d.]+)", src.split("const SITES")[1].split("];")[0])]

# palette from the page's :root
PAPER, PAPER_LIT, INK, INK_SOFT = "#e8e0cd", "#f2ecdd", "#1b2a33", "#4a5b64"
VERDIGRIS, CINNABAR, GRAPHITE = "#2c6156", "#a63a24", "#7c7a6c"
SOON = (28.49, -80.577)  # Cape Canaveral drawn as the "inside 24 h" pin


def globe(cx, cy, R, lat0, lon0, scale=1.0, label_pins=True):
    la0, lo0 = math.radians(lat0), math.radians(lon0)

    def proj(lat, lon):
        la, dl = math.radians(lat), math.radians(lon) - lo0
        c = math.sin(la0) * math.sin(la) + math.cos(la0) * math.cos(la) * math.cos(dl)
        x = cx + R * math.cos(la) * math.sin(dl)
        y = cy - R * (math.cos(la0) * math.sin(la) - math.sin(la0) * math.cos(la) * math.cos(dl))
        return x, y, c

    def paths(flat):
        """Split a [lon,lat,...] ring into visible polylines; report if cut."""
        segs, cur, cut = [], [], False
        for i in range(0, len(flat) - 1, 2):
            x, y, c = proj(flat[i + 1], flat[i])
            if c > 0:
                cur.append((x, y))
            else:
                if cur:
                    segs.append(cur); cur = []
                cut = True
        if cur:
            segs.append(cur)
        return segs, cut

    def d(seg, close=False):
        s = "M" + " L".join(f"{x:.1f},{y:.1f}" for x, y in seg)
        return s + ("Z" if close else "")

    w = scale
    g = [f'<defs><radialGradient id="ocean" cx="{cx-R*.3}" cy="{cy-R*.35}" r="{R*1.25}" gradientUnits="userSpaceOnUse">'
         '<stop offset="0" stop-color="#dcd3bc"/><stop offset=".7" stop-color="#d0c7ae"/><stop offset="1" stop-color="#bcb192"/></radialGradient>'
         f'<radialGradient id="limb" cx="{cx}" cy="{cy}" r="{R}" gradientUnits="userSpaceOnUse">'
         '<stop offset=".62" stop-color="#1b2a33" stop-opacity="0"/><stop offset="1" stop-color="#1b2a33" stop-opacity=".2"/></radialGradient>'
         f'<clipPath id="disc"><circle cx="{cx}" cy="{cy}" r="{R}"/></clipPath></defs>',
         f'<circle cx="{cx}" cy="{cy}" r="{R}" fill="url(#ocean)"/>',
         '<g clip-path="url(#disc)" fill="none" stroke-linejoin="round">']
    # graticule
    for lat in range(-60, 61, 30):
        for seg in paths([v for lon in range(-180, 181, 4) for v in (lon, lat)])[0]:
            g.append(f'<path d="{d(seg)}" stroke="{INK}" stroke-opacity="{.2 if lat == 0 else .13}" stroke-width="{(.85 if lat == 0 else .6)*w*2}"/>')
    for lon in range(-180, 180, 30):
        for seg in paths([v for lat in range(-88, 89, 3) for v in (lon, lat)])[0]:
            g.append(f'<path d="{d(seg)}" stroke="{INK}" stroke-opacity=".13" stroke-width="{.6*w*2}"/>')
    # land
    for ring in geo["land"]:
        segs, cut = paths(ring)
        if not segs:
            continue
        if not cut:
            g.append(f'<path d="{d(segs[0], True)}" fill="{INK}" fill-opacity=".21"/>')
        for seg in segs:
            g.append(f'<path d="{d(seg, not cut)}" stroke="{INK}" stroke-opacity=".74" stroke-width="{.9*w*2}"/>')
    for ring in geo.get("borders", []):
        for seg in paths(ring)[0]:
            g.append(f'<path d="{d(seg)}" stroke="{INK}" stroke-opacity=".26" stroke-width="{.55*w*2}"/>')
    g.append(f'<circle cx="{cx}" cy="{cy}" r="{R}" fill="url(#limb)"/></g>')
    g.append(f'<circle cx="{cx}" cy="{cy}" r="{R}" fill="none" stroke="{INK}" stroke-opacity=".55" stroke-width="{1*w*2}"/>')
    g.append(f'<circle cx="{cx}" cy="{cy}" r="{R+5.5*w*2}" fill="none" stroke="{INK}" stroke-opacity=".2" stroke-width="{.6*w*2}"/>')
    # pins
    for lat, lon in sites:
        x, y, c = proj(lat, lon)
        if c <= 0.05:
            continue
        soon = (lat, lon) == SOON
        col = CINNABAR if soon else VERDIGRIS
        k = w * 2
        if soon:
            for rr, op in ((9, .55), (15, .3), (21, .14)):
                g.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{rr*k}" fill="none" stroke="{CINNABAR}" stroke-opacity="{op}" stroke-width="{1.1*k}"/>')
        g.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{4.6*k}" fill="{PAPER_LIT}" stroke="{col}" stroke-width="{1.5*k}"/>')
        g.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{1.9*k}" fill="{col}"/>')
    return "\n".join(g)


def save(name, w, h, body):
    svg = f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">' \
          f'<rect width="{w}" height="{h}" fill="{PAPER}"/>{body}</svg>'
    p = out / f"{name}.svg"; p.write_text(svg, encoding="utf-8")
    png = out / f"{name}.png"
    subprocess.run(["rsvg-convert", "-w", str(w), "-h", str(h), "-o", str(png), str(p)], check=True)
    # flatten to RGB: no alpha channel (required for the manifest icon; harmless elsewhere)
    subprocess.run(["convert", str(png), "-background", PAPER, "-alpha", "remove", "-alpha", "off",
                    "-strip", "-define", "png:color-type=2", str(png)], check=True)
    p.unlink()


SERIF = "Gelasio, Georgia, serif"
MONO = "DejaVu Sans Mono, monospace"

# 1. embed card, 1200x800 (3:2)
card = globe(345, 400, 300, 24, -48, scale=1.05)
card += f'''
<line x1="705" y1="180" x2="1140" y2="180" stroke="{INK}" stroke-opacity=".22" stroke-width="2"/>
<text x="705" y="270" font-family="{SERIF}" font-size="54" letter-spacing="6" fill="{INK}">LAUNCHES</text>
<text x="705" y="336" font-family="{SERIF}" font-size="54" letter-spacing="6" fill="{INK}">FROM EARTH</text>
<text font-family="{SERIF}" font-style="italic" font-size="31" fill="{INK_SOFT}">
  <tspan x="705" y="440">Every upcoming rocket</tspan>
  <tspan x="705" y="482">launch, on a turning globe.</tspan></text>
<line x1="705" y1="560" x2="1140" y2="560" stroke="{INK}" stroke-opacity=".22" stroke-width="2"/>
<text font-family="{MONO}" font-size="17" letter-spacing="3" fill="{INK_SOFT}">
  <tspan x="705" y="602">A NEIGHBORHOOD EARTH</tspan>
  <tspan x="705" y="632">PROJECT BY STEAMHEAD</tspan></text>
'''
save("embed", 1200, 800, card)

# 2. splash, 200x200 (shown on the splashBackgroundColor = paper)
save("splash", 200, 200, globe(100, 100, 84, 24, -48, scale=.32))

# 3. app icon, 1024x1024, no alpha (needed later for the signed manifest)
save("icon", 1024, 1024, globe(512, 512, 430, 24, -48, scale=1.3))
print("ok", len(geo["land"]), "land rings,", len(sites), "sites")
