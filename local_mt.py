"""Offline MADLAD-400 translator. Only model assets are downloaded, never game text."""
from __future__ import annotations
import hashlib, http.client, os, re, shutil, time, urllib.error, urllib.request
from pathlib import Path

OPUS_ID="OPUS-MT-EN-AR"
OPUS_URL="local://opus-en-ar"
OPUS_FILES=("model.bin","config.json","shared_vocabulary.json","source.spm","target.spm","tokenizer_config.json","vocab.json")
LOCAL_MODELS={}
MODEL_ID='MADLAD-400-3B-INT8'
LOCAL_URL='local://madlad400'
BASE='https://huggingface.co/Zoowr/madlad400-3b-mt-ct2-int8/resolve/main/'
FILES={
 'config.json':(234,'5b74d87fd940afd7074813842dd5ca399fe288381e5a35d73fdef957cb6083b9'),
 'model.bin':(2950208324,'2725586867e4ed59b2d16ecdfb58ed80086c9d60084572e64afd8765d62cac3f'),
 'shared_vocabulary.json':(5733100,'96a87e56790161e612568fd3a9917c3eb05100632dbda0eb0f202dfc1890d91d'),
 'spiece.model':(4427844,'ef11ac9a22c7503492f56d48dce53be20e339b63605983e9f27d2cd0e0f3922c'),
 'LICENSE':(11358,'cfc7749b96f63bd31c3c42b5c471bf756814053e847c10f3eb003417bc523d30')}
LOCAL_MODELS.update({LOCAL_URL:MODEL_ID,OPUS_URL:OPUS_ID})

OPUS_HASHES={"model.bin":"1e19c13c6c6c284df05f7e757caf0124e8ffcee1106614282050cfda8c04ded2","source.spm":"0a9b220e324e29d4fbab530747ab82968a79d5408f1b3210f0f6d812d148b7d2"}
def ensure_opus(folder,cancel=lambda:False):
    folder=Path(folder)
    missing=[n for n in OPUS_FILES if not (folder/n).is_file() or (folder/n).stat().st_size==0]
    if missing: raise RuntimeError('OPUS model files missing: '+', '.join(missing)+' • '+str(folder))
    import json
    for n in ('config.json','shared_vocabulary.json','tokenizer_config.json','vocab.json'):
        try:
            with (folder/n).open(encoding='utf-8') as f: json.load(f)
        except (ValueError,OSError) as exc: raise RuntimeError('Invalid OPUS JSON file: '+n+' (download the raw file, not HTML).') from exc
    for name,sha in OPUS_HASHES.items():
        if not valid(folder/name,(folder/name).stat().st_size,sha,cancel): raise RuntimeError('OPUS file checksum failed: '+name)
    return folder

# Exact, conventional interface phrases only; never override spoken dialogue.
UI_TERMS={'save game':'حفظ اللعبة','load game':'تحميل اللعبة','new game':'لعبة جديدة','continue':'متابعة','settings':'الإعدادات','options':'الخيارات','exit game':'الخروج من اللعبة','resume game':'استئناف اللعبة','main menu':'القائمة الرئيسية','health points':'نقاط الصحة','hp':'نقاط الصحة','xp':'نقاط الخبرة','fps':'الإطارات في الثانية','inventory':'المخزون','subtitles':'الترجمة النصية','difficulty':'مستوى الصعوبة'}

def check_cancel(cancel):
    if cancel(): raise InterruptedError('Translation cancelled')

def valid(path,size,sha,cancel=lambda:False):
    if not path.is_file() or path.stat().st_size!=size: return False
    h=hashlib.sha256()
    with path.open('rb') as f:
        while chunk:=f.read(4*1024*1024):
            check_cancel(cancel); h.update(chunk)
    return h.hexdigest()==sha

# A timeout is an idle-read limit, not a total download deadline.
READ_TIMEOUT=120
MAX_DOWNLOAD_FAILURES=8

def retryable_download_error(exc):
    if isinstance(exc,urllib.error.HTTPError):
        return exc.code in {408,429,500,502,503,504}
    if isinstance(exc,urllib.error.URLError):
        return isinstance(exc.reason,(OSError,http.client.HTTPException))
    return isinstance(exc,(TimeoutError,ConnectionError,http.client.IncompleteRead,http.client.RemoteDisconnected))

def retry_pause(seconds,cancel):
    for _ in range(seconds*4):
        check_cancel(cancel); time.sleep(.25)

