"""Conservative Unity localization adapter using UnityPy 1.23.0.
Only known text structures are writable; never modify opaque bytes or execute game code.
"""
import re, json, copy, csv, io
from pathlib import Path
from collections import defaultdict
MAX_UNITY=256*1024*1024
SUFFIXES={'.assets','.bundle','.unity3d','.resource','.unity','.asset'}
MAGIC=(b'UnityFS\0',b'UnityRaw\0',b'UnityWeb\0')
SIGNAL='Unity / Addressables (experimental text adapter)'


def is_candidate(path):
    try:
        if path.stat().st_size>MAX_UNITY: return False
        with path.open('rb') as f: head=f.read(32)
        if head.startswith(MAGIC): return True
        # SerializedFile header, big endian; format version is at offset 8.
        if len(head)<20 or (path.suffix.lower() not in SUFFIXES and not re.fullmatch(r'level\d+|globalgamemanagers(?:\.assets)?',path.name.lower())): return False
        version=int.from_bytes(head[8:12],'big')
        if not 9<=version<=30: return False
        size=int.from_bytes(head[4:8],'big') if version<22 else int.from_bytes(head[24:32],'big') if len(head)>=32 else 0
        return size==path.stat().st_size
    except OSError: return False


def load(raw,name='localization.assets'):
    try: import UnityPy
    except ImportError as exc: raise ValueError('UnityPy is missing; run BUILD-EXE.bat or START.bat to install it') from exc
    env=UnityPy.Environment()
    env.file=env.load_file(raw,name=name)
    if not getattr(env,'file',None): raise ValueError('Unity container could not be opened')
    return env


def objkey(obj):
    return (str(obj.assets_file.name),int(obj.path_id))


def objects(env):
    result={}
    for obj in env.objects:
        key=objkey(obj)
        if key in result: raise ValueError('Ambiguous Unity object identity')
        result[key]=obj
    return result


def english(s):
    return isinstance(s,str) and bool(re.search(r'[A-Za-z]',s)) and not re.search(r'[\ud800-\udfff\x00-\x08\x0b\x0c\x0e-\x1f]',s)


def locale_is_en(s):
    return isinstance(s,str) and bool(re.fullmatch(r'en(?:[-_][a-zA-Z]{2,4})?|english',s,re.I))


def hint(name):
    import core
    words=core.semantic_words(name)
    if words & core.UI_WORDS:return 'Unity UI; '
    if words & core.STORY_WORDS:return 'Dialogue; '
    return ''


def tree_rows(tree):
    """English StringTable, or explicitly named dialogue/UI fields on MonoBehaviour."""
    import core
    name=str(tree.get('m_Name','')); locale=tree.get('m_LocaleId')
    if isinstance(locale,dict): locale=locale.get('m_Code')
    rows=tree.get('m_TableData')
    if isinstance(rows,list) and 'm_LocaleId' in tree:
        if not locale_is_en(locale): return
        for i,row in enumerate(rows):
            if isinstance(row,dict) and isinstance(row.get('m_Id'),int) and english(row.get('m_Localized')) and core.candidate(row['m_Localized']):
                yield ['m_TableData',i,'m_Localized'],row['m_Localized'],hint(name)+name+'; StringTable ID '+str(row['m_Id'])
        return
    if 'm_LocaleId' in tree: return
    # Restrict generic behaviours to explicitly named text fields, never arbitrary strings.
    story={'dialogue','dialoguetext','dialog','dialogtext','subtitle','subtitletext','spokenline','speechtext','narration','conversationtext'}
    ui={'m_text','tooltip','tooltiptext','labeltext','buttontext'}
    def walk(node,p,depth=0):
        if depth>18:return
        if isinstance(node,dict):
            for k,v in node.items():
                if k in {'m_Name','m_Script','m_GameObject','m_EditorClassIdentifier','m_Enabled','m_ObjectHideFlags','m_CorrespondingSourceObject','m_PrefabInstance','m_PrefabAsset','references'}:continue
                key=core.normkey(k)
                if isinstance(v,str) and english(v) and core.candidate(v):
                    if key in story:yield p+[k],v,'Dialogue; '+name+'; '+k
                    elif key in ui:yield p+[k],v,'Unity UI; '+name+'; '+k
                elif isinstance(v,(dict,list)):yield from walk(v,p+[k],depth+1)
        elif isinstance(node,list):
            for i,v in enumerate(node):yield from walk(v,p+[i],depth+1)
    yield from walk(tree,[])


