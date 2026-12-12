"""Stage an official Simple Mod Framework deploy and install its verified output."""
from hashlib import file_digest
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
from tempfile import TemporaryDirectory
import time
from zipfile import ZipFile

import hitman
import hitman_font
from arabic_display import display_text

VERSION = '2.33.46'
RELEASE = 'https://github.com/atampy25/simple-mod-framework/releases/tag/' + VERSION
ARCHIVE_HASH = '1fd9bcf62c3b5829976204db50c61c569d97112694036175e38e66e9d053e27b'
MOD_ID = 'GameTranslatorStudio.HitmanArabic'
RPKG = re.compile(r'chunk\d+patch300\.rpkg', re.I)
MOD_FILE = re.compile(r'content/chunk\d+/[0-9A-F]{16}\.(?:locr|rtlv)\.json', re.I)


def verify_framework(path):
    with Path(path).open('rb') as file:
        if file_digest(file, 'sha256').hexdigest() != ARCHIVE_HASH:
            raise ValueError('Choose the official Simple Mod Framework 2.33.46 Release.zip.')


def extract_mod(path, destination):
    import core
    with ZipFile(path) as archive:
        index = archive.infolist()
        names = [item.filename for item in index]
        if (len(set(name.casefold() for name in names)) != len(names)
                or len(names) > 15000 or sum(item.file_size for item in index) > 384*1024*1024
                or 'manifest.json' not in names):
            raise ValueError('Invalid BR Studio HITMAN mod archive.')
        manifest = json.loads(archive.read('manifest.json'))
        if manifest.get('id') != MOD_ID or manifest.get('contentFolders') != ['content']:
            raise ValueError('This ZIP is not a BR Studio HITMAN translation.')
        for name in names:
            if name != 'manifest.json' and not MOD_FILE.fullmatch(name):
                raise ValueError('Unexpected file in HITMAN translation archive')
        approved_keys={'id','name','description','authors','version','frameworkVersion','contentFolders'}
        if set(manifest)-approved_keys:
            raise ValueError('Unexpected manifest options in the HITMAN translation')
        for name in names:
            core.atomic_write(core.safe_path(destination,name),archive.read(name))


def render_line(text):
    return display_text(text,omit_marks=True)


def prepare_arabic(runtime,mod,cancel=lambda:False):
    import core
    for path in (mod/'content').rglob('*.json'):
        if cancel(): raise ValueError('Simple Mod Framework deployment cancelled.')
        obj=json.loads(path.read_bytes())
        if path.name.endswith('.locr.json'):
            english=obj.get('languages',{}).get('en',{})
            for key,value in english.items():
                if isinstance(value,str):
                    english[key]=render_line(value)
        else:
            subtitles=obj.get('subtitles',{})
            english=subtitles.get('en','')
            for start,end in reversed(hitman.cue_ranges(english)):
                english=english[:start]+render_line(english[start:end])+english[end:]
            if 'en' in subtitles:
                subtitles['en']=english
        core.atomic_write(path,json.dumps(obj,ensure_ascii=False).encode())
    hitman_font.add_to_mod(runtime,mod,cancel)


def process_running():
    result = subprocess.run(
        ['tasklist.exe','/fo','csv','/nh','/fi','IMAGENAME eq HITMAN3.exe'],
        capture_output=True, check=True, timeout=15,
        creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0),
    )
    return b'"hitman3.exe"' in result.stdout.lower()


def run_deploy(framework,log,cancel):
    with log.open('wb') as stream, subprocess.Popen(
        [str(framework/'Deploy.exe'),'--useConsoleLogging','--doNotPause'],
        cwd=framework, stdin=subprocess.DEVNULL, stdout=stream, stderr=subprocess.STDOUT,
        creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0),
    ) as runner:
        deadline=time.monotonic()+1800
        while runner.poll() is None:
            if cancel() or time.monotonic()>=deadline:
                # Child conversion commands may outlive the deploy process.
                subprocess.run(['taskkill.exe','/pid',str(runner.pid),'/t','/f'],
                               stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
                               creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0),
                               timeout=15,check=False)
                if runner.poll() is None: runner.kill()
                runner.wait()
                raise ValueError('Simple Mod Framework deployment cancelled or timed out.')
            try:
                runner.wait(.25)
            except subprocess.TimeoutExpired:
                continue
    with log.open('rb') as stream:
        stream.seek(max(0,log.stat().st_size-8192))
        tail=stream.read().decode('utf-8',errors='replace')
    if runner.returncode or re.search(r'^ERROR\b',tail,re.M):
        raise ValueError(f'Simple Mod Framework deployment failed. Log: {log}')


