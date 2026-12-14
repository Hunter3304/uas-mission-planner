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
import math,shapely,pyproj,networkx as nx
def read(d,f):return pq.read_table(d/(f+'.parquet')).to_pandas()
for d in [a,b]:
 m=json.loads((d/'manifest.json').read_bytes())
 print(d.name,all(hashlib.file_digest((d/k).open('rb'),'sha256').hexdigest()==v['sha256'] for k,v in m['files'].items()))
print(db.execute("select role,version,manifest_sha256 from route_artifacts where run_id=?",(runs[0][0],)).fetchall())
n=read(b,'flight_nodes').set_index('node_id',verify_integrity=True)
e=read(b,'flight_edges').set_index('edge_id',verify_integrity=True)
s=read(b,'edge_cell_intersections')
d=read(a,'exposure_M0')
print(n.query('is_start or is_end'),s.groupby(['coverage_status','in_search_graph']).intersection_length_m.agg(['size','sum']),d.groupby('coverage_status').density_people_km2.agg(['size','count','min']))
dens=d.query("window_id=='10-13'").set_index('cell_id',verify_integrity=True).density_people_km2
k=s[s.in_search_graph].copy()
print('density delta', (k.cell_id.map(dens)-k.density_people_km2).abs().max(),'missing',k[k.cell_id.notna()].cell_id.map(dens).isna().sum())
k['cost']=k.cell_id.map(dens)*k.intersection_length_m/100
g=k.groupby('edge_id')
print('edge set',len(set(g.groups)^set(e.index)),'length err',(g.intersection_length_m.sum()-e.length_m).abs().max(),'ordering',(g.cumcount()!=k.segment_order).sum(),(k.entry_distance_m-g.exit_distance_m.shift().fillna(0)).abs().max())
ex=g.cost.sum()
cost=.1*e.length_m+.9*ex
print('objective delta',(cost-e.objective_cost).abs().max())
tr=pyproj.Transformer.from_crs(4326,25832,always_xy=True)
G=nx.Graph()
err=[]
for i,row in e.iterrows():
 u,v=row.from_node,row.to_node
 pts=[(n.loc[j,'x'],n.loc[j,'y']) for j in (u,v)]
 err.append([abs(row.length_m-math.dist(*pts)),max(math.dist(tr.transform(*p),q) for p,q in zip(shapely.from_wkb(row.geometry).coords,pts))])
 G.add_edge(u,v,w=cost[i],l=row.length_m)
print('max geometry',list(map(max,zip(*err))),G.number_of_edges(),nx.number_connected_components(G),nx.bellman_ford_path_length(G,'start','end',weight='w'))
for i,v,r,ids in runs:
 ids=json.loads(ids);route=json.loads(r)
 print(i,route['graph_version'],len(ids),e.loc[ids].length_m.sum(),ex.loc[ids].sum(),cost.loc[ids].sum(),route['objective_cost'])
for r in json.loads(Path('../../tmp/iteration-026-verify/arrival-14600-monotone.json').read_bytes())['routes']:
 path=r['nodes']
 print(r['distance_m'],math.fsum(G[u][v]['l'] for u,v in zip(path,path[1:])),r['exposure_people_m_per_km2'])
