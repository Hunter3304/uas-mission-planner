"""OD component screen only. No path generation, resnapping or assignment."""
from pathlib import Path
from collections import Counter, defaultdict
import io
import csv
import json
import hashlib
import zipfile

import networkx as nx
import pyarrow.parquet as pq
from pyproj import Transformer

out = Path(__file__).resolve().parent
def read(p):
    return json.loads(p.read_bytes())

result = read(out/'results.json')
phase = out.parent/'phase2'
net_path = Path('../../tmp/f11-iteration027-network.json')
assert hashlib.sha256(net_path.read_bytes()).hexdigest() == result['hashes'][net_path.as_posix()]
net = read(net_path)
source = net['source_nodes']
skip = {i for typ,i,reason in net['decisions'] if typ=='way' and reason in (
    'invalid_geometry','unknown_direction','excluded_walkability')}
coords = defaultdict(set)
for wid,(ids,tags) in net['source_ways'].items():
    if wid not in skip:
        for i in ids:
            coords[tuple(source[str(i)][:2])].add(str(i))
graph = nx.DiGraph()
states = defaultdict(set)
for node in net['graph']['nodes']:
    states[node['id'][0]].add(tuple(node['id']))
graph.add_edges_from((tuple(e['source']),tuple(e['target'])) for e in net['graph']['edges'])
dag = nx.condensation(graph)
cid = dag.graph['mapping']
weak = {k:i for i,group in enumerate(nx.weakly_connected_components(dag)) for k in group}
access = {i for typ,i,reason in net['decisions'] if typ=='node' and reason=='excluded_access'}
reachable = {k:nx.descendants(dag,k)|{k} for k in dag}
old = pq.read_table('../../outputs/hannover-a1-k20-s50-seed42-geometry/nodes.parquet').to_pandas()
old = old[old.a1_surface_node_id.notna()]
xs,ys = Transformer.from_crs(25832,4326,always_xy=True).transform(old.x_m.to_numpy(),old.y_m.to_numpy())
mapping = {}
for key,x,y in zip(old.a1_surface_node_id,xs,ys,strict=True):
    ids=coords[round(x*1e7),round(y*1e7)]
    assert ids
    if len(ids)>1:
        mapping[key]='ambiguous_source'
        continue
    osm=next(iter(ids))
    group=states[osm]
    mapping[key]=(cid[next(iter(group))] if len(group)==1 else 'multiple_states' if group
                  else 'denied_endpoint' if osm in access else 'absent_endpoint')

def classify(u,v):
    if isinstance(u,str) or isinstance(v,str):
        return 'unmapped'
    if weak[u]!=weak[v]:
        return 'separate_components'
    return 'reachable' if v in reachable[u] else 'direction_only'

receipt=read(phase/'receipts.json')['artifacts']
with zipfile.ZipFile(receipt['K20']['path']) as f:
    rows=pq.read_table(io.BytesIO(f.read('walking_paths.parquet')),columns=['path_id','origin_id','destination_id']).to_pandas()
detailed=list(csv.DictReader((out/'od.csv').open()))
flags={r['path_id']:r['status'] for r in detailed if r['archive']=='K20' and not r['probe'].startswith('split')}
counts=defaultdict(Counter)
for row in rows.itertuples():
    a,b=mapping[row.origin_id],mapping[row.destination_id]
    status=classify(a,b)
    counts['all'][status]+=1
    if row.path_id in flags:
        counts['direct'][status]+=1
        assert flags[row.path_id]=={'unmapped':'unmapped','separate_components':'unreachable','direction_only':'unreachable','reachable':'longer'}[status]
    else:
        counts['outside_direct'][status]+=1
    if status=='unmapped':
        counts['mapping_reasons']['+'.join(sorted({k for k in (a,b) if isinstance(k,str)}))]+=1
        if row.path_id in flags:
            counts['direct_mapping_reasons']['+'.join(sorted({k for k in (a,b) if isinstance(k,str)}))]+=1
for typ,pair,reason in net['decisions']:
    if reason!='level_review':
        continue
    a,b=pair
    if a[2]!=b[2]:
        continue
    overlapping=(set(a[1].split(';')) & set(b[1].split(';'))) - {''}
    key='overlapping' if overlapping else 'unspecified_vs_zero' if {a[1],b[1]}=={'','0'} else 'other'
    counts['floor_pairs_'+key][classify(cid[tuple(a)],cid[tuple(b)])]+=1
assert sum(counts['direct'].values())==431
assert sum(counts['all'].values())==206601
print(json.dumps(counts,indent=2))
(out/'screen.json').write_text(json.dumps(counts,indent=2,sort_keys=True)+'\n')
