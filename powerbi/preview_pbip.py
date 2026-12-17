#!/usr/bin/env python3
"""Static preview of the generated Power BI project (no Power BI needed).

    python3 powerbi/preview_pbip.py      # writes powerbi/preview/<page>.html (+ .png with Chrome)

Reads the PBIR visual.json files, replays the default slicer states
(NDHS 2023/24, ₦1bn, Skilled birth %) on the embedded model tables, renders each
Deneb spec with Vega (node, powerbi/render_deneb.mjs) and lays out the native
visuals (cards, text boxes, slicers, buttons, tables) at their PBIR positions.
It is a layout check, not a Power BI screenshot.
"""
import base64, glob, json, os, shutil, subprocess, sys, html

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_pbip as B  # noqa: E402

ROOT = B.ROOT
PB = os.path.join(B.OUT, f'{B.NAME}.Report', 'definition', 'pages')
OUTD = os.path.join(ROOT, 'powerbi', 'preview')
VL = os.environ.get('VEGA_NODE_MODULES', '/tmp/vl')
FONT = '/tmp/selawik_ttf'
SLICE = {('Survey Round', 'Round'): 2024, ('Budget', 'Budget'): '₦1bn'}
LOCAL = {'Association': ('Outcome', 'Skilled birth %')}


def rows(entity):
    spec = B.T[entity]
    names = [c[0] for c in spec['cols']]
    out = [dict(zip(names, r)) for r in spec['rows']]
    for ft, fc, tt, tc in B.REL:
        if ft == entity and (tt, tc) in SLICE:
            out = [r for r in out if r[fc] == SLICE[(tt, tc)]]
    if entity in LOCAL:
        k, v = LOCAL[entity]
        out = [r for r in out if r[k] == v]
    return out


def measures():
    nat = {r['Round']: r for r in [dict(zip([c[0] for c in B.T['National Trend']['cols']], x)) for x in B.T['National Trend']['rows']]}
    k = B.T['Facility KPI']['rows'][0]
    kc = dict(zip([c[0] for c in B.T['Facility KPI']['cols']], k))
    st = {r['Rule']: r for r in rows('Strategy')}
    cur, prev = 2024, 2018

    def delta(col, unit=''):
        d = nat[cur][col] - nat[prev][col]
        return ('↘ ' if d < 0 else '↗ ') + f'{d:+.1f}' + f'{unit} vs NDHS {prev}'
    ch = st['Need-ranked (chosen)']
    return {
        'Under-5 mortality': f"{nat[cur]['U5MR']:.0f}", 'Under-5 mortality vs previous': delta('U5MR'),
        'Zero-dose children %': f"{nat[cur]['Zero-dose %']:.1f}", 'Zero-dose vs previous': delta('Zero-dose %', ' pp'),
        'Skilled birth % (national)': f"{nat[cur]['Skilled birth %']:.1f}", 'Skilled birth vs previous': delta('Skilled birth %', ' pp'),
        'PHC readiness score': f"{kc['Avg PHC readiness']:.1f}",
        'Readiness footnote': f"{kc['PHCs']:,} PHCs scored 0-100",
        'Readiness r': f"{kc['Readiness r skilled birth']:.2f}",
        'Readiness r note': f"95% CI {kc['r CI low']:.2f} to {kc['r CI high']:.2f}",
        'Gini of PHC access': f"{kc['Access Gini']:.2f}",
        'Access Gini note': f"Worst-served 20% hold {kc['PHC share worst 20%']:.0f}% of PHCs",
        'Share of PHCs in dark wards': f"{kc['PHCs in dark wards %']:.1f}%",
        'People reached (chosen rule)': f"{ch['People reached'] / 1e6:.2f}m", 'People reached note': 'Need-ranked rule, ₦1bn',
        'Reach in robust priority %': f"{ch['Reach in robust-priority LGAs %']:.1f}%",
        'PHCs funded (chosen rule)': f"{ch['PHCs funded']:,}", 'Robust-priority LGA count': str(kc['Robust priority LGAs']),
        'Rank stability rho': f"{kc['Ranking stability rho']:.2f}",
        'Ranking stability note': f"{kc['Same fifth %']:.1f}% of LGAs keep their rank group"}


def lit(o):
    if not o:
        return None
    e = o['expr']
    if 'Literal' in e:
        v = e['Literal']['Value']
        return v[1:-1].replace("''", "'") if v.startswith("'") else v
    return ('measure', e['Measure']['Property'])


def esc(s):
    return html.escape(str(s))


def fmt_cell(v, fmtstr):
    if v is None:
        return ''
    if isinstance(v, float) or isinstance(v, int):
        if fmtstr and '#,0' in fmtstr:
            return f'{v:,.0f}'
        if fmtstr and fmtstr.startswith('+'):
            return f'{v:+.1f}'
        if fmtstr == '0.0':
            return f'{v:.1f}'
        if fmtstr == '0':
            return f'{v:.0f}'
    return str(v)


