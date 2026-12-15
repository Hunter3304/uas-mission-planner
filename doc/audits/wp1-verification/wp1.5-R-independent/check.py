import sys,json,hashlib,subprocess,tempfile,tarfile,io,math,contextlib
from pathlib import Path
from copy import deepcopy
from datetime import datetime,timedelta,timezone
from fractions import Fraction as Q
from decimal import Decimal as D
from xml.etree import ElementTree as ET
import pytest,pyproj,shapely
import test_flight_graph_bundle as fixtures
from uas_planner.storage.flight_graph_bundle import load_flight_artifact as load,publish_route_assessment as publish
from uas_planner.acquisition import arrival_aware_replay as replay
from uas_planner.acquisition.flight_graph_compatibility import verify_graph_mission
from uas_planner.cli import main
assert __debug__
here=Path(__file__).resolve().parent
e=here.parent
r=e/'wp1.5-R'
f=r/'fixtures'
def read(p): return json.loads(p.read_bytes())
def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def digest(o): return hashlib.sha256(json.dumps(o,separators=(',',':'),sort_keys=True).encode()).hexdigest()
def git(*args,cwd=None): return subprocess.check_output(['git',*args],cwd=cwd)
I=read(r/'inputs.json')
out=dict(python=sys.version,pyproj=pyproj.__version__,shapely=shapely.__version__,base=git('rev-parse','HEAD').decode().strip(),plan=sha(here/'PLAN.md'),script=sha(Path(__file__)))
assert out['base']==I['base_commit']=='2862ed55098797f5fac487b105a1320344966591'
assert out['plan']=='0b40c07aa2239fd71d2eb9a940681187a1a9ba02d1aa257e5c518e7e2ce43c0e'
indices={k:v['checksum_manifest'] for k,v in read(e/'wp1.5/results.json')['phases'].items()}
indices.update({'wp1.5':I['wp1.5_evidence_index_sha256'],'wp1.5-R':'ddc52635b4d5faea3c5e464df0297eb4cbe85617a9a837f11d4f52fb50a37c22'})
out['indices']=indices
out['counts']={}
for phase,h in indices.items():
    p=e/phase/'SHA256SUMS'
    assert sha(p)==h
    rows=p.read_text().splitlines()
    for row in rows:
        expected,name=row.split('  ',1)
        assert sha(p.parent/name)==expected,name
    out['counts'][phase]=len(rows)
for name,v in I['receipts'].items():
    p=r/(name+'.xml')
    cases=ET.parse(p).findall('.//testcase')
    skipped=[x.find('skipped').get('message') for x in cases if x.find('skipped') is not None]
    assert all('OMPL' in x for x in skipped)
    assert not any(x.find('error') is not None or x.find('failure') is not None for x in cases)
    assert v==dict(passed=len(cases)-len(skipped),skipped=len(skipped),failed=0,sha256=sha(p))
out['prior_only']=I['receipts']
patches=[e/'wp1.4/accepted-wp1.1-wp1.2.patch',e/'wp1.3/implementation.patch',e/'wp1.4/implementation.patch',r/'implementation.patch']
out['patches']={str(p.relative_to(e)):sha(p) for p in patches}
assert sha(patches[-1])==I['implementation_patch_sha256']
def package(root):
    h=hashlib.sha256()
    for p in sorted(root.rglob('*.py')):
        h.update(p.relative_to(root).as_posix().encode())
        h.update(p.read_bytes().replace(b'\r\n',b'\n'))
    return '0.3.0+sha256:'+h.hexdigest()
with tempfile.TemporaryDirectory() as td:
    t=Path(td)
    with tarfile.open(fileobj=io.BytesIO(git('archive','HEAD','backend/src','backend/tests'))) as ar:
        ar.extractall(t,filter='data')
    paths=set()
    for patch in patches:
        paths.update(line.split('\t')[-1] for line in git('apply','--numstat',str(patch),cwd=t).decode().splitlines())
        git('apply',str(patch),cwd=t)
    assert len(paths)==18
    out['files']={k:sha(t/k) for k in sorted(paths)}
    assert all(sha(Path(k))==v for k,v in out['files'].items())
    assert I['changed_files'].items()<=out['files'].items()
    pkg=Path('backend/src/uas_planner')
    assert package(t/pkg)==package(pkg)==I['implementation']
out['implementation']=I['implementation']
for name,v in I['artifacts'].items():
    p=f/name/'manifest.json'
    m=read(p)
    assert sha(p)==v['manifest_sha256'] and m.pop('version')==v['version']==digest(m)
    for k,item in m['files'].items(): assert sha(p.parent/k)==item['sha256']
