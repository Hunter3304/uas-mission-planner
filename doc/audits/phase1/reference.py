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
import numpy as np,io,shapely
folder=Path('../../tmp/iteration-026-verify/D.3/benchmark')
manifest=json.loads((folder/'manifest.json').read_bytes())
name='od_allocation.parquet'
print('hash',hashlib.sha256((folder/name).read_bytes()).hexdigest()==manifest['files'][name]['sha256'])
ref=pq.read_table(folder/name).to_pandas()
print(ref.iloc[0].to_dict())
with zipfile.ZipFile(z) as f:
 p=pq.read_table(io.BytesIO(f.read('walking_paths.parquet'))).to_pandas()
 o=pq.read_table(io.BytesIO(f.read('walking_origin_allocations.parquet'))).to_pandas()
 print('a1',hashlib.sha256(f.read('manifest.json')).hexdigest()==manifest['candidate_archive']['manifest_sha256'])
for df in [p,ref]:
 for key in ['origin_id','destination_id']:df[key]=df[key].astype(str)
r=p.merge(ref,on=['origin_id','destination_id'],validate='one_to_one',suffixes=['','_ref'])
factors=r.destination_attractiveness*r.path_length_m**(-1.297)
probs=factors/factors.groupby(r.origin_id).transform('sum')
base=o.groupby('origin_id').allocated_population.sum()*manifest['h0']['rate']
print('ref',len(ref),len(r),r.origin_id.nunique(),(r.path_length_m-r.path_length_m_ref).abs().max(),(r.destination_attractiveness-r.destination_attractiveness_ref).abs().max(),(probs-r.destination_probability).abs().max(),(r.origin_id.map(base)-r.origin_daily_trips).abs().max(),(probs*r.origin_id.map(base)-r.daily_trips).abs().max(),ref.daily_trips.sum(),o.allocated_population.sum()*manifest['h0']['rate'])
c=pq.read_table(a/'exposure_cells.parquet').to_pandas()
gg=shapely.from_wkb(c.geometry.to_numpy())
bounds=shapely.bounds(gg)
rect=shapely.equals(gg,shapely.envelope(gg))
n=pq.read_table(b/'flight_nodes.parquet').to_pandas().set_index('node_id')
e=pq.read_table(b/'flight_edges.parquet').to_pandas()
s=pq.read_table(b/'edge_cell_intersections.parquet').to_pandas()
s=s[s.in_search_graph & s.cell_id.notna() & (s.intersection_length_m>1e-7)].groupby('edge_id')
errors=[];skipped=0;bad=0
for row in e.itertuples():
 xy=n.loc[[row.from_node,row.to_node],['x','y']].to_numpy()
 hit=np.flatnonzero(((bounds[:,:2]<=xy.max(axis=0))&(bounds[:,2:]>=xy.min(axis=0))).all(axis=1))
 if not rect[hit].all():skipped+=1;continue
 low=np.zeros(len(hit));high=np.ones(len(hit))
 for j,dx in enumerate(xy[1]-xy[0]):
    if dx==0:continue
    values=(bounds[hit][:,[j,j+2]]-xy[0,j])/dx
    low=np.maximum(low,values.min(axis=1));high=np.minimum(high,values.max(axis=1))
 take=np.flatnonzero((high-low)*row.length_m>1e-7)
 take=take[low[take].argsort()]
 orig=s.get_group(row.edge_id)
 if list(orig.cell_id)!=list(c.cell_id.iloc[hit[take]]):bad+=1;continue
 errors.extend(abs(orig.intersection_length_m.to_numpy()-(high[take]-low[take])*row.length_m))
print('A2 rectangle clipping',len(e),skipped,bad,len(errors),max(errors))
