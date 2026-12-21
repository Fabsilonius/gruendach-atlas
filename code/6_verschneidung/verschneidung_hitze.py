import geopandas as gpd, pandas as pd
P='../WGA_v6/data/'
pot=gpd.read_file(P+'potenzialflaechen.geojson').to_crs(25832)
n=gpd.read_file('bewertung_nachts_siedlung_verkehr.gml').set_crs(25832,allow_override=True)
t=gpd.read_file('bewertung_tags_siedlung_verkehr.gml').set_crs(25832,allow_override=True)
pt=pot.copy(); pt['geometry']=pot.representative_point()
j=gpd.sjoin(pt,n[['nutzung','temp_04h','bewertung_nacht_suv','geometry']],how='left',predicate='within').drop(columns='index_right')
j=gpd.sjoin(j,t[['pet_14h','pet_klasse','geometry']],how='left',predicate='within').drop(columns='index_right')
j=j[~j.index.duplicated()]
j['flaeche']=j['netto_m2']
print('ohne Zuordnung:',j['bewertung_nacht_suv'].isna().sum(),'von',len(j), 'Fläche ha',round(j.loc[j.bewertung_nacht_suv.isna(),'flaeche'].sum()/1e4,1))
f=j[j.typ=='flach']
def tab(col):
    x=f.pivot_table(index=col,columns='status',values='flaeche',aggfunc='sum',fill_value=0)/1e4
    x['anteil_begruent_%']=100*x['begruent']/(x['begruent']+x['potenzial'])
    x['%_potenzial']=100*x['potenzial']/x['potenzial'].sum()
    x['%_bestand']=100*x['begruent']/x['begruent'].sum()
    print(x.round(1)); print()
tab('bewertung_nacht_suv'); tab('pet_klasse'); tab('nutzung')
# area-weighted mean temp
for c in ['temp_04h','pet_14h']:
    for s in ['begruent','potenzial']:
        g=f[(f.status==s)&f[c].notna()]; print(c,s,round((g[c]*g.flaeche).sum()/g.flaeche.sum(),2))
# große Flächen
f2=f[f.flaeche>=500]; print('\nflach >=500m2:'); print((f2.pivot_table(index='bewertung_nacht_suv',columns='status',values='flaeche',aggfunc='sum',fill_value=0)/1e4).round(1))
j.drop(columns='geometry').to_csv('verschneidung.csv',index=False)