out['artifacts']=I['artifacts']
out['fixture_sources']={name:sha(Path('backend/tests')/name) for name in ['test_restrictions.py','test_full_horizon_graph.py','test_flight_graph_bundle.py']}
print('continuity passed',flush=True)
pin='7c130cab1f7271e5e23e3f0a09a84a3f96efad61f02fca825178b96d63272c76'
approved=read(f/'expected-mission.json')
assert digest(approved)==pin==(f/'acceptance-pin.txt').read_text().strip()
departure=approved['approved_departure']
def gate(a):
    return verify_graph_mission(a,departure,Q(30),Q(600),duration_limit_s=None,expected=approved,acceptance_sha256=pin)
def reject(fn,phrase):
    try: fn()
    except ValueError as exc:
        assert phrase in str(exc),str(exc)
        return str(exc)
    raise AssertionError('unexpected acceptance '+phrase)
def altered(source,name,payload=None,manifest=None):
    target=t/name
    target.mkdir()
    m=read(source/'manifest.json') if manifest is None else manifest
    p=target/'assessment.json'
    p.write_bytes((source/p.name).read_bytes() if payload is None else json.dumps(payload).encode())
    m['files'][p.name]=dict(bytes=p.stat().st_size,sha256=sha(p))
    m.pop('version')
    m['version']=digest(m)
    (target/'manifest.json').write_text(json.dumps(m))
    return target
