"""Audit turns and access on signed companion paths. Use only indexed frozen edges."""
from inputs import *
from match import match
import pandas as pd
import numpy as np
from collections import defaultdict, Counter
import heapq,io

report,n,e,edges,nodes,incident,flags,wflags,ways,raw_nodes=match(Path(sys.argv[1]))
mixed=report["multiple_original_ids"]
split=report["multiple_frozen_ids"]
ends={r.edge_id:(r.from_node_id,r.to_node_id) for r in e.itertuples()}
length=e.set_index("edge_id").length_m.to_dict()
surface={r.a1_surface_node_id:r.node_id for r in n.itertuples() if r.a1_surface_node_id is not None}
def origin_ids(v,edge):
    return {i if (direction>0)==(ends[edge][0]==v) else j for _,direction,i,j in edges[edge]}
def incompatible(v,i,j):
    return v in mixed and origin_ids(v,i).isdisjoint(origin_ids(v,j))
def detail(v):
    return dict(vertex=v,incidence=sorted(nodes[v]),edges={k:edges[k] for k in sorted(incident[v])},
        way_tags={w:{k:val for k,val in ways[w][1].items() if k in
            ("level","layer","bridge","tunnel","highway","foot","oneway:foot","covered","incline","access","barrier")}
            for w in sorted({x[1] for x in nodes[v]})})
report["junction_detail"]=[detail(v) for v in sorted(set(mixed)|{v for vs in split.values() for v in vs})]
report["parallel"]={i:v for i,v in edges.items() if len(v)>1}
report["oneway"]={i:edges[abs(i)] for i in wflags["oneway:foot_yes"]}
report["foot_no"]={v:dict(osm_id=x[0],barrier=x[1].get("barrier"),edges=sorted(incident[v])) for v,x in flags["node_foot_no"].items()}
report["shared_structure_junctions"]=report["structure_junctions"]-sum(
    v in mixed and any(i[2]!="0" for i in nodes[v]) for v in mixed)
report["split_count"]=len(split)
report["merged_count"]=len(mixed)
# Convert only the frozen path references to vectorized event indices.
node_labels=defaultdict(list)
for key,rows in flags.items():
    for v in rows:node_labels[v].append(key)
for v in mixed:node_labels[v].append("merged")
for vs in split.values():
    for v in vs:node_labels[v].append("split")
edge_labels=defaultdict(list)
for key,rows in wflags.items():
    for signed in rows:
        edge_labels[signed].append(key)
        if key in ("access:conditional","foot_use_sidepath","foot_destination"):edge_labels[-signed].append(key)
for eid,v in edges.items():
    if len(v)>1:
        for i in (eid,-eid):edge_labels[i].append("parallel")
tail=np.zeros(len(e)+1,dtype=int)
head=tail.copy()
tail[e.edge_id]=e.from_node_id
head[e.edge_id]=e.to_node_id
watch=np.zeros(len(n),bool)
watch[list(node_labels)]=True
edge_watch=np.zeros(2*len(e)+1,bool)
edge_watch[list(edge_labels)]=True
hits=defaultdict(set)
samples=defaultdict(list)
case_rows=[]
known={"identity_switch","node_foot_no","oneway:foot_yes"}
p=ziptable(z,"walking_paths").set_index("path_id")
assert p.index.is_unique
seen=set()
for batch in pq.ParquetFile(g/"paths.parquet").iter_batches(4096):
    seq=batch.column("signed_edge_ids")
    ids=seq.flatten().to_numpy()
    idx=np.abs(ids)
    offsets=seq.offsets.to_numpy()
    paths=batch.column("path_id").to_pylist()
    assert not seen.intersection(paths) and len(paths)==len(set(paths))
    seen.update(paths)
    assert np.array_equal(p.loc[paths].path_length_m.to_numpy(),batch.column("path_length_m").to_numpy())
    fr=np.where(ids>0,tail[idx],head[idx])
    to=np.where(ids>0,head[idx],tail[idx])
    def add(key,j,v,prev,nxt):
        pid=paths[j]
        hits[key].add(pid)
        if len(samples[key])<3:samples[key].append([pid,int(v),int(prev),int(nxt)])
        if key in known:case_rows.append([key,pid,int(v),int(prev),int(nxt)])
    jmap=np.repeat(np.arange(len(paths)),np.diff(offsets))
    for k in np.flatnonzero(edge_watch[ids]):
        for key in edge_labels[ids[k]]:add(key,jmap[k],fr[k],0,ids[k])
    for k in np.flatnonzero(watch[fr]):
        v=fr[k]
        j=jmap[k]
        first=k==offsets[j]
        for key in node_labels[v]:
            add(key+("_endpoint" if first else ""),j,v,0 if first else ids[k-1],ids[k])
        if not first and incompatible(v,idx[k-1],idx[k]):add("identity_switch",j,v,ids[k-1],ids[k])
    for j in np.flatnonzero(watch[to[offsets[1:]-1]]):
        k=offsets[j+1]-1
        for key in node_labels[to[k]]:add(key+"_endpoint",j,to[k],ids[k],0)
