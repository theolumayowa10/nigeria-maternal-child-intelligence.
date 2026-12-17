import json, sys, pandas as pd, numpy as np
import os; R=os.path.join(os.path.dirname(os.path.abspath(__file__)),'..','data')+'/'; M=R+'marts/'
rd=lambda f,**k: pd.read_csv(f, low_memory=False, true_values=['t'], false_values=['f'], **k)
st=rd(M+'dim_state.csv'); lga=rd(M+'dim_lga.csv'); fac=rd(M+'fact_facility.csv'); own=rd(M+'dim_ownership.csv'); ft=rd(M+'dim_facility_type.csv')
wc=rd(M+'fact_ward_coverage.csv'); gap=rd(M+'lga_gap.csv'); alloc=rd(M+'allocation.csv'); lg=rd(M+'dim_lga.csv')
sr=rd(R+'raw/ndhs_state_rounds.csv'); zr=rd(R+'raw/ndhs_zone_rounds.csv'); nr=rd(R+'raw/ndhs_national_rounds.csv'); wdi=rd(R+'raw/wdi_annual_2000_2024.csv')
fac=fac.merge(own,on='ownership_key').merge(st,on='state_key').merge(ft,on='facility_type_key')
P=fac[fac.is_primary & fac.is_operational].copy()
g=gap.merge(lg[['lga_key','lga_label','centroid_lat','centroid_lon']],on='lga_key').merge(st,on='state_key')
D={}
D['national']=nr.to_dict('records'); D['zones_r']=zr.to_dict('records'); D['states_r']=sr.to_dict('records')
D['wdi']=wdi.where(wdi.notna(),None).to_dict('records')
# facility aggregates by state & zone
def agg(df,key):
    a=df.groupby(key).agg(phc=('facility_key','count'),ready=('readiness_score','mean'),
        fnc=('functional_status',lambda s:100*(s=='Functional').mean()),
        dark=('power_band_key',lambda s:100*s.isin([0,1]).mean())).reset_index()
    return a
ps=g.groupby('state').agg(pop=('population','sum'),wphc=('primary_facilities','sum'),wnp=('wards_without_phc','sum'),pnp=('pop_without_phc','sum')).reset_index()
sa=agg(P,'state').merge(ps,on='state').merge(st[['state','zone']],on='state'); sa['ppp']=sa['pop']/sa.wphc
za=agg(P,'zone'); pz=sa.groupby('zone').agg(pop=('pop','sum'),wphc=('wphc','sum'),wnp=('wnp','sum'),pnp=('pnp','sum')).reset_index()
za=za.merge(pz,on='zone'); za['ppp']=za['pop']/za.wphc
# ownership split per state for matrix
for o,lab in [('Public','pub'),('Private','prv')]:
    x=P[P.ownership==o].groupby('state').agg(**{lab+'_n':('facility_key','count'),lab+'_ready':('readiness_score','mean'),lab+'_dark':('power_band_key',lambda s:100*s.isin([0,1]).mean())}).reset_index()
    sa=sa.merge(x,on='state',how='left')
D['states']=sa.round(2).where(sa.notna(),None).to_dict('records'); D['zones']=za.round(2).to_dict('records')
# readiness bands per zone (map donuts)
bz=P.groupby(['zone','readiness_band']).size().unstack(fill_value=0); D['zone_bands']={z:{b:int(v) for b,v in r.items()} for z,r in bz.iterrows()}
zc=P[P.is_locatable].groupby('zone')[['latitude','longitude']].median(); D['zone_xy']={z:[round(r.latitude,3),round(r.longitude,3)] for z,r in zc.iterrows()}
D['points']=fac[fac.latitude.notna() & fac.is_locatable][['latitude','longitude']].sample(6000,random_state=2).round(3).values.tolist()
D['owner']=[[k,int(v)] for k,v in P.ownership_type.replace({'Private for profit':'Private','Private not for profit':'Private','Federal Government':'State Government','Military & Paramilitary Formations':'Not recorded'}).value_counts().items()]
comp=[('Operating status','pts_status',35),('Power','pts_power',25),('Service scope','pts_scope',20),('Verified location','pts_location',10),('Public, BHCPF-eligible','pts_public',10)]
D['components']=[[a,round(P[c].mean(),1),m] for a,c,m in comp]
K=dict(primary=len(P),ready=round(P.readiness_score.mean(),1),func=round(100*(P.functional_status=='Functional').mean(),1),
   dark=round(100*P.power_band_key.isin([0,1]).mean(),1),wards=len(wc),wnp=int((wc.primary_facilities==0).sum()),
   pnp=float(wc.loc[wc.primary_facilities==0,'population_2025'].sum()),pop=float(wc.population_2025.sum()),ppp=float(wc.population_2025.sum()/wc.primary_facilities.sum()),
   critical=int((P.readiness_score<40).sum()),lgas10k=int((g.pop_per_phc>10000).sum()))
D['kpi']=K
def curve(s,n=40):
    s=np.sort(np.asarray(s,dtype=float)); s=s[~np.isnan(s)]; i=np.linspace(0,len(s)-1,n).astype(int); return [round(float(s[j]),1) for j in i]
