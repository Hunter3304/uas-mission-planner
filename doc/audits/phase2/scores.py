"""Independently verify applied scores, copied fields, and previously assigned flow."""
from inputs import *
import numpy as np
import pyarrow as pa
from uas_planner.acquisition.pedestrian_exposure import _PACKAGE_SCHEMAS
from uas_planner.acquisition.pedestrian_artifacts import PATHS

folder=next(Path("../../tmp/uas-iteration-025-full-final").rglob("manifest.json")).parent
tot=table(folder,"destination_attractiveness").set_index("destination_id")
features=table(folder,"destination_attractiveness_features")
types=table(folder,"destination_attractiveness_by_type")
score=tot.destination_attractiveness
assert score.index.is_unique and (score>0).all()
def error(x,y,tol=1e-8):
    assert x.index.is_unique and set(x.index)==set(y.index) and not x.isna().any() and not y.isna().any()
    v=float(abs(x-y).max())
    assert v<=tol,v
    return v
active=features[features.score_status=="scored"]
report=dict(destinations=len(tot),fractional_destinations=int((score%1!=0).sum()),
            excluded=len(features)-len(active),scored=len(active),
            contribution_error=error(active.score_contribution,active.size_quantity*active.rate_value),
            feature_sum_error=error(score,active.groupby("destination_id").score_contribution.sum()),
            type_sum_error=error(score,types.groupby("destination_id").type_score_subtotal.sum()))
key="destination_attractiveness"
p=ziptable(z,"walking_paths").set_index("path_id")
od=ziptable(z,"walking_origin_allocations").groupby("origin_id")
base=od.daily_trips.sum()
applied=p.destination_id.map(score)
report.update(paths=len(p),min_score=float(applied.min()),fractional_paths=int((applied%1!=0).sum()),
              count_error=error(p[key],p.destination_id.map(tot.legacy_destination_attractiveness),0))
def compare(rows,expected):
    rows=rows.set_index("path_id").loc[p.index]
    assert (rows.origin_id==p.origin_id).all() and (rows.destination_id==p.destination_id).all()
    error(rows.path_length_m,p.path_length_m,0)
    error(rows[key],expected,0)
    return rows
inline=compare(ziptable(fac1,"walking_paths"),applied)
override=compare(ziptable(fac2,"walking_paths"),p[key])
error(ziptable(fac2,"destination_scores").set_index("destination_id")[key],score,0)
assert inline[key].dtype=="float64" and override[key].dtype=="int64"
def check(rows,w,used,model,demand=base):
    f=used*(p.path_length_m**(-1.297) if model=="M4" else (500+p.path_length_m)**(-2))
    prob=f/f.groupby(p.origin_id).transform("sum")
    q=prob*p.origin_id.map(demand)
    return dict(model=model,score_copy=str(rows[key].dtype),max_probability_error=error(w,prob,1e-12),
                max_flow_error=error(rows.daily_trips,q,1e-9),assigned=float(rows.daily_trips.sum()))
weights=ziptable(fac2,"walking_path_weights").set_index("path_id").selection_weight
report["override"]=check(override,weights,applied,"D0")
assignments={}
for root in sorted(t.glob("*/.logbuch/artifacts/pedestrian-assignment/*/manifest.json")):
    sub=root.parent
    m=man(sub)
    model=m["provenance"]["model_history"][-1]["model"]
    is_float=m["provenance"].get("destination_attractiveness_storage")=="float64"
    values=applied if is_float else p[key]
    rows=compare(table(sub,"walking_paths"),values)
    w=table(sub,"walking_path_weights").set_index("path_id").selection_weight
    report[sub.name]=check(rows,w,values,model)
    assignments[sub.name]=rows
    if is_float:
        report["override_vs_inline"]=[error(w,weights,0),error(rows.daily_trips,override.daily_trips,0)]
        # Mirror write_rows' schema conversion in memory. Do not write an E product.
        for schema in (_PACKAGE_SCHEMAS["walking_paths.parquet"],PATHS):
            typ=schema.field(key).type
            cast=pa.array(rows[key].tolist(),type=typ).to_numpy()
            assert np.array_equal(cast,np.trunc(rows[key]))
        report["hypothetical_copy"]=dict(changed=int((cast!=applied).sum()),zeros=int((cast==0).sum()),
            exposed_origins=int(p.origin_id[cast!=applied].nunique()),zero_origins=int(p.origin_id[cast==0].nunique()))
for root in sorted(t.glob("E*/.logbuch/artifacts/pedestrian-exposure/*/manifest.json")):
    sub=root.parent
    m=man(sub)
    vid=m["provenance"]["upstream"]["D"]["artifact_version"]
    entry=dict(D=vid,model=m["provenance"]["model_history"][-1]["model"],paths="walking_paths.parquet" in m["files"])
    if entry["paths"]:
        rows=compare(table(sub,"walking_paths"),assignments[vid][key])
        entry["daily_trip_error"]=error(rows.daily_trips,assignments[vid].daily_trips,0)
    report[sub.name]=entry
bench=t/"D.3/benchmark"
ref=compare(table(bench,"od_allocation"),p[key])
demand=od.allocated_population.sum()*man(bench)["h0"]["rate"]
report["benchmark"]=check(ref,ref.destination_probability,p[key],"M4",demand)
report["benchmark"]["origin_error"]=error(ref.origin_daily_trips,p.origin_id.map(demand),1e-9)
report["all_trips"]={"regional":float(ziptable(z,"walking_origin_allocations").allocated_population.sum()*man(bench)["h0"]["rate"]),
                     "municipal":float(ziptable(z,"walking_origin_allocations").daily_trips.sum())}
save("scores.json",report)
print(report["override"],report["hypothetical_copy"])
