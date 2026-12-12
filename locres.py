"""Unreal loose LOCRES v1–3: preserve namespace/key hashes and reindex strings.
Format reference: https://github.com/akintos/UnrealLocres/blob/master/LocresLib/LocresFile.cs
No PAK/IoStore or custom encrypted container support.
"""
import struct
from collections import Counter
MAGIC=bytes.fromhex('0e147475674a03fc4a15909dc3377f1b')
MAX_COUNT=500000
class Reader:
    def __init__(self,b,pos=0): self.b=b; self.pos=pos
    def take(self,n):
        if n<0 or self.pos+n>len(self.b): raise ValueError('Truncated LOCRES')
        v=self.b[self.pos:self.pos+n]; self.pos+=n; return v
    def i32(self): return struct.unpack('<i',self.take(4))[0]
    def count(self):
        n=self.i32()
        if not 0<=n<=MAX_COUNT: raise ValueError('Invalid LOCRES count')
        return n
    def string(self):
        n=self.i32()
        if not n: return ''
        if abs(n)>1_000_000: raise ValueError('LOCRES string too large')
        if n<0:
            b=self.take(-n*2)
            if not b.endswith(b'\0\0'): raise ValueError('Invalid LOCRES UTF-16 terminator')
            return b[:-2].decode('utf-16-le')
        b=self.take(n)
        if not b.endswith(b'\0'): raise ValueError('Invalid LOCRES string terminator')
        return b[:-1].decode('utf-8')
def fstring(s):
    if '\0' in s: raise ValueError('NUL in LOCRES translation')
    if s.isascii(): b=s.encode()+b'\0'; return struct.pack('<i',len(b))+b
    b=s.encode('utf-16-le')+b'\0\0'; return struct.pack('<i',-len(b)//2)+b

def parse(raw):
    if not raw.startswith(MAGIC) or len(raw)<25 or raw[16] not in (1,2,3): raise ValueError('Unsupported LOCRES version (only compact/optimized v1–3)')
    v=raw[16]; offset=struct.unpack_from('<q',raw,17)[0]
    if not 25<=offset<len(raw): raise ValueError('Invalid LOCRES string table offset')
    r=Reader(raw,offset); strings=[]
    for _ in range(r.count()):
        strings.append(r.string())
        if v>=2: r.i32()
    if r.pos!=len(raw): raise ValueError('Unsupported trailing LOCRES data')
    r=Reader(raw[:offset],25); total=r.count() if v>=2 else None; keys=[]
    for _ in range(r.count()):
        if v>=2: r.take(4)
        ns=r.string()
        for _ in range(r.count()):
            if v>=2: r.take(4)
            key=r.string(); r.take(4); pos=r.pos; idx=r.i32()
            if not 0<=idx<len(strings): raise ValueError('Invalid LOCRES string index')
            keys.append((ns,key,pos,idx))
            if len(keys)>MAX_COUNT: raise ValueError('Too many LOCRES keys')
    if r.pos!=offset or (total is not None and total!=len(keys)): raise ValueError('Invalid LOCRES key table')
    return v,offset,strings,keys

def extract(rel,raw):
    import core
    v,offset,strings,keys=parse(raw); entries=[]
    for i,(ns,key,pos,idx) in enumerate(keys):
        src=strings[idx]
        if core.candidate(src) and any(c.isascii() and c.isalpha() for c in src):
            entries.append(core.entry(rel,[i],src,'Unreal localization; '+ns+'; '+key))
    return core.Document(rel,'locres',core.digest(raw),entries,raw,{})

def render(doc,active):
    v,offset,strings,keys=parse(doc.data); prefix=bytearray(doc.data[:offset]); lookup={s:i for i,s in enumerate(strings)}; edits={e.path[0]:e for e in active}; refs=Counter()
    for i,(ns,key,pos,idx) in enumerate(keys):
        if i in edits:
            e=edits[i]
            if strings[idx]!=e.source: raise ValueError('LOCRES source changed')
            if e.target not in lookup: lookup[e.target]=len(strings); strings.append(e.target)
            idx=lookup[e.target]; struct.pack_into('<i',prefix,pos,idx)
        refs[idx]+=1
    body=bytearray(struct.pack('<i',len(strings)))
    for i,s in enumerate(strings):
        body.extend(fstring(s))
        if v>=2: body.extend(struct.pack('<i',refs[i]))
    out=bytes(prefix+body); _,_,after,afterkeys=parse(out)
    if len(keys)!=len(afterkeys) or any(after[k[3]]!=(edits[i].target if i in edits else strings[keys[i][3]]) for i,k in enumerate(afterkeys)):
        raise ValueError('LOCRES round-trip verification failed')
    return out,len(active)
