"""Identify lost transitions on original chains outside the direct F11 list."""
from pathlib import Path
import sys
import csv
import json
from collections import Counter, defaultdict
import pyarrow.parquet as pq

out_dir=Path(__file__).resolve().parent
sys.path.insert(0,str(out_dir.parent/'phase2'))
from match import match
from inputs import js,sha,g

artifact=Path('../../tmp/f11-iteration027-network.json')
assert sha(artifact)==js(out_dir/'results.json')['hashes'][artifact.as_posix()]
report,old_nodes,old_edges,original,*rest=match(Path('../../tmp/f11-iteration027-decoded.json'))
del rest
net=js(artifact)
by_id=defaultdict(set)
arcs={}
parent={}
def root(x):
    while x!=parent[x]:
        parent[x]=parent[parent[x]]
        x=parent[x]
    return x
for n in net['graph'].pop('nodes'):
    s=tuple(n['id'])
    by_id[s[0]].add(s)
    parent[s]=s
excluded={i for kind,i,reason in net['decisions'] if kind=='node' and reason=='excluded_access'}
portal=set()
for e in net['graph'].pop('edges'):
    a,b=tuple(e['source']),tuple(e['target'])
    parent[root(a)]=root(b)
    if 'transfer' in e:
        portal.add((a,b))
    else:
        arcs[e['way'],a[0],b[0]]=a,b
ends={r.edge_id:(r.from_node_id,r.to_node_id) for r in old_edges.itertuples()}
ids=defaultdict(set)
for eid,options in original.items():
    u,v=ends[eid]
    for w,sign,x,y in options:
        a,b=(x,y) if sign>0 else (y,x)
        ids[u].add(str(a))
        ids[v].add(str(b))
surface={}
for r in old_nodes.itertuples():
    if r.a1_surface_node_id is None or len(ids[r.node_id])!=1:
        continue
    choices=by_id[next(iter(ids[r.node_id]))]
    if len(choices)==1:
        surface[r.a1_surface_node_id]=next(iter(choices))
direct={r['path_id'] for r in csv.DictReader((out_dir.parent/'phase2/path_events.csv').open())}
summary=Counter()
floor=Counter()
examples={}
rows=[]
for batch in pq.ParquetFile(g/'paths.parquet').iter_batches(4096,columns=['path_id','origin_id','destination_id','signed_edge_ids']):
    for idx,(pid,u,v) in enumerate(zip(*(batch.column(i).to_pylist() for i in range(3)),strict=True)):
        if pid in direct or u not in surface or v not in surface or root(surface[u])==root(surface[v]):
            continue
        seq=batch.column(3)[idx].as_py()
        last=None
        breaks=[]
        kinds=set()
        missing=set()
        previous=None
        for signed in seq:
            options=original[abs(signed)]
            if len(options)!=1:
                kinds.add('parallel')
                last=None
                continue
            w,sign,x,y=options[0]
            x,y=(str(x),str(y)) if sign==signed else (str(y),str(x))
            if (w,x,y) not in arcs:
                if x in excluded or y in excluded:
                    missing.update({x,y}&excluded)
                    kinds.add('excluded_node')
                else:
                    kinds.add('other_arc_loss')
                last=None
                continue
            a,b=arcs[w,x,y]
            if last and last!=a and (last,a) not in portal:
                if last[0]!=a[0]:
                    reason='distinct_identity'
                elif last[2]!=a[2]:
                    reason='different_layer'
                elif {last[1],a[1]}=={'','0'}:
                    reason='unspecified_vs_zero'
                elif (set(last[1].split(';')) & set(a[1].split(';')))-{''}:
                    reason='shared_floor_value'
                else:
                    reason='other_floor'
                breaks.append([reason,previous,w,last,a])
                kinds.add('transition')
            last=b
            previous=w
        if not kinds:
            raise AssertionError(pid)
        tag='+'.join(sorted(kinds))
        summary[tag]+=1
        if kinds=={'transition'}:
            detail='+'.join(sorted({x[0] for x in breaks}))
            floor[detail]+=1
            if len(breaks)==1 and detail not in examples:
                examples[detail]=dict(path=pid,transition=breaks[0])
        rows.append((pid,tag,' '.join(sorted(missing)),' '.join(x[0]+':'+x[3][0] for x in breaks)))
assert len(rows)==js(out_dir/'screen.json')['outside_direct']['separate_components']
with (out_dir/'disconnects.csv').open('w',newline='') as f:
    csv.writer(f).writerows([('path_id','observed_breaks','excluded_osm_ids','transition_and_osm_id'),*sorted(rows)])
info=dict(occurrences=summary,transition_only=floor,single_break_examples=examples)
print(info)
(out_dir/'trace.json').write_text(json.dumps(info,indent=2,sort_keys=True)+'\n')
