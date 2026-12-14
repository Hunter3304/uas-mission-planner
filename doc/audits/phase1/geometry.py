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
import numpy as np,shapely,io,networkx as nx,math
folder=Path('../../outputs/hannover-a1-k20-s50-seed42-geometry')
m=json.loads((folder/'manifest.json').read_bytes())
for name,r in m['files'].items():
 if 'sha256' in r:assert hashlib.file_digest((folder/name).open('rb'),'sha256').hexdigest()==r['sha256']
def read(name):return pq.read_table(folder/(name+'.parquet')).to_pandas()
e=read('edges').set_index('edge_id')
n=read('nodes').set_index('node_id')
sn=read('population_cell_snapping')
sf=read('destination_facility_snapping')
with zipfile.ZipFile(z) as f:
 p=pq.read_table(io.BytesIO(f.read('walking_paths.parquet'))).to_pandas().set_index('path_id')
 o=pq.read_table(io.BytesIO(f.read('walking_origin_allocations.parquet'))).to_pandas()
print('mapping',sn.a1_origin_mapping_status.value_counts(),(sn.a1_origin_id.fillna('-')!=sn.snapped_a1_surface_node_id.fillna('-')).sum(),(sn.set_index('cell_id').a1_origin_id.reindex(o.cell_id).fillna('-').to_numpy()!=o.origin_id.fillna('-').to_numpy()).sum())
for rows in [sn,sf]:
 dist=np.hypot(rows.representative_x_m-rows.nearest_x_m,rows.representative_y_m-rows.nearest_y_m)
 print(rows.snap_status.value_counts(),max(abs(dist-rows.nearest_distance_m)),((dist<=150)!=rows.snapped_node_id.notna()).sum())
 surf=n[n.a1_surface_node_id.notna()]
 for r in rows.iloc[::500].itertuples():
    ds=np.hypot(surf.x_m-r.representative_x_m,surf.y_m-r.representative_y_m)
    assert abs(ds.min()-r.nearest_distance_m)<1e-7
scores=sf.destination_purposes.str.len().groupby(sf.snapped_a1_surface_node_id).sum()
print('scores',p.destination_id.map(scores).isna().sum(),(p.destination_id.map(scores)-p.destination_attractiveness).abs().max())
u=e.from_node_id;v=e.to_node_id
geom=shapely.from_wkb(e.geometry_wkb.to_numpy())
print('edge',e.index.min(),e.index.max(),e.index.is_unique,n.index.is_unique,max(abs(shapely.length(geom)-e.length_m)),e.shelter_status.value_counts())
length=np.zeros(e.index.max()+1)
tail=np.zeros(len(length),dtype=int);head=tail.copy()
length[e.index]=e.length_m;tail[e.index]=u;head[e.index]=v
G=nx.Graph()
G.add_weighted_edges_from(zip(u,v,e.length_m))
print('components',nx.number_connected_components(G),G.number_of_edges())
surface=n.a1_surface_node_id.to_dict()
tot=0;worst=0;seen=set()
for batch in pq.ParquetFile(folder/'paths.parquet').iter_batches(4096):
 df=batch.to_pandas()
 ids=df.path_id
 assert not seen.intersection(ids)
 seen.update(ids)
 assert np.all(p.loc[ids].path_length_m.to_numpy()==df.path_length_m.to_numpy())
 paths=batch.column('signed_edge_ids')
 indexes=paths.flatten().to_numpy()
 offset=paths.offsets.to_numpy()
 x=np.abs(indexes)
 starts=offset[:-1];ends=offset[1:]-1
 fr=np.where(indexes>0,tail[x],head[x]);to=np.where(indexes>0,head[x],tail[x])
 assert np.all(np.delete(fr!=np.roll(to,1),starts)==False)
 assert np.all([surface[j] for j in fr[starts]]==p.loc[ids].origin_id.to_numpy())
 assert np.all([surface[j] for j in to[ends]]==p.loc[ids].destination_id.to_numpy())
 exits=batch.column('edge_exit_distance_m').flatten().to_numpy()
 entries=np.roll(exits,1);entries[starts]=0
 worst=max(worst,np.max(abs(exits-entries-length[x])),np.max(abs(exits[ends]-df.path_length_m)),np.max(abs(np.add.reduceat(length[x],starts)-df.path_length_m)))
 if tot%40960==0:
    cost=nx.bidirectional_dijkstra(G,fr[0],to[ends[0]])[0]
    assert abs(cost-df.path_length_m.iloc[0])<1e-7
    print(ids.iloc[0],cost)
 tot+=len(ids)
print('walk',tot,len(set(p.index)^seen),worst)
