"""Translate and install PNG overrides from a single Unreal archive."""
from pathlib import Path
from tempfile import TemporaryDirectory

import core
import unreal_pak


def translate_install(root,relative,api,storage,existing,glossary,cancel,*,only_members=None):
    source=core.safe_path(root,relative)
    if source.suffix.casefold()!='.pak':
        raise ValueError('Select an Unreal PAK file.')
    doc=unreal_pak.extract(relative,source,cancel=cancel,images_only=True,only_members=only_members)
    core.merge_extraction(existing,[doc])
    storage=Path(storage)
    storage.mkdir(parents=True,exist_ok=True)
    memory=core.Memory(storage/'memory.sqlite3')
    try:
        core.translate([doc],api,glossary,mode='Fast',batch_size=16,memory=memory,cancel=cancel)
    finally:
        memory.close()
    if cancel():
        return doc,0,None
    for entry in doc.entries:
        if entry.status in {'draft','existing'} and not entry.issues():
            entry.status='approved'
    if not core.export_entries(doc):
        return doc,0,None
    backups=storage/'backups'
    backup=core.new_backup_path(root,backups)
    with TemporaryDirectory(prefix='br-pak-images-',dir=storage) as directory:
        patch=Path(directory)/'patch'
        core.export(root,[doc],patch,backup_storage=backups)
        if cancel(): return doc,0,None
        installed=core.apply_patch(root,patch,backup,backup_storage=backups)
    return doc,installed,backup
