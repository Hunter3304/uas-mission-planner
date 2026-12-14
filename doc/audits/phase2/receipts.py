"""Hash actual bytes separately from signed descriptors and source candidates."""
from inputs import *
import subprocess,io,platform,importlib.metadata
import rasterio,numpy as np
from rasterio.windows import Window

def sig(obj):return digest(json.dumps(obj,sort_keys=True,allow_nan=False,separators=(",",":")).encode())
def git(*args):return subprocess.check_output(["git",*args])
def blob(f,name):
    with f.open(name) as stream:return hashlib.file_digest(stream,"sha256").hexdigest()
result={"head":git("rev-parse","HEAD").decode().strip(),"python":sys.version,"system":platform.platform(),
        "packages":{name:importlib.metadata.version(name) for name in
                    ("pyarrow","numpy","pandas","pyogrio","rasterio","pyproj","shapely","pytest","networkx")},
        "artifacts":{},"sources":{},"git":{}}
art=result["artifacts"]
def check(label,path):
    item=dict(path=path.as_posix())
    if path.is_file():
        with zipfile.ZipFile(path) as f:
            assert len(set(f.namelist()))==len(f.namelist())
            data=f.read("manifest.json")
            item.update(zip_sha256=sha(path),files={k:blob(f,k) for k in f.namelist() if k!="manifest.json"})
    else:
        data=(path/"manifest.json").read_bytes()
        item["files"]={k:sha(path/k) for k in json.loads(data)["files"] if (path/k).is_file()}
    m=json.loads(data)
    if "version" in m:item["version"]=m["version"]
    item["manifest_sha256"]=digest(data)
    item["unavailable"]=[k for k in m["files"] if k not in item["files"]]
    if label!="D3":assert not item["unavailable"],item
    for name,row in m["files"].items():
        if name in item["files"]:assert row["sha256"]==item["files"][name],(label,name)
    if "provenance" in m:
        prov=m["provenance"]
        item["upstream"]={k:v.get("artifact_version") for k,v in prov["upstream"].items()}
        item["models"]=[x["model"] for x in prov["model_history"]]
        item["config_sha256"]=sig(prov["model_history"])
    art[label]=item
    return m

k6=check("K6",a)
a2=check("A2",b)
k20=check("K20",z)
geom=check("geometry",next(g.parent.glob("*seed42-geometry-companion.zip")))
assert art["geometry"]["manifest_sha256"]==sha(g/"manifest.json")
for key,h in art["geometry"]["files"].items():
    loc=g/key if key!="build_companion.py" else g.parent/"hannover-a1-geometry-tools"/key
    assert sha(loc)==h,key
assert art["geometry"]["files"]["build_companion.py"]==geom["build_script_sha256"]
assert geom["frozen_a1_sha256"]==art["K20"]["zip_sha256"]
assert geom["frozen_a1_version"]==k20["version"] and geom["frozen_a1_provenance"]==k20["provenance"]
assert k6["parameters"]["walking_nodes"]==geom["files"]["nodes.parquet"]["rows"]
assert k6["parameters"]["walking_edges"]==geom["files"]["edges.parquet"]["rows"]
sc=check("facility",next(Path("../../tmp/uas-iteration-025-full-final").rglob("manifest.json")).parent)
shop=check("shopping",next(Path("../../tmp/uas-iteration-025-shopping-delivery").rglob("manifest.json")).parent)
assert sc["a1_version"]==shop["a1_version"]==k20["version"]
for label,path in (("facility_A1",fac1),("facility_D2",fac2)):
    m=check(label,path)
    ref=m["provenance"]["upstream"]["destination_attractiveness"]
    assert ref["artifact_version"]==sc["version"]
    assert ref["sha256"]==art["facility"]["files"]["destination_attractiveness.parquet"]
for root in sorted(t.glob("*/.logbuch/artifacts/pedestrian-*/*/manifest.json")):
    sub=root.parent
    if sub.parent.name not in ("pedestrian-assignment","pedestrian-exposure"):continue
    label=root.parts[4]+"_"+sub.name[:8]
    check(label,sub)
bench=check("D3",t/"D.3/benchmark")
for field in ("version","manifest_sha256","zip_sha256"):
    assert bench["candidate_archive"]["sha256" if field=="zip_sha256" else field]==art["K20"][field]
