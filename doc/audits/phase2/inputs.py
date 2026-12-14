from pathlib import Path
import json,zipfile,sqlite3,hashlib,sys
import pyarrow.parquet as pq
a=next(Path('data/.logbuch/artifacts/pedestrian').glob('9a06*'))
b=next(Path('data/.logbuch/artifacts/flight-graphs').glob('221529*'))
z=Path('../../praxis/78/Experiment/pedestrian-sensitivity/iteration-024/D/D.1/hannover-d1-a1-stratified-equal-k20-5000m.zip')
g=Path('../../outputs/hannover-a1-k20-s50-seed42-geometry')
t=Path('../../tmp/iteration-026-verify')
s=Path('data/hannover-part1-v4')
def js(x):return json.loads(x.read_bytes())
def man(x):return js(x/'manifest.json')
db=sqlite3.connect('file:data/.logbuch/route-plans.sqlite3?mode=ro&immutable=1',uri=True)

out=Path(__file__).parent
def sha(x):
    with x.open("rb") as f: return hashlib.file_digest(f,"sha256").hexdigest()
def save(name,obj):
    (out/name).write_text(json.dumps(obj,indent=2,ensure_ascii=False,allow_nan=False)+"\n",encoding="utf-8")
def digest(data): return hashlib.sha256(data).hexdigest()
def table(folder,name):
    return pq.read_table(folder/(name+".parquet")).to_pandas()
def ziptable(path,name):
    import io
    with zipfile.ZipFile(path) as f:
        return pq.read_table(io.BytesIO(f.read(name+".parquet"))).to_pandas()
raw=s/'raw/osm-source.osm.pbf'
gpkg=s/'osm/features.gpkg'
fac1=next(Path('../../tmp/uas-iteration-025-a1/D.1').glob('*facility*.zip'))
fac2=next(Path('../../tmp/uas-iteration-025-d2/D.2').glob('*facility*.zip'))
