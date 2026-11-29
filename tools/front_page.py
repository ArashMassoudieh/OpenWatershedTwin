#!/usr/bin/env python3
"""Front page of openhydrotwin.com: a regional map of the watershed twins and one card per twin (sub-catchment
map, gages, live status and the modelled flow at the outlet gage, both read in the browser from the twin's
outputs/status.json and outputs/gages/<id>.json).

  front_page.py [--out web/front/index.html]

The twins are listed in TWINS below; a twin with live = False gets a "coming soon" card without links.
"""
import argparse
import json
from html import escape
from pathlib import Path

import geopandas as gpd

REPO = Path(__file__).resolve().parents[1]

TWINS = [
    dict(key="RockCreek", name="Rock Creek", place="Montgomery County, MD and Washington, DC", live=True,
         outlet="01648000",
         blurb="Piedmont stream from Laytonsville to the Potomac, with Lake Needwood and Lake Frank. "
               "Calibrated on three USGS gages (WY2018-19), validated WY2020-25.",
         doc="https://github.com/ArashMassoudieh/OpenWatershedTwin/blob/main/docs/RockCreek/rockcreek_model.pdf",
         zip="RockCreek/download/RockCreek_model.zip"),
    dict(key="SligoCreek", name="Sligo Creek", place="Montgomery and Prince George's Counties, MD", live=True,
         outlet="01650800",
         blurb="Densely suburban Anacostia tributary with the Wheaton Branch stormwater pond. "
               "95% parameter-uncertainty band from MCMC.",
         doc="SligoCreek/download/sligocreek_model_description.pdf", zip="SligoCreek/download/SligoCreek_model.zip"),
    dict(key="TurkeyBranch", name="Turkey Branch", place="Montgomery County, MD", live=True, outlet="01647850",
         blurb="Small Rock Creek tributary with three stormwater ponds, modelled at a finer scale than the "
               "Rock Creek twin. 95% parameter-uncertainty band from MCMC.",
         doc="TurkeyBranch/download/turkeybranch_model_description.pdf",
         zip="TurkeyBranch/download/TurkeyBranch_model.zip"),
    dict(key="PaintBranch", name="Paint Branch", place="Montgomery County, MD", live=True, outlet="01649190",
         blurb="Piedmont Anacostia tributary with the Upper Paint Branch Special Protection Area. "
               "Final model: calibrated jointly on the College Park gage and the nested Colesville tributary "
               "gage (WY2018-19), validated WY2020-25. 95% parameter-uncertainty band from MCMC.",
         doc="PaintBranch/download/paintbranch_model_description.pdf",
         zip="PaintBranch/download/PaintBranch_model.zip"),
    dict(key="WattsBranch", name="Watts Branch", place="Washington, DC and Prince George's County, MD", live=True,
         outlet="01651800",
         blurb="Coastal Plain Anacostia tributary with a stream restoration (2011-12) above the gage. "
               "Calibrated on USGS 01651800 (WY2018-19). Provisional: the MCMC calibration is still running; "
               "95% parameter-uncertainty band from the samples so far.",
         doc="WattsBranch/download/wattsbranch_model_description.pdf",
         zip="WattsBranch/download/WattsBranch_model.zip"),
]

GAGE_COLOR = "#d9480f"


def load(key):
    g = REPO / "watersheds" / key / "gis"
    out = {n: gpd.read_file(g / f"{n}.geojson").to_crs(4326) for n in
           ("subcatchments", "reaches", "watershed_boundary", "control_points")}
    return out


class Proj:
    """lon/lat -> SVG x/y (equirectangular at the box mid-latitude), fitted into w x h with a margin"""

    def __init__(self, bounds, w, h, pad=8):
        import math
        x0, y0, x1, y1 = bounds
        self.k = math.cos(math.radians((y0 + y1) / 2))
        sx = (w - 2 * pad) / ((x1 - x0) * self.k)
        sy = (h - 2 * pad) / (y1 - y0)
        self.s = min(sx, sy)
        self.x0, self.y1 = x0, y1
        self.ox = (w - (x1 - x0) * self.k * self.s) / 2
        self.oy = (h - (y1 - y0) * self.s) / 2

    def __call__(self, lon, lat):
        return ((lon - self.x0) * self.k * self.s + self.ox, (self.y1 - lat) * self.s + self.oy)

    def km(self):
        return self.s * self.k / 111.32   # px per km (east-west)