art["D3"].update(h0_as_reported=bench["h0"],code_as_reported=bench["code"])
for rid in js(out/"horizon.json")["runs"]:
    refs=dict(db.execute("select version,manifest_sha256 from route_artifacts where run_id=?",(rid,)))
    for key in ("K6","A2"):assert refs[art[key]["version"]]==art[key]["manifest_sha256"]
for name,h in sc["inputs"].items():
    f=Path("doc/data-sources")/name
    historic=git("show","0a437ed:doc/plan/"+name)
    assert digest(f.read_bytes().replace(b"\r\n",b"\n"))==digest(historic)==h
    result["sources"][name]=dict(working_sha256=sha(f),LF_and_git_blob_sha256=h)

terrain=Path("data")/a2["terrain_id"]
for label,folder,filename,index in [("study",s,"study.json","files"),("terrain",terrain,"terrain.json","tiles")]:
    f=folder/filename
    m=js(f)
    assert sig(m)==a2["source_versions"][label+"_signature"]
    measurements={r["path"]:sha(folder/r["path"]) for r in m[index]}
    for r in m[index]:assert r["sha256"]==measurements[r["path"]]
    result["sources"][label]=dict(path=f.as_posix(),sha256=sha(f),signature=sig(m),files=measurements)
study=js(s/"study.json")
result["sources"]["study"]["config_sha256"]=sig(study["config"])
assert sha(s/"study.json")==k6["study_sha256"]==geom["study_sha256"]==sc["study_sha256"]
h=k20["provenance"]["upstream"]["H"]["provenance"]["source"]
for name,row in k6["municipal_inputs"].items():
    f=next(Path("data/.pedestrian-inputs").rglob(row["file"]))
    assert sha(f)==row["sha256"]==h[name]["sha256"]
    result["sources"][name]=dict(path=f.as_posix(),sha256=sha(f))
for name,val in k6["source"]["osm"]["sha256"].items():
    assert val==geom["osm_source"]["sha256"][name]==sha(s/name)
ghsl=s/"raw/ghsl.zip"
member=study["sources"]["ghsl"]["member"]
assert sha(s/"population.tif")==k6["source"]["ghsl"]["sha256"]==h["ghsl"]["sha256"]
with zipfile.ZipFile(ghsl) as f:
    result["sources"][member]=blob(f,member)
with rasterio.open(s/"population.tif") as dst,rasterio.open("zip://"+ghsl.resolve().as_posix()+"!"+member) as src:
    x,y=~src.transform*(dst.bounds.left,dst.bounds.top)
    win=Window(round(x),round(y),dst.width,dst.height)
    assert dst.crs==src.crs and dst.transform.almost_equals(src.window_transform(win))
    assert np.array_equal(dst.read(1),src.read(1,window=win))
    assert np.array_equal(dst.read_masks(1),src.read_masks(1,window=win))
    result["sources"]["crop_window"]=[round(x),round(y),dst.width,dst.height]
prefix="backend/src/uas_planner/"
for rev in ("cc312e1","33616b7","ab43e47","4c72f39","958a649","a4564de","f7eed9e","3a8a002","90f9ebc","0a437ed","64159f5","HEAD"):
    f=zipfile.ZipFile(io.BytesIO(git("archive","--format=zip",rev,prefix)))
    acc=hashlib.sha256()
    for path in sorted(Path(i) for i in f.namelist() if i.endswith(".py")):
        name=path.as_posix()
        acc.update(name[len(prefix):].encode())
        acc.update(f.read(name).replace(b"\r\n",b"\n"))
    result["git"][rev]=dict(commit=git("rev-parse",rev).decode().strip(),python_sha256=acc.hexdigest())
result["inspected_files"]={str(path.as_posix()):sha(path) for path in
    [Path(prefix+k) for k in ("core/regional.py","core/restrictions.py","core/flight_interval.py","core/regional_routing.py",
    "core/pedestrian_exposure.py","acquisition/pedestrian_network.py","acquisition/pedestrian_exposure.py",
    "acquisition/pedestrian_a1_export.py","acquisition/pedestrian_candidate_paths.py","storage/artifacts.py")]+
    [Path("backend/tests")/k for k in ("test_flight_interval.py","test_restrictions.py")]}
save("receipts.json",result)
for k,v in art.items():print(k,v["manifest_sha256"],v.get("zip_sha256",""))
