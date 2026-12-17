#!/usr/bin/env python3
"""Generate the Power BI project (PBIP, PBIR + TMDL) for the dashboard.

    python3 powerbi/build_pbip.py            # writes powerbi/pbip/NigeriaMCH.*

Everything comes from the exported marts in data/marts/*.csv (run
ingest/export_marts.sh first). The data is embedded in the model as M #table
literals, so the project opens in Power BI Desktop with no data-source setup.

Report text (page titles, questions, visual titles and subtitles, KPI values,
table cells, slicers and page buttons) is native Power BI text in Segoe UI.
The custom charts are Deneb (Vega-Lite) visuals bound to model fields.
"""
import csv, json, os, shutil, uuid
from collections import defaultdict

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MARTS = os.path.join(ROOT, 'data', 'marts')
OUT = os.path.join(ROOT, 'powerbi', 'pbip')
NAME = 'NigeriaMCH'
MT = 'Key Measures'  # 'Measures' is a reserved table name in Power BI
DENEB = 'deneb7E15AEF80B9E4D4F8E12924291ECE89A'
SCHEMA = 'https://developer.microsoft.com/json-schemas/fabric'

# dark palette (same as powerbi/theme.json)
C = dict(frame='#11181A', card='#192225', line='#26323A', grid='#223036', ink='#E6ECEC', ink2='#C3CDCF',
         muted='#8C989C', faint='#55636A', p1='#3D8597', p2='#7CC3C5', p3='#C49D4E', p4='#8A93B8',
         neg='#E0858A', pill='#223036', pillon='#2E6B79')
ACTION_COL = {'Upgrade readiness': C['p2'], 'Extend coverage': C['p3'], 'Power the PHCs': C['p1'],
              'Demand-side outreach': C['p4'], 'Maintain': C['faint']}


def gid(*parts):
    return str(uuid.uuid5(uuid.NAMESPACE_URL, 'nigeria-mch/' + '/'.join(map(str, parts))))


def rd(name):
    with open(os.path.join(MARTS, name + '.csv'), newline='', encoding='utf-8') as f:
        return list(csv.DictReader(f))


def num(v, nd=None):
    if v in (None, ''):
        return None
    x = float(v)
    return round(x, nd) if nd is not None else x


def flag(v):
    return 1 if v in ('t', 'true', '1', 'True') else 0


# --------------------------------------------------------------------------- data
states = {r['state_key']: r for r in rd('dim_state')}
lgas = {r['lga_key']: r for r in rd('dim_lga')}
panel = rd('state_panel')
pop_by_state = {r['state']: num(r['population']) for r in panel}
ROUND_LABEL = {2013: 'NDHS 2013', 2018: 'NDHS 2018', 2024: 'NDHS 2023/24'}

T = {}  # table name -> dict(cols=[(name, type, fmt)], rows=[...], hidden=set(), sort={col: by})

T['Survey Round'] = dict(cols=[('Round', 'int', '0'), ('Round label', 'str', None)],
                         rows=[[k, v] for k, v in ROUND_LABEL.items()], sort={'Round label': 'Round'})

T['Budget'] = dict(cols=[('Budget', 'str', None), ('Budget naira', 'dbl', '#,0'), ('Budget order', 'int', '0')],
                   rows=[[r['scenario'], num(r['budget_naira']), int(r['sort_order'])] for r in rd('budget_scenario')],
                   sort={'Budget': 'Budget order'})

nat = rd('fact_national_outcome')
nat_cols = [('Round', 'int', '0'), ('Skilled birth %', 'dbl', '0.0'), ('Facility delivery %', 'dbl', '0.0'),
            ('ANC4 %', 'dbl', '0.0'), ('Basic vaccination %', 'dbl', '0.0'), ('Partly vaccinated %', 'dbl', '0.0'),
            ('Zero-dose %', 'dbl', '0.0'), ('U5MR', 'dbl', '0'), ('NMR', 'dbl', '0'),
            ('Neonatal deaths', 'dbl', '0'), ('Post-neonatal deaths', 'dbl', '0'), ('Age 1-4 deaths', 'dbl', '0')]
nat_rows = [[int(r['ndhs_round']), num(r['skilled_birth_pct']), num(r['facility_delivery_pct']), num(r['anc4_pct']),
             num(r['basic_vacc_pct']), num(r['partial_vacc_pct']), num(r['zero_dose_pct']), num(r['u5mr']),
             num(r['nmr']), num(r['deaths_neonatal']), num(r['deaths_postneonatal']), num(r['deaths_age_1_4'])]
            for r in nat]
T['National Round'] = dict(cols=nat_cols, rows=[r for r in nat_rows if r[0] in ROUND_LABEL])  # round slicer
T['National Trend'] = dict(cols=nat_cols, rows=nat_rows)          # unfiltered copy for sparklines

T['Annual'] = dict(cols=[('Year', 'int', '0'), ('U5MR', 'dbl', '0.0'), ('NMR', 'dbl', '0.0'),
                         ('DTP3 %', 'dbl', '0'), ('MCV1 %', 'dbl', '0')],
                   rows=[[int(r['year']), num(r['u5mr']), num(r['nmr']), num(r['dtp3_pct']), num(r['mcv1_pct'])]
                         for r in rd('fact_annual_indicator')])

T['State Outcome'] = dict(
    cols=[('State', 'str', None), ('Zone', 'str', None), ('Round', 'int', '0'), ('Population', 'dbl', '#,0'),
          ('Skilled birth %', 'dbl', '0.0'), ('Facility delivery %', 'dbl', '0.0'), ('ANC4 %', 'dbl', '0.0'),
          ('Basic vaccination %', 'dbl', '0.0'), ('Zero-dose %', 'dbl', '0.0'), ('U5MR', 'dbl', '0')],
    rows=[[states[r['state_key']]['state'], states[r['state_key']]['zone'], int(r['ndhs_round']),
           pop_by_state.get(states[r['state_key']]['state']), num(r['skilled_birth_pct']),
           num(r['facility_delivery_pct']), num(r['anc4_pct']), num(r['basic_vacc_pct']), num(r['zero_dose_pct']),
           num(r['u5mr_10yr'])] for r in rd('fact_state_outcome_round') if int(r['ndhs_round']) in ROUND_LABEL])

T['Zone Outcome'] = dict(
    cols=[('Zone', 'str', None), ('Round', 'int', '0'), ('Skilled birth %', 'dbl', '0.0'),
          ('Facility delivery %', 'dbl', '0.0'), ('Zero-dose %', 'dbl', '0.0'), ('U5MR', 'dbl', '0')],
    rows=[[r['zone'], int(r['ndhs_round']), num(r['skilled_birth_pct']), num(r['facility_delivery_pct']),
           num(r['zero_dose_pct']), num(r['u5mr_10yr'])] for r in rd('fact_zone_outcome')
          if int(r['ndhs_round']) in ROUND_LABEL])

T['State'] = dict(
    cols=[('State', 'str', None), ('Zone', 'str', None), ('Region', 'str', None), ('Population', 'dbl', '#,0'),
          ('People per PHC', 'dbl', '#,0'), ('Avg PHC readiness', 'dbl', '0.0'), ('PHCs in dark wards %', 'dbl', '0.0'),
          ('Skilled birth 2013', 'dbl', '0.0'), ('Skilled birth 2018', 'dbl', '0.0'),
          ('Skilled birth 2023/24', 'dbl', '0.0'), ('Skilled birth change', 'dbl', '+0.0;-0.0;0.0'),
          ('Trend', 'str', None), ('Decline rank', 'int', '0')],
    rows=[[r['state'], r['zone'], 'Northern states' if r['is_north'] == '1' else 'Southern states',
           num(r['population']), num(r['pop_per_phc']), num(r['avg_readiness']), num(r['pct_phc_dark']),
           num(r['sba_2013']), num(r['sba_2018']), num(r['sba_2024']), num(r['sba_change']), r['sba_trend'],
           int(r['sba_change_rank'])] for r in panel])

zr = rd('zone_readiness')
T['Zone'] = dict(
    cols=[('Zone', 'str', None), ('PHCs', 'int', '#,0'), ('Avg PHC readiness', 'dbl', '0.0'),
          ('PHCs functional %', 'dbl', '0.0'), ('PHCs in dark wards %', 'dbl', '0.0'), ('Population', 'dbl', '#,0'),
          ('People per PHC', 'dbl', '#,0')],
    rows=[[r['zone'], int(r['phc']), num(r['avg_readiness']), num(r['pct_functional']), num(r['pct_phc_dark']),
           num(r['population']), num(r['pop_per_phc'])] for r in zr])

T['Association'] = dict(
    cols=[('Outcome', 'str', None), ('Driver', 'str', None), ('States', 'int', '0'), ('r', 'dbl', '0.00'),
          ('CI low', 'dbl', '0.00'), ('CI high', 'dbl', '0.00'), ('p value', 'dbl', '0.000'),
          ('Partial r', 'dbl', '0.00'), ('Partial p', 'dbl', '0.000'), ('Verdict', 'str', None)],
    rows=[[r['outcome'], r['driver'], int(r['n']), num(r['r']), num(r['r_ci_low']), num(r['r_ci_high']),
           num(r['p_value']), num(r['r_partial_north']), num(r['p_partial']), r['verdict']] for r in rd('association')])

T['Lorenz'] = dict(cols=[('Step', 'int', '0'), ('People share', 'dbl', '0.0%'), ('PHC share', 'dbl', '0.0%')],
                   rows=[[0, 0.0, 0.0]] + [[int(r['k']), num(r['cum_pop_share'], 5), num(r['cum_phc_share'], 5)]
                                           for r in rd('access_lorenz')])

strat = [[r['scenario'], r['strategy'], int(r['phcs_funded']), num(r['people_reached']),
          num(r['pct_reach_robust_priority']), num(r['pct_reach_worst_fifth'])] for r in rd('strategy_comparison')]
st_cols = [('Budget', 'str', None), ('Rule', 'str', None), ('PHCs funded', 'int', '#,0'),
           ('People reached', 'dbl', '#,0'), ('Reach in robust-priority LGAs %', 'dbl', '0.0'),
           ('Reach in worst fifth %', 'dbl', '0.0')]
T['Strategy'] = dict(cols=st_cols, rows=strat)              # filtered by the budget slicer
T['Strategy Frontier'] = dict(cols=st_cols, rows=strat)     # every rule at every budget