def path(geom, p, tol):
    geom = geom.simplify(tol, preserve_topology=True)
    parts = []

    def ring(coords, close):
        pts = [p(x, y) for x, y in coords]
        d = "M" + "L".join(f"{x:.1f},{y:.1f}" for x, y in pts)
        parts.append(d + ("Z" if close else ""))

    def walk(g):
        t = g.geom_type
        if t == "Polygon":
            ring(g.exterior.coords, True)
            for r in g.interiors:
                ring(r.coords, True)
        elif t == "LineString":
            ring(g.coords, False)
        elif t.startswith("Multi") or t == "GeometryCollection":
            for x in g.geoms:
                walk(x)
    walk(geom)
    return "".join(parts)


def thumb(layers, w=320, h=240):
    p = Proj(layers["watershed_boundary"].total_bounds, w, h, pad=10)
    tol = 0.6 / p.s
    units = "".join(f'<path class="u" d="{path(g, p, tol)}"/>' for g in layers["subcatchments"].geometry)
    reaches = "".join(f'<path class="r" d="{path(g, p, tol)}"/>' for g in layers["reaches"].geometry)
    gages = ""
    for _, r in layers["control_points"].iterrows():
        x, y = p(r.geometry.x, r.geometry.y)
        if r["kind"] == "gage" and r.get("calibration"):
            gages += (f'<circle class="g" cx="{x:.1f}" cy="{y:.1f}" r="4"><title>USGS {escape(r["id"])} '
                      f'{escape(str(r["name"]))}</title></circle>')
        elif r["kind"] == "dam":
            gages += (f'<rect class="d" x="{x - 3:.1f}" y="{y - 3:.1f}" width="6" height="6">'
                      f'<title>{escape(str(r["name"]))}</title></rect>')
    km = p.km()
    bar = 1 if km * 1 > 30 else (2 if km * 2 > 30 else 5)
    while km * bar > 110:
        bar /= 2
    sb = (f'<g class="sb"><line x1="10" y1="{h - 10}" x2="{10 + km * bar:.1f}" y2="{h - 10}"/>'
          f'<text x="{14 + km * bar:.1f}" y="{h - 7}">{bar:g} km</text></g>')
    return (f'<svg viewBox="0 0 {w} {h}" role="img" aria-label="sub-catchment map">{units}{reaches}{gages}{sb}'
            f'</svg>')