def loc_rows(name, script):
    import core

    lines=script.splitlines(keepends=True)
    if not lines or not re.fullmatch(r'#loc 1 en(?:-[A-Za-z]{2,4})?', lines[0].rstrip('\r\n'), re.I):
        return None
    values=[]
    rows=[]
    keys=set()
    for line in lines[1:]:
        body=line.rstrip('\r\n')
        key,separator,value=body.partition('\t')
        ending=line[len(body):]
        if not separator or not re.fullmatch(r'[A-Za-z0-9_.:-]+(?:#(?:zero|one|two|few|many|other))?',key) or key in keys or '\t' in value:
            return None
        keys.add(key)
        values.append([key,value,ending])
        if english(value) and core.candidate(value):
            rows.append(([len(values)-1,1],value,hint(key)+name+'; '+key))
    return 'loc_tsv',values,rows,{'header':lines[0]}


def text_structure(name,script):
    """Structured text only, plus dialogue-labelled plain lines. Preserve format on write."""
    import core
    if not isinstance(script,str) or len(script)>core.MAX_FILE or not english(script):return None
    if script.startswith('#loc ') and locale_is_en(name):
        return loc_rows(name,script)
    clean=script.lstrip('\ufeff \t\r\n'); evidence=core.semantic_words(name)
    if not (evidence & (core.STORY_WORDS|core.UI_WORDS|{'localization','localisation','strings','stringtable','english','en','language','translations','locale'})):return None
    rows=[]
    if clean.startswith(('{','[')):
        try: data=json.loads(script.lstrip('\ufeff'),object_pairs_hook=core.json_no_duplicates)
        except ValueError:return None
        def walk(n,p,allow=False):
            if isinstance(n,dict):
                for k,v in n.items():
                    key=core.normkey(k); words=core.semantic_words(k)
                    if key in {'id','key','name','path','url','file','filename','asset','script','code','command','type','version','uuid','guid','metadata','speaker','locale','language'}:continue
                    if key in {'ar','fr','de','es','ja','zh','ru','ko','it','pt','pl','tr','arabic','french','german','japanese','spanish','chinese','russian','korean'}:continue
                    a=key in core.TEXT_KEYS or bool(words & core.STORY_WORDS) or locale_is_en(k)
                    # Flat ID->text maps are permitted only for explicit English localization assets.
                    if not p and ('english' in evidence or 'en' in evidence) and isinstance(v,str):a=True
                    yield from walk(v,p+[k],a)
            elif isinstance(n,list):
                for i,v in enumerate(n):yield from walk(v,p+[i],allow)
            elif allow and english(n) and core.candidate(n):yield p,n,hint(name+' '+' '.join(map(str,p)))+name+'; JSON'
        rows=list(walk(data,[])); return ('json',data,rows,{'bom':script.startswith('\ufeff'),'trailing':script.endswith('\n')})
    if ',' in script or '\t' in script or ';' in script:
        try:
            dialect=csv.Sniffer().sniff(script[:8192],delimiters=',;\t'); data=list(csv.reader(io.StringIO(script.lstrip('\ufeff'),newline=''),dialect)); headers=[v.strip().lower() for v in data[0]]
            col=next((i for i,h in enumerate(headers) if locale_is_en(h) or h in {'en_us','en_gb','source','source_text','text','dialogue','subtitle'}),None)
            if col is not None and all(len(r)==len(headers) for r in data):
                idx=next((i for i,h in enumerate(headers) if h in {'key','id','context'}),None)
                for i,r in enumerate(data[1:],1):
                    if english(r[col]) and core.candidate(r[col]):rows.append(([i,col],r[col],hint(name+' '+headers[col]+' '+(r[idx] if idx is not None else ''))+name+'; CSV'))
                return ('csv',data,rows,{'delimiter':dialect.delimiter,'quotechar':dialect.quotechar or '"','doublequote':dialect.doublequote,'escapechar':dialect.escapechar,'quoting':dialect.quoting,'lineterminator':'\r\n' if '\r\n' in script else '\n','bom':script.startswith('\ufeff'),'trailing':script.endswith(('\n','\r'))})
        except (ValueError,csv.Error,IndexError): pass
    # No heuristic plain-text writing: unknown formats may have structural syntax.
    return None


def serialize(kind,data,meta):
    if kind=='loc_tsv':
        if any(any(ch in value for ch in '\t\r\n') for _,value,_ in data):
            raise ValueError('Localization table requires escaped tabs and line breaks')
        return meta['header']+''.join(key+'\t'+value+ending for key,value,ending in data)
    if kind=='json': out=json.dumps(data,ensure_ascii=False,indent=2,allow_nan=False)+ ('\n' if meta['trailing'] else '')
    else:
        buf=io.StringIO(newline=''); csv.writer(buf,**{k:meta[k] for k in ('delimiter','quotechar','doublequote','escapechar','quoting','lineterminator')}).writerows(data); out=buf.getvalue()
        if not meta['trailing']:out=out.removesuffix(meta['lineterminator'])
    return ('\ufeff' if meta['bom'] else '')+out



