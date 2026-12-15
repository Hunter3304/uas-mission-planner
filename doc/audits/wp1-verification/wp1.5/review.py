"""Run from the worktree root with PYTHONPATH=backend/src:backend/tests and python -B."""
import hashlib, json, math, sys, tarfile, tempfile, subprocess, shutil
import xml.etree.ElementTree as ET
from datetime import datetime, timezone, timedelta
from pathlib import Path
from fractions import Fraction
from decimal import Decimal as D, ROUND_CEILING
from io import BytesIO
from itertools import combinations
from collections import Counter
import pyarrow.parquet as pq
from pyproj import Transformer
from shapely import from_wkb, LineString
import pytest
import test_restrictions as synthetic
from uas_planner.storage.flight_graph_bundle import load_flight_artifact, publish_route_assessment
from uas_planner.acquisition.flight_graph_compatibility import verify_graph_mission
from uas_planner.core.full_horizon_graph import build_full_horizon_graph
from uas_planner.core import regional_routing

root=Path.cwd()
e=Path(__file__).resolve().parent.parent
a=e/"wp1.4"
f=a/"fixtures"
read=lambda p: json.loads(p.read_bytes())
sha=lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
digest=lambda obj: hashlib.sha256(json.dumps(obj,sort_keys=True,separators=(",",":")).encode()).hexdigest()
run=lambda *args,**kw: subprocess.check_output(args,**kw)
out={"python":sys.version,"base":run("git","rev-parse","HEAD",text=True).strip()}
inputs=read(a/"inputs.json")
assert inputs["base_commit"]==out["base"]
out["phases"]={}
for phase in ("wp1.1-wp1.2","wp1.3","wp1.4"):
    folder=e/phase
    index=folder/"SHA256SUMS"
    files=index.read_text().splitlines()
    for line in files:
        h,name=line.split("  ",1)
        assert h==sha(folder/name)
    if phase!="wp1.4":
        assert sha(index)==inputs["accepted_checksum_manifests"][phase]
    entry={"checksum_manifest":sha(index),"entries":len(files)}
    for xml in sorted(folder.glob("*.xml")):
        cases=ET.parse(xml).findall(".//testcase")
        skips=Counter(t.find("skipped").get("message") for t in cases if t.find("skipped") is not None)
        assert all(t.find("failure") is None and t.find("error") is None for t in cases)
        entry[xml.name]=dict(sha256=sha(xml),passed=len(cases)-sum(skips.values()),skips=skips,failed=0)
        if phase=="wp1.4" and xml.name=="backend.xml":
            assert len(cases)==521 and sum(skips.values())==15 and all("OMPL" in k for k in skips)
    out["phases"][phase]=entry
for name,h in read(e/"wp1.3/inputs.json")["fixture_sha256"].items():
    assert sha(Path(name))==h
assert sha(Path("backend/tests/test_flight_graph_bundle.py"))==inputs["test_source_sha256"]
for name,identity in inputs["fixture_artifacts"].items():
    path=f/name/"manifest.json"
    assert sha(path)==identity["manifest_sha256"]
    manifest=read(path)
    assert manifest.pop("version")==identity["version"]==digest(manifest)
    for k,v in manifest["files"].items():
        assert sha(path.parent/k)==v["sha256"]
assert sha(f/"expected-mission.json")==inputs["fixture_expectations_sha256"]
assert sha(f/"study/study.json")==inputs["fixture_study_sha256"]
patches=[a/"accepted-wp1.1-wp1.2.patch",e/"wp1.3/implementation.patch",a/"implementation.patch"]
out["patches"]={str(p.relative_to(e)):sha(p) for p in patches}
with tempfile.TemporaryDirectory() as temp:
    tmp=Path(temp)
    with tarfile.open(fileobj=BytesIO(run("git","archive","HEAD","backend/src","backend/tests"))) as archive:
        archive.extractall(tmp,filter="data")
    changed=set()
    for p in patches:
        changed.update(line.split("\t",2)[2] for line in run("git","apply","--numstat",str(p),cwd=tmp,text=True).splitlines())
        run("git","apply",str(p),cwd=tmp)
    assert len(changed)==17 and all(sha(tmp/k)==sha(root/k) for k in changed)
    out["files"]={k:sha(root/k) for k in sorted(changed)}
    pkg=tmp/"backend/src/uas_planner"
    h=hashlib.sha256()
    for p in sorted(pkg.rglob("*.py")):
        h.update(p.relative_to(pkg).as_posix().encode())
        h.update(p.read_bytes().replace(b"\r\n",b"\n"))
    out["package_digest"]=h.hexdigest()