def overview(all_layers, w=760, h=470):
    import pandas as pd
    b = pd.concat([L["watershed_boundary"] for L in all_layers.values()]).total_bounds
    p = Proj(b, w, h, pad=24)
    tol = 0.8 / p.s
    order = sorted(TWINS, key=lambda t: -all_layers[t["key"]]["watershed_boundary"].to_crs(5070).area.sum())
    body = ""
    for i, t in enumerate(order):
        L = all_layers[t["key"]]
        cls = "b live" if t["live"] else "b soon"
        rch = "".join(path(g, p, tol) for g in L["reaches"].geometry)
        href = f'{t["key"]}/' if t["live"] else f'#{t["key"]}'
        body += (f'<a href="{href}" class="{cls}" data-k="{t["key"]}"><title>{escape(t["name"])}</title>'
                 f'<path class="bd" d="{path(L["watershed_boundary"].union_all(), p, tol)}"/>'
                 f'<path class="rc" d="{rch}"/></a>')
    labels = ""
    for t in TWINS:
        c = all_layers[t["key"]]["watershed_boundary"].to_crs(5070).union_all().representative_point()
        c = gpd.GeoSeries([c], crs=5070).to_crs(4326).iloc[0]
        x, y = p(c.x, c.y)
        dx = {"TurkeyBranch": -70, "RockCreek": -70, "SligoCreek": 50, "PaintBranch": 48}.get(t["key"], 0)
        dy = {"TurkeyBranch": -30, "RockCreek": 50, "SligoCreek": 20}.get(t["key"], 0)
        anchor = "end" if dx < 0 else "start"
        labels += (f'<line class="ll" x1="{x:.0f}" y1="{y:.0f}" x2="{x + dx * .85:.0f}" y2="{y + dy * .85:.0f}"/>'
                   f'<text class="lb" x="{x + dx:.0f}" y="{y + dy + 4:.0f}" text-anchor="{anchor}">'
                   f'{escape(t["name"])}</text>')
    km = p.km()
    sb = (f'<g class="sb"><line x1="24" y1="{h - 18}" x2="{24 + km * 5:.1f}" y2="{h - 18}"/>'
          f'<text x="{30 + km * 5:.1f}" y="{h - 14}">5 km</text></g>'
          f'<g class="na"><path d="M{w - 30},{h - 52} l7,18 l-7,-5 l-7,5z"/><text x="{w - 30}" y="{h - 58}" '
          f'text-anchor="middle">N</text></g>')
    return (f'<svg viewBox="0 0 {w} {h}" role="img" aria-label="Map of the watershed twins">{body}{labels}{sb}'
            f'</svg>')


def stats(L):
    a = L["watershed_boundary"].to_crs(5070).area.sum() / 1e6
    n = len(L["subcatchments"])
    gages = [r for _, r in L["control_points"].iterrows() if r["kind"] == "gage" and r.get("calibration")]
    ponds = sum(1 for _, r in L["control_points"].iterrows() if r["kind"] == "dam")
    return a, n, gages, ponds


def card(t, L):
    a, n, gages, ponds = stats(L)
    gl = "".join(f'<li><span class="dot"></span>USGS {escape(g["id"])} {escape(str(g["name"]))}</li>' for g in gages)
    facts = f'<b>{a:.0f}</b> km² <span class="sep">·</span> <b>{n}</b> sub-catchments'
    if ponds:
        facts += f' <span class="sep">·</span> <b>{ponds}</b> pond{"s" if ponds > 1 else ""}/reservoir{"s" if ponds > 1 else ""}'
    if t["live"]:
        links = (f'<a class="btn primary" href="{t["key"]}/">Open the twin</a>'
                 + (f'<a class="btn" href="{t["doc"]}">Model description</a>' if t["doc"] else "")
                 + (f'<a class="btn" href="{t["zip"]}">Download model</a>' if t["zip"] else ""))
        status = '<div class="status" aria-live="polite"><span class="pill wait">checking…</span></div>'
        spark = '<div class="spark"><svg viewBox="0 0 300 64" preserveAspectRatio="none"></svg><div class="cap"></div></div>'
    else:
        links = '<span class="btn disabled">In preparation</span>'
        status = '<div class="status"><span class="pill soon">coming soon</span></div>'
        spark = ""
    head = f'<a href="{t["key"]}/">{escape(t["name"])}</a>' if t["live"] else escape(t["name"])
    return (f'<article class="card{"" if t["live"] else " soon"}" id="{t["key"]}" data-k="{t["key"]}" '
            f'data-live="{int(t["live"])}" data-outlet="{t["outlet"]}">'
            f'<div class="map">{thumb(L)}</div><div class="body"><div class="top"><h2>{head}</h2>{status}</div>'
            f'<p class="place">{escape(t["place"])}</p><p class="facts">{facts}</p>'
            f'<p class="blurb">{escape(t["blurb"])}</p><ul class="gages">{gl}</ul>{spark}'
            f'<div class="links">{links}</div></div></article>')


