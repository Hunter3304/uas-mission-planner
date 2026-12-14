"""Scan original PBF tags independently, then join frozen classification records."""
from inputs import *
from osm_ids import blocks,fields,unpack,deltas
from collections import Counter,defaultdict
import numpy as np
import pyogrio
from uas_planner.core.pedestrian_exposure import destination_purposes

neg={"no","false","0","none","off"}
def negative(tags):return tags.get("office","").strip().casefold() in neg
def other(tags):
    return tags.get("building") in {"office","industrial","warehouse","commercial"} or tags.get("landuse") in {"commercial","industrial"}
def work(tags):
    return tags.get("access") not in {"no","private","customers","permit","delivery"} and (bool(tags.get("office")) or other(tags))

sf=table(g,"destination_facility_snapping")
frozen={(r.osm_element_type,str(r.osm_id)):r for r in sf.itertuples()}
assert len(frozen)==len(sf)
seen={}
counts=Counter()
negative_sources=[]
def log(kind,i,tags):
    k=(kind,str(i))
    if k in frozen:seen[k]=tags
    if "office" in tags:counts[kind]+=1
    if negative(tags):
        negative_sources.append(dict(source=k,value=tags["office"],work=work(tags),alternative=other(tags),
                                     classified=k in frozen))
for strings,group in blocks():
    if group[0]>>3==2:
        for typ,msg in fields(group):
            assert typ==2
            row=dict(fields(msg))
            kv=row.get(10,b"")
            if not kv:continue
            sep=np.flatnonzero(np.frombuffer(kv,dtype="u1")==0)
            ids=deltas(row[1])
            assert len(ids)==len(sep)
            start=np.r_[0,sep[:-1]+1]
            vocab=[v.decode() for _,v in fields(strings)]
            needs_office="office" in vocab
            for j in np.flatnonzero(sep>start):
                if not needs_office and ("node",str(ids[j])) not in frozen:continue
                it=unpack(kv[start[j]:sep[j]])
                tags={vocab[k]:vocab[v] for k,v in zip(it,it,strict=True)}
                log("node",int(ids[j]),tags)
    else:
        vocab=[v.decode() for _,v in fields(strings)]
        for typ,msg in fields(group):
            assert typ in (3,4)
            kind="way" if typ==3 else "relation"
            row=dict(fields(msg))
            if "office" not in vocab and (kind,str(row[1])) not in frozen:continue
            tags={vocab[k]:vocab[v] for k,v in zip(unpack(row.get(2,b"")),unpack(row.get(3,b"")),strict=True)}
            log(kind,row[1],tags)
assert seen.keys()==frozen.keys(),len(set(frozen)-set(seen))
gp=pyogrio.read_dataframe(gpkg,columns=["element_type","osm_id","tags_json"],
                          where="""tags_json LIKE '%"office"%'""",read_geometry=False)
tags=[json.loads(r) for r in gp.tags_json]
p=ziptable(z,"walking_paths")
scores=sf.destination_purposes.str.len().groupby(sf.snapped_a1_surface_node_id).sum()
assert (p.destination_id.map(scores)==p.destination_attractiveness).all()
purposes=defaultdict(set)
for row in frozen.values():
    purposes[row.snapped_a1_surface_node_id].update(row.destination_purposes)
assert all(set(r.destination_type)==purposes[r.destination_id] for r in p.itertuples())
details=[]
bad=[]
for k,tags0 in seen.items():
    r=frozen[k]
    assigned="work" in r.destination_purposes
    if assigned!=work(tags0):bad.append(k)
    if negative(tags0):
        dest=r.snapped_a1_surface_node_id
        rows=p[p.destination_id==dest]
        details.append(dict(source=k,work=assigned,alternative=other(tags0),purposes=list(r.destination_purposes),
                            destination=dest,selected_paths=len(rows),origins=int(rows.origin_id.nunique()),
                            score=int(scores.get(dest,0))))
fac=table(next(Path("../../tmp/uas-iteration-025-full-final").rglob("manifest.json")).parent,"destination_attractiveness_features")
report=dict(negative_values=sorted(neg),pbf_office_tags=counts,pbf_negative=negative_sources,
    gpkg_office=sum("office" in x for x in tags),gpkg_negative=sum(map(negative,tags)),
    frozen_features=len(frozen),work_assignments=sum("work" in x.destination_purposes for x in frozen.values()),
    frozen_office=sum("office" in x for x in seen.values()),work_predicate_disagreements=bad,
    selected_destinations=int(p.destination_id.nunique()),verified_path_scores_and_purposes=len(p),
    frozen_negative=details,facility_rows=len(fac),facility_negative=sum(negative(json.loads(x)) for x in fac.osm_tags_json),
    synthetic_no=destination_purposes({"office":"no"}),synthetic_without=destination_purposes({}))
save("office.json",report)
print(str(report)[:1000])
