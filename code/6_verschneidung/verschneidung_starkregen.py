import geopandas as gpd, pandas as pd, numpy as np, rasterio
from rasterio.features import geometry_mask
from rasterio.windows import from_bounds
P='DATA_ROOT/WGA_v6/data/'
pot=gpd.read_file(P+'potenzialflaechen.geojson').to_crs(25832)
geb=pot.dissolve('gebaeude_id')[['geometry']].reset_index()
geb['geometry']=geb.buffer(0)
res={}
for L in ['sri06','sri07']:
    r=rasterio.open(f'{L}_whb.tif'); A=r.read(1).astype('int16'); A[A==255]=0  # cm, trocken=0
    out=[]
    for gid,g in zip(geb.gebaeude_id,geb.geometry):
        ring=g.buffer(10).difference(g)
        w=from_bounds(*ring.bounds,transform=r.transform).round_offsets().round_lengths()
        sub=A[w.row_off:w.row_off+w.height, w.col_off:w.col_off+w.width]
        tr=r.window_transform(w)
        if sub.size==0: out.append((gid,np.nan,np.nan,np.nan)); continue
        mr=~geometry_mask([ring],sub.shape,tr); mi=~geometry_mask([g],sub.shape,tr,all_touched=False)
        vr=sub[mr]; vi=sub[mi]
        out.append((gid, np.percentile(vr,95) if vr.size else np.nan, (vr>=10).mean() if vr.size else np.nan, (vi>0).mean() if vi.size else np.nan))
    res[L]=pd.DataFrame(out,columns=['gebaeude_id',f'{L}_p95',f'{L}_anteil10',f'{L}_dach_nass'])
df=res['sri06'].merge(res['sri07'],on='gebaeude_id')
df.to_csv('regen_gebaeude.csv',index=False)
print(df.describe().round(2))
