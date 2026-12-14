"""Read-only Iteration 027 acceptance probes. Run from the repository root."""
from collections import Counter, defaultdict
from pathlib import Path
from math import hypot, fsum
from heapq import heappop, heappush
from itertools import pairwise
import csv
import hashlib
import io
import json
import zipfile

import networkx as nx
import pyarrow.parquet as pq
from pyproj import Transformer

out = Path(__file__).resolve().parent
phase = out.parent / 'phase2'
experiment = Path('doc/experiments/iteration-027')
tmp = Path('../../tmp')
artifact = tmp / 'f11-iteration027-network.json'
decoded = tmp / 'f11-iteration027-decoded.json'
geometry = Path('../../outputs/hannover-a1-k20-s50-seed42-geometry')

def read(path):
    return json.loads(path.read_bytes())

def sha(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()

def allowed(tags):
    foot = tags.get('foot')
    allow = {'yes','designated','permissive','official'}
    deny = {'no','private','customers','permit','delivery'}
    return foot in allow or (foot not in deny and tags.get('access') not in deny)

record = read(phase / 'receipts.json')
top = read(phase / 'topology.json')
docs = record['artifacts']
k20 = Path(docs['K20']['path'])
k6 = Path(docs['K6']['path']) / 'walking_paths.parquet'
files = [artifact, tmp / 'f11-iteration027-repeat.json', decoded,
         tmp / 'nightfast-audit-1214/osm-ids.json', experiment/'reconstruct.py',
         experiment/'validate.py', phase/'topology.json', phase/'path_events.csv',
         geometry/'nodes.parquet', k20, k6, Path('data/hannover-part1-v4/study.json'),
         Path('data/hannover-part1-v4/raw/osm-source.osm.pbf'),
         Path('data/hannover-part1-v4/osm/features.gpkg')]
hashes = {p.as_posix():sha(p) for p in files}
def h(i):
    return hashes[files[i].as_posix()]

assert h(0) == h(1) and h(2) == h(3)
assert h(8) == docs['geometry']['files']['nodes.parquet']
assert h(9) == docs['K20']['zip_sha256'] and h(10) == docs['K6']['files'][k6.name]
for name in record['inspected_files']:
    if name.endswith(('pedestrian_network.py','pedestrian_exposure.py')):
        hashes[name] = sha(Path(name))
        assert hashes[name] == record['inspected_files'][name]
net = read(artifact)
m = net['manifest']
for field,i in [('builder',4),('decoded',2),('study',11),('pbf',12),('gpkg',13)]:
    assert m[field+'_sha256'] == h(i)
assert h(11) == record['sources']['study']['sha256']
source = read(decoded)
ways, nodes = source['ways'], source['nodes']
assert ways == net.pop('source_ways') and nodes == net.pop('source_nodes')
result = {'hashes':hashes, 'policy':m['policy'], 'manifest_counts':m['counts']}
# Reconcile completeness independently of the builder's decision ledger.
blocked = {i for i,(_,_,tags) in nodes.items() if not allowed(tags)}
assert blocked == {i for typ,i,reason in net['decisions'] if typ=='node' and reason=='excluded_access'}
expected = set()
ref_at = defaultdict(set)
eligible_count = 0
for wid,(refs,tags) in ways.items():
    road = tags.get('highway')
    explicit = tags.get('foot') in {'yes','designated','official','permissive'}
    regular = road in 'footway pedestrian path steps living_street residential service unclassified track'.split()
    sidewalk = road in ('primary','secondary','tertiary','trunk') and tags.get('sidewalk') in ('yes','both','left','right')
    if road in (None,'motorway','motorway_link','construction','proposed') or not allowed(tags):
        continue
    if not explicit and (tags.get('service') in ('driveway','parking_aisle') or not (regular or sidewalk)):
        continue
    eligible_count += 1
    for i in refs:
        key = str(i)
        ref_at[tuple(nodes[key][:2])].add(key)
    direction = tags.get('oneway:foot','no')
    assert direction in ('yes','no')
    for idx,(u,v) in enumerate(pairwise(map(str,refs))):
        if u == v or u in blocked or v in blocked:
            continue
        expected.add(f'{wid}:{idx}:1')
        if direction == 'no':
            expected.add(f'{wid}:{idx}:-1')
assert eligible_count == 61857
states = {}
by_id = defaultdict(list)
xy = []
transform = Transformer.from_crs(4326,25832,always_xy=True)
for item in net['graph'].pop('nodes'):
    key = tuple(item['id'])
    assert key not in states and key[0] not in blocked
    states[key] = len(xy)
    by_id[key[0]].append(len(xy))
    lon,lat,_ = nodes[key[0]]
    loc = transform.transform(lon/1e7, lat/1e7)
    assert hypot(loc[0]-item['x'],loc[1]-item['y']) < 1e-7
    xy.append(loc)
adj = [[] for _ in xy]
portals = set()
inc = defaultdict(set)
arcs_by_way = defaultdict(list)
max_err = 0
shelter = Counter()
for e in net['graph'].pop('edges'):
    a,b = tuple(e['source']),tuple(e['target'])
    u,v = states[a],states[b]
    assert u != v
    d = hypot(xy[u][0]-xy[v][0],xy[u][1]-xy[v][1])
    max_err = max(max_err,abs(d-e['length']))
    if 'transfer' in e:
        assert a[:2] == b[:2] and (a[2]=='0') != (b[2]=='0')
        assert e['length'] == 0 and (u,v) not in portals
        portals.add((u,v))
    else:
        expected.remove(e['key'])
        wid,idx,sign = e['way'],e['segment'],e['direction']
        assert e['key'] == f'{wid}:{idx}:{sign}'
        refs,tags = ways[wid]
        assert [a[0],b[0]] == list(map(str,refs[idx:idx+2][::sign]))
        assert d > 0 and a[1:] == b[1:]
        values = {tags.get(k) for k in ('tunnel','covered','indoor')}
        cover = 'uncertain' if values & {'unknown','uncertain'} else (
            'covered' if values - {None,'','no','false','0'} else 'outdoor')
        assert e['shelter'] == cover
        shelter[cover] += 1
        for state in (a,b):
            inc[states[state]].add(wid)
        arcs_by_way[wid].append((a[0],b[0],cover))
    adj[u].append((v,e['length'],e['key']))
assert not expected and max_err < 1e-7 and all((v,u) in portals for u,v in portals)
assert len(portals)==5084
for a,i in states.items():
    if a[2]=='0':
        continue
    for v,_,key in adj[i]:
        if key=='portal':
            for wid in inc[i]:
                refs,tags = ways[wid]
                assert int(a[0]) in (refs[0],refs[-1]) and any(tags.get(k,'no') not in ('no','0','false','') for k in ('bridge','tunnel'))
assert len(arcs_by_way['778922926']) == 3
assert {x[2] for x in arcs_by_way['1553635247']} == {'outdoor'}
assert {x[2] for x in arcs_by_way['1553635249']} == {'covered'}
old_denied = {str(x['osm_id']) for x in top['foot_no'].values()}
assert len(old_denied)==27 and not old_denied.intersection(by_id)
result.update(eligible_ways=eligible_count,physical_arcs=sum(shelter.values()),shelter=dict(shelter),
              max_arc_error_m=max_err,portal_arcs=len(portals),excluded_nodes=len(blocked),
              old_denied_excluded=len(old_denied))
# Collapse parallel arcs only for the independent reachability/distance oracle.
graph = nx.DiGraph()
graph.add_nodes_from(range(len(xy)))
for i,edges in enumerate(adj):
    for j,length,key in edges:
        if not graph.has_edge(i,j) or graph[i][j]['weight'] > length:
            graph.add_edge(i,j,weight=length)
components = list(nx.weakly_connected_components(graph))
scc = list(nx.strongly_connected_components(graph))
assert len(components)==2879 and len(scc)==2882
comp = {v:k for k,vs in enumerate(components) for v in vs}
result['components'] = dict(largest=max(map(len,components)), weak=len(components), strong=len(scc))
del components,scc
state_keys = list(states)
witnesses = ('26882835','267283338','14135124076','14135124077','14135124078','14135124079','562882372')
result['junctions'] = {key:[dict(state=state_keys[i], ways=sorted(inc[i]),
                            weak_component=comp[i],portal_targets=[state_keys[j] for j,_,kind in adj[i] if kind=='portal'])
                            for i in by_id[key]] for key in witnesses}
result['split_screen'] = dict(Counter('absent' if not by_id.get(k) else 'single' if len(by_id[k])==1 else
        'portal_connected' if all(any((u,v) in portals for v in by_id[k]) for u in by_id[k]) else 'review'
        for k in top['multiple_frozen_ids']))
result['floor_review'] = dict(Counter('unspecified_vs_zero' if {a[1],b[1]}=={'','0'} else
          'overlapping_floor_sets' if set(a[1].split(';')) & set(b[1].split(';')) - {''} else 'other'
          for typ,pair,reason in net['decisions'] if reason=='level_review'
          for a,b in [pair] if a[2]==b[2]))
print('Structure',result['split_screen'],result['floor_review'],flush=True)
# Match old surface keys by source coordinates only if both identity and state are unique.
old = pq.read_table(geometry/'nodes.parquet').to_pandas()
old = old[old.a1_surface_node_id.notna()]
inverse = Transformer.from_crs(25832,4326,always_xy=True)
xs,ys = inverse.transform(old.x_m.to_numpy(),old.y_m.to_numpy())
mapping = {}
for key,x,y in zip(old.a1_surface_node_id,xs,ys,strict=True):
    ids = ref_at[(round(x*1e7),round(y*1e7))]
    assert ids
    if len(ids)>1:
        mapping[key]='ambiguous_source'
        continue
    osm = next(iter(ids))
    choices = by_id.get(osm,[])
    mapping[key] = (choices[0] if len(choices)==1 else 'multiple_states' if choices
                    else 'denied_endpoint' if osm in blocked else 'absent_endpoint')
def solve(start,goal):
    # Euclidean A* on original directed arcs. Keep the chosen edge keys.
    def lower(i):
        return hypot(xy[i][0]-xy[goal][0],xy[i][1]-xy[goal][1]) * (1-1e-10)
    best = {start:0.}
    prev = {}
    todo = [(lower(start),0.,start)]
    while todo:
        _,cost,i=heappop(todo)
        if cost!=best[i]:
            continue
        if i==goal:
            distances=[]
            while i!=start:
                j,d,key=prev[i]
                assert (i,d,key) in adj[j]
                distances.append(d)
                i=j
            assert abs(fsum(distances)-cost)<1e-7
            return cost
        for j,d,key in adj[i]:
            new = cost+d
            if new < best.get(j,float('inf')):
                best[j]=new
                prev[j]=(i,d,key)
                heappush(todo,(new+lower(j),new,j))
    return None

events = {}
with (phase/'path_events.csv').open() as f:
    for row in csv.DictReader(f):
        events[row['path_id']]=row['event']
assert len(events)==431
with zipfile.ZipFile(k20) as f:
    p = pq.read_table(io.BytesIO(f.read('walking_paths.parquet'))).to_pandas().set_index('path_id')
p6 = pq.read_table(k6).to_pandas().set_index('path_id')
targets = [('K20',pid,kind) for pid,kind in events.items()]
targets.extend(('K6',pid,'sensitive') for pid in top['k6_sensitive']['ids'])
for key,v in top['local_links'].items():
    for label in ('K20','K6'):
        targets.extend((label,pid,'split_'+key) for pid in v[label.lower()])
rows = []
err = 0.
for label,pid,kind in sorted(targets):
    oldrow=(p if label=='K20' else p6).loc[pid]
    start,goal=mapping[oldrow.origin_id],mapping[oldrow.destination_id]
    baseline=float(oldrow.path_length_m)
    dist=None
    if isinstance(start,str) or isinstance(goal,str):
        status='unmapped'
    else:
        dist=solve(start,goal)
        try:
            oracle=nx.bidirectional_dijkstra(graph,start,goal)[0]
        except nx.NetworkXNoPath:
            oracle=None
        assert (dist is None)==(oracle is None)
        if dist is None:
            status='unreachable'
        else:
            err=max(err,abs(dist-oracle))
            assert err<1e-7
            status='same' if abs(dist-baseline)<1e-7 else 'longer' if dist>baseline else 'shorter'
    rows.append([label,pid,kind,baseline,status,dist,
                 start if isinstance(start,str) else '/'.join(state_keys[start]),
                 goal if isinstance(goal,str) else '/'.join(state_keys[goal])])
with (out/'od.csv').open('w',newline='') as f:
    csv.writer(f).writerows([['archive','path_id','probe','original_m','status','v1_m','start','end'],*rows])
result['od'] = {label+' '+kind:dict(Counter(r[4] for r in rows if r[0]==label and r[2]==kind))
                for label,kind in sorted({(x,z) for x,y,z in targets})}
result['max_solver_delta_m']=err
result['over_limit']=dict(Counter(r[0]+' '+r[2] for r in rows if r[5] and r[5]>(5000 if r[0]=='K20' else 2500)))
result['od_sha256']=sha(out/'od.csv')
(out/'results.json').write_text(json.dumps(result,indent=2,sort_keys=True)+'\n')
print(result['od'],result['over_limit'],err)