class TextSchemas:
    def __init__(self, root):
        self.root=Path(root)
        self.datasets={}

    def attach(self, env, rel):
        relative=Path(rel)
        data=self.root/relative.parts[0] if len(relative.parts)>1 else self.root
        if not (data/'globalgamemanagers.assets').is_file():
            return False
        if data not in self.datasets:
            managers=data/'globalgamemanagers.assets'
            if managers.stat().st_size>MAX_UNITY:
                return False
            self.datasets[data]=(managers.read_bytes(),{})
        raw,generators=self.datasets[data]
        env.load_file(raw,name=str(data/'globalgamemanagers.assets'))
        versions={o.assets_file.unity_version for o in env.file.objects.values()} if hasattr(env.file,'objects') else set()
        if len(versions)!=1:
            return False
        version=next(iter(versions))
        if version not in generators:
            try:
                from UnityPy.helpers.TypeTreeGenerator import TypeTreeGenerator
                generator=TypeTreeGenerator(version,'AssetsTools')
                dll=self.root/'GameAssembly.dll'
                metadata=data/'il2cpp_data/Metadata/global-metadata.dat'
                if not dll.is_file() or not metadata.is_file():
                    return False
                if dll.stat().st_size>384*1024*1024 or metadata.stat().st_size>64*1024*1024:
                    return False
                generator.load_il2cpp(dll.read_bytes(),metadata.read_bytes())
                nodes=generator.get_nodes
                generator.get_nodes=lambda assembly,name:nodes(assembly.removesuffix('.dll'),name)
                generators[version]=generator
            except (ImportError,OSError,RuntimeError,AssertionError):
                generators[version]=None
        env.typetree_generator=generators[version]
        return env.typetree_generator is not None


def supported_script(obj):
    from unity_display import script_for
    script=script_for(obj)
    return (script.m_Namespace,script.m_ClassName) in {
        ('UnityEngine.UI','Text'),('TMPro','TextMeshProUGUI'),('TMPro','TextMeshPro'),
        ('UnityEngine.Localization.Tables','StringTable'),
    }

IMAGE_NAME=re.compile(r'(?:^|[ _.-])(?:logo|banner|title|warning|sign|poster|label|subtitles?|signage)(?:$|[ _.-])',re.I)


def texture_document(obj,key,rel,asset_path):
    import image_text
    texture=obj.read()
    if (not IMAGE_NAME.search(re.sub(r'(?<=[a-z])(?=[A-Z])',' ',texture.m_Name)) or not 4500<=texture.m_Width*texture.m_Height<=3_000_000
            or texture.m_TextureFormat not in {3,4,5,10,12}):
        return None
    stream=texture.m_StreamData
    if not texture.image_data and stream and stream.path and not stream.path.startswith('archive:/'):
        name=re.split(r'[/\\]',stream.path)[-1]
        if asset_path is None or name not in {asset_path.name+'.resS',asset_path.with_suffix('.resource').name}:
            return None
        path=asset_path.parent/name
        if path.is_symlink() or not path.is_file() or not 0<stream.size<=24*1024*1024:
            return None
        with path.open('rb') as resource:
            resource.seek(stream.offset)
            texture.image_data=resource.read(stream.size)
        if len(texture.image_data)!=stream.size:
            return None
    return image_text.extract(rel,image_text.png(texture.image))



