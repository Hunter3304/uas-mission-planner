"""Cross-check reported K20 witness sequences against the frozen segment file."""
from inputs import *
import io,numpy as np,pandas as pd,pyarrow as pa,pyarrow.compute as pc
from collections import Counter
cases=pd.read_csv(out/"path_events.csv")
top=js(out/"topology.json")
ids=set(cases.path_id)
assert len(ids)==top["events"]["direct_union"]["paths"]
assert digest("\n".join(sorted(ids)).encode())==top["events"]["direct_union"]["path_set_sha256"]
def subset(file,include_uncertain=False):
    chunks=[]
    for batch in pq.ParquetFile(file).iter_batches(160000):
        keep=pc.is_in(batch.column("path_id"),value_set=pa.array(sorted_ids))
        if include_uncertain:keep=pc.or_(keep,pc.equal(batch.column("shelter_status"),"uncertain"))
        if pc.any(keep).as_py():chunks.append(batch.filter(keep).to_pandas())
    return pd.concat(chunks).reset_index(drop=True)
sorted_ids=sorted(ids)
paths=subset(g/"paths.parquet").set_index("path_id")
with zipfile.ZipFile(z) as f:
    seg=subset(io.BytesIO(f.read("walking_segments.parquet")),True)
status=table(g,"edges").set_index("edge_id").shelter_status
residual=0.
for pid,rows in seg.groupby("path_id"):
    p=paths.loc[pid]
    exits=rows.exit_distance_m.to_numpy()
    idx=np.searchsorted(exits,p.edge_exit_distance_m-1e-8)
    residual=max(residual,float(abs(exits[idx]-p.edge_exit_distance_m).max()))
    assert np.array_equal(status.loc[np.abs(p.signed_edge_ids)].to_numpy(),rows.shelter_status.to_numpy()[idx])
assert residual<1e-7 and set(paths.index)==ids==set(seg.path_id)
chains=set(cases[cases.event=="incompatible_chain"].path_id)
triples=Counter()
for pid in sorted(chains):
    route=paths.loc[pid].signed_edge_ids
    i,=np.flatnonzero(abs(route)==51988)
    triples[tuple(map(int,route[i-1:i+2]))]+=1
unc=seg[seg.shelter_status=="uncertain"]
assert set(unc.path_id)==chains
k6=table(a,"walking_segments")
u=k6[k6.shelter_status=="uncertain"]
assert set(u.path_id)==set(x["path"] for x in top["comparisons"] if x["event"]=="K6 merged" and x["baseline"]!=x["restricted"])
for frame in (unc,u):
    assert set(frame.cell_id)=={"population150:39:30"} and abs(frame.segment_length_m-2.4214778869027795).max()<1e-9
pieces=table(b,"edge_cell_intersections")
edges=pieces[pieces.in_search_graph&pieces.cell_id.notna()]
density=table(a,"exposure_M0")
ref=density[density.window_id=="10-13"].set_index("cell_id").density_people_km2
assert man(a)["product_key"]==man(b)["exposure_model"]["product_key"]
error=abs(edges.density_people_km2-edges.cell_id.map(ref))
assert error.notna().all() and error.max()==0
product=Path("data/.pedestrian-exposure/hannover-part1-v4.json")
report=dict(paths=len(ids),segments=len(seg),edge_exits=int(paths.signed_edge_ids.str.len().sum()),max_exit_error_m=residual,
            triples=[list(k)+[v] for k,v in sorted(triples.items())],k6_uncertain=len(u),k20_uncertain=len(unc),
            uncertain_on_graph=bool(set(u.cell_id)&set(edges.cell_id)),A2_joined=len(edges),max_density_error=float(error.max()),
            product_key=man(a)["product_key"],logged_layer=man(b)["exposure_model"]["layer_identity"],
            current_product_size=product.stat().st_size,current_product_sha256=sha(product))
save("crosscheck.json",report)
print(report)