assert seen==set(p.index)
hits["direct_union"]=set.union(*(hits[k] for k in known))
for key in list(node_labels.values())+list(edge_labels.values()):
    for item in key:hits[item]
orig=ziptable(z,"walking_origin_allocations").groupby("origin_id")[["daily_trips","allocated_population"]].sum()
ref=table(t/"D.3/benchmark","od_allocation").set_index("path_id")
assert set(ref.index)==seen
k6=table(a,"walking_paths").set_index("path_id")
local=table(next((t/"M4").glob(".logbuch/artifacts/pedestrian-assignment/8f032f*")),"walking_paths").set_index("path_id")
def quantify(ids):
    rows=p.loc[sorted(ids)]
    support=orig.loc[rows.origin_id.unique()]
    shared=rows.index.intersection(k6.index)
    return dict(paths=len(rows),origins=len(support),destinations=int(rows.destination_id.nunique()),
        population=float(support.allocated_population.sum()),origin_trips=float(support.daily_trips.sum()),
        municipal_M4_path_trips=float(local.loc[rows.index].daily_trips.sum()),
        regional_D3_path_trips=float(ref.loc[rows.index].daily_trips.sum()),
        k6_shared_ids=len(shared),k6_shared_trips=float(k6.loc[shared].daily_trips.sum()),
        path_set_sha256=digest(("\n".join(rows.index)).encode()))
report["events"]={k:quantify(ids) for k,ids in sorted(hits.items())}
report["examples_by_event"]=dict(sorted(samples.items()))
report["by_vertex"]={int(v):quantify({row[1] for row in case_rows if row[2]==v}) for v in sorted({row[2] for row in case_rows})}
shared=sorted(hits["direct_union"]&set(k6.index))
if shared:
    def subset(f):
        parts=[]
        for batch in pq.ParquetFile(f).iter_batches(200000):
            import pyarrow.compute as pc,pyarrow as pa
            part=batch.filter(pc.is_in(batch.column("path_id"),value_set=pa.array(shared)))
            if len(part):parts.append(part.to_pandas())
        return pd.concat(parts).sort_values(["path_id","segment_order"]).reset_index(drop=True)
    with zipfile.ZipFile(z) as f:
        seg=subset(io.BytesIO(f.read("walking_segments.parquet")))
    other=subset(a/"walking_segments.parquet")
    assert set(seg.path_id)==set(shared)
    pd.testing.assert_frame_equal(seg,other,check_exact=False,atol=1e-8,rtol=0)
    report["k6_matched_segments"]=len(seg)