def main():
    os.makedirs(OUTD, exist_ok=True)
    M = measures()
    fonts = ''.join(
        f'@font-face{{font-family:"Segoe UI{n}";src:url(data:font/ttf;base64,'
        f'{base64.b64encode(open(f"{FONT}/Selawik-{f}.ttf", "rb").read()).decode()})}}'
        for n, f in [('', 'Regular'), (' Semibold', 'Bold'), (' Light', 'Light')])
    jobs, pages = [], json.load(open(os.path.join(PB, 'pages.json')))['pageOrder']
    tmp = '/tmp/pbip_preview'
    os.makedirs(tmp, exist_ok=True)
    for page in pages:
        for vf in glob.glob(os.path.join(PB, page, 'visuals', '*', 'visual.json')):
            v = json.load(open(vf))
            if v['visual']['visualType'] == B.DENEB:
                p = v['visual']['query']['queryState']['dataset']['projections']
                ents = {x['field']['Column']['Expression']['SourceRef']['Entity'] for x in p}
                ent = ents.pop()
                cols = [x['nativeQueryRef'] for x in p]
                seen, data = set(), []
                for r in rows(ent):
                    t = tuple(r[c] for c in cols)
                    if t not in seen:
                        seen.add(t)
                        data.append({c: r[c] for c in cols})
                spec = json.loads(lit(v['visual']['objects']['vega'][0]['properties']['jsonSpec']))
                conf = json.loads(lit(v['visual']['objects']['vega'][0]['properties']['jsonConfig']))
                pos = v['position']
                hasT = v['visual']['visualContainerObjects']['title'][0]['properties']['show']['expr']['Literal']['Value'] == 'true'
                hasS = 'text' in v['visual']['visualContainerObjects']['subTitle'][0]['properties']
                pad = v['visual']['visualContainerObjects']['padding'][0]['properties']
                pv = {k: float(lit(pad[k])[:-1]) for k in pad}
                w = pos['width'] - pv['left'] - pv['right']
                h = pos['height'] - pv['top'] - pv['bottom'] - (18 if hasT else 0) - (14 if hasS else 0)
                spec.update(width=round(w), height=round(h), data={'values': data}, config=conf)
                spec['autosize'] = conf.get('autosize')
                base = f'{tmp}/{page}__{v["name"]}'
                json.dump(spec, open(base + '.vl.json', 'w'))
                jobs.append(base)
    shutil.copy(os.path.join(ROOT, 'powerbi', 'render_deneb.mjs'), VL)
    subprocess.run(['node', os.path.join(VL, 'render_deneb.mjs')] + jobs, check=True, cwd=VL,
                   env={**os.environ, 'NODE_PATH': os.path.join(VL, 'node_modules')})
    for page in pages:
        pj = json.load(open(os.path.join(PB, page, 'page.json')))
        parts = []
        for vf in sorted(glob.glob(os.path.join(PB, page, 'visuals', '*', 'visual.json'))):
            v = json.load(open(vf))
            parts.append((v['position']['z'], render_visual(page, v, M, tmp)))
        body = ''.join(p for _, p in sorted(parts))
        doc = (f'<!DOCTYPE html><html><head><meta charset="utf-8"><title>{esc(pj["displayName"])} · PBIP preview</title>'
               f'<style>{fonts}body{{margin:0;background:{B.C["frame"]}}}#c{{position:relative;width:1280px;height:720px;'
               f'background:{B.C["frame"]};overflow:hidden;font-family:"Segoe UI";color:{B.C["ink"]}}}'
               f'.v{{position:absolute;box-sizing:border-box;overflow:hidden}}'
               f'.t{{font-family:"Segoe UI Semibold";font-size:14.7px;line-height:18px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}}'
               f'.s{{font-size:10.7px;line-height:14px;color:{B.C["muted"]};white-space:nowrap;overflow:hidden;text-overflow:ellipsis}}'
               f'table{{border-collapse:collapse;width:100%;font-size:10.7px}}th{{font-family:"Segoe UI Semibold";font-weight:normal;color:{B.C["muted"]};'
               f'text-align:left;padding:3px 5px;border-bottom:1px solid {B.C["line"]};white-space:nowrap}}td{{padding:2px 5px;'
               f'border-bottom:1px solid {B.C["line"]};color:{B.C["ink"]};white-space:nowrap}}td.n{{text-align:right}}</style></head>'
               f'<body><div id="c">{body}</div></body></html>')
        out = os.path.join(OUTD, f'{page}.html')
        open(out, 'w').write(doc)
        png = os.path.join(OUTD, f'{page}.png')
        subprocess.run(['google-chrome', '--headless=new', '--no-sandbox', '--disable-gpu', '--hide-scrollbars',
                        '--window-size=1280,720', '--virtual-time-budget=2000', f'--screenshot={png}', 'file://' + out],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        print('preview', png)


def render_visual(page, v, M, tmp):
    p, vis = v['position'], v['visual']
    vt, vco = vis['visualType'], vis.get('visualContainerObjects', {})
    st = f'left:{p["x"]}px;top:{p["y"]}px;width:{p["width"]}px;height:{p["height"]}px;'
    bg = vco.get('background', [{}])[0].get('properties', {})
    if lit(bg.get('show')) == 'true':
        st += f'background:{B.C["card"]};border:1px solid {B.C["line"]};border-radius:2px;'
    pad = {k: lit(x)[:-1] for k, x in vco.get('padding', [{'properties': {}}])[0]['properties'].items()}
    st += f'padding:{pad.get("top", 0)}px {pad.get("right", 0)}px {pad.get("bottom", 0)}px {pad.get("left", 0)}px;'
    head = ''
    t = vco.get('title', [{}])[0].get('properties', {})
    if lit(t.get('show')) == 'true':
        head += f'<div class="t">{esc(lit(t["text"]))}</div>'
    s = vco.get('subTitle', [{}])[0].get('properties', {})
    if 'text' in s:
        sv = lit(s['text'])
        head += f'<div class="s">{esc(M[sv[1]] if isinstance(sv, tuple) else sv)}</div>'
    if vt == B.DENEB:
        svg = open(f'{tmp}/{page}__{v["name"]}.svg').read()
        return f'<div class="v" style="{st}">{head}{svg}</div>'
    if vt == 'textbox':
        out = ''
        for para in vis['objects']['general'][0]['properties']['paragraphs']:
            out += '<div>' + ''.join(
                f'<span style="font-family:\'{r["textStyle"]["fontFamily"]}\';font-size:{float(r["textStyle"]["fontSize"][:-2]) * 4 / 3:.1f}px;'
                f'color:{r["textStyle"]["color"]}">{esc(r["value"])}</span>' for r in para['textRuns']) + '</div>'
        return f'<div class="v" style="{st}">{out}</div>'
    if vt == 'card':
        m = vis['query']['queryState']['Values']['projections'][0]['nativeQueryRef']
        return (f'<div class="v" style="{st}">{head[:head.find("</div>") + 6]}<div style="font-family:\'Segoe UI Semibold\';'
                f'font-size:29px;line-height:38px;margin:2px 0">{esc(M[m])}</div>{head[head.find("</div>") + 6:]}</div>')
    if vt == 'actionButton':
        o = vis['objects']
        tp = {k: v for e in o['text'] for k, v in e['properties'].items()}
        on = lit(tp['bold']) == 'true'
        return (f'<div class="v" style="{st}text-align:center;line-height:28px;font-size:13.3px;border-radius:3px;'
                f'background:{B.C["pillon"] if on else B.C["frame"]};color:{B.C["ink"] if on else B.C["muted"]}">'
                f'{esc(lit(tp["text"]))}</div>')
    if vt == 'slicer':
        pr = vis['query']['queryState']['Values']['projections'][0]
        ent, col = pr['field']['Column']['Expression']['SourceRef']['Entity'], pr['nativeQueryRef']
        spec = B.T[ent]
        sort = spec.get('sort', {}).get(col)
        names = [c[0] for c in spec['cols']]
        vals = sorted({(r[names.index(sort)] if sort else 0, r[names.index(col)]) for r in spec['rows']})
        sel = vis['objects']['general'][0]['properties']['filter']['filter']['Where'][0]['Condition']['In']['Values'][0][0]['Literal']['Value'][1:-1]
        n = len(vals)
        cells = ''.join(f'<div style="flex:1;margin-left:{0 if i == 0 else 6}px;text-align:center;line-height:{p["height"]}px;font-size:12px;border-radius:3px;'
                        f'background:{B.C["pillon"] if x == sel else B.C["pill"]};color:{"#fff" if x == sel else B.C["muted"]}">{esc(x)}</div>'
                        for i, (_, x) in enumerate(vals))
        return f'<div class="v" style="{st}display:flex">{cells}</div>'
    if vt == 'tableEx':
        prs = vis['query']['queryState']['Values']['projections']
        ent = prs[0]['field']['Column']['Expression']['SourceRef']['Entity']
        cols = [x['nativeQueryRef'] for x in prs]
        fm = {c[0]: c[2] for c in B.T[ent]['cols']}
        rr = rows(ent)
        for srt in vis['query'].get('sortDefinition', {}).get('sort', []):  # noqa
            k = srt['field']['Column']['Property']
            rr = sorted(rr, key=lambda r: r[k], reverse=srt['direction'] == 'Descending')
        th = ''.join(f'<th>{esc(x.get("displayName", x["nativeQueryRef"]))}</th>' for x in prs)
        tb = ''.join('<tr>' + ''.join(
            f'<td class="{"n" if isinstance(r[c], (int, float)) else ""}">{esc(fmt_cell(r[c], fm[c]))}</td>' for c in cols) + '</tr>'
                     for r in rr[:14])
        return f'<div class="v" style="{st}">{head}<table><tr>{th}</tr>{tb}</table></div>'
    return f'<div class="v" style="{st}">{head}<i>{vt}</i></div>'


if __name__ == '__main__':
    main()
