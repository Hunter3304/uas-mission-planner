"""Read the original extract. Retain only source identities for the line features.
The scratch file is disposable. No network construction or candidate generation.
"""
from inputs import raw,gpkg,man,g,sha
from pathlib import Path
import zlib,struct,sys,collections,json
import numpy as np
import pyogrio

def var(buf,i):
    v=shift=0
    while True:
        c=buf[i]
        i+=1
        v|=(c&127)<<shift
        if c<128:return v,i
        shift+=7
        assert shift<70

def fields(buf):
    i=0
    while i<len(buf):
        head,i=var(buf,i)
        v,i=var(buf,i)
        if head&7==2:
            i+=v
            v=buf[i-v:i]
        else:
            assert head&7==0
        yield head>>3,v

def blocks():
    with raw.open('rb') as f:
        while h:=f.read(4):
            header=dict(fields(f.read(struct.unpack('>I',h)[0])))
            blob=f.read(header[3])
            if header[1]!=b'OSMData':continue
            bd=dict(fields(blob))
            data=zlib.decompress(bd[3]) if 3 in bd else bd[1]
            block=list(fields(data))
            assert all(i in (1,2) or (i==17 and v==100) or (i in (19,20) and v==0) for i,v in block)
            for i,group in block:
                if i==2: yield block[0][1],group

def unpack(buf):
    pos=0
    while pos<len(buf):
        v,pos=var(buf,pos)
        yield v

def deltas(buf):
    x=np.frombuffer(buf,dtype='u1')
    end=np.flatnonzero(x<128)
    start=np.concatenate(([0],end[:-1]+1))
    value=(x&127).astype(np.int64)
    shift=np.arange(len(x))-np.repeat(start,end-start+1)
    u=np.add.reduceat(value<<(shift*7),start)
    return ((u>>1)^-(u&1)).cumsum()

def extract():
    for path in (gpkg,raw):
        assert sha(path)==man(g)['osm_source']['sha256'][path.parent.name+'/'+path.name]
    data=pyogrio.read_dataframe(gpkg,columns=['osm_id'],where="""element_type='way' AND tags_json LIKE '%"highway"%'""")
    wanted=set(map(int,data.osm_id[data.geom_type=='LineString']))
    ways={}
    nodes=set()
    for strings,group in blocks():
        if group[0]>>3!=3:continue
        vocab=None
        for kind,msg in fields(group):
            assert kind==3 and msg[0]==8
            wid=var(msg,1)[0]
            if wid not in wanted:continue
            if vocab is None:vocab=[v.decode() for _,v in fields(strings)]
            row=dict(fields(msg))
            tags={vocab[k]:vocab[v] for k,v in zip(unpack(row[2]),unpack(row[3]),strict=True)}
            ids=[]
            ref=0
            for u in unpack(row[8]):
                ref+=(u>>1)^-(u&1)
                ids.append(ref)
            nodes.update(ids)
            ways[wid]=[ids,tags]
    print('ways',len(ways),len(wanted),'node references',len(nodes),flush=True)
    assert set(ways)==wanted
    target=np.array(sorted(nodes))
    found={}
    for strings,group in blocks():
        if group[0]>>3!=2:
            assert group[0]>>3!=1
            continue
        for k,msg in fields(group):
            assert k==2
            row=dict(fields(msg))
            ids=deltas(row[1])
            assert (np.diff(ids)>0).all()
            lo,hi=np.searchsorted(target,[ids[0],ids[-1]+1])
            if hi==lo:continue
            subset=target[lo:hi]
            index=np.searchsorted(ids,subset)
            assert np.array_equal(ids[index],subset)
            lat,lon=deltas(row[8]),deltas(row[9])
            kv=row.get(10,b'')
            if kv:
                sep=[-1]+np.flatnonzero(np.frombuffer(kv,dtype='u1')==0).tolist()
                assert len(sep)==len(ids)+1
                vocab=[v.decode() for _,v in fields(strings)]
            for j in index:
                tags={}
                if kv and sep[j]+1<sep[j+1]:
                    it=unpack(kv[sep[j]+1:sep[j+1]])
                    tags={vocab[key]:vocab[val] for key,val in zip(it,it,strict=True)}
                found[int(ids[j])]=[int(lon[j]),int(lat[j]),tags]
    assert set(found)==nodes
    return dict(pbf=sha(raw),gpkg=sha(gpkg),ways=ways,nodes=found)
if __name__=='__main__':
    result=extract()
    Path(sys.argv[1]).write_text(json.dumps(result),encoding='utf-8')
    print('Source IDs and coordinates read.',flush=True)
