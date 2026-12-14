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
from types import SimpleNamespace
import numpy as np,rasterio,pyarrow as pa
from shapely import box,LineString,Point
from uas_planner.core.population_costs import aggregate_native
from uas_planner.core.pedestrian_exposure import walking_graph,surface_node_snapper,nearby_destinations,assign_walking_paths
from uas_planner.core.pedestrian_candidates import candidate_parameters, destination_selector,band_quotas
from uas_planner.core.line_parts import partition_line
from uas_planner.core.flight_solve import search_graph
from uas_planner.core.mid_profiles import mean_interval_overlap
from uas_planner.acquisition.pedestrian_candidate_paths import spatial_cells
from uas_planner.acquisition.pedestrian_artifacts import walking_origin_rows
from uas_planner.acquisition.pedestrian_exposure import _PACKAGE_SCHEMAS,PATH_FILE,_replay_spatial
from uas_planner.storage.artifacts import publish_bundle,staging_directory,bundle_reference,write_rows
from tempfile import TemporaryDirectory
with rasterio.MemoryFile() as f:
 with f.open(driver='GTiff',width=3,height=1,count=1,dtype='float64',transform=rasterio.transform.from_origin(0,100,100,100),nodata=-200,crs='ESRI:54009') as src:
    src.write(np.array([[80.,0.,-200.]]),1)
    for v in [True,False]:
        for left,right in [(0,25),(25,200),(100,200),(50,350)]:
            r=aggregate_native(src,box(left,0,right,100),vectorized=v)
            print(v,left,right,[r[k] for k in ('estimated_people','observed_estimated_people','nodata_area_m2','outside_area_m2')])
road={'highway':'footway'}
g=walking_graph([(LineString([(0,0),(100,0),(200,0),(300,0),(400,0)]),road)])
nodes,snap=surface_node_snapper(g)
print('ties',snap(Point(50,0)),snap(Point(0,150)),snap(Point(0,150.001)))
dest=dict.fromkeys(nodes,1)
sel=destination_selector(g,candidate_parameters('stratified',4,400,42))
print('strat',sel(g,nodes[0],dest,max_destinations=4)[0],band_quotas(6,[1,0,10,10]))
print('knn',nearby_destinations(g,nodes[0],dest,max_destinations=2,walk_limit_m=200)[0])
g2=walking_graph([(LineString([(0,0),(10,0)]),dict(road,layer='1',bridge='yes')),(LineString([(10,0),(20,0)]),dict(road,layer='-1',tunnel='yes'))])
print('grades',list(g2.edges(data=True)))
for pts in [[(-1,1),(3,1)],[(3,1),(-1,1)]]:
 print('line',partition_line(LineString(pts),[('a',box(0,0,1,1)),('b',box(0,1,1,2)),('c',box(1,0,2,2))]))
print('overlap',mean_interval_overlap(0,10,5,10,15))
shares={'x':[dict(municipality_id='A',area_m2=10,population=None,daily_trips=None)]}
print(next(spatial_cells(SimpleNamespace(shares=shares),[dict(cell_id='x',baseline_coverage_reason='ghsl_coverage')])),list(walking_origin_rows(shares,{'x':None})))
with TemporaryDirectory(dir=t) as td:
 with staging_directory(td,'probe') as stage:
    write_rows(stage/PATH_FILE,_PACKAGE_SCHEMAS[PATH_FILE],[{'destination_attractiveness':0.75},{'destination_attractiveness':12.875}])
    v=publish_bundle(stage,{'type':'probe'})
 p=Path(td)/'artifacts'/'probe'/v/PATH_FILE
 print('saved scores',pq.read_table(p)['destination_attractiveness'].to_pylist())
 raw=p.read_bytes()
 p.write_bytes(b'X'+raw[1:])
 print('altered',bundle_reference(td,'probe',v))
 with staging_directory(td,'probe') as stage:
    (stage/PATH_FILE).write_bytes(raw)
    print('republish',publish_bundle(stage,{'type':'probe'}),p.read_bytes()==raw)
print('budget cancellation',_replay_spatial([dict(cell_id=x,baseline_coverage_reason=None) for x in 'ab'],[dict(path_id=x,path_length_m=10) for x in 'ab'],[dict(path_id=x,cell_id=x,segment_length_m=l,shelter_status='outdoor') for x,l in zip('ab',[15,5])],[{'a':10,'b':10}],[20],[0]))
for alg in ['astar','dijkstra']:
 print(alg,search_graph({'s':(0,0),'m':(1,0),'t':(2,0)},[('s','t',2,5),('s','m',1,1),('m','t',1,2)],'s','t',objective='risk',algorithm=alg))
 print('micro',search_graph({'s':(0,0),'m':(1,0),'t':(2,0)},[('s','t',2,2),('s','m',1,1.0000002),('m','t',1,.9999995)],'s','t',objective='risk',distance_weight=1,algorithm=alg))
