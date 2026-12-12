"""Read selected localization resources from Unreal PAK and build a separate overlay."""
import copy
import os
from hashlib import file_digest
from pathlib import Path, PureWindowsPath
import re
import shutil
import subprocess
import tempfile

MAGIC = b'\xe1\x12\x6f\x5a'
VERSIONS = {'V2', 'V3', 'V4', 'V5', 'V7', 'V8A', 'V8B', 'V9', 'V11'}
ENGLISH = {'en', 'en-us', 'en-gb', 'english'}
ROOT_MOUNT = '../../../'
MAX_CATALOGS = 256
MAX_IMAGES = 24
MAX_TEXTURE_CANDIDATES = 96
MAX_OVERLAY = 128 * 1024 * 1024
OVERLAY_SUFFIX = '_GTS_AR_P.pak'
VENDOR = Path(__file__).resolve().parent / 'vendor' / 'repak'


def signature(path):
    with path.open('rb') as handle:
        return file_digest(handle, 'sha256').hexdigest()


def is_candidate(path):
    if path.name.casefold().endswith(OVERLAY_SUFFIX.casefold()):
        return False
    try:
        with path.open('rb') as handle:
            handle.seek(max(0, path.stat().st_size - 512))
            tail = handle.read(512)
            return any(tail[i:i+4] == MAGIC and 1 <= int.from_bytes(tail[i+4:i+8], 'little') <= 12
                       for i in range(len(tail) - 7))
    except OSError:
        return False


