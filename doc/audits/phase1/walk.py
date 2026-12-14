from pathlib import Path
import json,hashlib,zipfile,subprocess
import pyarrow.parquet as pq
t=Path('D:/Aostfalia/tmp/nightfast-audit-1214')
a=next(Path('data/.logbuch/artifacts/pedestrian').glob('9a06*'))
b=next(Path('data/.logbuch/artifacts/flight-graphs').iterdir())
z=Path('../../praxis/78/Experiment/pedestrian-sensitivity/iteration-024/D/D.1/hannover-d1-a1-stratified-equal-k20-5000m.zip')
report=Path('PLATFORM_CODE_AUDIT.md')
import sqlite3
db=sqlite3.connect('file:data/.logbuch/route-plans.sqlite3?mode=ro&immutable=1',uri=True)
runs=db.execute("select run_id,code_version,result_json,edge_ids from route_runs join route_evidence using(run_id) where run_id in ('fe1fed2d988c44cea1ca016d02a3e4be','b90a7700b7a4488c810b85b6eb588702')").fetchall()
import io, numpy as np, pandas as pd, math, shapely
for source in [None,zipfile.ZipFile(z)]:
 def read(f):
    return source.read(f) if source else (a/f).read_bytes()
 m=json.loads(read('manifest.json'))
 print(m['version'],str(m.get('diagnostics'))[:600],flush=True)
 if source:print(hashlib.file_digest(z.open('rb'),'sha256').hexdigest())
 def table(f):
    name=f+'.parquet'
    payload=read(name)
    assert hashlib.sha256(payload).hexdigest()==m['files'][name]['sha256']
    return pq.ParquetFile(io.BytesIO(payload))
 cells=table('exposure_cells').read().to_pandas().set_index('cell_id')
 geom=shapely.from_wkb(cells.geometry.to_numpy())
 print('grid',cells.index.is_unique,cells.population.sum(),cells.population.isna().sum(),sum(~shapely.is_valid(geom)),max(abs(shapely.area(geom)-cells.area_m2)),cells.iloc[0].municipality_allocations)
 p=table('walking_paths').read().to_pandas()
 print('paths',len(p),p.path_id.nunique(),p.duplicated(['origin_id','destination_id']).sum(),p.groupby('origin_id').size().max(),p.path_length_m.agg(['min','max']).tolist(),p.iloc[0].to_dict())
 if source:
    r=table('walking_origin_allocations').read().to_pandas()
    print('origin',r.groupby('allocation_status',dropna=False).daily_trips.agg(['size','sum']),r.origin_id.isna().sum(),r.duplicated(['cell_id','municipality_id']).sum(),(r.groupby('cell_id').allocated_population.sum()-cells.population).abs().max(),r.daily_trips.sum(),m['daily_walking_departures'])
    print('no path',r[r.origin_id.notna()&~r.origin_id.isin(p.origin_id)].daily_trips.sum(),len(set(p.origin_id)-set(r.origin_id)),p.destination_attractiveness.min(),p.destination_attractiveness.isna().sum())
    print('orphans',len(set(r.cell_id)^set(cells.index)),r.groupby('cell_id').origin_id.nunique().max(),r.groupby('origin_id').cell_id.nunique().max())
 else:
    print('demand',p.daily_trips.sum(),table('walking_demand_ledger').read().slice(0,9).to_pylist())
    d=table('exposure_M0').read().to_pandas()
    print('windows',d.duplicated(['cell_id','window_id']).sum(),d.cell_id.nunique(),d.window_id.unique(),(d.density_people_km2==0).sum())
 print('checking segments',flush=True)
 expected=p.set_index('path_id').path_length_m
 seen=set(); last=None; offset=0; order=-1; errors=np.zeros(4); count=0; types={}
 for batch in table('walking_segments').iter_batches(batch_size=200000):
    s=batch.to_pandas(); count+=len(s)
    pid=s.path_id
    starts=pid!=pid.shift(fill_value=last)
    new=list(pid[starts])
    assert not seen.intersection(new) and len(new)==len(set(new))
    seen.update(new)
    assert s.cell_id.dropna().isin(cells.index).all()
    assert ((s.segment_status=='outside')==s.cell_id.isna()).all()
    assert (s.segment_length_m>0).all()
    ends=starts.shift(-1,fill_value=False)
    if starts.iloc[0] and last:errors[3]=max(errors[3],abs(expected[last]-offset))
    errors=np.maximum(errors,[abs(s.segment_order-(s.segment_order.shift(fill_value=order)+1).mask(starts,0)).max(),abs(s.entry_distance_m-s.exit_distance_m.shift(fill_value=offset).mask(starts,0)).max(),abs(s.exit_distance_m-s.entry_distance_m-s.segment_length_m).max(),abs(s.exit_distance_m[ends]-pid[ends].map(expected)).max()])
    last=pid.iloc[-1];offset=s.exit_distance_m.iloc[-1];order=s.segment_order.iloc[-1]
    for k,v in s.shelter_status.value_counts().items():types[k]=types.get(k,0)+v
 errors[3]=max(errors[3],abs(expected[last]-offset))
 print('segments',count,types,len(seen^set(expected.index)),errors,flush=True)