act = rd('lga_action')
T['LGA'] = dict(
    cols=[('LGA', 'str', None), ('State', 'str', None), ('Zone', 'str', None), ('Latitude', 'dbl', '0.000'),
          ('Longitude', 'dbl', '0.000'), ('Population', 'dbl', '#,0'), ('Avg PHC readiness', 'dbl', '0.0'),
          ('Gap index', 'dbl', '0.0'), ('Gap fifth', 'int', '0'), ('Median rank', 'dbl', '0'),
          ('Robustness', 'str', None), ('Primary action', 'str', None)],
    rows=[[lgas[r['lga_key']]['lga_label'], states[r['state_key']]['state'], states[r['state_key']]['zone'],
           num(lgas[r['lga_key']]['centroid_lat'], 4), num(lgas[r['lga_key']]['centroid_lon'], 4),
           num(r['population'], 0), num(r['avg_readiness'], 1), num(r['gap_index']), int(r['gap_quintile']),
           num(r['median_rank']), r['robustness'], r['primary_action']] for r in act])

T['Priority List'] = dict(
    cols=[('Rank', 'int', '0'), ('LGA', 'str', None), ('Zone', 'str', None), ('Action', 'str', None),
          ('Population', 'dbl', '#,0'), ('Readiness', 'dbl', '0.0'), ('PHCs dark %', 'dbl', '0'),
          ('Skilled birth %', 'dbl', '0'), ('Rank p05', 'dbl', '0'), ('Rank p95', 'dbl', '0'), ('Rank range', 'str', None),
          ('Robustness', 'str', None), ('Funded at ₦1bn', 'str', None)],
    rows=[[int(r['national_rank']), r['lga'], r['zone'], r['primary_action'], num(r['population']),
           num(r['avg_readiness']), num(r['pct_phc_dark']), num(r['skilled_birth_pct']), num(r['rank_p05']),
           num(r['rank_p95']), f"{num(r['rank_p05']):.0f}-{num(r['rank_p95']):.0f}", r['robustness'], 'Yes' if flag(r['funded_at_1bn']) else 'No']
          for r in rd('priority_action_list')])

# ₦ funded by zone for each budget (need-ranked rule), from mart.allocation
fz = defaultdict(float)
for r in rd('allocation'):
    if flag(r['is_funded']):
        fz[(r['scenario'], states[r['state_key']]['zone'])] += num(r['unit_cost']) / 1e6
T['Zone Funding'] = dict(cols=[('Budget', 'str', None), ('Zone', 'str', None), ('Naira millions', 'dbl', '#,0')],
                         rows=[[b, z, round(v, 1)] for (b, z), v in sorted(fz.items())])

ineq = rd('access_inequality')[0]
mc = rd('mc_summary')[0]
assoc_sba = next(r for r in rd('association') if r['outcome'] == 'Skilled birth %' and r['driver'] == 'Avg PHC readiness')
tot_phc = sum(int(r['phc']) for r in zr)
ready = sum(num(r['avg_readiness']) * int(r['phc']) for r in zr) / tot_phc
dark = sum(num(r['pct_phc_dark']) * int(r['phc']) for r in zr) / tot_phc
T['Facility KPI'] = dict(
    cols=[('PHCs', 'int', '#,0'), ('Avg PHC readiness', 'dbl', '0.0'), ('PHCs in dark wards %', 'dbl', '0.0'),
          ('Readiness r skilled birth', 'dbl', '0.00'), ('r CI low', 'dbl', '0.00'), ('r CI high', 'dbl', '0.00'),
          ('Partial r', 'dbl', '0.00'), ('Access Gini', 'dbl', '0.00'), ('PHC share worst 20%', 'dbl', '0.0'),
          ('Robust priority LGAs', 'int', '0'), ('Ranking stability rho', 'dbl', '0.00'), ('Same fifth %', 'dbl', '0.0')],
    rows=[[tot_phc, round(ready, 1), round(dark, 1), num(assoc_sba['r']), num(assoc_sba['r_ci_low']),
           num(assoc_sba['r_ci_high']), num(assoc_sba['r_partial_north']), num(ineq['gini_phc_access']),
           num(ineq['phc_share_worst20_pop']), int(mc['robust_priority_lgas']), num(mc['median_spearman']),
           num(mc['pct_lgas_same_fifth'])]])

T['Readiness Component'] = dict(cols=[('Component', 'str', None), ('Points', 'dbl', '0.0'), ('Maximum', 'dbl', '0')],
                                rows=json.load(open(os.path.join(ROOT, 'mockup', 'data.json')))['components'])

REL = [('State Outcome', 'Round', 'Survey Round', 'Round'), ('Zone Outcome', 'Round', 'Survey Round', 'Round'),
       ('National Round', 'Round', 'Survey Round', 'Round'), ('Strategy', 'Budget', 'Budget', 'Budget'),
       ('Zone Funding', 'Budget', 'Budget', 'Budget')]

# --------------------------------------------------------------------------- measures
NR = "'National Round'"
DELTA = """
			VAR cur = SELECTEDVALUE ( 'Survey Round'[Round] )
			VAR prev = CALCULATE ( MAX ( 'National Trend'[Round] ), 'National Trend'[Round] < cur )
			VAR pv = CALCULATE ( AVERAGE ( 'National Trend'[{c}] ), 'National Trend'[Round] = prev )
			VAR d = [{m}] - pv
			RETURN IF ( ISBLANK ( cur ) || ISBLANK ( pv ), BLANK (),
			    IF ( d < 0, "↘ ", "↗ " ) & FORMAT ( d, "+0.0;-0.0;0.0" ) & "{u} vs NDHS " & prev )"""
MEAS = [
    ('Round selected', "SELECTEDVALUE ( 'Survey Round'[Round label], \"NDHS 2023/24\" )", None),
    ('Under-5 mortality', f"AVERAGE ( {NR}[U5MR] )", '0'),
    ('Under-5 mortality vs previous', DELTA.format(c='U5MR', m='Under-5 mortality', u=''), None),
    ('Zero-dose children %', f"AVERAGE ( {NR}[Zero-dose %] )", '0.0'),
    ('Zero-dose vs previous', DELTA.format(c='Zero-dose %', m='Zero-dose children %', u=' pp'), None),
    ('Skilled birth % (national)', f"AVERAGE ( {NR}[Skilled birth %] )", '0.0'),
    ('Skilled birth vs previous', DELTA.format(c='Skilled birth %', m='Skilled birth % (national)', u=' pp'), None),
    ('PHC readiness score', "MAX ( 'Facility KPI'[Avg PHC readiness] )", '0.0'),
    ('Readiness footnote', "FORMAT ( MAX ( 'Facility KPI'[PHCs] ), \"#,0\" ) & \" PHCs scored 0-100\"", None),
    ('Readiness r', "MAX ( 'Facility KPI'[Readiness r skilled birth] )", '0.00'),
    ('Readiness r note', "\"95% CI \" & FORMAT ( MAX ( 'Facility KPI'[r CI low] ), \"0.00\" ) & \" to \" & FORMAT ( MAX ( 'Facility KPI'[r CI high] ), \"0.00\" )", None),
    ('Gini of PHC access', "MAX ( 'Facility KPI'[Access Gini] )", '0.00'),
    ('Access Gini note', "\"Worst-served 20% hold \" & FORMAT ( MAX ( 'Facility KPI'[PHC share worst 20%] ), \"0\" ) & \"% of PHCs\"", None),
    ('Share of PHCs in dark wards', "MAX ( 'Facility KPI'[PHCs in dark wards %] ) / 100", '0.0%'),
    ('Zero-dose state spread', "\"Highest state: \" & FORMAT ( MAX ( 'State Outcome'[Zero-dose %] ), \"0\" ) & \"%\"", None),
    ('People reached (chosen rule)', "CALCULATE ( SUM ( Strategy[People reached] ), Strategy[Rule] = \"Need-ranked (chosen)\" ) / 1000000", '0.00'),
    ('People reached note', "\"Need-ranked rule, \" & SELECTEDVALUE ( Budget[Budget], \"₦1bn\" )", None),
    ('Reach in robust priority %', "CALCULATE ( AVERAGE ( Strategy[Reach in robust-priority LGAs %] ), Strategy[Rule] = \"Need-ranked (chosen)\" ) / 100", '0.0%'),
    ('PHCs funded (chosen rule)', "CALCULATE ( SUM ( Strategy[PHCs funded] ), Strategy[Rule] = \"Need-ranked (chosen)\" )", '#,0'),
    ('Reach-max extra people %', "DIVIDE ( CALCULATE ( SUM ( Strategy[People reached] ), Strategy[Rule] = \"Reach-maximising\" ), [People reached (chosen rule)] ) - 1", '+0%'),
    ('Robust-priority LGA count', "MAX ( 'Facility KPI'[Robust priority LGAs] )", '0'),
    ('Rank stability rho', "MAX ( 'Facility KPI'[Ranking stability rho] )", '0.00'),
    ('Ranking stability note', "FORMAT ( MAX ( 'Facility KPI'[Same fifth %] ), \"0.0\" ) & \"% of LGAs keep their rank group\"", None),
]

# --------------------------------------------------------------------------- TMDL writer
TYPES = {'int': ('int64', 'Int64.Type'), 'dbl': ('double', 'number'), 'str': ('string', 'text')}


def q(name):
    return name if name.replace('_', '').isalnum() else "'" + name.replace("'", "''") + "'"


def mname(name):
    return name if name.replace('_', '').isalnum() else '#"' + name.replace('"', '""') + '"'


def mval(v):
    if v is None:
        return 'null'
    if isinstance(v, str):
        return '"' + v.replace('"', '""') + '"'
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return repr(v)