def repak(*args, limit=8 * 1024 * 1024):
    bundled = VENDOR / 'repak.exe'
    program = str(bundled) if bundled.is_file() and os.name=='nt' else shutil.which('repak')
    if not program:
        raise ValueError('Unreal PAK requires repak. Install it or use the Windows build.')
    with tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as err:
        try:
            result = subprocess.run([program, *map(str, args)], stdin=subprocess.DEVNULL,
                                    stdout=out, stderr=err, timeout=120, check=False,
                                    creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise ValueError('repak could not complete the PAK operation') from exc
        if result.returncode:
            err.seek(0)
            message = err.read(1024).decode('utf-8', errors='replace').strip()
            raise ValueError('Unreal PAK: ' + (message or 'repak could not read the archive'))
        if out.tell() > limit:
            raise ValueError('Unreal PAK command output exceeds size limit')
        out.seek(0)
        return out.read()


def info(path):
    metadata = dict(line.split(': ', 1) for line in repak('info', path).decode('utf-8').splitlines()
                    if ': ' in line)
    mount = metadata.get('mount point', '')
    version = metadata.get('version', '')
    if (metadata.get('encrypted index') != 'false' or version not in VERSIONS
            or not mount.startswith(ROOT_MOUNT) or not mount.endswith('/')):
        raise ValueError('Unreal PAK version, encryption or mount point is unsupported')
    prefix = mount[len(ROOT_MOUNT):]
    if prefix and not safe_member(prefix[:-1]):
        raise ValueError('Invalid Unreal PAK mount point')
    return mount, version


def safe_member(member):
    parts = member.split('/')
    return all(part not in {'', '.', '..'} and part == part.rstrip(' .')
               and not PureWindowsPath(part).is_reserved()
               and not re.search(r'[\\:<>|"*?\x00-\x1f]', part) for part in parts)


def members(path, mount):
    prefix = mount[len(ROOT_MOUNT):]
    result = []
    seen = set()
    for entry in repak('list', path).decode('utf-8').splitlines():
        if not entry.startswith(prefix):
            raise ValueError('Unexpected Unreal PAK entry prefix')
        member = entry[len(prefix):]
        if not safe_member(member) or member.casefold() in seen:
            raise ValueError('Invalid or duplicate Unreal PAK entry path')
        seen.add(member.casefold())
        result.append(member)
    return result


def read_member(path, mount, member):
    import core
    return repak('get', '--strip-prefix', mount, '--', path, member, limit=core.MAX_FILE)


def texture_priority(member):
    path, _, name = member.rpartition('/')
    if re.search(r'pressstart|title|logo|wordmark|sign|poster|label|banner', name, re.I):
        return 0
    if '/ui/' in '/' + path.casefold() + '/':
        return 1
    return 2


def texture_members(contents):
    candidates = [member for member in contents if member.casefold().endswith('.uasset')
                  and (texture_priority(member) < 2
                       or re.match(r'(tx|t|tex|texture)_', Path(member).stem, re.I))]
    return sorted(candidates, key=lambda member: (texture_priority(member), member))


def read_texture(path, mount, member, contents, companions):
    import unreal_texture

    parts = {'.uasset': read_member(path, mount, member)}
    if b'Texture2D\0' not in parts['.uasset']:
        raise ValueError('Asset has no Texture2D.')
    stem = member[:-7]
    for ext in unreal_texture.EXTENSIONS[1:]:
        sibling = stem + ext
        if sibling in contents:
            parts[ext] = read_member(path, mount, sibling)
        elif sibling in companions:
            source, companion_mount, actual = companions[sibling]
            parts[ext] = read_member(source, companion_mount, actual)
    return unreal_texture.decode(parts)


def bulk_companions(path, mount):
    stem, separator, tail = path.stem.rpartition('-')
    if not separator or tail.casefold() != 'cooked':
        return {}
    sibling = path.with_name(stem + '-Bulk.pak')
    if not sibling.is_file() or sibling.is_symlink():
        return {}
    sibling_mount, _ = info(sibling)
    prefix = mount[len(ROOT_MOUNT):]
    return {full[len(prefix):]: (sibling, sibling_mount, name)
            for name in members(sibling, sibling_mount)
            if (full := sibling_mount[len(ROOT_MOUNT):] + name).startswith(prefix)
            and name.casefold().endswith(('.ubulk', '.uptnl'))}


def extract(relative, path, *, cancel=lambda:False, images_only=False, only_members=None):
    import core

    initial=path.stat()
    mount, version = info(path)
    contents=members(path,mount)
    available=set(contents)
    if only_members is not None:
        contents=[member for member in contents if member in only_members]
    textures=texture_members(contents)
    try:
        companions=bulk_companions(path,mount) if textures else {}
    except (ValueError,OSError):
        companions={}
    images=[member for member in contents if Path(member).suffix.casefold()=='.png']
    localized=[member for member in contents if member.casefold().endswith('.locres')
               and any(part.casefold() in ENGLISH for part in member.split('/')[:-1])]
    if not images_only and len(localized)>MAX_CATALOGS:
        raise ValueError('Unreal PAK contains too many localization catalogs')
    images.sort(key=lambda member: (not re.search(r'ui|menu|title|sign|localization|banner',member,re.I),member))
    eligible=([] if images_only else localized)+images[:MAX_IMAGES]+textures[:MAX_TEXTURE_CANDIDATES]
    if not eligible:
        raise ValueError('Unreal PAK has no supported PNG, Texture2D or English LOCRES files')
    entries = []
    catalogs = {}
    errors = []
    if len(images)>MAX_IMAGES: errors.append(f"PNG scan limited to {MAX_IMAGES} of {len(images)} images")
    if len(textures)>MAX_TEXTURE_CANDIDATES:
        errors.append(f"Texture2D scan limited to {MAX_TEXTURE_CANDIDATES} of {len(textures)} candidates")
    texture_set=set(textures)
    dependencies={}
    size = 0
    for member in eligible:
        if cancel(): raise InterruptedError('Unreal PAK extraction cancelled')
        try:
            if member in texture_set:
                import image_text

                texture=read_texture(path,mount,member,available,companions)
                size += sum(map(len,texture.parts.values())) + len(texture.png)
                if size > MAX_OVERLAY:
                    raise ValueError('Localization data limit reached')
                doc=image_text.extract(member,texture.png)
                doc.meta['unreal_texture']=texture
                for ext in texture.parts:
                    dependency=companions.get(member[:-7]+ext)
                    if dependency and member[:-7]+ext not in available:
                        dep=dependency[0]
                        if dep.name not in dependencies:
                            dependencies[dep.name]=signature(dep)
            else:
                raw=read_member(path,mount,member)
                size += len(raw)
                if size > MAX_OVERLAY:
                    raise ValueError('Localization data limit reached')
                doc=core.parse_bytes(member,raw)
        except (ValueError, OSError, RuntimeError) as exc:
            errors.append(f'{member}: {exc}')
            if size > MAX_OVERLAY:
                break
            continue
        catalogs[member] = doc
        for entry in doc.entries:
            entries.append(core.entry(relative, [member, entry.id], entry.source,
                                      member + '; ' + entry.context))
    if not entries:
        detail = errors[0] if errors else 'no eligible strings'
        raise ValueError('No supported Unreal PAK localization found: ' + detail)
    sha=signature(path)
    final=path.stat()
    if (initial.st_size,initial.st_mtime_ns)!=(final.st_size,final.st_mtime_ns):
        raise ValueError('Source PAK changed during extraction')
    return core.Document(relative, 'unreal_pak', sha, entries, catalogs,
                         {'mount': mount, 'version': version, 'warnings': errors, 'dependencies': dependencies})


def render(doc, active):
    import core
    mount = doc.meta['mount']
    version = doc.meta['version']
    groups = {}
    for entry in active:
        member, entry_id = entry.path
        groups.setdefault(member, {})[entry_id] = entry.target
    with tempfile.TemporaryDirectory(prefix='gts-pak-') as temporary:
        root = Path(temporary) / 'localization'
        packed = root.with_suffix('.pak')
        written=set()
        for member, edits in groups.items():
            local = copy.deepcopy(doc.data[member])
            for entry in local.entries:
                if entry.id in edits:
                    entry.target = edits[entry.id]
                    entry.status = 'approved'
            raw, count = core.render(local)
            if count != len(edits):
                raise ValueError('Unreal PAK export entry mismatch')
            texture=local.meta.get('unreal_texture')
            if texture is None:
                output={member:raw}
            else:
                import unreal_texture

                parts = texture.parts | unreal_texture.render(texture,raw)
                output={member[:-7]+ext:data for ext,data in parts.items()}
            for name,data in output.items():
                if name in written:
                    raise ValueError('Duplicate Unreal overlay member.')
                core.atomic_write(core.safe_path(root,name),data)
                written.add(name)
        repak('pack', '--quiet', '--version', version, '--mount-point', mount, root, packed)
        if (packed.stat().st_size > MAX_OVERLAY or info(packed) != (mount, version)
                or set(members(packed, mount)) != written):
            raise ValueError('Unreal PAK overlay metadata verification failed')
        for member in written:
            if read_member(packed, mount, member) != core.safe_path(root, member).read_bytes():
                raise ValueError('Unreal PAK overlay content verification failed')
        return packed.read_bytes(), len(active)