def publish(game,staged,destination,backup,backup_storage=None):
    import core
    game=Path(game).resolve()
    staged=Path(staged)
    output=[]
    index=game/'Runtime'/hitman.INDEX
    source='Runtime/'+hitman.INDEX
    if not hitman.is_index(index): raise ValueError('Select the HITMAN 3 installation folder.')
    original_index=hitman.signature(index)
    for item in sorted(staged.iterdir()):
        if not item.is_file() or item.is_symlink(): raise ValueError('Unexpected framework output')
        name=item.name.casefold()
        if RPKG.fullmatch(name):
            with item.open('rb') as packed:
                if packed.read(4) not in {b'2KPR',b'GKPR'}:
                    raise ValueError('Simple Mod Framework produced an invalid RPKG')
            relative='Runtime/'+name
            if core.safe_path(game,relative).exists():
                raise ValueError('An SMF patch already exists. Restore or disable it before reinstalling.')
            descriptor={'original':None,'source':source,'source_hash':original_index}
        elif name==hitman.INDEX:
            relative=source
            descriptor={'original':core.digest(index.read_bytes())}
        else:
            raise ValueError('Unexpected output from Simple Mod Framework: '+item.name)
        raw=item.read_bytes()
        core.atomic_write(core.safe_path(destination,relative),raw)
        output.append({'path':relative,**descriptor,'translated':core.digest(raw),'entries':0})
    if not any(entry['original'] is None for entry in output) or not any(entry['path']==source for entry in output):
        raise ValueError('Simple Mod Framework did not produce a complete HITMAN translation.')
    core.atomic_write(destination/'GTS-MANIFEST.json',json.dumps({'version':1,'files':output}).encode())
    return core.apply_patch(game,destination,backup,backup_storage=backup_storage)


def install(game,mod,release,storage,backup,cancel=lambda:False):
    import core
    game=Path(game).resolve()
    release=Path(release).resolve()
    storage=Path(storage)
    if os.name!='nt': raise ValueError('HITMAN 3 deployment is available on Windows.')
    if process_running(): raise ValueError('Close HITMAN 3 before deploying the translation.')
    if not hitman.is_index(game/'Runtime'/hitman.INDEX):
        raise ValueError('Select the HITMAN 3 installation folder.')
    verify_framework(release)
    storage.mkdir(parents=True,exist_ok=True)
    log=storage/f'smf-deploy-{time.strftime("%Y%m%d-%H%M%S")}.log'
    with TemporaryDirectory(prefix='qalam-hitman-',dir=storage) as temporary:
        root=Path(temporary)
        framework=root/'Framework'
        with ZipFile(release) as archive:
            archive.extractall(framework)
        prepared=framework/'Mods'/'BRHitmanArabic'
        extract_mod(mod,prepared)
        prepare_arabic(game/'Runtime',prepared,cancel)
        cfg=json.loads((framework/'config.json').read_bytes())
        cfg.update(runtimePath=str(game/'Runtime'),retailPath=str(game/'Retail'),
                   skipIntro=False,outputToSeparateDirectory=True,
                   loadOrder=[MOD_ID],outputConfigToAppDataOnDeploy=False)
        core.atomic_write(framework/'config.json',json.dumps(cfg).encode())
        run_deploy(framework,log,cancel)
        if cancel(): raise ValueError('Simple Mod Framework deployment cancelled.')
        if process_running(): raise ValueError('Close HITMAN 3 before deploying the translation.')
        return publish(game,framework/'Output',root/'Patch',backup,backup_storage=backup.parent.parent)