def table_tmdl(tname, spec, measures=None):
    L = [f'table {q(tname)}', f'\tlineageTag: {gid("t", tname)}', '']
    for m, expr, fmt in measures or []:
        if '\n' in expr:
            L.append(f'\tmeasure {q(m)} = ```{expr}\n\t\t\t```')
        else:
            L.append(f'\tmeasure {q(m)} = {expr}')
        if fmt:
            L.append(f'\t\tformatString: {fmt}')
        L += [f'\t\tlineageTag: {gid("m", m)}', '']
    for name, typ, fmt in spec['cols']:
        L.append(f'\tcolumn {q(name)}')
        L.append(f'\t\tdataType: {TYPES[typ][0]}')
        if fmt:
            L.append(f'\t\tformatString: {fmt}')
        if name in spec.get('hidden', ()):
            L.append('\t\tisHidden')
        L.append(f'\t\tlineageTag: {gid("c", tname, name)}')
        L.append('\t\tsummarizeBy: none')
        L.append(f'\t\tsourceColumn: {name}')
        if name in spec.get('sort', {}):
            L.append(f'\t\tsortByColumn: {q(spec["sort"][name])}')
        L += ['', '\t\tannotation SummarizationSetBy = User', '']
    ttype = ', '.join(f'{mname(n)} = {TYPES[t][1]}' for n, t, _ in spec['cols'])
    rows = ',\n'.join('\t\t\t\t\t\t{' + ', '.join(mval(v) for v in r) + '}' for r in spec['rows'])
    L += [f'\tpartition {q(tname)} = m', '\t\tmode: import', '\t\tsource =', '\t\t\t\tlet',
          '\t\t\t\t    Source = #table(', f'\t\t\t\t        type table [{ttype}],', '\t\t\t\t        {',
          rows, '\t\t\t\t        }', '\t\t\t\t    )', '\t\t\t\tin', '\t\t\t\t    Source', '',
          '\tannotation PBI_ResultType = Table', '']
    return '\n'.join(L)