D['curves']=dict(ready=curve(g.avg_readiness)[::-1],ppp=curve(g.pop_per_phc.clip(upper=40000)),dark=curve(g.pct_phc_dark),unserved=curve(100*g.pop_without_phc/g.population),func=curve(P.groupby('lga_key').functional_status.apply(lambda s:100*(s=='Functional').mean())))
# investment
A={}
for sc,d in alloc.groupby('scenario'):
    f=d[d.is_funded].merge(st,on='state_key')
    fl=g[g.lga_key.isin(f.lga_key.unique())]
    byz=f.groupby('zone').agg(cost=('unit_cost','sum'),n=('facility_key','count'),reach=('catchment_pop','sum')).reindex(za.zone).fillna(0).reset_index()
    byz['alloc_share']=100*byz.cost/f.unit_cost.sum(); byz['pop_share']=byz.zone.map(za.set_index('zone')['pop']/za['pop'].sum()*100)
    bys=f.groupby(['state','zone']).agg(cost=('unit_cost','sum'),n=('facility_key','count'),reach=('catchment_pop','sum')).reset_index()
    s24=sr[sr['round']==2024].set_index('state')
    fl=fl.assign(sk=fl.state.map(s24.skilled_birth_pct),fd=fl.state.map(s24.facility_delivery_pct),an=fl.state.map(s24.anc4_pct),zd=fl.state.map(s24.zero_dose_pct),u5=fl.state.map(s24.u5mr_10yr))
    w=lambda c: float(np.average(fl[c],weights=fl.population))
    zsk=fl.groupby('zone').apply(lambda x: np.average(x.sk,weights=x.population)).to_dict()
    A[sc]=dict(budget=float(d.budget_naira.iloc[0]),funded=len(f),cost=float(f.unit_cost.sum()),reach=float(f.catchment_pop.sum()),lgas=int(f.lga_key.nunique()),
      states=int(f.state.nunique()),cand=len(d),by_zone=byz.round(1).to_dict('records'),by_state=bys.round(0).to_dict('records'),zone_skilled=zsk,
      prof=dict(pop=float(fl.population.sum()),phc=float(fl.primary_facilities.sum()),wnp=float(fl.wards_without_phc.sum()),pnp=float(fl.pop_without_phc.sum()),
        ready=float(np.average(fl.avg_readiness,weights=fl.primary_facilities)),dark=float(np.average(fl.pct_phc_dark,weights=fl.primary_facilities)),
        crit=float(np.average(fl.pct_critical,weights=fl.primary_facilities)),sk=w('sk'),fd=w('fd'),an=w('an'),zd=w('zd'),u5=w('u5')))
D['alloc']=A; D['unit']=float(alloc.unit_cost.iloc[0])
d2=alloc[alloc.scenario=='₦2bn'].sort_values('priority_rank'); cum=d2.catchment_pop.cumsum().values; i=np.linspace(0,len(cum)-1,60).astype(int)
D['reach']=[[round(float(d2.cumulative_cost.values[j])/1e6,1),round(float(cum[j]))] for j in i]
json.dump(D,open(sys.argv[1],'w'),separators=(',',':'),default=float)
print(K); print(za[['zone','ppp','ready','dark']]); 

# ---------------- analytics layer (sql/10) ----------------
D=json.load(open(sys.argv[1]))
sp=rd(M+'state_panel.csv'); D['panel']=sp.where(sp.notna(),None).to_dict('records')
D['assoc']=rd(M+'association.csv').to_dict('records')
lz=rd(M+'access_lorenz.csv'); idx=np.unique(np.linspace(0,len(lz)-1,120).astype(int))
D['lorenz']=[[0,0]]+lz.iloc[idx][['cum_pop_share','cum_phc_share']].round(4).values.tolist()
D['ineq']=rd(M+'access_inequality.csv').iloc[0].to_dict()
D['mc']=rd(M+'mc_summary.csv').iloc[0].to_dict()
D['strat']=rd(M+'strategy_comparison.csv').to_dict('records')
la=rd(M+'lga_action.csv').merge(lg[['lga_key','lga_label','centroid_lat','centroid_lon']],on='lga_key')
D['actions']=la.groupby('primary_action').agg(lgas=('lga_key','count'),pop=('population','sum')).reset_index().to_dict('records')
D['actions_q1']=la[la.gap_quintile==1].groupby('primary_action').agg(lgas=('lga_key','count'),pop=('population','sum'),robust=('robustness',lambda s:(s=='Robust priority').sum())).reset_index().to_dict('records')
D['lga_pts']=la[la.gap_quintile==1][['lga_label','centroid_lat','centroid_lon','primary_action','population','robustness','median_rank']].round(3).values.tolist()
pl=rd(M+'priority_action_list.csv')
fund={sc:set(alloc[(alloc.scenario==sc)&alloc.is_funded].lga_key) for sc in alloc.scenario.unique()}
lk=dict(zip(lg.lga_label,lg.lga_key))
pl['funded']=[[sc for sc in fund if lk.get(l) in fund[sc]] for l in pl.lga]
D['plist']=pl.head(40).where(pl.notna(),None).to_dict('records')
D['robust']=rd(M+'lga_rank_uncertainty.csv').robustness.value_counts().to_dict()
json.dump(D,open(sys.argv[1],'w'),separators=(',',':'),default=float)
print('analytics keys added')
