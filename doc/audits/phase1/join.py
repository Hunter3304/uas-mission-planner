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
import numpy as np,io
import rasterio,zipfile
from rasterio.windows import Window
root=Path('data/hannover-part1-v4')
with rasterio.open(root/'population.tif') as dst, rasterio.open('zip://'+(root/'raw/ghsl.zip').resolve().as_posix()+'!'+zipfile.ZipFile(root/'raw/ghsl.zip').namelist()[0]) as src:
 x,y=~src.transform*(dst.bounds.left,dst.bounds.top)
 print('native',x,y,src.crs,src.mask_flag_enums,np.array_equal(src.read(1,window=Window(x,y,dst.width,dst.height)),dst.read(1)))
with zipfile.ZipFile(z) as f:
 p=pq.read_table(io.BytesIO(f.read('walking_paths.parquet'))).to_pandas().set_index('path_id')
 o=pq.read_table(io.BytesIO(f.read('walking_origin_allocations.parquet'))).to_pandas()
q=o.groupby('origin_id').daily_trips.sum()
for tag in ['M4','D0','legacy','facility-D0']:
 for folder in Path('../../tmp/iteration-026-verify',tag,'.logbuch/artifacts/pedestrian-assignment').iterdir():
    if not (folder/'walking_paths.parquet').exists():continue
    rows=pq.read_table(folder/'walking_paths.parquet').to_pandas().set_index('path_id')
    w=pq.read_table(folder/'walking_path_weights.parquet').to_pandas().set_index('path_id')
    assert set(rows.index)==set(p.index)==set(w.index)
    factors=rows.destination_attractiveness*(p.path_length_m**(-1.297) if tag=='M4' else (p.path_length_m+500)**(-2))
    probs=factors/factors.groupby(p.origin_id).transform('sum')
    print(tag,folder.name[:7],abs(probs-w.selection_weight).max(),abs(rows.daily_trips-probs*p.origin_id.map(q)).max(),rows.daily_trips.sum(),abs(rows.path_length_m-p.path_length_m).max())
d=pq.read_table(a/'exposure_M0.parquet').to_pandas()
areas=pq.read_table(a/'exposure_cells.parquet').to_pandas().set_index('cell_id').area_m2
ledger=pq.read_table(a/'walking_demand_ledger.parquet').to_pandas()
for k,g in d.groupby('window_id'):
 start,end=map(int,k.split('-'))
 minutes=(end-start)%24*60
 calc=(g.density_people_km2*g.cell_id.map(areas)).sum()*minutes/1e6
 target=ledger.loc[ledger.window_id==k].set_index('category').amount
 print(k,calc-target['outdoor_in_region'],target.drop('budget').sum()-target['budget'])