# A bounded number of independent shortest-path queries. No candidate selection.
def shortest(u,end,change=""):
    todo=[(0.,u,0)]
    cost={(u,0):0.}
    while todo:
        d,v,last=heapq.heappop(todo)
        if d!=cost[v,last]:continue
        if v==end:return d
        if change=="node_foot_no" and v in flags[change] and v!=u:continue
        for eid in incident[v]:
            i,j=ends[eid]
            nxt=j if i==v else i
            signed=eid if i==v else -eid
            if change=="oneway:foot_yes" and signed in wflags[change]:continue
            if change=="chain":
                for _,direction,i0,j0 in edges[eid]:
                    start,finish=(i0,j0) if direction==signed else (j0,i0)
                    if last and last!=start:continue
                    state=(nxt,finish if nxt in mixed else 0)
                    new=d+length[eid]
                    if new<cost.get(state,float("inf")):
                        cost[state]=new
                        heapq.heappush(todo,(new,*state))
                continue
            if change=="identity_switch" and last and incompatible(v,last,eid):continue
            state=(nxt,eid if nxt in mixed else 0)
            new=d+length[eid]
            if new<cost.get(state,float("inf")):
                cost[state]=new
                heapq.heappush(todo,(new,*state))
    return None

report["comparisons"]=[]
for k in sorted(known):
    for pid in sorted(set(sorted(hits[k])[:3]) | (set(shared) & hits[k])):
        r=p.loc[pid]
        u,v=surface[r.origin_id],surface[r.destination_id]
        base=shortest(u,v)
        assert abs(base-r.path_length_m)<1e-7
        report["comparisons"].append(dict(event=k,path=pid,baseline=base,restricted=shortest(u,v,k)))
report["split_examples"]=[dict(osm_node=i,vertices=vs,detour_m=shortest(*vs)) for i,vs in sorted(split.items())[:3] if len(vs)==2]
# Propagate possible OSM identities across parallel edges to detect hidden switches.
for eid in (51988,53409):
    hits[str(eid)]=set()
for batch in pq.ParquetFile(g/"paths.parquet").iter_batches(4096):
    seq=batch.column("signed_edge_ids")
    ids=seq.flatten().to_numpy()
    idx=np.abs(ids)
    offsets=seq.offsets.to_numpy()
    for pos in np.flatnonzero((idx==51988)|(idx==53409)):
        j=int(np.searchsorted(offsets,pos,side="right")-1)
        pid=batch.column("path_id")[j].as_py()
        hits[str(idx[pos])].add(pid)
        start,end=offsets[j:j+2]
        possible=None
        for signed in ids[start:end]:
            pairs=[(i,j) if signed==direction else (j,i) for _,direction,i,j in edges[abs(signed)]]
            possible={b for a0,b in pairs if possible is None or a0 in possible}
            if not possible:
                hits["incompatible_chain"].add(pid)
                case_rows.append(["incompatible_chain",pid,ends[int(idx[pos])][int(ids[pos]<0)],int(ids[pos-1]),int(ids[pos])])
                break
for key in ("51988","53409","incompatible_chain"):
    report["events"][key]=quantify(hits[key])
report["events"]["direct_union"]=quantify(hits["direct_union"]|hits["incompatible_chain"])
for pid in sorted(hits["incompatible_chain"])[:3]:
    r=p.loc[pid]
    u,v=surface[r.origin_id],surface[r.destination_id]
    base=shortest(u,v)
    assert abs(base-r.path_length_m)<1e-7
    report["comparisons"].append(dict(event="chain",path=pid,baseline=base,restricted=shortest(u,v,"chain")))
pd.DataFrame(sorted(case_rows),columns=["event","path_id","vertex","incoming_signed_edge","outgoing_signed_edge"]).to_csv(
    out/"path_events.csv",index=False,lineterminator="\n")
# Two local sensitivity probes. Require common ID, matching layer and tunnel tags.
def nearby(v,limit=1500):
    dist={v:0.}
    todo=[(0.,v)]
    while todo:
        d0,node=heapq.heappop(todo)
        if d0!=dist[node]:continue
        for eid in incident[node]:
            x,y=ends[eid]
            other=y if node==x else x
            alt=d0+length[eid]
            if alt<=limit and alt<dist.get(other,float("inf")):
                dist[other]=alt
                heapq.heappush(todo,(alt,other))
    return dist