def download_file(name,part,size,cancel,status):
    failures=0
    while True:
        check_cancel(cancel)
        offset=part.stat().st_size if part.exists() else 0
        if offset==size: return
        if shutil.disk_usage(part.parent).free<size-offset+64*1024*1024:
            raise RuntimeError('Not enough free disk space for local translation model.')
        headers={'Accept-Encoding':'identity','User-Agent':'GameTranslatorStudio/1.8'}
        if offset: headers['Range']=f'bytes={offset}-'
        req=urllib.request.Request(BASE+name,headers=headers)
        status(f'Downloading local model • {name} • {offset*100//size}%')
        try:
            with urllib.request.urlopen(req,timeout=READ_TIMEOUT) as r:
                resume=bool(offset and r.status==206)
                if r.status==206:
                    match=re.fullmatch(r'bytes (\d+)-(\d+)/(\d+)',r.headers.get('Content-Range',''))
                    if not match or int(match[1])!=offset or int(match[3])!=size or not offset<=int(match[2])<size:
                        raise RuntimeError('Invalid download range; retry setup.')
                elif r.status!=200:
                    raise RuntimeError(f'Unexpected model download HTTP status: {r.status}')
                if not resume:
                    if shutil.disk_usage(part.parent).free+offset<size+64*1024*1024:
                        raise RuntimeError('Not enough free disk space to restart model download.')
                    offset=0
                # read1 returns available bytes instead of waiting to fill a large buffer.
                read=getattr(r,'read1',r.read)
                with part.open('ab' if resume else 'wb') as f:
                    last=-1
                    while offset<size:
                        check_cancel(cancel)
                        chunk=read(min(256*1024,size-offset))
                        if not chunk: break
                        if offset+len(chunk)>size: raise RuntimeError('Model download exceeds expected size.')
                        f.write(chunk); offset+=len(chunk); pct=offset*100//size
                        if pct!=last: status(f'Downloading local model • {name} • {pct}%'); last=pct
            if part.stat().st_size==size: return
            raise http.client.IncompleteRead(b'')
        except (OSError,http.client.HTTPException) as exc:
            if not retryable_download_error(exc): raise
            failures+=1
            saved=part.stat().st_size if part.exists() else 0
            if failures>=MAX_DOWNLOAD_FAILURES:
                raise RuntimeError(f'Model download interrupted • {name} • {saved*100//size}% saved. Test connection again to resume.') from exc
            status(f'Model download retry • {name} • {saved*100//size}% • {failures}/{MAX_DOWNLOAD_FAILURES}')
            retry_pause(min(2**failures,30),cancel)

def ensure_model(folder,cancel=lambda:False,status=lambda _:None):
    folder=Path(folder); folder.mkdir(parents=True,exist_ok=True)
    for name,(size,sha) in FILES.items():
        check_cancel(cancel); dest=folder/name; status('Verifying local model files…')
        if valid(dest,size,sha,cancel): continue
        part=dest.with_suffix(dest.suffix+'.part')
        if part.exists() and part.stat().st_size>=size:
            if valid(part,size,sha,cancel): os.replace(part,dest); continue
            part.unlink()
        download_file(name,part,size,cancel,status)
        if not valid(part,size,sha,cancel): part.unlink(); raise RuntimeError('Model checksum failed; retry setup.')
        os.replace(part,dest)
    return folder

_DLL_HANDLES=[]
def cuda_dlls():
    if os.name!='nt': return
    import sys, site
    roots=[Path(p) for p in site.getsitepackages()]
    roots.extend([Path(getattr(sys,'_MEIPASS',Path(sys.executable).parent)),Path(sys.executable).parent])
    for root in roots:
        for p in (root/'nvidia/cublas/bin',root/'nvidia/cuda_runtime/bin'):
            if p.is_dir(): _DLL_HANDLES.append(os.add_dll_directory(str(p))); os.environ['PATH']=str(p)+os.pathsep+os.environ.get('PATH','')