CSS = """
:root{--bg:#f6f7f5;--panel:#fff;--ink:#1d2421;--muted:#5d6762;--line:#dfe3df;--accent:#1f6f8b;--accent-ink:#fff;
--unit:#e8efe9;--unit-line:#b9c8bd;--reach:#2f7fb0;--soon:#a3a9a5;--live:#2b8a3e;--warn:#c27c0e;--map-bg:#eef2ee;
--bd-live:#1f6f8b;--bd-fill:rgba(31,111,139,.13);--bd-soon:#8d948f;--fill-soon:rgba(141,148,143,.12)}
@media (prefers-color-scheme:dark){:root:not([data-theme="light"]){--bg:#121614;--panel:#1b201d;--ink:#e6ebe7;
--muted:#9aa49e;--line:#2c332f;--accent:#5fb3d0;--accent-ink:#0d1a1f;--unit:#232a26;--unit-line:#3b463f;
--reach:#64b0e0;--soon:#6d746f;--live:#5cc46d;--warn:#e0a640;--map-bg:#171c19;--bd-live:#5fb3d0;
--bd-fill:rgba(95,179,208,.14);--bd-soon:#7b837e;--fill-soon:rgba(123,131,126,.12)}}
:root[data-theme="dark"]{--bg:#121614;--panel:#1b201d;--ink:#e6ebe7;--muted:#9aa49e;--line:#2c332f;--accent:#5fb3d0;
--accent-ink:#0d1a1f;--unit:#232a26;--unit-line:#3b463f;--reach:#64b0e0;--soon:#6d746f;--live:#5cc46d;--warn:#e0a640;
--map-bg:#171c19;--bd-live:#5fb3d0;--bd-fill:rgba(95,179,208,.14);--bd-soon:#7b837e;--fill-soon:rgba(123,131,126,.12)}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.5 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif}
a{color:var(--accent)}
.wrap{max-width:1120px;margin:0 auto;padding:0 16px}
header{padding:40px 0 8px}
header .kicker{font-size:12px;letter-spacing:.12em;text-transform:uppercase;color:var(--muted);margin:0 0 6px}
header h1{font-size:clamp(26px,4vw,38px);line-height:1.15;margin:0 0 12px;font-weight:700}
header p{max-width:760px;color:var(--muted);margin:0 0 8px}
.hero{display:grid;grid-template-columns:minmax(0,1.5fr) minmax(0,1fr);gap:24px;align-items:center;margin:20px 0 8px}
.overview{background:var(--map-bg);border:1px solid var(--line);border-radius:14px;overflow:hidden}
.overview svg{display:block;width:100%;height:auto}
.overview .bd{stroke-width:1.6;stroke-linejoin:round}
.overview .live .bd{fill:var(--bd-fill);stroke:var(--bd-live)}
.overview .soon .bd{fill:var(--fill-soon);stroke:var(--bd-soon);stroke-dasharray:5 3}
.overview .rc{fill:none;stroke:var(--reach);stroke-width:.9;opacity:.75}
.overview a:hover .bd,.overview a.hl .bd{stroke-width:3}
.overview .lb{font-size:14px;font-weight:600;fill:var(--ink);paint-order:stroke;stroke:var(--map-bg);stroke-width:4px}
.overview .ll{stroke:var(--muted);stroke-width:1}
.sb line{stroke:var(--ink);stroke-width:2}.sb text,.na text{font-size:11px;fill:var(--muted)}.na path{fill:var(--muted)}
.what{display:grid;gap:12px}
.what div{background:var(--panel);border:1px solid var(--line);border-radius:12px;padding:12px 14px}
.what b{display:block;font-size:14px}.what span{color:var(--muted);font-size:13.5px}
h3.sec{font-size:13px;letter-spacing:.1em;text-transform:uppercase;color:var(--muted);margin:32px 0 12px;font-weight:600}
.grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:18px}
.card{background:var(--panel);border:1px solid var(--line);border-radius:14px;overflow:hidden;display:flex;flex-direction:column}
.card.hl{outline:2px solid var(--accent)}
.card .map{background:var(--map-bg);border-bottom:1px solid var(--line);aspect-ratio:4/3;max-height:240px}
.card .map svg{display:block;width:100%;height:100%}
.card .u{fill:var(--unit);stroke:var(--unit-line);stroke-width:.7}
.card .r{fill:none;stroke:var(--reach);stroke-width:1.3;stroke-linecap:round}
.card .g{fill:#d9480f;stroke:var(--panel);stroke-width:1.5}.card .d{fill:var(--ink);opacity:.7}
.card.soon .u{fill:var(--fill-soon)}
.body{padding:14px 16px 16px;display:flex;flex-direction:column;gap:6px;flex:1}
.top{display:flex;justify-content:space-between;align-items:center;gap:10px}
.card h2{margin:0;font-size:20px}.card h2 a{color:inherit;text-decoration:none}.card h2 a:hover{color:var(--accent)}
.place{margin:0;color:var(--muted);font-size:13.5px}
.facts{margin:0;font-size:14px}.facts .sep{color:var(--muted)}
.blurb{margin:2px 0 0;font-size:14px}
.gages{list-style:none;margin:2px 0 0;padding:0;font-size:13px;color:var(--muted)}
.gages .dot{display:inline-block;width:8px;height:8px;border-radius:50%;background:#d9480f;margin-right:6px}
.pill{font-size:12px;padding:2px 9px;border-radius:999px;border:1px solid var(--line);white-space:nowrap;color:var(--muted)}
.pill.ok{color:var(--live);border-color:currentColor}.pill.stale{color:var(--warn);border-color:currentColor}
.pill.soon{color:var(--soon)}
.spark{margin-top:6px}.spark svg{display:block;width:100%;height:64px;background:var(--map-bg);border-radius:8px}
.spark .q{fill:none;stroke:var(--reach);stroke-width:1.5;vector-effect:non-scaling-stroke}
.spark .fc{fill:var(--line);opacity:.6}.spark .now{stroke:var(--ink);stroke-width:1;stroke-dasharray:3 3;vector-effect:non-scaling-stroke}
.spark .cap{font-size:12px;color:var(--muted);margin-top:3px;min-height:18px}
.links{display:flex;flex-wrap:wrap;gap:8px;margin-top:auto;padding-top:10px}
.btn{font-size:13.5px;padding:7px 12px;border-radius:8px;border:1px solid var(--line);text-decoration:none;color:var(--ink)}
.btn:hover{border-color:var(--accent)}.btn.primary{background:var(--accent);border-color:var(--accent);color:var(--accent-ink);font-weight:600}
.btn.disabled{color:var(--muted);border-style:dashed}
footer{color:var(--muted);font-size:13px;padding:32px 0 40px;border-top:1px solid var(--line);margin-top:36px}
@media (max-width:820px){.hero{grid-template-columns:1fr}.grid{grid-template-columns:1fr}}
"""