report["local_links"]={}
for osm in (26882835,267283338):
    u,v=split[osm]
    left,right=nearby(u),nearby(v)
    def candidate_paths(df):
        start=df.origin_id.map(surface)
        end=df.destination_id.map(surface)
        through=pd.concat([start.map(left)+end.map(right),start.map(right)+end.map(left)],axis=1).min(axis=1)
        improving=through[through<df.path_length_m-1e-7]
        return {key:[float(df.loc[key,"path_length_m"]),float(val)] for key,val in improving.items()}
    impacted=candidate_paths(p)
    match6=candidate_paths(k6)
    report["local_links"][osm]=dict(k20=impacted,support=quantify(impacted),k6=match6)
    for pid in sorted(impacted)[:1]:
        r=p.loc[pid]
        assert abs(shortest(surface[r.origin_id],surface[r.destination_id])-r.path_length_m)<1e-7
# Screen K6 OD lengths against specific bottlenecks without recovering routes.
ks=k6.origin_id.map(surface)
ke=k6.destination_id.map(surface)
assert ks.notna().all() and ke.notna().all()
report["k6_screen"]={}
for key,targets in [("foot_no",[(i,i,0) for i in flags["node_foot_no"]]),
                    ("reverse",[(ends[abs(i)][1],ends[abs(i)][0],length[abs(i)]) for i in wflags["oneway:foot_yes"]]),
                    ("merged",[(v,v,0) for v in mixed])]:
    potential=set()
    for u,v,dist in targets:
        left=nearby(u,2500)
        right=left if u==v else nearby(v,2500)
        mask=abs(ks.map(left)+ke.map(right)+dist-k6.path_length_m)<=1e-7
        if u==v:mask&=(ks!=u)&(ke!=v)
        potential.update(k6.index[mask])
    ids=sorted(potential)
    rows=k6.loc[ids]
    report["k6_screen"][key]=dict(ids=ids,paths=len(ids),origins=int(rows.origin_id.nunique()),
        destinations=int(rows.destination_id.nunique()),daily_trips=float(rows.daily_trips.sum()),
        population_proxy=float(orig.loc[rows.origin_id.unique()].allocated_population.sum()))
    for pid in ids:
        base=shortest(ks[pid],ke[pid])
        assert abs(base-k6.loc[pid,"path_length_m"])<1e-7
        variant=dict(foot_no="node_foot_no",reverse="oneway:foot_yes",merged="chain")[key]
        report["comparisons"].append(dict(event="K6 "+key,path=pid,baseline=base,
            restricted=shortest(ks[pid],ke[pid],variant)))
identified=sorted({x["path"] for x in report["comparisons"] if x["event"].startswith("K6 ")
                   and (x["restricted"] is None or x["restricted"]>x["baseline"]+1e-7)})
subset6=k6.loc[identified]
report["k6_sensitive"]=dict(ids=identified,paths=len(identified),origins=int(subset6.origin_id.nunique()),
        destinations=int(subset6.destination_id.nunique()),daily_trips=float(subset6.daily_trips.sum()),
        population_proxy=float(orig.loc[subset6.origin_id.unique()].allocated_population.sum()))
seg6=table(a,"walking_segments")
affected=seg6[seg6.path_id.isin(identified)&(seg6.shelter_status=="outdoor")].cell_id.dropna()
pieces=table(b,"edge_cell_intersections")
report["shared_k6_paths"]=shared
report["k6_outdoor_cells"]=int(affected.nunique())
report["k6_outdoor_cells_on_A2"]=sorted(set(affected)&set(pieces[pieces.in_search_graph].cell_id))
save("topology.json",report)
print("Direct path count",report["events"]["direct_union"]["paths"])
