"""Annotate existing companion edges using original PBF IDs. Never add network edges."""
from inputs import *
from collections import defaultdict, Counter
import pyogrio
from pyproj import Transformer

def level(d):
    layer=d.get("layer","0")
    for key in ("bridge","tunnel"):
        if layer=="0" and d.get(key,"no")!="no":return key
    return layer

def eligible(d):
    h=d.get("highway")
    deny={"no","private","customers","permit","delivery"}
    if h in (None,"construction","proposed","motorway","motorway_link") or d.get("foot") in deny:return False
    if d.get("foot") in ("official","designated","yes","permissive"):return True
    if d.get("access") in deny or d.get("service") in ("driveway","parking_aisle"):return False
    return h in "footway pedestrian path steps living_street residential service unclassified track".split() or (
        h in ("primary","secondary","tertiary","trunk") and d.get("sidewalk") in ("yes","both","left","right"))

def match(scratch):
    source=js(scratch)
    assert source["pbf"]==sha(raw) and source["gpkg"]==sha(gpkg)
    ways=source["ways"]
    raw_nodes={int(k):v for k,v in source["nodes"].items()}
    n=table(g,"nodes")
    e=table(g,"edges")
    node_index={(r.x_m,r.y_m,r.layer):r.node_id for r in n.itertuples()}
    edge_index={(r.from_node_id,r.to_node_id):r.edge_id for r in e.itertuples()}
    assert len(node_index)==len(n) and len(edge_index)==len(e)
    frame=pyogrio.read_dataframe(gpkg,columns=["osm_id","tags_json"],
        where="""element_type='way' AND tags_json LIKE '%"highway"%'""")
    frame=frame[frame.geom_type=="LineString"]
    projected=frame.to_crs(25832)
    edges=defaultdict(list)
    nodes=defaultdict(set)
    refs=defaultdict(set)
    incident=defaultdict(set)
    waystats=Counter()
    mismatches=Counter()
    keys=("foot","highway","access","service","sidewalk","bridge","tunnel","layer","oneway:foot","conveying","covered","indoor")
    for r,line in zip(frame.itertuples(),projected.geometry,strict=True):
        wid=str(r.osm_id)
        ids,tags=ways[wid]
        saved=json.loads(r.tags_json)
        for k in keys:
            if tags.get(k)!=saved.get(k):mismatches[k]+=1
        coords=list(r.geometry.coords)
        assert len(coords)==len(ids)
        assert all((round(x*1e7),round(y*1e7))==tuple(raw_nodes[i][:2]) for (x,y),i in zip(coords,ids))
        if not eligible(saved) or not line.is_valid:continue
        layer=level(saved)
        waystats["eligible"]+=1
        for key in ("bridge","tunnel","layer","foot","oneway:foot","access:conditional","conveying"):
            if key in tags:waystats[key+"="+tags[key]]+=1
        seq=[]
        for j,(x,y) in enumerate(line.coords):
            anchor=j in (0,len(ids)-1)
            v=node_index.get((x,y,"0" if anchor else layer))
            seq.append(v)
        for i,(u,v) in enumerate(zip(seq,seq[1:])):
            if u==v:continue
            assert u is not None and v is not None,(wid,u,v)
            eid=edge_index[min(u,v),max(u,v)]
            edges[eid].append((wid,eid if u<v else -eid,ids[i],ids[i+1]))
            for j in (i,i+1):
                nodes[seq[j]].add((ids[j],wid,layer,j in (0,len(ids)-1)))
                incident[seq[j]].add(eid)
                refs[ids[j]].add(seq[j])
    assert len(edges)==len(e) and len(nodes)==len(n)
    mixed={k:sorted(v) for k,v in nodes.items() if len({x[0] for x in v})>1}
    split={k:sorted(v) for k,v in refs.items() if len(v)>1}
    structures={k:sorted(v) for k,v in nodes.items() if any(x[2]!="0" for x in v) and len({x[1] for x in v})>1}
    flags=defaultdict(dict)
    for k,v in nodes.items():
        for i in {x[0] for x in v}:
            t=raw_nodes[i][2]
            if t.get("foot") in ("no","private","customers","permit","delivery"):
                flags["node_foot_"+t["foot"]][k]=[i,t]
            if t.get("access") in ("no","private","customers","permit","delivery") and "foot" not in t:
                flags["node_access_"+t["access"]][k]=[i,t]
            if "access:conditional" in t:flags["node_conditional"][k]=[i,t]
    wayflags=defaultdict(dict)
    for eid,sources in edges.items():
        for wid,signed,i,j in sources:
            tags=ways[wid][1]
            for key,vals in [("oneway:foot",["yes","1","-1"]),("conveying",["forward","backward"]),
                             ("foot",["use_sidepath","destination","discouraged"]),("access:conditional",None),
                             ("foot:forward",["no"]),("foot:backward",["no"])]:
                if key not in tags or (vals and tags[key] not in vals):continue
                val=tags[key]
                direction=signed if val in ("-1","backward") or key=="foot:forward" else -signed
                label=key+("_"+val if vals else "")
                wayflags[label][direction if key not in ("foot","access:conditional") else eid]=[wid,len(sources)]
    report=dict(line_ways=len(frame),raw_node_ids=len(raw_nodes),way_stats=dict(sorted(waystats.items())),
        relevant_tag_differences=mismatches,nodes=len(nodes),edges=len(edges),
        parallel_sources=sum(len(v)>1 for v in edges.values()),multiple_original_ids=mixed,
        multiple_frozen_ids=split,structure_junctions=len(structures),
        shared_structure_endpoints=sum(all(x[3] for x in v) for v in structures.values()),
        different_source_levels=sum(len({x[2] for x in v})>1 for v in structures.values()),
        examples=list(sorted(structures.items()))[:4],
        node_flags={k:len(v) for k,v in flags.items()},edge_flags={k:len(v) for k,v in wayflags.items()})
    return report,n,e,edges,nodes,incident,flags,wayflags,ways,raw_nodes
if __name__=="__main__":
    report,*_=match(Path(sys.argv[1]))
    print(str(report)[:2300],str(report)[-700:])