def wjson(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(obj, f, indent=2, ensure_ascii=False)
        f.write('\n')


def wtext(path, s):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', encoding='utf-8', newline='\n') as f:
        f.write(s)


def build_model():
    base = os.path.join(OUT, f'{NAME}.SemanticModel')
    wjson(os.path.join(base, '.platform'), {
        '$schema': f'{SCHEMA}/gitIntegration/platformProperties/2.0.0/schema.json',
        'metadata': {'type': 'SemanticModel', 'displayName': NAME},
        'config': {'version': '2.0', 'logicalId': gid('model')}})
    wjson(os.path.join(base, 'definition.pbism'), {
        '$schema': f'{SCHEMA}/item/semanticModel/definitionProperties/1.0.0/schema.json',
        'version': '4.2', 'settings': {}})
    d = os.path.join(base, 'definition')
    wtext(os.path.join(d, 'database.tmdl'), 'database\n\tcompatibilityLevel: 1606\n\n')
    names = [MT] + list(T)
    model = ['model Model', '\tculture: en-US', '\tdefaultPowerBIDataSourceVersion: powerBI_V3',
             '\tsourceQueryCulture: en-US', '\tdataAccessOptions', '\t\tlegacyRedirects', '\t\treturnErrorValuesAsNull',
             '', 'annotation PBI_QueryOrder = ' + json.dumps(names, ensure_ascii=False), '',
             'annotation __PBI_TimeIntelligenceEnabled = 0', '', 'annotation PBI_ProTooling = ["DevMode"]', '']
    model += [f'ref table {q(n)}' for n in names] + ['', 'ref cultureInfo en-US', '']
    wtext(os.path.join(d, 'model.tmdl'), '\n'.join(model))
    wtext(os.path.join(d, 'cultures', 'en-US.tmdl'),
          'cultureInfo en-US\n\n\tlinguisticMetadata =\n\t\t\t{\n\t\t\t  "Version": "1.0.0",\n'
          '\t\t\t  "Language": "en-US"\n\t\t\t}\n\t\tcontentType: json\n\n')
    rel = []
    for ft, fc, tt, tc in REL:
        rel += [f'relationship {gid("rel", ft, fc, tt)}', f'\tfromColumn: {q(ft)}.{q(fc)}',
                f'\ttoColumn: {q(tt)}.{q(tc)}', '']
    wtext(os.path.join(d, 'relationships.tmdl'), '\n'.join(rel))
    tdir = os.path.join(d, 'tables')
    wtext(os.path.join(tdir, MT + '.tmdl'), table_tmdl(
        MT, dict(cols=[('Measure holder', 'int', None)], rows=[[1]], hidden={'Measure holder'}), MEAS))
    for n, spec in T.items():
        wtext(os.path.join(tdir, n + '.tmdl'), table_tmdl(n, spec))


# --------------------------------------------------------------------------- report helpers
def lit(v):
    if isinstance(v, bool):
        s = 'true' if v else 'false'
    elif isinstance(v, (int, float)):
        s = f'{v}D'
    else:
        s = "'" + str(v).replace("'", "''") + "'"
    return {'expr': {'Literal': {'Value': s}}}


def solid(hexc):
    return {'solid': {'color': lit(hexc)}}


def mref(m):
    return {'expr': {'Measure': {'Expression': {'SourceRef': {'Entity': MT}}, 'Property': m}}}


def props(**kw):
    return [{'properties': kw}]


def proj(entity, prop, measure=False, display=None):
    kind = 'Measure' if measure else 'Column'
    p = {'field': {kind: {'Expression': {'SourceRef': {'Entity': entity}}, 'Property': prop}},
         'queryRef': f'{entity}.{prop}', 'nativeQueryRef': prop}
    if display:
        p['displayName'] = display
    return p


def container(title=None, sub=None, sub_measure=None, card=True, pad=(8, 6, 12, 12)):
    o = {}
    if card:
        o['background'] = props(show=lit(True), color=solid(C['card']), transparency=lit(0))
        o['border'] = props(show=lit(True), color=solid(C['line']), radius=lit(2), width=lit(1))
    else:
        o['background'] = props(show=lit(False))
        o['border'] = props(show=lit(False))
    o['dropShadow'] = props(show=lit(False))
    o['padding'] = props(top=lit(pad[0]), bottom=lit(pad[1]), left=lit(pad[2]), right=lit(pad[3]))
    if title:
        o['title'] = props(show=lit(True), text=lit(title), fontFamily=lit('Segoe UI Semibold'), fontSize=lit(11),
                           fontColor=solid(C['ink']), bold=lit(False), alignment=lit('left'), titleWrap=lit(True))
    else:
        o['title'] = props(show=lit(False))
    if sub or sub_measure:
        o['subTitle'] = props(show=lit(True), text=mref(sub_measure) if sub_measure else lit(sub),
                              fontFamily=lit('Segoe UI'), fontSize=lit(8), fontColor=solid(C['muted']),
                              italic=lit(False), titleWrap=lit(True))
    else:
        o['subTitle'] = props(show=lit(False))
    o['visualHeader'] = props(show=lit(False))
    return o


class Page:
    def __init__(self, name, display):
        self.name, self.display, self.visuals, self.z = name, display, [], 0

    def add(self, vname, vtype, x, y, w, h, query=None, objects=None, vco=None, filters=None):
        self.z += 100
        v = {'$schema': f'{SCHEMA}/item/report/definition/visualContainer/2.4.0/schema.json',
             'name': vname, 'position': {'x': x, 'y': y, 'z': self.z, 'height': h, 'width': w, 'tabOrder': self.z},
             'visual': {'visualType': vtype}}
        if query:
            query = dict(query)
            sort = query.pop('sortDefinition', None)
            v['visual']['query'] = {'queryState': query, **({'sortDefinition': sort} if sort else {})}
        if objects:
            v['visual']['objects'] = objects
        if vco:
            v['visual']['visualContainerObjects'] = vco
        v['visual']['drillFilterOtherVisuals'] = True
        if filters:
            v['filterConfig'] = {'filters': filters}
        self.visuals.append(v)
        return v


def textbox(pg, name, x, y, w, h, runs_by_par):
    paras = [{'textRuns': [{'value': t, 'textStyle': st} for t, st in runs]} for runs in runs_by_par]
    pg.add(name, 'textbox', x, y, w, h, objects={'general': [{'properties': {'paragraphs': paras}}]},
           vco=container(card=False, pad=(0, 0, 0, 0)))


def header(pg, question):
    textbox(pg, 'header-title', 16, 8, 480, 52, [
        [('Nigeria Maternal & Child Care Intelligence',
          {'fontFamily': 'Segoe UI Semibold', 'fontSize': '16pt', 'color': C['ink']})],
        [(question, {'fontFamily': 'Segoe UI', 'fontSize': '10pt', 'color': C['muted']})]])
    for i, (pname, label) in enumerate(PAGES):
        on = pname == pg.name
        dflt = {'id': 'default'}
        pg.add(f'nav-{pname}', 'actionButton', 520 + i * 96, 16, 88, 28, objects={
            'icon': [{'properties': {'show': lit(False)}}],
            'text': [{'properties': {'show': lit(True)}},
                     {'properties': {'text': lit(label), 'fontFamily': lit('Segoe UI'), 'fontSize': lit(10),
                                     'fontColor': solid('#FFFFFF' if on else C['ink2']), 'bold': lit(on),
                                     'horizontalAlignment': lit('center'), 'verticalAlignment': lit('middle')},
                      'selector': dflt}],
            'fill': [{'properties': {'show': lit(True)}},
                     {'properties': {'fillColor': solid(C['pillon'] if on else C['pill']), 'transparency': lit(0)},
                      'selector': dflt}],
            'outline': [{'properties': {'show': lit(False)}}],
            'shape': [{'properties': {'tileShape': lit('rectangleRounded'), 'roundEdge': lit(3)}}]},
            vco={**container(card=False, pad=(0, 0, 0, 0)),
                 'visualLink': props(show=lit(True), type=lit('PageNavigation'), navigationSection=lit(pname))})


def slicer(pg, name, x, y, w, h, entity, column, default, sort_entity=None):
    filt = {'filter': {'Version': 2, 'From': [{'Name': 's', 'Entity': entity, 'Type': 0}],
                       'Where': [{'Condition': {'In': {'Expressions': [{'Column': {
                           'Expression': {'SourceRef': {'Source': 's'}}, 'Property': column}}],
                           'Values': [[{'Literal': {'Value': "'" + default + "'"}}]]}}}]}}
    pg.add(name, 'slicer', x, y, w, h, query={'Values': {'projections': [{**proj(entity, column), 'active': True}]}},
           objects={'data': props(mode=lit('Basic')),
                    'general': [{'properties': {'orientation': lit(1), 'filter': filt}}],
                    'selection': props(singleSelect=lit(True), strictSingleSelect=lit(True), selectAllCheckboxEnabled=lit(False)),
                    'header': props(show=lit(False)),
                    'items': props(fontColor=solid(C['ink2']), background=solid(C['pill']), fontFamily=lit('Segoe UI'),
                                   textSize=lit(9), outline=lit('None'), padding=lit(2))},
           vco=container(card=False, pad=(0, 0, 0, 0)))


def card(pg, name, x, y, w, h, measure, title, sub_measure=None, sub=None):
    pg.add(name, 'card', x, y, w, h, query={'Values': {'projections': [proj(MT, measure, True)]}},
           objects={'labels': props(color=solid(C['ink']), fontSize=lit(22), fontFamily=lit('Segoe UI Semibold')),
                    'categoryLabels': props(show=lit(False))},
           vco=container(title, sub, sub_measure))


VL_CONFIG = {
    'autosize': {'type': 'fit', 'contains': 'padding'}, 'background': None, 'font': 'Segoe UI',
    'view': {'stroke': 'transparent'}, 'padding': 4,
    'axis': {'labelColor': C['muted'], 'labelFontSize': 10, 'titleColor': C['muted'], 'titleFontSize': 10,
             'titleFontWeight': 'normal', 'domain': False, 'ticks': False, 'gridColor': C['grid'], 'labelPadding': 4},
    'legend': {'labelColor': C['ink2'], 'labelFontSize': 10, 'titleColor': C['muted'], 'orient': 'top',
               'symbolSize': 60, 'symbolType': 'circle', 'title': None},
    'text': {'color': C['ink2'], 'fontSize': 10}, 'title': {'color': C['ink']}}


def deneb(pg, name, x, y, w, h, fields, spec, title=None, sub=None, sub_measure=None, card_bg=True):
    spec = {'$schema': 'https://vega.github.io/schema/vega-lite/v5.json', 'data': {'name': 'dataset'}, **spec,
            'width': 'container', 'height': 'container'}
    pg.add(name, DENEB, x, y, w, h,
           query={'dataset': {'projections': [proj(e, p, m) for e, p, m in fields]}},
           objects={'vega': props(provider=lit('vegaLite'), jsonSpec=lit(json.dumps(spec, ensure_ascii=False, indent=2)),
                                  jsonConfig=lit(json.dumps(VL_CONFIG, indent=2)), isNewDialogOpen=lit(False),
                                  enableTooltips=lit(True), enableContextMenu=lit(True),
                                  enableHighlight=lit(False), enableSelection=lit(False)),
                    'developer': props(version=lit('1.6.2.1')),
                    'display': props(viewportHeight=lit(float(h)), viewportWidth=lit(float(w)))},
           vco=container(title, sub, sub_measure, card=card_bg))
    SPECS.append((pg.name, name, spec))


SPECS = []
PAGES = [('overview', 'Overview'), ('diagnosis', 'Diagnosis'), ('action', 'Action')]

# ------------------------------------------------------------------ chart specs (Vega-Lite)
def area_by_year(field, color, fmt='.0f'):
    enc = {'x': {'field': 'Year', 'type': 'quantitative', 'title': None, 'axis': {'format': 'd', 'tickCount': 5, 'grid': False}},
           'y': {'field': field, 'type': 'quantitative', 'axis': {'tickCount': 3}, 'title': None},
           'tooltip': [{'field': 'Year', 'type': 'ordinal'}, {'field': field, 'type': 'quantitative', 'format': fmt}]}
    return {'encoding': enc, 'layer': [
        {'mark': {'type': 'area', 'interpolate': 'monotone', 'opacity': 0.15, 'color': color}},
        {'mark': {'type': 'line', 'interpolate': 'monotone', 'strokeWidth': 2, 'color': color}},
        {'transform': [{'window': [{'op': 'rank', 'as': 'r'}], 'sort': [{'field': 'Year', 'order': 'descending'}]},
                       {'filter': 'datum.r == 1'}],
         'layer': [{'mark': {'type': 'point', 'filled': True, 'size': 50, 'color': color}},
                   {'mark': {'type': 'text', 'align': 'right', 'dy': -12, 'fontWeight': 600, 'color': C['ink']},
                    'encoding': {'text': {'field': field, 'format': fmt}}}]}]}


def sparkline(field, color, xfield='Round'):
    return {'encoding': {'x': {'field': xfield, 'type': 'quantitative', 'axis': None},
                         'y': {'field': field, 'type': 'quantitative', 'axis': None, 'scale': {'zero': False}}},
            'layer': [{'mark': {'type': 'area', 'opacity': 0.25, 'color': color, 'interpolate': 'monotone'}},
                      {'mark': {'type': 'line', 'color': color, 'strokeWidth': 1.5, 'interpolate': 'monotone'}},
                      {'transform': [{'window': [{'op': 'rank', 'as': 'r'}], 'sort': [{'field': xfield, 'order': 'descending'}]},
                                     {'filter': 'datum.r == 1'}],
                       'mark': {'type': 'point', 'filled': True, 'size': 30, 'color': color}}]}


ROUT = 'min(width, height) / 2 - 18'
RIN = '(min(width, height) / 2 - 18) * 0.62'


def donut(fold_fields, labels, colors, as_pct=True, extra=None):
    tr = list(extra or []) + [{'fold': fold_fields, 'as': ['Group', 'Value']},
                              {'joinaggregate': [{'op': 'sum', 'field': 'Value', 'as': 'Total'}]},
                              {'calculate': 'datum.Value / datum.Total', 'as': 'Share'}]
    color = {'field': 'Group', 'type': 'nominal', 'scale': {'domain': fold_fields, 'range': colors},
             'legend': {'orient': 'right', 'labelExpr': ' : '.join(
                 f"datum.label == '{f}' ? '{l}'" for f, l in zip(fold_fields, labels)) + " : datum.label"}}
    return {'transform': tr, 'encoding': {'theta': {'field': 'Value', 'type': 'quantitative', 'stack': True},
                                          'color': color, 'order': {'field': 'Group'},
                                          'tooltip': [{'field': 'Group'}, {'field': 'Share', 'format': '.0%'}]},
            'layer': [{'mark': {'type': 'arc', 'innerRadius': {'expr': RIN}, 'outerRadius': {'expr': ROUT},
                                'stroke': C['card'], 'strokeWidth': 2}},
                      {'mark': {'type': 'text', 'radius': {'expr': ROUT + ' + 12'}, 'fontSize': 10, 'color': C['ink2']},
                       'encoding': {'text': {'field': 'Share', 'format': '.0%'}}}]}


def hbar(cat, val, color, fmt='.0f', sort='-x', highlight=None, extra=None, label_at_zero=False):
    col = {'value': color}
    if highlight:
        col = {'condition': {'test': highlight, 'value': C['neg']}, 'value': color}
    return {'transform': list(extra or []),
            'encoding': {'y': {'field': cat, 'type': 'nominal', 'sort': sort, 'title': None,
                               'axis': {'labelColor': C['ink2'], 'labelLimit': 120}},
                         'x': {'field': val, 'type': 'quantitative', 'axis': None},
                         'tooltip': [{'field': cat}, {'field': val, 'format': fmt}]},
            'layer': [{'mark': {'type': 'bar', 'height': {'band': 0.55}, 'cornerRadiusEnd': 2}, 'encoding': {'color': col}},
                      {'mark': {'type': 'text', 'color': C['ink2'], 'align': 'left', 'dx': 4} if label_at_zero else
                       {'type': 'text', 'color': C['ink2'], 'align': {'expr': f"datum['{val}'] < 0 ? 'right' : 'left'"},
                        'dx': {'expr': f"datum['{val}'] < 0 ? -4 : 4"}},
                       'encoding': {'text': {'field': val, 'format': fmt},
                                    **({'x': {'datum': 0, 'type': 'quantitative'}} if label_at_zero else {})}}]}


def build_report():
    base = os.path.join(OUT, f'{NAME}.Report')
    wjson(os.path.join(base, '.platform'), {
        '$schema': f'{SCHEMA}/gitIntegration/platformProperties/2.0.0/schema.json',
        'metadata': {'type': 'Report', 'displayName': NAME}, 'config': {'version': '2.0', 'logicalId': gid('report')}})
    wjson(os.path.join(base, 'definition.pbir'), {
        '$schema': f'{SCHEMA}/item/report/definitionProperties/2.0.0/schema.json', 'version': '4.0',
        'datasetReference': {'byPath': {'path': f'../{NAME}.SemanticModel'}}})
    d = os.path.join(base, 'definition')
    theme = json.load(open(os.path.join(ROOT, 'powerbi', 'theme.json')))
    rr = os.path.join(base, 'StaticResources', 'RegisteredResources')
    os.makedirs(rr, exist_ok=True)
    wjson(os.path.join(rr, 'NigeriaMCH_dark.json'), theme)
    wjson(os.path.join(d, 'report.json'), {
        '$schema': f'{SCHEMA}/item/report/definition/report/3.3.0/schema.json',
        'themeCollection': {'customTheme': {'name': 'NigeriaMCH_dark.json',
                                            'reportVersionAtImport': {'visual': '1.8.95', 'report': '2.0.95', 'page': '1.3.95'},
                                            'type': 'RegisteredResources'}},
        'objects': {'outspacePane': [{'properties': {'expanded': lit(False)}}]},
        'publicCustomVisuals': [DENEB],
        'resourcePackages': [{'name': 'RegisteredResources', 'type': 'RegisteredResources',
                              'items': [{'name': 'NigeriaMCH_dark.json', 'path': 'NigeriaMCH_dark.json', 'type': 'CustomTheme'}]}],
        'settings': {'useEnhancedTooltips': True, 'useStylableVisualContainerHeader': True,
                     'exportDataMode': 'AllowSummarized', 'allowChangeFilterTypes': True}})
    wjson(os.path.join(d, 'version.json'), {'$schema': f'{SCHEMA}/item/report/definition/versionMetadata/1.0.0/schema.json',
                                            'version': '2.0.0'})
    pages = [overview(), diagnosis(), action()]
    wjson(os.path.join(d, 'pages', 'pages.json'), {
        '$schema': f'{SCHEMA}/item/report/definition/pagesMetadata/1.1.0/schema.json',
        'pageOrder': [p.name for p in pages], 'activePageName': pages[0].name})
    for p in pages:
        pd = os.path.join(d, 'pages', p.name)
        wjson(os.path.join(pd, 'page.json'), {
            '$schema': f'{SCHEMA}/item/report/definition/page/2.1.0/schema.json', 'name': p.name,
            'displayName': p.display, 'displayOption': 'FitToPage', 'height': 720, 'width': 1280,
            'objects': {'background': props(color=solid(C['frame']), transparency=lit(0)),
                        'outspace': props(color=solid(C['frame']))}})
        for v in p.visuals:
            wjson(os.path.join(pd, 'visuals', v['name'], 'visual.json'), v)


# ------------------------------------------------------------------ pages
HOVER = {'name': 'hov', 'select': {'type': 'point', 'encodings': ['x'], 'nearest': True, 'on': 'mouseover', 'clear': 'mouseout'}}


def trend_story(field, target, target_label, unit='', color=None):
    """Gradient area + line, first/last callouts, target line, hover crosshair."""
    color = color or C['p1']
    x = {'field': 'Year', 'type': 'quantitative', 'title': None,
         'axis': {'format': 'd', 'tickCount': 4, 'grid': False, 'labelColor': C['faint']}}
    y = {'field': field, 'type': 'quantitative', 'title': None,
         'scale': {'domainMin': 0}, 'axis': {'tickCount': 3, 'labelColor': C['faint'], 'gridDash': [2, 3]}}
    grad = {'x1': 1, 'y1': 1, 'x2': 1, 'y2': 0, 'gradient': 'linear',
            'stops': [{'offset': 0, 'color': C['card']}, {'offset': 1, 'color': color}]}
    first = [{'window': [{'op': 'rank', 'as': 'r'}], 'sort': [{'field': 'Year'}]}, {'filter': 'datum.r == 1'}]
    last = [{'window': [{'op': 'rank', 'as': 'r'}], 'sort': [{'field': 'Year', 'order': 'descending'}]},
            {'filter': 'datum.r == 1'}]
    lab = f"format(datum['{field}'], '.0f') + '{unit}'"
    return {'encoding': {'x': x, 'y': y}, 'layer': [
        {'mark': {'type': 'area', 'interpolate': 'monotone', 'color': grad, 'opacity': 0.35}},
        {'mark': {'type': 'line', 'interpolate': 'monotone', 'strokeWidth': 2.5, 'color': color, 'strokeCap': 'round'}},
        {'data': {'values': [{'t': target}]}, 'layer': [
            {'mark': {'type': 'rule', 'color': C['p3'], 'strokeDash': [4, 4], 'strokeWidth': 1.2},
             'encoding': {'y': {'field': 't', 'type': 'quantitative'}, 'x': None}},
            {'mark': {'type': 'text', 'align': 'left', 'baseline': 'bottom', 'x': 2, 'dy': -3, 'fontSize': 9.5,
                      'color': C['p3'], 'text': target_label},
             'encoding': {'y': {'field': 't', 'type': 'quantitative'}, 'x': None}}]},
        {'transform': first + [{'calculate': lab + " + ' in ' + datum.Year", 'as': 'l'}], 'layer': [
            {'mark': {'type': 'point', 'filled': True, 'size': 36, 'color': C['muted']}},
            {'mark': {'type': 'text', 'align': 'left', 'dx': 6, 'dy': -10, 'fontSize': 10, 'color': C['muted']},
             'encoding': {'text': {'field': 'l'}}}]},
        {'transform': last + [{'calculate': lab, 'as': 'l'}], 'layer': [
            {'mark': {'type': 'point', 'filled': True, 'size': 90, 'color': color, 'stroke': C['card'], 'strokeWidth': 2}},
            {'mark': {'type': 'text', 'align': 'right', 'dy': -16, 'fontSize': 15, 'fontWeight': 600, 'color': C['ink']},
             'encoding': {'text': {'field': 'l'}}}]},
        {'params': [HOVER], 'mark': {'type': 'point', 'opacity': 0, 'size': 400},
         'encoding': {'tooltip': [{'field': 'Year', 'type': 'ordinal'}, {'field': field, 'format': '.1f'}]}},
        {'transform': [{'filter': {'param': 'hov', 'empty': False}}], 'layer': [
            {'mark': {'type': 'rule', 'color': C['muted'], 'strokeDash': [2, 2]}, 'encoding': {'y': None}},
            {'mark': {'type': 'point', 'filled': True, 'size': 60, 'color': C['ink'], 'stroke': color, 'strokeWidth': 2}}]}]}


def radial_rings():
    """Custom donut: one ring per NDHS round, arc = share of births in a facility, centre = latest value."""
    return {
        'transform': [
            {'window': [{'op': 'rank', 'as': 'k'}], 'sort': [{'field': 'Round'}]},
            {'joinaggregate': [{'op': 'max', 'field': 'k', 'as': 'n'}]},
            {'calculate': '0.42 + (datum.k - 1) * 0.12', 'as': 'ri'},
            {'calculate': 'datum.ri + 0.085', 'as': 'ro'},
            {'calculate': '(datum.ri + datum.ro) / 2', 'as': 'rm'},
            {'calculate': '0', 'as': 't0'}, {'calculate': '100', 'as': 't100'},
            {'calculate': "datum.Round == 2024 ? '2023/24' : '' + datum.Round", 'as': 'Survey'},
            {'calculate': "format(datum['Facility delivery %'], '.0f') + '%'", 'as': 'pct'}],
        'encoding': {'radius': {'field': 'ro', 'type': 'quantitative', 'scale': {'type': 'linear', 'domain': [0, 1], 'zero': True}},
                     'radius2': {'field': 'ri'}},
        'layer': [
            {'mark': {'type': 'arc', 'color': C['grid']},
             'encoding': {'theta': {'field': 't0', 'type': 'quantitative', 'scale': {'domain': [0, 100]}},
                          'theta2': {'field': 't100'}}},
            {'mark': {'type': 'arc', 'cornerRadius': 6},
             'encoding': {'theta': {'field': 't0', 'type': 'quantitative'}, 'theta2': {'field': 'Facility delivery %'},
                          'color': {'condition': {'test': 'datum.k == datum.n', 'value': C['p1']}, 'value': '#2A4F59'},
                          'tooltip': [{'field': 'Survey', 'title': 'NDHS'},
                                      {'field': 'Facility delivery %', 'format': '.1f', 'title': 'Births in a facility, %'}]}},
            {'mark': {'type': 'text', 'align': 'right', 'dx': -5, 'fontSize': 9, 'color': C['muted']},
             'encoding': {'theta': {'datum': 0, 'type': 'quantitative'}, 'radius': {'field': 'rm', 'type': 'quantitative'},
                          'radius2': None, 'text': {'field': 'Survey'}}},
            {'transform': [{'filter': 'datum.k == datum.n'}], 'layer': [
                {'mark': {'type': 'text', 'fontSize': 26, 'fontWeight': 600, 'color': C['ink'], 'dy': -6},
                 'encoding': {'text': {'field': 'pct'}, 'radius': None, 'radius2': None}},
                {'mark': {'type': 'text', 'fontSize': 9.5, 'color': C['muted'], 'dy': 14, 'text': 'in a facility'},
                 'encoding': {'radius': None, 'radius2': None}}]}]}


def state_strip(field):
    """Dot strip: every state as a dot (size = population) on its zone row, zone mean as a tick."""
    return {
        'transform': [{'joinaggregate': [{'op': 'mean', 'field': field, 'as': 'zm'}], 'groupby': ['Zone']}],
        'encoding': {'y': {'field': 'Zone', 'type': 'nominal', 'title': None, 'sort': {'field': 'zm', 'order': 'descending'},
                           'axis': {'labelColor': C['ink2'], 'grid': True, 'gridColor': C['grid'], 'gridDash': [1, 3],
                                    'bandPosition': 0.5}},
                     'x': {'field': field, 'type': 'quantitative', 'title': None, 'scale': {'zero': True},
                           'axis': {'tickCount': 4, 'labelColor': C['faint'], 'grid': False}}},
        'layer': [
            {'mark': {'type': 'circle', 'opacity': 0.55, 'stroke': C['card'], 'strokeWidth': 1, 'color': C['p1']},
             'encoding': {'size': {'field': 'Population', 'type': 'quantitative', 'scale': {'range': [20, 260]}, 'legend': None},
                          'tooltip': [{'field': 'State'}, {'field': 'Zone'}, {'field': field, 'format': '.0f'},
                                      {'field': 'Population', 'format': ',.0f'}]}},
            {'mark': {'type': 'tick', 'color': C['ink'], 'thickness': 2.5, 'size': 18},
             'encoding': {'x': {'field': 'zm', 'type': 'quantitative'},
                          'tooltip': [{'field': 'Zone'}, {'field': 'zm', 'format': '.0f', 'title': 'Average of states'}]}},
            {'transform': [{'aggregate': [{'op': 'mean', 'field': field, 'as': 'zm'}], 'groupby': ['Zone']}],
             'mark': {'type': 'text', 'align': 'left', 'x': 'width', 'dx': 8, 'fontSize': 10.5, 'fontWeight': 600, 'color': C['ink']},
             'encoding': {'x': None, 'text': {'field': 'zm', 'format': '.0f'}}}]}


def progress_bars(field):
    """Rounded progress bars: a full track to 100 and a filled pill to the value, '47 of 100' label."""
    return {
        'transform': [{'calculate': '100', 'as': 'full'},
                      {'calculate': f"format(datum['{field}'], '.0f') + ' of 100'", 'as': 'lab'}],
        'encoding': {'y': {'field': 'Zone', 'type': 'nominal', 'title': None, 'sort': {'field': field, 'order': 'descending'},
                           'axis': {'labelColor': C['ink2'], 'labelPadding': 8}},
                     'tooltip': [{'field': 'Zone'}, {'field': field, 'format': '.1f', 'title': 'Zero-dose, % of children'}]},
        'layer': [
            {'mark': {'type': 'bar', 'height': 14, 'cornerRadius': 7, 'color': C['grid']},
             'encoding': {'x': {'field': 'full', 'type': 'quantitative', 'axis': None, 'scale': {'domain': [0, 100]}}}},
            {'mark': {'type': 'bar', 'height': 14, 'cornerRadius': 7},
             'encoding': {'x': {'field': field, 'type': 'quantitative'},
                          'color': {'condition': {'test': f"datum['{field}'] >= 25", 'value': C['neg']}, 'value': '#8A5457'}}},
            {'mark': {'type': 'text', 'align': 'left', 'dx': 8, 'fontSize': 10.5, 'fontWeight': 600, 'color': C['ink']},
             'encoding': {'x': {'field': field, 'type': 'quantitative'}, 'text': {'field': 'lab'}}}]}


def bubble_lollipop():
    """People per PHC by zone: stem to the value, bubble sized by population, national line."""
    v = 'People per PHC'
    return {
        'transform': [{'joinaggregate': [{'op': 'sum', 'field': 'Population', 'as': 'tp'}, {'op': 'sum', 'field': 'PHCs', 'as': 'tc'}]},
                      {'calculate': 'datum.tp / datum.tc', 'as': 'nat'}],
        'encoding': {'y': {'field': 'Zone', 'type': 'nominal', 'title': None, 'sort': {'field': v, 'order': 'descending'},
                           'axis': {'labelColor': C['ink2']}},
                     'x': {'field': v, 'type': 'quantitative', 'title': None, 'scale': {'domainMin': 0},
                           'axis': {'tickCount': 3, 'format': '~s', 'labelColor': C['faint'], 'grid': False}}},
        'layer': [
            {'mark': {'type': 'rule', 'color': C['faint'], 'strokeWidth': 1.5},
             'encoding': {'x': {'datum': 0, 'type': 'quantitative'}, 'x2': {'field': v}}},
            {'mark': {'type': 'circle', 'opacity': 0.9, 'stroke': C['card'], 'strokeWidth': 1.5},
             'encoding': {'size': {'field': 'Population', 'type': 'quantitative', 'scale': {'range': [60, 520]}, 'legend': None},
                          'color': {'condition': {'test': 'datum[\'People per PHC\'] > datum.nat', 'value': C['p1']},
                                    'value': '#2A4F59'},
                          'tooltip': [{'field': 'Zone'}, {'field': v, 'format': ',.0f'},
                                      {'field': 'Population', 'format': ',.0f'}, {'field': 'PHCs', 'format': ',.0f'}]}},
            {'mark': {'type': 'text', 'align': 'left', 'dx': 14, 'fontSize': 10, 'color': C['ink2']},
             'encoding': {'text': {'field': v, 'format': ',.0f'}}},
            {'transform': [{'aggregate': [{'op': 'max', 'field': 'nat', 'as': 'nat'}]}], 'layer': [
                {'mark': {'type': 'rule', 'color': C['p3'], 'strokeDash': [4, 4]},
                 'encoding': {'x': {'field': 'nat', 'type': 'quantitative'}, 'y': None}},
                {'mark': {'type': 'text', 'y': -2, 'baseline': 'bottom', 'align': 'center', 'fontSize': 9.5, 'color': C['p3']},
                 'encoding': {'x': {'field': 'nat', 'type': 'quantitative'}, 'y': None,
                              'text': {'value': 'National'}}}]}]}


def overview():
    """Four KPIs and six custom Deneb visuals on a 3 x 2 grid."""
    pg = Page('overview', 'Overview')
    header(pg, 'Is care for mothers and children reaching more people?')
    slicer(pg, 'slicer-round', 880, 16, 376, 28, 'Survey Round', 'Round label', 'NDHS 2023/24')
    A, G = C['p1'], 16
    KX, KW = [24 + i * 312 for i in range(4)], 296
    kpi = [('Under-5 mortality', 'Under-5 mortality', 'Under-5 mortality vs previous', 'U5MR'),
           ('Zero-dose children %', 'Zero-dose children (%)', 'Zero-dose vs previous', 'Zero-dose %'),
           ('Skilled birth % (national)', 'Skilled birth attendance (%)', 'Skilled birth vs previous', 'Skilled birth %'),
           ('PHC readiness score', 'PHC readiness score', 'Readiness footnote', None)]
    for i, (m, t, s, spark) in enumerate(kpi):
        card(pg, f'kpi-{i+1}', KX[i], 68, KW, 100, m, t, sub_measure=s)
        if spark:
            deneb(pg, f'kpi-{i+1}-spark', KX[i] + 196, 112, 88, 40, [('National Trend', 'Round', False),
                  ('National Trend', spark, False)], sparkline(spark, A), card_bg=False)
    CX, CW, H = [24 + i * 416 for i in range(3)], 400, 252
    Y1, Y2 = 184, 184 + H + G
    deneb(pg, 'u5mr-year', CX[0], Y1, CW, H, [('Annual', 'Year', False), ('Annual', 'U5MR', False)],
          trend_story('U5MR', 25, 'SDG 2030 target: 25'),
          'Under-5 mortality trend', 'Deaths per 1,000 live births')
    deneb(pg, 'dtp3-year', CX[1], Y1, CW, H, [('Annual', 'Year', False), ('Annual', 'DTP3 %', False)],
          trend_story('DTP3 %', 90, 'IA2030 target: 90%', '%'),
          'DTP3 vaccination trend', '% of infants vaccinated')
    deneb(pg, 'birth-rings', CX[2], Y1, CW, H, [('National Trend', 'Round', False),
          ('National Trend', 'Facility delivery %', False)], radial_rings(),
          'Births in a health facility', 'One ring per survey, 2003 to 2023/24')
    deneb(pg, 'u5mr-states', CX[0], Y2, CW, H, [('State Outcome', f, False) for f in ('State', 'Zone', 'U5MR', 'Population')],
          state_strip('U5MR'), 'Under-5 mortality by state', 'Each dot is a state, bar is the zone average')
    deneb(pg, 'zd-waffle', CX[1], Y2, CW, H, [('Zone Outcome', 'Zone', False), ('Zone Outcome', 'Zero-dose %', False)],
          progress_bars('Zero-dose %'), 'Zero-dose children by zone', 'Per 100 children aged 12-23 months')
    deneb(pg, 'ppp-bubbles', CX[2], Y2, CW, H, [('Zone', f, False) for f in ('Zone', 'People per PHC', 'Population', 'PHCs')],
          bubble_lollipop(), 'People per PHC by zone', 'Gold line is the national average')
    return pg


def diagnosis():
    pg = Page('diagnosis', 'Diagnosis')
    header(pg, 'What explains weak outcomes: how many PHCs, or how ready they are?')
    slicer(pg, 'slicer-round', 880, 16, 376, 28, 'Survey Round', 'Round label', 'NDHS 2023/24')
    X = [16 + i * 251 for i in range(5)]
    cards = [('PHC readiness score', 'PHC readiness score', None, 'Readiness footnote'),
             ('Readiness r', 'Readiness vs skilled birth (r)', None, 'Readiness r note'),
             ('Gini of PHC access', 'PHC access inequality (Gini)', None, 'Access Gini note'),
             ('Share of PHCs in dark wards', 'PHCs without reliable power', 'Wards under 20% electricity access', None),
             ('Zero-dose children %', 'Zero-dose children (%)', None, 'Zero-dose vs previous')]
    for i, (m, t, s, sm) in enumerate(cards):
        card(pg, f'kpi-{i+1}', X[i], 62, 243, 96, m, t, sub=s, sub_measure=sm)
    # forest plot with a native outcome slicer
    slicer(pg, 'slicer-outcome', 330, 172, 316, 28, 'Association', 'Outcome', 'Skilled birth %')
    forest = {
        'transform': [{'calculate': "format(datum.r, '.2f') + (datum['p value'] < 0.001 ? '  p<0.001' : '  p=' + format(datum['p value'], '.3f'))", 'as': 'lab'}],
        'encoding': {'y': {'field': 'Driver', 'type': 'nominal', 'title': None, 'sort': {'field': 'r', 'order': 'descending'},
                           'axis': {'labelColor': C['ink2'], 'labelLimit': 200}}},
        'layer': [
            {'mark': {'type': 'rule', 'color': C['faint']}, 'encoding': {'x': {'datum': 0, 'type': 'quantitative'}}},
            {'mark': {'type': 'rule', 'strokeWidth': 3, 'opacity': 0.6},
             'encoding': {'x': {'field': 'CI low', 'type': 'quantitative', 'scale': {'domain': [-1, 1]},
                                'title': 'Correlation across 37 states (95% CI)', 'axis': {'tickCount': 5}},
                          'x2': {'field': 'CI high'},
                          'color': {'condition': {'test': "datum['CI low'] > 0 || datum['CI high'] < 0",
                                                  'value': C['p2']}, 'value': C['faint']}}},
            {'mark': {'type': 'tick', 'color': C['p3'], 'thickness': 2, 'size': 14},
             'encoding': {'x': {'field': 'Partial r', 'type': 'quantitative'},
                          'tooltip': [{'field': 'Partial r', 'format': '.2f', 'title': 'Partial r (North/South)'},
                                      {'field': 'Partial p', 'format': '.3f'}]}},
            {'mark': {'type': 'point', 'filled': True, 'size': 80, 'stroke': C['card'], 'strokeWidth': 1.5},
             'encoding': {'x': {'field': 'r', 'type': 'quantitative'},
                          'color': {'condition': {'test': 'datum.r < 0', 'value': C['neg']}, 'value': C['p2']},
                          'tooltip': [{'field': 'Driver'}, {'field': 'r', 'format': '.2f'},
                                      {'field': 'CI low', 'format': '.2f'}, {'field': 'CI high', 'format': '.2f'},
                                      {'field': 'p value', 'format': '.4f'}, {'field': 'Verdict'}]}},
            {'mark': {'type': 'text', 'align': 'left', 'x': 'width', 'dx': 8, 'color': C['ink2']},
             'encoding': {'text': {'field': 'lab'}}}]}
    deneb(pg, 'forest', 16, 166, 636, 272, [('Association', f, False) for f in
          ('Outcome', 'Driver', 'r', 'CI low', 'CI high', 'p value', 'Partial r', 'Partial p', 'Verdict')], forest,
          'Drivers of health outcomes', 'Correlation across 37 states with 95% CI')
    scatter = {
        'layer': [
            {'mark': {'type': 'circle', 'opacity': 0.9, 'stroke': C['card'], 'strokeWidth': 1},
             'encoding': {'x': {'field': 'Avg PHC readiness', 'type': 'quantitative', 'scale': {'zero': False},
                                'title': 'Avg PHC readiness (0-100)'},
                          'y': {'field': 'Skilled birth 2023/24', 'type': 'quantitative', 'title': 'Skilled birth %',
                                'scale': {'domain': [0, 100]}, 'axis': {'tickCount': 5}},
                          'color': {'field': 'Region', 'type': 'nominal',
                                    'scale': {'domain': ['Northern states', 'Southern states'], 'range': [C['p3'], C['p2']]}},
                          'size': {'value': 60},
                          'tooltip': [{'field': 'State'}, {'field': 'Avg PHC readiness', 'format': '.1f'},
                                      {'field': 'Skilled birth 2023/24', 'format': '.1f'}]}},
            {'transform': [{'regression': 'Skilled birth 2023/24', 'on': 'Avg PHC readiness'}],
             'mark': {'type': 'line', 'strokeDash': [4, 3], 'color': C['p3']},
             'encoding': {'x': {'field': 'Avg PHC readiness', 'type': 'quantitative'},
                          'y': {'field': 'Skilled birth 2023/24', 'type': 'quantitative'}}},
            {'transform': [{'window': [{'op': 'rank', 'as': 'hi'}], 'sort': [{'field': 'Skilled birth 2023/24', 'order': 'descending'}]},
                           {'window': [{'op': 'rank', 'as': 'lo'}], 'sort': [{'field': 'Skilled birth 2023/24'}]},
                           {'filter': 'datum.hi <= 2 || datum.lo <= 2'}],
             'mark': {'type': 'text', 'align': 'left', 'dx': 7, 'fontSize': 9, 'color': C['muted']},
             'encoding': {'x': {'field': 'Avg PHC readiness', 'type': 'quantitative'},
                          'y': {'field': 'Skilled birth 2023/24', 'type': 'quantitative'}, 'text': {'field': 'State'}}}]}
    deneb(pg, 'scatter', 660, 166, 604, 272, [('State', f, False) for f in
          ('State', 'Region', 'Avg PHC readiness', 'Skilled birth 2023/24')], scatter,
          'PHC readiness vs skilled birth', 'Each dot is a state')
    lorenz = {'layer': [
        {'data': {'values': [{'a': 0}, {'a': 1}]}, 'mark': {'type': 'line', 'strokeDash': [4, 3], 'color': C['faint']},
         'encoding': {'x': {'field': 'a', 'type': 'quantitative'}, 'y': {'field': 'a', 'type': 'quantitative'}}},
        {'mark': {'type': 'area', 'color': C['neg'], 'opacity': 0.18},
         'encoding': {'x': {'field': 'People share', 'type': 'quantitative', 'axis': {'format': '.0%', 'tickCount': 5},
                            'title': 'Share of people, worst-served LGAs first'},
                      'y': {'field': 'PHC share', 'type': 'quantitative', 'axis': {'format': '.0%', 'tickCount': 5}, 'title': None},
                      'y2': {'field': 'People share'}}},
        {'mark': {'type': 'line', 'color': C['p2'], 'strokeWidth': 2},
         'encoding': {'x': {'field': 'People share', 'type': 'quantitative'}, 'y': {'field': 'PHC share', 'type': 'quantitative'},
                      'order': {'field': 'Step'}}},
        {'transform': [{'calculate': "format(datum['People share'], '.0%')", 'as': 'Worst-served people'},
                       {'calculate': "format(datum['PHC share'], '.1%')", 'as': 'Share of PHCs they have'}],
         'params': [{'name': 'hov', 'select': {'type': 'point', 'encodings': ['x'], 'nearest': True,
                                               'on': 'mouseover', 'clear': 'mouseout'}}],
         'mark': {'type': 'point', 'opacity': 0, 'size': 300},
         'encoding': {'x': {'field': 'People share', 'type': 'quantitative'}, 'y': {'field': 'PHC share', 'type': 'quantitative'},
                      'tooltip': [{'field': 'Worst-served people'}, {'field': 'Share of PHCs they have'}]}},
        {'transform': [{'filter': {'param': 'hov', 'empty': False}}],
         'layer': [{'mark': {'type': 'rule', 'color': C['muted'], 'strokeDash': [2, 2]},
                    'encoding': {'x': {'field': 'People share', 'type': 'quantitative'}}},
                   {'mark': {'type': 'point', 'filled': True, 'size': 70, 'color': C['p2'], 'stroke': C['card']},
                    'encoding': {'x': {'field': 'People share', 'type': 'quantitative'},
                                 'y': {'field': 'PHC share', 'type': 'quantitative'}}}]}]}
    deneb(pg, 'lorenz', 16, 446, 410, 262, [('Lorenz', f, False) for f in ('Step', 'People share', 'PHC share')], lorenz,
          'PHC access inequality', 'Share of PHCs held by the least-served people')
    mapspec = {'projection': {'type': 'mercator'}, 'layer': [
        {'mark': {'type': 'circle', 'size': 6, 'color': C['faint'], 'opacity': 0.6},
         'encoding': {'longitude': {'field': 'Longitude', 'type': 'quantitative'},
                      'latitude': {'field': 'Latitude', 'type': 'quantitative'}}},
        {'transform': [{'filter': "datum['Gap fifth'] == 1"}],
         'mark': {'type': 'circle', 'opacity': 0.9, 'stroke': C['card'], 'strokeWidth': 0.8},
         'encoding': {'longitude': {'field': 'Longitude', 'type': 'quantitative'},
                      'latitude': {'field': 'Latitude', 'type': 'quantitative'},
                      'size': {'field': 'Population', 'type': 'quantitative', 'scale': {'range': [15, 220]}, 'legend': None},
                      'color': {'field': 'Primary action', 'type': 'nominal', 'legend': {'orient': 'right', 'labelLimit': 140},
                                'scale': {'domain': list(ACTION_COL), 'range': list(ACTION_COL.values())}},
                      'tooltip': [{'field': 'LGA'}, {'field': 'Primary action'}, {'field': 'Population', 'format': ',.0f'},
                                  {'field': 'Median rank'}, {'field': 'Robustness'}]}}]}
    deneb(pg, 'lga-map', 434, 446, 410, 262, [('LGA', f, False) for f in
          ('LGA', 'Latitude', 'Longitude', 'Population', 'Gap fifth', 'Primary action', 'Median rank', 'Robustness')],
          mapspec, 'Recommended action by LGA', '155 worst-served LGAs')
    dumb = {
        'transform': [{'window': [{'op': 'rank', 'as': 'lo'}], 'sort': [{'field': 'Skilled birth change'}]},
                      {'window': [{'op': 'rank', 'as': 'hi'}], 'sort': [{'field': 'Skilled birth change', 'order': 'descending'}]},
                      {'filter': 'datum.lo <= 6 || datum.hi <= 5'},
                      {'calculate': "datum['Skilled birth change'] <= -10 ? 'fall' : datum['Skilled birth change'] >= 10 ? 'gain' : 'flat'", 'as': 'Call'}],
        'encoding': {'y': {'field': 'State', 'type': 'nominal', 'title': None,
                           'sort': {'field': 'Skilled birth change', 'order': 'ascending'},
                           'axis': {'labelColor': C['ink2'], 'grid': False}},
                     'tooltip': [{'field': 'State'}, {'field': 'Skilled birth 2013', 'format': '.1f', 'title': '2013'},
                                 {'field': 'Skilled birth 2023/24', 'format': '.1f', 'title': '2023/24'},
                                 {'field': 'Skilled birth change', 'format': '+.1f', 'title': 'Change, points'},
                                 {'field': 'Trend'}]},
        'layer': [
            {'mark': {'type': 'rule', 'strokeWidth': 2},
             'encoding': {'x': {'field': 'Skilled birth 2013', 'type': 'quantitative', 'scale': {'domain': [0, 100]},
                                'title': None, 'axis': {'tickCount': 5, 'labelExpr': "datum.value + '%'"}},
                          'x2': {'field': 'Skilled birth 2023/24'},
                          'color': {'field': 'Call', 'legend': None,
                                    'scale': {'domain': ['fall', 'flat', 'gain'], 'range': [C['neg'], C['faint'], C['p2']]}}}},
            {'mark': {'type': 'point', 'size': 40, 'color': C['muted'], 'filled': False, 'strokeWidth': 1.5},
             'encoding': {'x': {'field': 'Skilled birth 2013', 'type': 'quantitative'}}},
            {'mark': {'type': 'point', 'size': 60, 'filled': True, 'opacity': 1},
             'encoding': {'x': {'field': 'Skilled birth 2023/24', 'type': 'quantitative'},
                          'color': {'field': 'Call', 'legend': None}}},
            {'mark': {'type': 'text', 'align': 'left', 'x': 'width', 'dx': 6, 'fontSize': 10},
             'encoding': {'text': {'field': 'Skilled birth change', 'format': '+.0f'},
                          'color': {'field': 'Call', 'legend': None}}}]}
    deneb(pg, 'sba-dumbbell', 852, 446, 412, 262, [('State', f, False) for f in
          ('State', 'Skilled birth 2013', 'Skilled birth 2023/24', 'Skilled birth change', 'Trend')], dumb,
          'Skilled birth change by state', '2013 (hollow) vs 2023/24 (solid)')
    return pg


def action():
    pg = Page('action', 'Action')
    header(pg, 'Where should the next naira go, and what should it buy?')
    slicer(pg, 'slicer-budget', 880, 16, 376, 28, 'Budget', 'Budget', '₦1bn')
    X = [16 + i * 251 for i in range(5)]
    cards = [('People reached (chosen rule)', 'People reached (millions)', 'People reached note'),
             ('Reach in robust priority %', 'Reach in priority LGAs', None),
             ('PHCs funded (chosen rule)', 'PHCs funded', None),
             ('Robust-priority LGA count', 'Priority LGAs', None),
             ('Rank stability rho', 'Ranking stability', 'Ranking stability note')]
    subs = {1: 'Selected budget', 2: '₦3.2m per PHC per year', 3: 'Stable across 1,000 scenarios'}
    for i, (m, t, sm) in enumerate(cards):
        card(pg, f'kpi-{i+1}', X[i], 62, 243, 96, m, t, sub=subs.get(i), sub_measure=sm)
    BARS = [{'mark': {'type': 'bar', 'color': C['grid'], 'cornerRadius': 4, 'height': {'band': 0.5}},
             'encoding': {'x': {'datum': 0, 'type': 'quantitative'}, 'x2': {'field': 'track'}}},
            {'mark': {'type': 'bar', 'cornerRadius': 4, 'height': {'band': 0.5}},
             'encoding': {'x2': {'datum': 0}, 'color': {'condition': {'test': "datum.hi", 'value': C['p1']}, 'value': '#4A5A60'}}}]
    rules = ['Need-ranked (chosen)', 'Reach-maximising', 'Population share by state', 'Equal split by state']
    reach = {'transform': [{'calculate': "datum['People reached'] / 1e6", 'as': 'm'},
                           {'calculate': "datum.Rule == 'Need-ranked (chosen)'", 'as': 'hi'},
                           {'calculate': '6', 'as': 'track'},
                           {'calculate': "format(datum.m, '.2f') + 'm'", 'as': 'lab'}],
             'encoding': {'y': {'field': 'Rule', 'type': 'nominal', 'sort': rules, 'title': None,
                                'axis': {'labelColor': C['ink2'], 'labelLimit': 240, 'labelPadding': 8}},
                          'x': {'field': 'm', 'type': 'quantitative', 'title': None, 'scale': {'domain': [0, 6]}, 'axis': None},
                          'tooltip': [{'field': 'Rule'}, {'field': 'People reached', 'format': ',.0f'},
                                      {'field': 'Reach in robust-priority LGAs %', 'format': '.1f', 'title': '% in priority LGAs'}]},
             'layer': BARS + [{'mark': {'type': 'text', 'align': 'left', 'dx': 8, 'fontSize': 11, 'color': C['ink']},
                               'encoding': {'text': {'field': 'lab'}}}]}
    deneb(pg, 'reach-rule', 16, 166, 500, 262, [('Strategy', f, False) for f in
          ('Rule', 'People reached', 'Reach in robust-priority LGAs %')], reach,
          'People reached by allocation rule', 'Millions of people, selected budget')
    frontier = {'encoding': {'x': {'field': 'Reach in robust-priority LGAs %', 'type': 'quantitative',
                                   'title': 'Reach in robust-priority LGAs %', 'scale': {'domain': [0, 100]}},
                             'y': {'field': 'People reached', 'type': 'quantitative', 'title': None,
                                   'axis': {'format': '~s', 'tickCount': 5}},
                             'color': {'field': 'Rule', 'type': 'nominal', 'sort': rules, 'legend': {'labelLimit': 220},
                                       'scale': {'domain': rules, 'range': [C['p2'], C['p3'], C['p4'], C['faint']]}},
                             'detail': {'field': 'Rule'}},
                'layer': [{'mark': {'type': 'line', 'strokeWidth': 1, 'opacity': 0.5}, 'encoding': {'order': {'field': 'Budget'}}},
                          {'mark': {'type': 'circle', 'opacity': 0.95, 'stroke': C['card']},
                           'encoding': {'size': {'field': 'Budget', 'type': 'ordinal', 'sort': ['₦0.5bn', '₦1bn', '₦2bn'],
                                                 'scale': {'range': [50, 120, 240]}, 'legend': None},
                                        'tooltip': [{'field': 'Rule'}, {'field': 'Budget'},
                                                    {'field': 'People reached', 'format': ',.0f'},
                                                    {'field': 'Reach in robust-priority LGAs %', 'format': '.1f'}]}}]}
    deneb(pg, 'frontier', 524, 166, 740, 262, [('Strategy Frontier', f, False) for f in
          ('Budget', 'Rule', 'People reached', 'Reach in robust-priority LGAs %')], frontier,
          'Reach vs targeting by allocation rule', 'Each dot is a budget level')
    need = {'transform': [{'filter': "datum['Gap fifth'] == 1"},
                          {'aggregate': [{'op': 'count', 'as': 'LGAs'}, {'op': 'sum', 'field': 'Population', 'as': 'People'}],
                           'groupby': ['Primary action']},
                          {'calculate': 'datum.People / 1e6', 'as': 'm'},
                          {'joinaggregate': [{'op': 'max', 'field': 'm', 'as': 'mx'}]},
                          {'calculate': 'datum.m == datum.mx', 'as': 'hi'},
                          {'calculate': "format(datum.m, '.1f') + 'm  ·  ' + datum.LGAs + ' LGAs'", 'as': 'lab'}],
            'encoding': {'y': {'field': 'Primary action', 'type': 'nominal', 'sort': '-x', 'title': None, 'axis': None,
                               'scale': {'paddingInner': 0.55, 'paddingOuter': 0.6}},
                         'x': {'field': 'm', 'type': 'quantitative', 'title': None, 'scale': {'domain': [0, 26]}, 'axis': None},
                         'tooltip': [{'field': 'Primary action'}, {'field': 'LGAs'}, {'field': 'People', 'format': ',.0f'}]},
            'layer': [{'mark': {'type': 'bar', 'cornerRadius': 4},
                       'encoding': {'x2': {'datum': 0},
                                    'color': {'condition': {'test': "datum.hi", 'value': C['p1']}, 'value': '#4A5A60'}}},
                      {'mark': {'type': 'text', 'align': 'left', 'baseline': 'bottom', 'dy': -10, 'fontSize': 11, 'color': C['ink2']},
                       'encoding': {'x': {'datum': 0}, 'text': {'field': 'Primary action'}}},
                      {'mark': {'type': 'text', 'align': 'left', 'dx': 8, 'fontSize': 10.5, 'color': C['ink']},
                       'encoding': {'text': {'field': 'lab'}}}]}
    deneb(pg, 'need-action', 16, 436, 300, 272, [('LGA', f, False) for f in ('LGA', 'Gap fifth', 'Primary action', 'Population')],
          need, 'Recommended action', 'Millions of people in the 155 worst-served LGAs')
    wf = {'transform': [{'calculate': "replace(replace(datum.Zone, 'North ', 'N '), 'South ', 'S ')", 'as': 'Z'},
                        {'window': [{'op': 'sum', 'field': 'Naira millions', 'as': 'end'}],
                         'sort': [{'field': 'Naira millions', 'order': 'descending'}]},
                        {'calculate': "datum.end - datum['Naira millions']", 'as': 'start'}],
          'encoding': {'x': {'field': 'Z', 'type': 'nominal', 'sort': {'field': 'Naira millions', 'order': 'descending'},
                             'title': None, 'axis': {'labelAngle': 0, 'labelColor': C['ink2']}},
                       'tooltip': [{'field': 'Zone'}, {'field': 'Naira millions', 'format': ',.0f', 'title': '₦ millions'}]},
          'layer': [{'mark': {'type': 'bar', 'color': C['p1'], 'width': {'band': 0.7}, 'cornerRadius': 3},
                     'encoding': {'y': {'field': 'start', 'type': 'quantitative', 'title': None,
                                        'axis': {'tickCount': 3, 'labelColor': C['faint'], 'gridDash': [2, 3]}},
                                  'y2': {'field': 'end'}}},
                    {'mark': {'type': 'text', 'dy': -8, 'fontSize': 10.5, 'color': C['ink2']},
                     'encoding': {'y': {'field': 'end', 'type': 'quantitative'}, 'text': {'field': 'Naira millions', 'format': ',.0f'}}}]}
    deneb(pg, 'waterfall', 324, 436, 300, 272, [('Zone Funding', f, False) for f in ('Budget', 'Zone', 'Naira millions')], wf,
          'Funding by zone', '₦ millions, selected budget')
    plist = {
        'transform': [{'filter': 'datum.Rank <= 10'},
                      {'calculate': "datum.LGA", 'as': 'Row'}],
        'encoding': {'y': {'field': 'Row', 'type': 'nominal', 'title': None, 'sort': {'field': 'Rank'},
                           'axis': {'labelColor': C['ink2'], 'labelFontSize': 10, 'labelLimit': 160, 'labelPadding': 8}},
                     'tooltip': [{'field': 'LGA'}, {'field': 'Action'}, {'field': 'Population', 'format': ',.0f'},
                                 {'field': 'Rank'}, {'field': 'Rank p05', 'title': 'Best rank'},
                                 {'field': 'Rank p95', 'title': 'Worst rank'}, {'field': 'Funded at ₦1bn'}]},
        'layer': [
            {'mark': {'type': 'rule', 'strokeWidth': 3, 'strokeCap': 'round', 'color': C['faint']},
             'encoding': {'x': {'field': 'Rank p05', 'type': 'quantitative', 'scale': {'domain': [0, 150]}, 'title': None,
                                'axis': {'tickCount': 3, 'grid': False, 'labelColor': C['faint']}},
                          'x2': {'field': 'Rank p95'}}},
            {'mark': {'type': 'circle', 'size': 80, 'color': C['p1'], 'opacity': 1, 'stroke': C['card'], 'strokeWidth': 1.5},
             'encoding': {'x': {'field': 'Rank', 'type': 'quantitative'}}},
            {'mark': {'type': 'text', 'align': 'left', 'x': 'width', 'dx': 10, 'fontSize': 10, 'color': C['ink2']},
             'encoding': {'x': None, 'text': {'field': 'Action'}}}]}
    deneb(pg, 'priority-table', 632, 436, 632, 272, [('Priority List', f, False) for f in
          ('Rank', 'LGA', 'Action', 'Population', 'Rank p05', 'Rank p95', 'Funded at ₦1bn')], plist,
          'Top 10 priority LGAs', 'Dot is the rank, line is the likely range')
    return pg


def main():
    if os.path.isdir(OUT):
        shutil.rmtree(OUT)
    os.makedirs(OUT)
    wjson(os.path.join(OUT, f'{NAME}.pbip'), {
        '$schema': f'{SCHEMA}/pbip/pbipProperties/1.0.0/schema.json', 'version': '1.0',
        'artifacts': [{'report': {'path': f'{NAME}.Report'}}], 'settings': {'enableAutoRecovery': True}})
    wtext(os.path.join(OUT, '.gitignore'), '**/.pbi/localSettings.json\n**/.pbi/cache.abf\n')
    build_model()
    build_report()
    sd = os.path.join(ROOT, 'powerbi', 'pbip_specs')   # copies for compile checks and previews
    shutil.rmtree(sd, ignore_errors=True)
    for page, name, spec in SPECS:
        wjson(os.path.join(sd, f'{page}__{name}.json'), spec)
    print(f'wrote {OUT}: {len(T) + 1} tables, {len(MEAS)} measures, {len(SPECS)} Deneb visuals')


if __name__ == '__main__':
    main()
