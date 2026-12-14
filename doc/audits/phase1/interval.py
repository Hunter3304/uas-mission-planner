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
import sys,pytest,os,tempfile
sys.path.insert(0,str(Path('backend/tests').resolve()))
import test_flight_interval as fi
from copy import deepcopy
from shapely import STRtree
from uas_planner.acquisition import pedestrian as ped
from uas_planner.core.geodata import checksum
with pytest.MonkeyPatch.context() as patch:
 model=fi.model.__wrapped__(fi.scenario.__wrapped__())
 model,counts,run=fi.automatic.__wrapped__(model,patch)
 notice=deepcopy(model.records[0])
 notice.update(source='notice/soon',geometry=model.boundary,reviewed_notice=True,notice_state='prohibited',evidence='Synthetic reviewed notice')
 notice['properties'].update(valid_from='2026-10-07T10:00:12+02:00',valid_until='2026-10-07T11:00:00+02:00')
 model.records.append(notice)
 model.tree=STRtree([r['geometry'] for r in model.records])
 scenario=dict(model.scenario,mission_end='2026-10-07T10:00:10+02:00')
 result=fi.routing.plan_regional_route('unused',scenario,'a','b',objective='distance',planning_mode='conservative',cell_m=50)
 print('explicit',result['status'],result['cruise_time_s'],result['independent_validation'])
 if result['geometry']:
    model.expand_interval('2026-10-07T10:00:20+02:00')
    print(model.check(result['geometry']['coordinates'],mode='conservative')['state'])
 result=run()
 print('automatic',result['status'],result['timing']['passes'][0])
with tempfile.TemporaryDirectory(dir=t) as td:
 directory=Path(td)/'study'
 directory.mkdir()
 study=directory/'study.json'
 study.write_text('{}')
 p=ped.product_path(directory)
 data=dict(version=ped.MODEL_VERSION,study_sha256=checksum(study),input_kind='mid-public',display_max_people=1)
 ped.write_product(p,data)
 stamp=p.stat()
 print('old',ped.read_pedestrian_product(directory))
 ped.write_product(p,dict(data,display_max_people=2))
 os.utime(p,ns=(stamp.st_atime_ns,stamp.st_mtime_ns))
 print('new',json.loads(p.read_bytes()),ped.read_pedestrian_product(directory))