class Engine:
    def __init__(self,folder,status,model=MODEL_ID,cancel=lambda:False):
        from gpu_guard import ThermalGuard
        self.model=model; self.guard=None; self.cancel=cancel
        cuda_dlls()
        try:
            import ctranslate2 as ct
            import sentencepiece as sp
        except ImportError as exc: raise RuntimeError('Local runtime missing. Run BUILD-EXE.bat or START.bat again.') from exc
        self.sp=sp.SentencePieceProcessor(model_file=str(folder/('source.spm' if model==OPUS_ID else 'spiece.model')))
        self.target_sp=sp.SentencePieceProcessor(model_file=str(folder/'target.spm')) if model==OPUS_ID else self.sp
        self.device='cpu'; self.translator=None
        try:
            if ct.get_cuda_device_count()>0:
                self.guard=ThermalGuard(status,cancel); self.guard.wait()
                if self.guard.free_mib is not None and self.guard.free_mib < (1400 if model==OPUS_ID else 4200):
                    raise RuntimeError("Insufficient free GPU memory; close other GPU applications.")
                self.translator=ct.Translator(str(folder),device='cuda',compute_type='float16' if model==OPUS_ID else 'int8_float16'); self.device='cuda'
                # Force a real inference to catch missing CUDA libraries before starting the job.
                warm=self.batch_partial(['Save the game.'],1,cancel)
                check_cancel(cancel)
                if not isinstance(warm[0],str): raise RuntimeError('GPU warm-up failed: '+str(warm[0]))
        except InterruptedError: raise
        except (RuntimeError,ValueError,OSError) as exc:
            self.translator=None; self.device='cpu'; self.guard=None; status('GPU unavailable • using CPU: '+str(exc)[:140])
        if self.translator is None:
            self.translator=ct.Translator(str(folder),device='cpu',compute_type='int8',intra_threads=min(8,os.cpu_count() or 4))
        status('Local model ready • '+self.device.upper())
    def batch_partial(self,texts,beam,cancel=lambda:False):
        """Report failures per input; do not discard the rest of a GPU batch."""
        opus=getattr(self,'model',MODEL_ID)==OPUS_ID
        encoded=[self.sp.encode(s if opus else '<2ar> '+s,out_type=str)+['</s>'] for s in texts]
        out=[None]*len(texts)
        good=[]
        for i,x in enumerate(encoded):
            if len(x)>450: out[i]=ValueError('Text exceeds safe local model length; split it in the editor.')
            else: good.append(i)
        # Group similar lengths so a runaway long sequence does not stall all short ones.
        good.sort(key=lambda i:len(encoded[i]))
        def infer(indices,limit,retry=False):
            if not indices or cancel(): return
            guard=getattr(self,'guard',None)
            if guard is not None:
                try: guard.wait(cancel)
                except InterruptedError: return
            options=dict(beam_size=(1 if retry else beam),max_batch_size=2048 if getattr(self,'device','cpu')=='cuda' else 512,batch_type='tokens',max_input_length=0,max_decoding_length=limit,return_end_token=True,disable_unk=True)
            # Only constrain repetition on a recovery attempt; ordinary dialogue may deliberately repeat words.
            if retry: options.update(repetition_penalty=1.1,no_repeat_ngram_size=4)
            try:
                results=self.translator.translate_batch([encoded[i] for i in indices],**options)
            except RuntimeError as exc:
                if len(indices)>1 and 'out of memory' in str(exc).lower():
                    mid=len(indices)//2; infer(indices[:mid],limit,retry); infer(indices[mid:],limit,retry); return
                raise
            if len(results)!=len(indices): raise ValueError('Local model returned an incomplete batch.')
            for i,result in zip(indices,results):
                pieces=result.hypotheses[0]
                if not pieces or pieces[-1]!='</s>': out[i]=ValueError('Local translation hit output limit; review this entry.')
                else:
                    text=getattr(self,'target_sp',self.sp).decode_pieces([p for p in pieces if p not in ('</s>','<pad>')])
                    out[i]=text if text.strip() else ValueError('Empty local translation.')
        # Bucket by source length; keep short inputs away from long decoding limits.
        buckets={}
        for i in good:
            bucket=max(16,2**(len(encoded[i])-1).bit_length())
            buckets.setdefault(bucket,[]).append(i)
        group_size=(128 if opus else 96) if getattr(self,'device','cpu')=='cuda' else 16
        for bucket,indices in buckets.items():
            for start in range(0,len(indices),group_size):
                if cancel(): return out
                group=indices[start:start+group_size]
                length=max(len(encoded[i]) for i in group)
                limit=min(640,max(40,3*length+16)) if opus else min(640,max(64,3*length+32))
                infer(group,limit)
                failed=[i for i in group if isinstance(out[i],ValueError)]
                if failed and not cancel():
                    # A short source must not trigger a 640-token retry. Longer sources retain room.
                    failed_length=max(len(encoded[i]) for i in failed)
                    retry_limit=min(192 if length<=32 else 640,max(limit,96,5*failed_length+48))
                    infer(failed,retry_limit,True)
        return out
    def batch(self,texts,beam):
        out=self.batch_partial(texts,beam,getattr(self,'cancel',lambda:False))
        if any(result is None for result in out): raise InterruptedError('Translation cancelled')
        for result in out:
            if isinstance(result,ValueError): raise result
        return out