JS = """
const days=(t)=>new Date(Date.UTC(1899,11,30)+t*864e5);
function ago(d){const m=(Date.now()-d)/6e4;if(m<90)return Math.round(m)+' min ago';const h=m/60;if(h<48)return Math.round(h)+' h ago';return Math.round(h/24)+' days ago'}
async function j(u){const r=await fetch(u+'?v='+Date.now());if(!r.ok)throw new Error(r.status);return r.json()}
document.querySelectorAll('.card[data-live="1"]').forEach(async c=>{
  const k=c.dataset.k,pill=c.querySelector('.pill');
  try{const s=await j(k+'/outputs/status.json');const d=new Date(s.issued_utc);
    pill.className='pill '+(s.stale?'stale':'ok');pill.textContent=(s.stale?'stale · ':'live · ')+'updated '+ago(d);
    pill.title='Forecast issued '+d.toLocaleString()+(s.rain_source?'\\nRain: '+s.rain_source:'');}
  catch(e){pill.className='pill stale';pill.textContent='status unavailable'}
  try{const g=await j(k+'/outputs/gages/'+c.dataset.outlet+'.json');const q=g.series.Q_model;if(!q)return;
    const t=q.t,v=q.v,t0=t[0],t1=t[t.length-1],vmax=Math.max(...v)*1.08||1,W=300,H=64;
    const X=x=>(x-t0)/(t1-t0)*W,Y=y=>H-2-(y/vmax)*(H-6);
    const svg=c.querySelector('.spark svg');let i=0,d='';
    for(;i<t.length;i++)d+=(i?'L':'M')+X(t[i]).toFixed(1)+','+Y(v[i]).toFixed(1);
    const xn=X(g.now);
    svg.innerHTML=`<rect class="fc" x="${xn}" y="0" width="${W-xn}" height="${H}"/><path class="q" d="${d}"/><line class="now" x1="${xn}" x2="${xn}" y1="0" y2="${H}"/>`;
    let qn=v[0];for(i=0;i<t.length&&t[i]<=g.now;i++)qn=v[i];
    const fmax=Math.max(...v.filter((_,i)=>t[i]>g.now));
    c.querySelector('.cap').textContent=`Modelled flow at ${g.name}: ${qn.toFixed(2)} m³/s now, peak ${fmax.toFixed(2)} m³/s in the next ${Math.round(t1-g.now)} days (shaded)`;}
  catch(e){}
});
document.querySelectorAll('.overview a').forEach(a=>{const c=document.getElementById(a.dataset.k);
  a.addEventListener('mouseenter',()=>c&&c.classList.add('hl'));a.addEventListener('mouseleave',()=>c&&c.classList.remove('hl'));});
document.querySelectorAll('.card').forEach(c=>{const a=document.querySelector(`.overview a[data-k="${c.dataset.k}"]`);
  c.addEventListener('mouseenter',()=>a&&a.classList.add('hl'));c.addEventListener('mouseleave',()=>a&&a.classList.remove('hl'));});
"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(REPO / "web/front/index.html"))
    a = ap.parse_args()
    layers = {t["key"]: load(t["key"]) for t in TWINS}
    nlive = sum(t["live"] for t in TWINS)
    html = f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>OpenHydroTwin watersheds</title>
<meta name="description" content="Live digital twins of urban watersheds in the Washington, DC area, built on OpenHydroQual.">
<style>{CSS}</style></head><body><div class="wrap">
<header><p class="kicker">OpenHydroTwin · OpenHydroQual</p>
<h1>Live digital twins of urban watersheds around Washington, DC</h1>
<p>Each twin runs a physically based OpenHydroQual model of the watershed, driven by MRMS radar rainfall and
reference evapotranspiration, and issues a 7-day forecast of streamflow, soil moisture and groundwater every 6 hours.
The models are calibrated and validated against USGS gages and are openly documented and downloadable.</p></header>
<section class="hero"><div class="overview">{overview(layers)}</div>
<div class="what">
<div><b>Observed rain, then forecast</b><span>Hourly MRMS multi-sensor radar rainfall up to now, Open-Meteo forecast
beyond, area-weighted for every sub-catchment.</span></div>
<div><b>Physically based</b><span>Impervious and pervious surfaces, three soil layers, regional and near-stream
aquifers, compound channels, ponds and reservoirs.</span></div>
<div><b>Checked against USGS gages</b><span>Modelled flow and stage are shown with the latest USGS measurements;
some twins also show a 95% band from MCMC posterior parameter sets.</span></div>
</div></section>
<h3 class="sec">{nlive} live twins{"" if nlive == len(TWINS) else f", {len(TWINS) - nlive} in preparation"}</h3>
<section class="grid">{"".join(card(t, layers[t["key"]]) for t in TWINS)}</section>
<footer>OpenHydroTwin and OpenHydroQual are developed at The Catholic University of America (Arash Massoudieh).
Source code: <a href="https://github.com/ArashMassoudieh/OpenWatershedTwin">OpenWatershedTwin</a>,
<a href="https://github.com/ArashMassoudieh/OpenHydroQual">OpenHydroQual</a>. Forecasts are research products,
not official flood warnings; for warnings see the <a href="https://www.weather.gov/lwx/">National Weather Service</a>.
</footer></div><script>{JS}</script></body></html>
"""
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(html)
    print(f"wrote {out} ({len(html) / 1024:.0f} kB)")


if __name__ == "__main__":
    main()