def stop(*args,**kw): raise AssertionError('optimizer called')
with tempfile.TemporaryDirectory() as td,pytest.MonkeyPatch.context() as mp:
    t=Path(td)
    mp.setattr(replay,'search',stop)
    mp.setattr(replay,'reference_search',stop)
    common=f/'full-horizon'
    a=load(common)
    assert a.manifest['implementation']==I['implementation'] and gate(a)['verified']
    g=read(common/'assessment.json')
    mission=a.manifest['mission']
    bindings=[digest(dict(candidates=g['candidates'],assessment=x,sources=mission['source_identities'],nodes={k:v[i] for k,v in g['node_assessments'].items()},motions={k:v['motion_by_interval'][i] for k,v in g['edge_assessments'].items()})) for i,x in enumerate(mission['assessments'])]
    assert bindings==g['evaluation_bindings'] and len(set(bindings))==2
    one=out['R1']=dict(common_pin=pin,bindings=bindings)
    g['evaluation_bindings'].reverse()
    one['swap']=reject(lambda:load(altered(common,'swap',g)),'Graph evaluation evidence')
    fx=fixtures.artifacts.__wrapped__(t,mp)
    late=fixtures.notice(fx['template'],shapely.box(500192,5800048,500208,5800052))
    late['properties']['valid_from']='2026-10-07T10:00:22+02:00'
    fx['records'].append(late)
    def receipt(path):
        m=load(path).manifest
        j=m['mission']
        return {**approved,**{k:j[k] for k in approved if k in j},'graph_version':m['version'],'restriction_evidence_identity':j['assessments'][0]['restriction_evidence_identity']}
    short=fx['build'](600)
    old=fx['publish'](fx['known'],short)
    orig=receipt(old)
    anchor=digest(orig)
    assert verify_graph_mission(load(old),departure,Q(30),Q(600),duration_limit_s=None,expected=orig,acceptance_sha256=anchor)['verified']
    one.update(original=orig,anchor=anchor)
    m=read(old/'manifest.json')
    j=m['mission']
    j.update(maximum_distance_m=750,effective_duration_s='25')
    x=j['assessments'][0]
    prov=x['constraint_provenance']
    for z in [x['required_interval'],x['assessed_interval'],prov['scenario']]:
        z['mission_end']='2026-10-07T10:00:25+02:00'
    prov['model_signature']=digest(prov['scenario'])
    j.pop('assessment_identity')
    j['assessment_identity']=digest(j)
    fake=altered(old,'unsupported',manifest=m)
    assert sha(fake/'assessment.json')==sha(old/'assessment.json')
    one.update(unchanged_payload=sha(fake/'assessment.json'),fake_version=m['version'],extension=reject(lambda:load(fake),'Graph evaluation evidence'))
    long=fx['build'](750)
    lost=[k for k,v in short.edge_assessments.items() if v['eligible'] and not long.edge_assessments[k]['eligible'] and any(b['source']=='notice/late' for b in long.edge_assessments[k]['motion_by_interval'][0]['blocked'])]
    assert lost
    new=fx['publish'](fx['known'],long)
    regen=receipt(new)
    one.update(lost=lost,regenerated=regen,new_digest=digest(regen))
    for method in ('reference','monotone'):
        for name,exp,key,msg in [('missing',regen,None,'digest missing'),('regenerated',regen,anchor,'digest missing'),('original',orig,anchor,'mismatch: graph_version')]:
            one[method+'_'+name]=reject(lambda:replay.solve_saved_graph(new,fx['known'],departure,'30','600',method=method,expected_mission=exp,acceptance_sha256=key),msg)
    buf=io.StringIO()
    with contextlib.redirect_stderr(buf),contextlib.redirect_stdout(buf):
        rc=main(['study-pedestrian-arrival-aware','--flight-graph',str(common),'--exposure-bundle',str(f/'exposure-zero'),'--departure',departure,'--speed-m-s','30','--distance-budget-m','600','--mission-expectations',str(f/'expected-mission.json')])
    one['cli_missing']=buf.getvalue()
    assert rc and 'digest missing' in one['cli_missing']
    print('R1 passed',flush=True)
    route=f/'complete-route'
    rec=read(route/'assessment.json')
    forward=pyproj.Transformer.from_crs(4326,25832,always_xy=True).transform
    inverse=pyproj.Transformer.from_crs(25832,4326,always_xy=True).transform
    def coords(y): return [complex(*forward(*p)) for p in y['geometry']['coordinates']]
    def length(y):
        pts=coords(y)
        return math.fsum(abs(b-a) for a,b in zip(pts,pts[1:]))
    def arrival(y):
        us=math.ceil(Q(str(length(y)))*1000000/Q(str(y['mission']['speed_m_s'])))
        return datetime.fromisoformat(y['mission']['mission_start']).astimezone(timezone.utc)+timedelta(microseconds=us)
    points=rec['geometry']['coordinates']
    assert [points[0],points[-1]]==[rec['start'],rec['end']]==[rec['catalog_endpoints'][k] for k in ('start','end')]
    assert abs(length(rec)-rec['length_m'])<1e-6 and arrival(rec)==datetime.fromisoformat(rec['timing']['estimated_arrival'])
    assert load(publish(t,rec)).scope==load(route).scope=='complete_route'
    two=out['R2']=dict(length=length(rec),arrival=str(arrival(rec)),scope=load(route).scope,gate=reject(lambda:gate(load(route)),'full-horizon'))
    for name in ['waypoint','reflection','endpoint','arrival']:
        y=deepcopy(rec)
        pts=y['geometry']['coordinates']
        msg='geometry, length'
        if name=='waypoint': pts.insert(1,[9.01,52.36])
        if name=='reflection':
            z=coords(y)
            axis=z[-1]-z[0]
            for i,v in enumerate(z[1:-1],1):
                w=z[0]+axis*((v-z[0])/axis).conjugate()
                pts[i]=list(inverse(w.real,w.imag))
            assert pts!=points and abs(length(y)-length(rec))<1e-6 and arrival(y)==arrival(rec)
            msg='differs from evaluated'
        if name=='endpoint': y['start'][0]+=0.001
        if name=='arrival':
            y['timing']['estimated_arrival']=y['timing']['estimated_interval']['mission_end']='2026-10-07T10:00:12.357022+02:00'
            msg='complete-arrival'
        dest=altered(route,name,y)
        two[name]=dict(length=length(y),arrival=str(arrival(y)),payload=sha(dest/'assessment.json'),publication=reject(lambda:publish(t,y),msg),loading=reject(lambda:load(dest),msg))
    print('R2 passed',flush=True)
    fx['records'].clear()
    original=read(e/'wp1.5/results.json')['budget_counterexample']
    three=out['R3']=dict(original=original,controls=[])
    def independent(graph):
        edges=[(x.tail,x.head,D(str(x.length_m))) for x in graph.physical_graph.edges]
        dist={'start':D(0)}
        for _ in range(len(graph.candidates['positions'])-1):
            olddist=dist.copy()
            for u,v,w in edges:
                for i,j in [(u,v),(v,u)]:
                    if i in olddist: dist[j]=min(dist.get(j,D('Infinity')),olddist[i]+w)
            if olddist==dist: break
        return dist.get('end'),digest([(u,v,str(w)) for u,v,w in edges])
    for b in [float(original['budget']),original['budget'],'354.95091557091088','354.95091557091089']:
        graph=fx['build'](b,start_coordinate=original['start'])
        minimum,h=independent(graph)
        assert minimum==D('354.95091557091088') and Q(minimum)==Q(graph.provenance['shortest_distance_exact_m'])
        assert graph.status==('ready' if D(str(b))>=minimum else 'no_admissible_route')
        assert replay.stored_rational(b)==Q(D(str(b)))
        three['controls'].append(dict(budget=b,minimum=str(minimum),rational=str(Q(minimum)),status=graph.status,edge_digest=h))
    fx['records'].append(fixtures.notice(fx['template'],shapely.box(500195,5800000,500205,5800400)))
    barrier=fx['build'](600)
    assert independent(barrier)[0] is None and barrier.status=='disconnected' and barrier.shortest_distance_m is None
    three['barrier']=barrier.status
    arcs=replay._arcs(a,replay.load_exposure(f/'exposure-zero'))[-1]
    weights={frozenset((v['tail'],v['head'])):Q(D(str(v['length_m']))) for v in g['candidates']['edges'].values()}
    assert len(arcs)==2*len(weights) and all(isinstance(z.length,Q) and z.length==weights[frozenset((z.tail,z.head))] for z in arcs.values())
    three['exact_replay_arcs']=len(arcs)
    print('R3 passed',flush=True)
(here/'results.json').write_text(json.dumps(out,indent=2)+'\n')