def extract(rel,raw,schemas=None,*,asset_path=None):
    import core
    env=load(raw,rel); entries=[]; skipped=0; generated=set(); attached=None; textures={}; image_reads=0
    for key,obj in objects(env).items():
        try:
            typ=obj.type.name
            if typ=='TextAsset':
                a=obj.read(); parsed=text_structure(a.m_Name,a.m_Script)
                rows=parsed[2] if parsed else []
            elif typ=='Texture2D' and asset_path is not None and image_reads<8:
                candidate=obj.read()
                if not IMAGE_NAME.search(re.sub(r'(?<=[a-z])(?=[A-Z])',' ',candidate.m_Name)):
                    continue
                image_reads+=1
                document=texture_document(obj,key,rel,asset_path)
                if document is None:
                    continue
                textures[key]=document
                rows=[(row.path,row.source,'Image label; '+candidate.m_Name) for row in document.entries]
            elif typ=='MonoBehaviour':
                stripped=not getattr(getattr(obj,'serialized_type',None),'node',None)
                if stripped:
                    if attached is None:
                        attached=bool(schemas and schemas.attach(env,rel))
                    if not attached:
                        skipped+=1
                        continue
                    if not supported_script(obj):
                        continue
                tree=obj.read_typetree()
                rows=list(tree_rows(tree))
                if stripped and rows:
                    if obj.save_typetree(tree)!=obj.get_raw_data():
                        skipped+=1
                        continue
                    generated.add(key)
                    rows=[row for row in rows if row[1].strip().casefold() not in {'new text','button','sample text'}]
            else:continue
            for p,s,ctx in rows:entries.append(core.entry(rel,[*key,typ,*p],s,ctx))
        except (Exception) as exc: skipped+=1
    if not entries:raise ValueError(f'Unity: no supported text objects found ({skipped} unreadable or missing type trees); custom formats may need a dedicated adapter')
    return core.Document(rel,'unity',core.digest(raw),entries,raw,{'skipped_objects':skipped,'generated_text':generated,'schemas':schemas if generated else None,'textures':textures})


def render(doc,active):
    import core
    env=load(doc.data,doc.relative); objs=objects(env); grouped=defaultdict(list)
    for e in active:grouped[tuple(e.path[:3])].append(e)
    generated=doc.meta.get('generated_text',set())
    schemas=doc.meta.get('schemas')
    if generated and not schemas.attach(env,doc.relative):
        raise ValueError('Unity text schema is unavailable for export')
    expected={}
    for (name,pid,typ),edits in grouped.items():
        obj=objs[(name,pid)]
        if obj.type.name!=typ:raise ValueError('Unity object type changed')
        if typ=='Texture2D':
            import image_text
            from dataclasses import replace
            original=doc.meta['textures'][name,pid]
            selected=[replace(entry,path=entry.path[3:]) for entry in edits]
            png,_=image_text.render(original,selected)
            texture=obj.read()
            old_format=texture.m_TextureFormat
            old_mips=texture.m_MipCount
            bitmap=image_text.decode(png)
            texture.set_image(bitmap,target_format=old_format,mipmap_count=old_mips or 1)
            if old_mips and texture.m_MipCount and texture.m_MipCount<old_mips:
                from UnityPy.export import Texture2DConverter
                parts=[bytes(texture.image_data)]
                for mip in range(texture.m_MipCount,old_mips):
                    size=(max(1,bitmap.width>>mip),max(1,bitmap.height>>mip))
                    part,fmt=Texture2DConverter.image_to_texture2d(bitmap.resize(size),old_format)
                    if fmt!=old_format:
                        raise ValueError('Cannot preserve the texture format in small mipmaps')
                    parts.append(part)
                texture.image_data=b''.join(parts)
                texture.m_CompleteImageSize=len(texture.image_data)
                texture.m_MipCount=old_mips
                if texture.m_MipMap is not None: texture.m_MipMap=True
            if texture.m_TextureFormat!=old_format or (old_mips is not None and texture.m_MipCount!=old_mips):
                raise ValueError('Unity texture format or mipmaps changed during repack')
            texture.save()
            expected[(name,pid)]=(typ,bytes(texture.image_data))
            continue

        if typ=='TextAsset':
            a=obj.read(); parsed=text_structure(a.m_Name,a.m_Script)
            if not parsed:raise ValueError('Unity text format changed')
            kind,data,rows,meta=parsed
        else:
            data=obj.read_typetree(); rows=list(tree_rows(data))
        allowed={tuple(p):s for p,s,_ in rows}
        for e in edits:
            p=e.path[3:]
            if allowed.get(tuple(p))!=e.source:raise ValueError('Unity source text changed')
            core.put(data,p,e.target)
        if typ=='TextAsset':
            a.m_Script=serialize(kind,data,meta); a.save(); expected[(name,pid)]=(typ,a.m_Script)
        else:obj.save_typetree(data); expected[(name,pid)]=(typ,data)
    result=env.file.save(); verified=load(result,doc.relative)
    check=objects(verified)
    if generated and not schemas.attach(verified,doc.relative):
        raise ValueError('Unity text schema is unavailable for verification')
    if set(check)!=set(objs):raise ValueError('Unity object inventory changed during repack')
    for key,(typ,value) in expected.items():
        a=check[key]
        actual=(a.read().m_Script if typ=='TextAsset' else bytes(a.read().image_data)
                if typ=='Texture2D' else a.read_typetree())
        if actual!=value:raise ValueError('Unity round-trip verification failed')
    return result,len(active)
