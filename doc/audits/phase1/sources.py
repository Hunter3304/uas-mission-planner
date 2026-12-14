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
import io, rasterio, numpy as np
root=Path('data/hannover-part1-v4')
m=json.loads((root/'study.json').read_bytes())
terrain=Path('data/hannover-part2-terrain-v1')
tm=json.loads((terrain/'terrain.json').read_bytes())
print(m['saved_at_utc'],m['sources'].keys(),tm.keys(),len(tm['tiles']))
def sha(path):
 with path.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
for folder,entries in [(root,m['files']),(terrain,tm['tiles'])]:
 print(folder,len(entries),[r['path'] for r in entries if sha(folder/r['path'])!=r['sha256']])
for k,r in json.loads((a/'manifest.json').read_bytes())['municipal_inputs'].items():print(k,sha(next(Path('data/.pedestrian-inputs').rglob(r['file'])))==r['sha256'])
with rasterio.open(root/'population.tif') as src:
 print(src.crs,src.bounds,src.mask_flag_enums,src.read(1,masked=True).min(),src.read(1,masked=True).max())
 print('ghsl archives',[x['path'] for x in m['files'] if 'ghs' in x['path'].lower()])
for rev in ['cc312e1','33616b7','ab43e47','4c72f39','3a8a002','90f9ebc']:
 prefix='backend/src/uas_planner/'
 data=zipfile.ZipFile(io.BytesIO(subprocess.check_output(['git','archive','--format=zip',rev,prefix])))
 h=hashlib.sha256()
 for p in sorted(Path(i) for i in data.namelist() if i.endswith('.py')):
    h.update(p.as_posix()[len(prefix):].encode());h.update(data.read(p.as_posix()).replace(b'\r\n',b'\n'))
 print(rev,h.hexdigest())
for row in runs:
 print(row[0],[(v,sha((a if v==a.name else b)/'manifest.json')==h) for v,h in db.execute('select version,manifest_sha256 from route_artifacts where run_id=?',(row[0],))])
