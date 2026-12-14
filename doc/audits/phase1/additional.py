from pathlib import Path
import json,hashlib,zipfile,subprocess
import pyarrow.parquet as pq
t=Path('D:/Aostfalia/tmp/nightfast-audit-1214')
a=next(Path('data/.logbuch/artifacts/pedestrian').glob('9a06*'))
b=next(Path('data/.logbuch/artifacts/flight-graphs').iterdir())
z=Path('../../praxis/78/Experiment/pedestrian-sensitivity/iteration-024/D/D.1/hannover-d1-a1-stratified-equal-k20-5000m.zip')
report=Path('PLATFORM_CODE_AUDIT.md')
import sqlite3
db=sqlite3.connect('file:data/.logbuch/route-plans.sqlite3?mode=ro&immutable=1',uri=True)
runs=db.execute("select run_id,code_version,result_json,edge_ids from route_runs join route_evidence using(run_id) where run_id in ('fe1fed2d988c44cea1ca016d02a3e4be','b90a7700b7a4488c810b85b6eb588702')").fetchall()
from uas_planner.legacy.yao_o.arrival_aware import Arc
from uas_planner.legacy.yao_o.monotone_arrival_aware import search,MissionContract
from uas_planner.core.static_pareto import solve_static_pareto
from uas_planner.core.flight_graph import FlightGraph
from uas_planner.core.flight_exposure import ScoredFlightGraph
from uas_planner.core.flight_solve import search_graph
from fractions import Fraction as F
import io,pyogrio
windows={'first':(0,1),'second':(1,1440)}
edges=[('s','t',3,'high'),('s','m',2,'low'),('m','t',2,'low')]
graph={k:[] for k in 'smt'}
for u,v,l,c in edges:graph[u].append(Arc(u+v,u,v,((c,F(l)),)))
for pair in [(1,2),(2,1)]:
 for cap in [1,None]:
    density={'high':{'first':4,'second':4},'low':dict(zip(windows,pair))}
    front,stats=search(graph,'s','t',58,1,windows,density,4,contract=MissionContract(True,True,True),label_limit=cap)
    print(pair,cap,stats['mode'],stats['queue_exhausted'],front)
fg=FlightGraph(dict.fromkeys('smt'),{},(),'metric','s','t')
sg=ScoredFlightGraph([(u,v,l,l) for u,v,l,_ in edges],[],{('s','t'):12,('m','s'):2,('m','t'):4})
print(solve_static_pareto(fg,sg))
for alg in ['astar','dijkstra']:
 for limit in [0,5]:print(search_graph({'s':(0,0),'t':(1,1)},[],'s','t',algorithm=alg,max_expansions=limit))
with zipfile.ZipFile(z) as f:
 o=pq.read_table(io.BytesIO(f.read('walking_origin_allocations.parquet'))).to_pandas()
rates=pyogrio.read_dataframe(next(Path('data/.pedestrian-inputs').rglob('*.xlsx')),layer='SAE-Ergebnisse-Gem. > 10.000 EW',read_geometry=False)
codes=set(o.municipality_id)
r={str(k).zfill(8):float(x)*float(y)/100 for k,x,y in rates[['GKZ','SAE\nAnzahl Wege','SAE\nAnteil Fuß-Wege\n(in %)']].itertuples(index=False,name=None) if str(k).zfill(8) in codes}
print(r)
calc=o.municipality_id.map(r)*o.allocated_population
print(calc.isna().sum(),abs(calc-o.daily_trips).max(),calc.sum(),(o.groupby('cell_id').size()>1).sum())
