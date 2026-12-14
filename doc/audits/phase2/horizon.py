"""Cross-check archived intervals and synthetic explicit/automatic behavior."""
from inputs import *
from datetime import datetime
from copy import deepcopy
import pytest
from shapely import STRtree
sys.path.insert(0,str(Path("backend/tests").resolve()))
import test_flight_interval as fi

def regression(kind):
    with pytest.MonkeyPatch.context() as patch:
        model=fi.model.__wrapped__(fi.scenario.__wrapped__())
        model,counts,auto=fi.automatic.__wrapped__(model,patch)
        zone=model.records[0]
        if kind=="notice":
            new=deepcopy(zone)
            new.update(source="notice/soon",geometry=model.boundary,reviewed_notice=True,
                       notice_state="prohibited",evidence="Synthetic reviewed notice")
            new["properties"].update(valid_from="2026-10-07T10:00:12+02:00",
                                     valid_until="2026-10-07T11:00:00+02:00")
        else:
            new=dict(deepcopy(zone),source="way/999",category="building_obstacle",
                     state="blocked",height_m=150)
            zone["geometry"]=model.boundary
            consent=dict(fi.assessment(),valid_until="2026-10-07T10:00:12+02:00")
            model.scenario["zone_assessments"]={zone["source"]:consent}
        model.records.append(new)
        model.tree=STRtree([r["geometry"] for r in model.records])
        scenario=dict(model.scenario,mission_end="2026-10-07T10:00:10+02:00")
        result=fi.routing.plan_regional_route("unused",scenario,"a","b",objective="distance",
                                               planning_mode="conservative",cell_m=50)
        seconds=result["length_m"]/scenario["speed_m_s"]
        arrival=fi.flight.timestamp_after(scenario,seconds)
        model.expand_interval(arrival)
        state=model.check(result["geometry"]["coordinates"],mode="conservative")["state"]
        auto_result=auto()
        first=auto_result["timing"]["passes"][0]
        assert seconds>12 and state==first["complete_interval_state"]=="blocked"
        assert auto_result["status"]!="success"
        return dict(explicit_status=result["status"],validation=result["independent_validation"],
                    explicit_end=scenario["mission_end"],transition_s=12,seconds=seconds,
                    arrival=arrival,recheck=state,automatic_status=auto_result["status"],automatic_first=first)

graph=man(b)
sc=graph["scenario"]
assert graph["constraints"]==sc and sc["zone_assessments"]=={}
def elapsed(end):
    return (datetime.fromisoformat(end)-datetime.fromisoformat(sc["mission_start"])).total_seconds()
window=elapsed(sc["mission_end"])
study=js(s/"study.json")
responses=study["sources"]["dipul"]["responses"]
props={}
files={r["path"]:r["sha256"] for r in study["files"]}
total=0
for layer in responses:
    count=0
    for page in layer["pages"]:
        assert sha(s/page)==files[page]
        for feature in js(s/page)["features"]:
            count+=1
            for key,v in feature["properties"].items():
                if v is not None:props[key]=props.get(key,0)+1
    assert count==layer["feature_count"]
    total+=count
assert not set(props).intersection({"valid_from","valid_until","schedule"})
record=dict(graph=graph["version"],scenario=sc,seconds=window,layers=len(responses),
            features=total,non_null_properties=props,runs={},synthetic={})
for rid,code,req,data in db.execute("SELECT run_id,code_version,request_json,result_json FROM route_runs WHERE run_id IN ('fe1fed2d988c44cea1ca016d02a3e4be','b90a7700b7a4488c810b85b6eb588702') ORDER BY run_id"):
    r=json.loads(data)
    timing=r["timing"]
    rr=r["restriction_report"]
    assert r["graph_version"]==b.name
    assert timing["provisional_interval"]=={k:sc[k] for k in ("mission_start","mission_end")}
    assert timing["assessed_interval"]==timing["passes"][-1]["rechecked_interval"]==rr["assessed_interval"]
    duration=r["length_m"]/sc["speed_m_s"]
    residual=elapsed(rr["assessed_interval"]["mission_end"])-duration
    assert 0<=residual<=1e-6 and rr["counts"]["unresolved"]==total and rr["coverage"]["reviewed_notices"]==0
    record["runs"][rid]=dict(code=code,result_sha256=digest(data.encode()),request_sha256=digest(req.encode()),
        algorithm=r["algorithm"],mode=r["planning_mode"],weights=r["effective_weights"],timing=timing,
        counts=rr["counts"],coverage=rr["coverage"],extra_s=duration-window,rounding_s=residual)
assert len(record["runs"])==2
path=t/"arrival-14600-monotone.json"
replay=js(path)
assert replay["graph_version"]==b.name and replay["departure"]==sc["mission_start"] and replay["speed_m_s"]==sc["speed_m_s"]
record["replay"]=dict(sha256=sha(path),exposure=replay["exposure_version"],
    budget_s=replay["distance_budget_m"]/sc["speed_m_s"],
    routes_s=[r["distance_m"]/sc["speed_m_s"] for r in replay["routes"]])
for kind in ("notice","consent"):
    record["synthetic"][kind]=regression(kind)
save("horizon.json",record)
print(record["synthetic"],props)
