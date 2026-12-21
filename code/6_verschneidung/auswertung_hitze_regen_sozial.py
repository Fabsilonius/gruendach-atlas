import geopandas as gpd, pandas as pd, numpy as np
pd.set_option('display.width',200)
P='DATA_ROOT/WGA_v6/data/'
pot=gpd.read_file(P+'potenzialflaechen.geojson').to_crs(25832)
rg=pd.read_csv('regen_gebaeude.csv'); hz=pd.read_csv('verschneidung.csv')[['nutzung','bewertung_nacht_suv']]
pot=pd.concat([pot.reset_index(drop=True),hz],axis=1).merge(rg,on='gebaeude_id',how='left')
so=gpd.read_file('sozial.gml').set_crs(25832,allow_override=True)
print('Berichtsjahre',sorted(so.berichtsjahr.unique())[-3:])
so=so[so.berichtsjahr==so.berichtsjahr.max()]
pt=gpd.GeoDataFrame(pot.drop(columns='geometry'),geometry=gpd.GeoSeries(pot.geometry).representative_point(),crs=25832)
pt=gpd.sjoin(pt,so[['statgeb','stadtteil','statusindex','dynamikindex','geometry']],how='left',predicate='within').drop(columns='index_right')
pt=pt[~pt.index.duplicated()]
pt['regen07']=pd.cut(pt.sri07_p95,[-1,9.99,29.99,49.99,1e4],labels=['<10 cm','10–30 cm','30–50 cm','≥50 cm'])
pt['regen06']=pd.cut(pt.sri06_p95,[-1,9.99,29.99,49.99,1e4],labels=['<10 cm','10–30 cm','30–50 cm','≥50 cm'])
f=pt[pt.typ=='flach']
def tab(col,order=None,d=f):
    x=d.pivot_table(index=col,columns='status',values='netto_m2',aggfunc='sum',fill_value=0,observed=False)/1e4
    if order: x=x.reindex(order).fillna(0)
    x['begrünt_%']=100*x.begruent/(x.begruent+x.potenzial)
    x['%_vom_Potenzial']=100*x.potenzial/x.potenzial.sum(); x['%_vom_Bestand']=100*x.begruent/x.begruent.sum()
    x['n_Geb']=d.groupby(col,observed=False).gebaeude_id.nunique()
    print(x.round(1)); print()
print('=== Starkregen SRI-07 (P95 im 10-m-Ring)'); tab('regen07')
print('=== Starkregen SRI-06'); tab('regen06')
for g in ['Industrie und Gewerbe','Wohnbaufläche']:
    print('--- SRI-07 nur',g); tab('regen07',d=f[f.nutzung==g])
print('=== Sozialstatus', so.berichtsjahr.max()); tab('statusindex',['hoch','mittel','niedrig','sehr niedrig'])
print('nicht zugeordnet Sozial (ha flach):', round(f[f.statusindex.isna()].netto_m2.sum()/1e4,1))
print(f.groupby(['statusindex','nutzung']).netto_m2.sum().unstack(0).div(1e4).round(1).fillna(0).loc[['Industrie und Gewerbe','Wohnbaufläche']])
print('Stat. Gebiete mit Dachflächen:'); print(f.groupby(['stadtteil','statusindex']).statgeb.nunique())
# Überlagerung
f2=f.copy(); f2['hitze']=f2.bewertung_nacht_suv.isin(['Ungünstig','Sehr ungünstig']); f2['regen']=f2.sri07_p95>=10; f2['sozial']=f2.statusindex.isin(['niedrig','sehr niedrig'])
print('=== Überlagerung (flach)'); print((f2.groupby(['hitze','regen','status']).netto_m2.sum().unstack().div(1e4)).round(1))
pt.drop(columns='geometry').to_csv('verschneidung_alle.csv',index=False)