m=read(f/"full-horizon/manifest.json")
assert m["implementation"].endswith(out["package_digest"])
g=read(f/"full-horizon/assessment.json")
r=read(f/"complete-route/assessment.json")
expected=read(f/"expected-mission.json")
project=Transformer.from_crs(4326,25832,always_xy=True).transform
utc=lambda s:datetime.fromisoformat(s).astimezone(timezone.utc)
def length(points):
    xy=[project(*p) for p in points]
    return math.fsum(math.dist(a,b) for a,b in zip(xy,xy[1:]))
actual=length(r["geometry"]["coordinates"])
assert abs(actual-r["length_m"])<1e-6
timing=r["timing"]
arr=utc(timing["departure"])+timedelta(microseconds=int((D(str(actual))*1000000/30).to_integral_value(rounding=ROUND_CEILING)))
assert arr==utc(timing["estimated_arrival"])<=utc(timing["assessed_interval"]["mission_end"])
out["route"]={"length_m":actual,"utc_arrival":arr.isoformat()}
for item in m["mission"]["assessments"]:
    i=item["assessed_interval"]
    assert i==item["required_interval"] and utc(i["mission_end"])-utc(i["mission_start"])==timedelta(seconds=20)
c=g["candidates"]
pos=c["positions"]
cells={f"{i}:{j}":[500050+100*j,5800050+100*i] for i in range(4) for j in range(4)}
assert all(pos[k]==xy for k,xy in cells.items())
assert all(math.dist(project(*c["coordinates"][k]),xy)<1e-6 for k,xy in pos.items())
pairs={frozenset((u,v)) for u,v in combinations(cells,2) if math.dist(pos[u],pos[v])<150}
links={frozenset((u,v)) for u in ("start","end") for v in cells if math.dist(pos[u],pos[v])<=200}
geo=pq.read_table(f/"exposure-zero/exposure_cells.parquet").to_pylist()
values=pq.read_table(f/"exposure-zero/exposure.parquet").to_pylist()
assert len(geo)==len(values)==1 and values[0]["density_people_km2"]==0 and values[0]["window_id"]=="10-13"
poly=from_wkb(geo[0]["geometry"])
edges={}
for k,edge in c["edges"].items():
    u,v=edge["tail"],edge["head"]
    edges[frozenset((u,v))]=D(str(edge["length_m"]))
    assert abs(math.dist(pos[u],pos[v])-edge["length_m"])<1e-6
    assert poly.covers(LineString((pos[u],pos[v])))
    decision=g["edge_assessments"][k]
    assert decision["eligible"] and [t["state"] for t in decision["motion_by_interval"]]==["permitted"]*2
    assert g["exposure"]["edge_assessments"][k]["optimization_eligible"]
assert set(edges)==pairs|links and len(edges)==len(c["edges"])
assert all([t["state"] for t in reports]==["permitted"]*2 for reports in g["node_assessments"].values())
record=read(f/"prospective-result.json")["routes"][0]
path=record["nodes"]
exact=sum(edges[frozenset((u,v))] for u,v in zip(path,path[1:]))
assert Fraction(exact)==Fraction(record["exact_objectives"][0])
reported=D(str(m["shortest_distance_m"]))
out["geometry"]={"neighbors":len(pairs),"connectors":len(links),"exact_saved_path_m":str(exact),"graph_shortest_m":str(reported),"difference_m":str(reported-exact),"midpoint":str((exact+reported)/2)}
def evaluate(fn):
    try:
        return fn()
    except ValueError as err:
        return str(err)
def gate(obj,expect):
    return verify_graph_mission(obj,"2026-10-07T10:00:00+02:00",Fraction(30),Fraction(750),duration_limit_s=None,expected=expect)