# Keep the loaded model in memory between the test and actual translation.
_engines={}
class LocalAPI:
    local=True; url=LOCAL_URL; model=MODEL_ID
    def __init__(self,folder,status=lambda _:None,cancel=lambda:False,model=MODEL_ID):
        self.model=model; self.url=OPUS_URL if model==OPUS_ID else LOCAL_URL
        self.folder=Path(folder); self.status=status; self.cancel=cancel; self.mode='Maximum'; self.allow_partial=False; self.last_errors={}
    def prepare(self):
        key=str(self.folder.resolve())
        if key not in _engines:
            # Check runtime before attempting a multi-GB download.
            cuda_dlls()
            try:
                import ctranslate2, sentencepiece
            except ImportError as exc: raise RuntimeError('Local runtime missing. Run BUILD-EXE.bat or START.bat again.') from exc
            folder=ensure_opus(self.folder,self.cancel) if self.model==OPUS_ID else ensure_model(self.folder,self.cancel,self.status); check_cancel(self.cancel)
            # Do not keep both models allocated on an 8 GB GPU.
            _engines.clear()
            self.status('Loading local model…'); _engines[key]=Engine(folder,self.status,self.model,self.cancel)
        engine=_engines[key]
        if getattr(engine,'guard',None) is not None:
            engine.guard.status=self.status; engine.guard.cancel=self.cancel
        if isinstance(engine,Engine): engine.cancel=self.cancel
        return engine
    def request(self,items,glossary='',review=False):
        import core
        self.last_errors={}
        # Explicit whole-phrase overrides only, never blindly replace inside a sentence.
        overrides={}
        for line in re.split(r'[\n|]',glossary):
            if '=' in line:
                a,b=(x.strip() for x in line.split('=',1))
                if a and b and core.ARABIC.search(b) and core.tokens(a)==core.tokens(b): overrides[a.casefold()]=b
        plans={}; unique={}; beam={'Fast':1,'Professional':2,'Maximum':4}.get(self.mode,4)
        for item in items:
            check_cancel(self.cancel); src=item['source']; exact=overrides.get(src.strip().casefold())
            if exact is None and item.get('category')=='Other / UI': exact=UI_TERMS.get(src.strip().casefold())
            context=item.get('context') or ''
            if isinstance(context,dict):
                context=context.get('hint','')
            pattern=core.token_pattern(context)
            if exact is not None and 'Placeholders / line breaks changed' not in core.quality(src,exact,context): plans[item['id']]=[(False,exact)]; continue
            # Do not expose format strings, escapes, newlines or markup to the model.
            pieces=[]; start=0
            for m in pattern.finditer(src):
                pieces.append((True,src[start:m.start()])); pieces.append((False,m.group())); start=m.end()
            pieces.append((True,src[start:])); plan=[]
            for trans,piece in pieces:
                if not trans or not any(c.isalpha() for c in piece) or (core.ARABIC.search(piece) and not re.search('[A-Za-z]',piece)):
                    plan.append((False,piece)); continue
                # Preserve whole short dialogue lines for context; split only long pieces at sentence boundaries.
                for sub in (re.split(r'(?<=[.!?。！？])([ \t]+)',piece) if len(piece)>500 else [piece]):
                    if not sub: continue
                    if not any(c.isalpha() for c in sub): plan.append((False,sub)); continue
                    left=sub[:len(sub)-len(sub.lstrip())]; right=sub[len(sub.rstrip()):]; body=sub.strip()
                    plan.extend([(False,left),(True,body),(False,right)]); unique[body]=None
            plans[item['id']]=plan
        if unique:
            engine=self.prepare(); keys=list(unique)
            gpu=isinstance(engine,Engine) and engine.device=='cuda'
            block_size=128 if gpu else 16
            for start in range(0,len(keys),block_size):
                if self.cancel():
                    if self.allow_partial: break
                    check_cancel(self.cancel)
                block=keys[start:start+block_size]
                if self.allow_partial and isinstance(engine,Engine):
                    translated=engine.batch_partial(block,beam,self.cancel)
                else:
                    translated=engine.batch_partial(block,beam) if self.allow_partial and hasattr(engine,'batch_partial') else engine.batch(block,beam)
                if len(translated)!=len(block): raise ValueError('Incomplete local translation batch.')
                for key,value in zip(block,translated):
                    if value is None and self.cancel(): continue
                    unique[key]=value if isinstance(value,ValueError) or (isinstance(value,str) and value.strip()) else ValueError('Empty local translation.')
        out={}
        for id,plan in plans.items():
            values=[unique[v] if trans else v for trans,v in plan]
            error=next((v for v in values if isinstance(v,ValueError)),None)
            if error is not None:
                if not self.allow_partial: raise error
                self.last_errors[id]=str(error)
            elif None not in values: out[id]=''.join(values)
        return out
