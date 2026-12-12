"""Read/repack ZIP-based localization containers without extracting to disk."""
import io, zipfile, copy
from pathlib import PurePosixPath
MAX_ARCHIVE=128*1024*1024

def extract(rel,raw,all_strings=False):
    import core
    if len(raw)>MAX_ARCHIVE: raise ValueError('ZIP exceeds 128 MiB limit')
    docs={}; entries=[]; images=0
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        infos=z.infolist(); names=set()
        if len(infos)>20000 or sum(i.file_size for i in infos)>MAX_ARCHIVE: raise ValueError('ZIP expanded size limit exceeded')
        for idx,i in enumerate(infos):
            p=PurePosixPath(i.filename)
            if p.is_absolute() or '..' in p.parts or '\\' in i.filename or i.filename in names or i.flag_bits&1: raise ValueError('Unsafe or encrypted ZIP')
            names.add(i.filename)
            if i.is_dir() or (p.suffix.lower() not in {'.json','.csv','.tsv','.po','.rpy','.srt','.vtt','.png'} and not core.extra_formats.scan_candidate(p.as_posix())) or i.file_size>core.MAX_FILE: continue
            if p.suffix.lower()=='.rpy' and 'tl' not in p.parts: continue
            if p.suffix.lower()=='.png':
                if images>=20: continue
                images+=1
            try: d=core.parse_bytes(i.filename,z.read(i),all_strings)
            except (ValueError,UnicodeError): continue
            docs[idx]=d
            for e in d.entries:
                hint=core.category(e)
                prefix='Dialogue; ' if hint=='Dialogue' else 'Archive UI; ' if hint=='Other / UI' else ''
                entries.append(core.entry(rel,[idx,e.id],e.source,prefix+i.filename+'; '+e.context,e.target))
    return core.Document(rel,'zip',core.digest(raw),entries,(raw,docs),{})

def render(doc,active):
    import core
    raw,docs=doc.data; changed={}; grouped={}
    for e in active: grouped.setdefault(e.path[0],{})[e.path[1]]=e
    for idx,edits in grouped.items():
        d=copy.deepcopy(docs[idx]); n=0
        for e in d.entries:
            if e.id in edits:
                e.target=edits[e.id].target; e.status='approved'; n+=1
            else: e.status='pending'
        if n!=len(edits): raise ValueError('ZIP entry mismatch')
        changed[idx]=core.render(d)[0]
    out=io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(raw)) as src, zipfile.ZipFile(out,'w') as dst:
        dst.comment=src.comment
        for idx,i in enumerate(src.infolist()): dst.writestr(copy.copy(i),changed[idx] if idx in changed else src.read(i))
    with zipfile.ZipFile(io.BytesIO(out.getvalue())) as z:
        if z.testzip(): raise ValueError('ZIP verification failed')
    return out.getvalue(),len(active)