with tempfile.TemporaryDirectory() as directory:
    tmp=Path(directory)
    dest=tmp/"extended"
    shutil.copytree(f/"full-horizon",dest)
    mission=m["mission"]
    mission.update(maximum_distance_m=750,effective_duration_s="25")
    for item in mission["assessments"]:
        scenario=item["constraint_provenance"]["scenario"]
        end=(datetime.fromisoformat(scenario["mission_start"])+timedelta(seconds=25)).isoformat()
        for x in (scenario,item["required_interval"],item["assessed_interval"]):
            x["mission_end"]=end
        item["constraint_provenance"]["model_signature"]=digest(scenario)
    mission.pop("assessment_identity")
    mission["assessment_identity"]=digest(mission)
    m.pop("version")
    m["version"]=digest(m)
    (dest/"manifest.json").write_text(json.dumps(m))
    assert sha(dest/"assessment.json")==sha(f/"full-horizon/assessment.json")
    modified=load_flight_artifact(dest)
    out["extension"]={"payload_sha256":sha(dest/"assessment.json"),"modified_version":m["version"],
        "original_pin":evaluate(lambda:gate(modified,expected)),
        "self_derived_pin":evaluate(lambda:gate(modified,dict(expected,graph_version=m["version"],assessment_identity=mission["assessment_identity"])))}
    snap=tmp/"snapshot"
    shutil.copytree(f/"search-snapshot",snap)
    metadata=read(snap/"manifest.json")
    metadata.pop("version")
    metadata["assessment_scope"]="fixed_graph_full_horizon"
    metadata["version"]=digest(metadata)
    (snap/"manifest.json").write_text(json.dumps(metadata))
    out["relabel"]=evaluate(lambda:load_flight_artifact(snap).scope)
    points=r["geometry"]["coordinates"]
    points.insert(1,[9.01,52.36])
    route=load_flight_artifact(publish_route_assessment(tmp,r))
    out["changed_route"]={"length_m":length(points),"claimed_m":r["length_m"],"scope":route.scope,"gate":evaluate(lambda:gate(route,expected))}

scenario=synthetic.scenario.__wrapped__()
del scenario["mission_end"]
def prepare(directory,config,**kw):
    model=synthetic.model.__wrapped__(config)
    model.records=[]
    from shapely import STRtree
    model.tree=STRtree([])
    model.provenance.update(study_signature="synthetic",terrain_signature="synthetic",restrictions_rules_version="synthetic",scenario=config)
    return model
def build(budget,**overrides):
    return build_full_horizon_graph("synthetic",scenario,"a","b",cell_m=100,planning_mode="conservative",maximum_distance_m=budget,**overrides)
with pytest.MonkeyPatch.context() as monkey:
    monkey.setattr(regional_routing,"RegionalConstraints",prepare)
    same=build(600,end_coordinate=c["coordinates"]["start"])
    out["same_site"]={"status":same.status,"shortest":same.shortest_distance_m,"zero_edges":[x.edge_id for x in same.physical_graph.edges if x.length_m==0]}
    for i in range(1,14):
        point=list(c["coordinates"]["start"])
        point[0]+=i*1e-10
        x,y=project(*point)
        value=D(str(math.hypot(x-500150,y-5800250)))+D(100)+edges[frozenset(("2:2","end"))]
        upper=D(str(float(value)))
        if upper >= value: continue
        result=build(float(upper),start_coordinate=point)
        if result.status!="ready": continue
        # The distance to the opposite endpoint is at least the horizontal displacement.
        # Add each connector's excess over horizontal progress for both ends.
        left=[];right=[]
        positions=result.candidates["positions"]
        for edge in result.physical_graph.edges:
            if edge.tail=="start":
                left.append(D(str(edge.length_m))-D(str(positions[edge.head][0])))
            if edge.tail=="end":
                right.append(D(str(edge.length_m))+D(str(positions[edge.head][0])))
        lower=min(left)+min(right)
        if lower>upper:
            out["budget_counterexample"]={"start":point,"status":result.status,"budget":str(upper),"lower_bound":str(lower),"feasible_witness":str(value),"gap":str(lower-upper)}
            break
print(json.dumps(out,indent=2))
