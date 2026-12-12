"""Guided extraction, translation and verified installation."""
import hashlib
import json
import os
import re
import uuid
from dataclasses import replace
from pathlib import Path

import core


def run(root, api, memory_path, storage, *, sample, cancel, stage,
        visual_compat=False, auto_font=False, repair_font=None, batch=8):
    root = Path(root).resolve()
    storage = Path(storage).resolve()
    if not root.is_dir():
        raise ValueError("مجلد اللعبة غير موجود.")
    storage.mkdir(parents=True, exist_ok=True)
    backups = storage / "backups"
    patches = storage / "guided-patches"
    game_key = hashlib.sha256(str(root).casefold().encode()).hexdigest()
    report_path = storage / "guided-diagnostics" / (game_key + ".json")

    def report(phase, **details):
        core.atomic_write(report_path, json.dumps(
            {"game": str(root), "phase": phase, "sample": sample, **details},
            ensure_ascii=False, indent=2).encode("utf-8"))

    sample_pointer = storage / (game_key + ".sample")
    previous_sample = None
    if sample_pointer.is_file():
        previous_sample = Path(sample_pointer.read_text(encoding="utf-8")).resolve()
        if not previous_sample.is_relative_to(backups):
            raise ValueError("مسار النسخة الاحتياطية للعيّنة غير صالح.")
    def check_cancel():
        if cancel():
            raise InterruptedError("أُوقف العمل قبل تثبيت الترجمة.")

    stage("فحص نظام الترجمة")
    files, signals = core.scan(root)
    check_cancel()
    stage("استخراج النصوص")
    original_files = {}
    if previous_sample:
        backup_index = core.backup_index(root, backups)
        for item in core.verify_manifest(previous_sample)["files"]:
            if item["original"] is not None:
                relative = item["path"]
                original_files[relative] = core.checked_source(
                    root, relative, item["original"], backup_index)
    documents, issues, _ = core.extract_files(root, set(files) - original_files.keys(), cancel=cancel)
    for relative, source in original_files.items():
        check_cancel()
        try:
            document = core.parse_file(root, relative, source_path=source, cancel=cancel)
            if document.entries:
                documents.append(document)
        except (ValueError, OSError) as error:
            issues.append((relative, str(error)))
    check_cancel()
    report("extraction", signals=signals, files=files, issues=issues)
    if not documents:
        detail = next((f"{path}: {message}" for path, message in issues), ", ".join(signals))
        raise ValueError("لم يُعثر على نص قابل للترجمة في هذه اللعبة. " + detail)
    if sample:
        choices = [(doc, entry) for doc in documents for entry in doc.entries
                   if len(entry.source.strip()) >= 3 and re.search(r"[^\W\d_]{2}", entry.source)]
        def priority(pair):
            doc, entry = pair
            return (core.category(entry) != "Other / UI",
                    not bool(re.search(r"menu|start|play|settings|options|quit|exit|continue", entry.context + ' ' + entry.source, re.I)),
                    doc.relative, len(entry.source))
        choices.sort(key=priority)
        selected = {}
        for doc, entry in choices[:12]:
            selected.setdefault(doc.relative, []).append(entry)
        if not selected:
            raise ValueError("لم توجد تسميات أو عبارات مناسبة لصنع عيّنة.")
        documents = [replace(doc, entries=selected[doc.relative]) for doc in documents if doc.relative in selected]

    count = sum(len(doc.entries) for doc in documents)
    stage(f"ترجمة النصوص (0/{count})")
    completed = 0
    def progress(_entry):
        nonlocal completed
        completed += 1
        stage(f"ترجمة النصوص ({completed}/{count})")

    memory = core.Memory(memory_path)
    try:
        core.translate(documents, api, batch_size=batch, memory=memory, cancel=cancel, progress=progress)
    finally:
        memory.close()
    check_cancel()
    failures = []
    rejected = []
    for doc in documents:
        for entry in doc.entries:
            if entry.status in {"draft", "existing", "approved"} and entry.target and not entry.issues():
                entry.status = "approved"
            else:
                reason = entry.error or "يحتاج النص إلى مراجعة"
                failures.append((doc.relative, reason))
                if len(rejected) < 50:
                    rejected.append({"file": doc.relative, "source": entry.source[:500], "reason": reason})
    report("translation", signals=signals, files=files, issues=issues, rejected=rejected,
           rejected_count=len(failures))
    if sample:
        issues.extend(failures)
    if failures and not sample:
        file, reason = failures[0]
        raise ValueError(f"تعذّر اعتماد {len(failures)} نصًا. {file}: {reason}\n{report_path}")

    sample_targets = [entry.target for doc in documents for entry in core.export_entries(doc, entry_limit=3)][:3] if sample else []
    if sample and not sample_targets:
        detail = failures[0][1] if failures else "لم يتغير أي نص"
        raise ValueError(f"لم ينتج المترجم أي سطر عربي صالح للعينة. {detail}")

    stage("تجهيز ملفات الترجمة والتحقق منها")
    patch = patches / uuid.uuid4().hex
    font_path = None
    if all(doc.kind == "katana" for doc in documents):
        font_path = Path(os.environ.get("WINDIR", r"C:\\Windows")) / "Fonts" / "arial.ttf"
        auto_font = False
    manifest = core.export(root, documents, patch, backup_storage=backups, sample=sample, font_path=font_path,
                           visual_compat=visual_compat, auto_font=auto_font, repair_font=repair_font)
    check_cancel()
    result = dict(files=0, backup=None, patch=patch, documents=len(documents), entries=count, issues=issues,
                  external=bool(manifest.get("external")), sample_targets=sample_targets, report=report_path)
    if result["external"]:
        return result
    if not manifest["files"]:
        raise ValueError("لم ينتج عن الترجمة أي ملف قابل للتثبيت.")
    backup = core.new_backup_path(root, backups)
    stage("حفظ نسخة احتياطية وتثبيت الترجمة")
    # Original files can be replaced via the verified backup index; old overlays must be removed first.
    if previous_sample:
        core.restore(root, previous_sample)
        sample_pointer.unlink()
    installed = core.apply_patch(root, patch, backup, backup_storage=backups)
    if sample and installed:
        core.atomic_write(sample_pointer, str(backup).encode("utf-8"))
    result.update(files=installed, backup=backup)
    return result

