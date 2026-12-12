"""Experimental AOT3 ARC/TextBin adapter. Format reference: Santaniel0/aot3-ru-localization (MIT).
Only local owned game resources, no executable modification, no key transmission.
"""
import struct
from pathlib import Path
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

MAGIC=0x9186A482
MAX_ARCHIVE=256*1024*1024
CATS='GUI PM JK NM SI MEV CEV DM RT GEV SV VMES'.split()

def hash_path(name):
    h=0xcbf29ce484222325
    for b in name.lower().replace('.','_').replace('/','_').encode('ascii'):
        h=((h^b)*0x100000001b3)&0xffffffffffffffff
    return h

class Crypto:
    def __init__(self,key,iv,tail):
        if (len(key),len(iv),len(tail))!=(32,16,304): raise ValueError('Invalid Katana parameters')
        self.key,self.iv,self.tail=key,iv,tail
    @classmethod
    def from_game(cls,root):
        from core import safe_path
        with safe_path(root,'AOT3.exe').open('rb') as f:
            f.seek(0x3F2B3F4); k=f.read(32)
            f.seek(0x362E660); iv=f.read(16)
            f.seek(0x362E310); tail=f.read(304)
        return cls(b''.join(k[i:i+4][::-1] for i in range(0,len(k),4)),iv,tail)
    def transform(self,data,encrypt=False):
        n=len(data)//16*16; cipher=Cipher(algorithms.AES(self.key),modes.CBC(self.iv)); ctx=cipher.encryptor() if encrypt else cipher.decryptor()
        out=bytearray(ctx.update(data[:n])+ctx.finalize()); last=(out[n-16:n] if encrypt else data[n-16:n]) if n else self.iv; prev=last[0]
        for j,b in enumerate(data[n:]):
            v=b^self.tail[(prev%19)*16+j]^last[j]; out.append(v); prev=v if encrypt else b
        return bytes(out)

def read_arc(raw):
    if len(raw)<32 or len(raw)>MAX_ARCHIVE: raise ValueError('Unsupported ARC size')
    magic,version,header,record,count,start=struct.unpack_from('<IIQIIQ',raw)
    if (magic,version,header,record,start)!=(MAGIC,1,32,32,32) or count>100000 or 32+32*count>len(raw): raise ValueError('Invalid Katana ARC header')
    rows=[]; ids=set(); end=32+32*count
    for i in range(count):
        h,flag,pad,size,off=struct.unpack_from('<QIIQQ',raw,32+i*32)
        if h in ids or off<end or off%32 or off+size>len(raw): raise ValueError('Invalid Katana ARC entry')
        ids.add(h); end=off+size; rows.append((h,flag,pad,raw[off:end]))
    return rows

def build_arc(rows):
    head=bytearray(struct.pack('<IIQIIQ',MAGIC,1,32,32,len(rows),32)); body=bytearray(); start=32+32*len(rows)
    for h,flag,pad,data in rows:
        head.extend(struct.pack('<QIIQQ',h,flag,pad,len(data),start+len(body))); body.extend(data); body.extend(b'\0'*(-len(body)%32))
        if start+len(body)>MAX_ARCHIVE: raise ValueError('Translated ARC too large')
    return bytes(head+body)

def cstr(data,off,minimum=0):
    if not minimum<=off<len(data): raise ValueError('Invalid text offset')
    end=data.find(b'\0',off)
    if end<0: raise ValueError('Unterminated text')
    return data[off:end].decode('utf-8')

def read_text(data):
    if len(data)<16: raise ValueError('Invalid TextBin')
    count,pool=struct.unpack_from('<II',data); end=16+count*20
    if count>200000 or end+pool!=len(data): raise ValueError('Invalid TextBin size')
    rows=[]
    for i in range(count):
        pos=16+i*20; ident,rel=struct.unpack_from('<Ii',data,pos)
        rows.append((ident,data[pos+8:pos+20],cstr(data,pos+4+rel,end)))
    return data[8:16],rows

def build_text(header,rows):
    table=bytearray(); pool=bytearray(); end=16+20*len(rows)
    for i,(ident,meta,text) in enumerate(rows):
        if '\0' in text or len(meta)!=12: raise ValueError('Invalid translated string')
        table.extend(struct.pack('<Ii',ident,end+len(pool)-(16+20*i+4))); table.extend(meta); pool.extend(text.encode('utf-8')+b'\0')
    return struct.pack('<II',len(rows),len(pool))+header+table+pool

def discover(rows,crypto,name):
    index={h:i for i,(h,*_) in enumerate(rows)}; found={}
    if name.lower()=='data4.arc':
        if len(rows)!=72: raise ValueError('Unsupported AOT3 PC archive layout')
        for i in range(8,16): found[i]=('GUI',f'PC menu {i-8}')
    else:
        for cat in CATS:
            h=hash_path('./asset/bulk/text_data/Type/Common/StringType_'+cat+'.bin')
            if h not in index: continue
            b=crypto.transform(rows[index[h]][3]); n=struct.unpack_from('<I',b)[0] if len(b)>=16 else 10001
            if n>10000 or 16+n*24>len(b): raise ValueError('Unsupported AOT3 version or invalid catalog')
            for j in range(n):
                p=16+j*24; directory=cstr(b,p+8+struct.unpack_from('<i',b,p+8)[0],16+n*24); filename=cstr(b,p+12+struct.unpack_from('<i',b,p+12)[0],16+n*24)
                h=hash_path('./asset/bulk/'+directory+'ENG/'+filename)
                if h in index: found[index[h]]=(cat,directory+filename)
    if not found: raise ValueError('No validated English text tables in ARC; game version may differ')
    return found

def extract(root,rel,raw):
    import core
    crypto=Crypto.from_game(root); rows=read_arc(raw); tables={}; entries=[]
    for idx,(cat,name) in discover(rows,crypto,Path(rel).name).items():
        header,strings=read_text(crypto.transform(rows[idx][3])); tables[idx]=(header,strings)
        # Explicit categories only; ambiguous tables are excluded in dialogue-only mode.
        hint='AOT3 '+cat+' '+name
        for j,(_,_,text) in enumerate(strings):
            if core.candidate(text): entries.append(core.entry(rel,[idx,j],text,hint))
    if not entries: raise ValueError('No eligible AOT3 text')
    return core.Document(rel,'katana',core.digest(raw),entries,(rows,tables,crypto),{})

def render(doc,active):
    rows,tables,crypto=doc.data; rows=list(rows); grouped={}
    for e in active: grouped.setdefault(e.path[0],[]).append(e)
    for idx,entries in grouped.items():
        header,strings=tables[idx]; strings=list(strings)
        for e in entries:
            j=e.path[1]; ident,meta,original=strings[j]
            if original!=e.source: raise ValueError('AOT3 original text mismatch')
            strings[j]=(ident,meta,e.target)
        packed=build_text(header,strings)
        if read_text(packed)!=(header,strings): raise ValueError('AOT3 text verification failed')
        rows[idx]=(*rows[idx][:3],crypto.transform(packed,True))
    raw=build_arc(rows)
    if read_arc(raw)!=rows: raise ValueError('AOT3 archive verification failed')
    return raw,len(active)
