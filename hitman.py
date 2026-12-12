"""HITMAN 3 LOCR and RTLV via Glacier RPKG Tool. Export an SMF mod ZIP."""
import copy
from collections import defaultdict
import io
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import time
from zipfile import ZIP_DEFLATED, ZipFile

VENDOR = Path(__file__).resolve().parent / 'vendor' / 'rpkg'
INDEX = 'packagedefinition.txt'
MOD_NAME = 'HITMAN 3 - Arabic (SMF).zip'
FORMATS = ('locr', 'rtlv')
CHUNK = re.compile(r'chunk(\d+)(?:patch(\d+))?\.rpkg', re.I)
CUE = re.compile(r'//(?:(?P<timing>\(-?\d+(?:\.\d+)?,-?\d+(?:\.\d+)?\))|\[[^\]\r\n]*\])\\+')
SIGNAL = 'Glacier / HITMAN 3 LOCR and RTLV'


def is_index(path):
    if path.name.casefold() != INDEX or path.parent.name.casefold() != 'runtime':
        return False
    try:
        with (path.parent / 'chunk0.rpkg').open('rb') as source:
            return source.read(4) == b'2KPR'
    except OSError:
        return False


def signature(path):
    import core
    packages = []
    for package in sorted(path.parent.glob('*.rpkg')):
        if CHUNK.fullmatch(package.name):
            package = core.safe_path(path.parent, package.name)
            stat = package.stat()
            packages.append((package.name.casefold(), stat.st_size, stat.st_mtime_ns))
    if not packages:
        raise ValueError('HITMAN 3 Runtime has no RPKG chunks')
    return core.digest(json.dumps([core.digest(path.read_bytes()), packages]).encode())


def tool(*args, cancel=lambda: False):
    exe = VENDOR / 'rpkg-cli.exe'
    program = str(exe) if os.name == 'nt' and exe.is_file() else shutil.which('rpkg-cli')
    if not program:
        raise ValueError('RPKG Tool is required to read HITMAN 3')
    with tempfile.TemporaryFile() as log, subprocess.Popen(
        [program, *map(str,args)], cwd=Path(program).parent,
        stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
        creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0),
    ) as process:
        deadline = time.monotonic()+180
        while process.poll() is None:
            if cancel() or time.monotonic()>=deadline:
                process.kill()
                process.wait()
                if cancel():
                    raise InterruptedError('HITMAN 3 extraction cancelled')
                raise ValueError('RPKG Tool timed out')
            try:
                process.wait(.25)
            except subprocess.TimeoutExpired:
                continue
        if process.returncode:
            log.seek(max(0,log.tell()-2048))
            error=log.read().decode('utf-8',errors='replace').strip()
            raise ValueError('RPKG Tool: '+(error or 'failed to read localization'))


def resources(folder,kind):
    # Keep the newest copy within a partition. Different partitions may reuse IDs.
    latest={}
    for path in sorted((folder / kind.upper()).glob(f'*/*.{kind}.json')):
        match=CHUNK.fullmatch(path.parent.name)
        runtime_id=path.name.split('.')[0].upper()
        if not match or not re.fullmatch(r'[0-9A-F]{16}',runtime_id):
            continue
        chunk=int(match[1])
        patch=int(match[2] or '0')
        key=(chunk,runtime_id,kind)
        if key not in latest or patch>latest[key][0]:
            latest[key]=(patch,path)
    return {key:path for key,(_,path) in latest.items()}


def cue_ranges(text):
    positions=list(CUE.finditer(text))
    if (not positions or positions[0].start()!=0
            or text.count('//(')+text.count('//[')!=len(positions)):
        return []
    return [(cue.end(), positions[i+1].start() if i+1<len(positions) else len(text))
            for i,cue in enumerate(positions) if cue['timing']]


def extract(relative,index,cancel=lambda: False):
    import core
    before=signature(index)
    data={}
    entries=[]
    warnings=[]
    with tempfile.TemporaryDirectory(prefix='gts-hitman-') as directory:
        root=Path(directory)
        for kind in FORMATS:
            tool(f'-extract_{kind}_to_json_from',index.parent,'-output_path',root,cancel=cancel)
            files=resources(root,kind)
            for key,path in files.items():
                if cancel(): raise InterruptedError('HITMAN 3 extraction cancelled')
                try:
                    if path.stat().st_size>core.MAX_FILE: raise ValueError('Localization file is too large')
                    obj=json.loads(path.read_bytes(),object_pairs_hook=core.json_no_duplicates)
                    if obj.get('$schema')!=f'https://tonytools.win/schemas/{kind}.schema.json':
                        raise ValueError('Unexpected localization schema')
                    if kind=='locr':
                        english=obj.get('languages',{}).get('en',{})
                        rows=[(tag,text,'HITMAN LOCR; '+tag) for tag,text in english.items()
                              if core.candidate(text)]
                    else:
                        english=obj.get('subtitles',{}).get('en','')
                        cues=cue_ranges(english)
                        if english and not cues: raise ValueError('Unsupported subtitle cue syntax')
                        rows=[(i,english[start:end],'Subtitle; HITMAN RTLV')
                              for i,(start,end) in enumerate(cues) if core.candidate(english[start:end])]
                    if rows:
                        data[key]=obj
                        entries.extend(core.entry(relative,[*key,entry_key],text,context)
                                       for entry_key,text,context in rows)
                except (ValueError,AttributeError,TypeError) as error:
                    warnings.append(f'{path.name}: {error}')
    if signature(index)!=before: raise ValueError('HITMAN 3 data changed during extraction')
    if not entries: raise ValueError('No supported English LOCR or RTLV text extracted')
    return core.Document(relative,'hitman',before,entries,data,{'warnings':warnings})


def render(doc,active):
    grouped=defaultdict(list)
    for entry in active:
        grouped[tuple(entry.path[:3])].append(entry)
    manifest={
        'id':'GameTranslatorStudio.HitmanArabic',
        'name':'HITMAN 3 Arabic',
        'description':'Arabic localization from Game Translator Studio. Select English in HITMAN 3.',
        'authors':['Game Translator Studio'],
        'version':'1.0.0',
        'frameworkVersion':'2.33.42',
        'contentFolders':['content'],
    }
    archive=io.BytesIO()
    with ZipFile(archive,'w',ZIP_DEFLATED) as output:
        output.writestr('manifest.json',json.dumps(manifest,ensure_ascii=False,indent=2))
        for (chunk,runtime_id,kind),edits in sorted(grouped.items()):
            obj=copy.deepcopy(doc.data[(chunk,runtime_id,kind)])
            if kind=='locr':
                english=obj['languages']['en']
                for entry in edits:
                    english[entry.path[-1]]=entry.target
            else:
                english=obj['subtitles']['en']
                cues=cue_ranges(english)
                for entry in sorted(edits,key=lambda entry:entry.path[-1],reverse=True):
                    if '//(' in entry.target or '//[' in entry.target:
                        raise ValueError('Subtitle translation contains a timing marker')
                    start,end=cues[entry.path[-1]]
                    english=english[:start]+entry.target+english[end:]
                obj['subtitles']['en']=english
            output.writestr(f'content/chunk{chunk}/{runtime_id}.{kind}.json',
                            json.dumps(obj,ensure_ascii=False,indent=2))
    with ZipFile(archive) as check:
        if check.testzip(): raise ValueError('HITMAN 3 mod ZIP could not be verified')
    return archive.getvalue(),len(active)
