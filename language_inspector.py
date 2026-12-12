"""Inspect local localization resources without altering game files."""
import codecs
import os
import re
from collections import Counter
from pathlib import Path

TEXT = {'.srt','.vtt','.ass','.ssa','.csv','.tsv','.json','.po','.rpy','.lang','.properties','.resx','.xlf','.xliff'}
BINARY = {'.mo','.strings','.dlstrings','.ilstrings','.locres','.pak','.ucas','.utoc','.arc','.rpkg','.pck','.rpa','.rpf','.ba2','.bsa','.ttarch','.ttarch2','.unity3d','.assets','.bundle','.zip','.pk3','.jar'}
IMAGES = {'.png','.jpg','.jpeg','.bmp','.webp','.tga','.dds'}
ROUTES = {
    '.png': ('استخراج نص الصورة عبر Windows OCR', 'Extract image text with Windows OCR'),
    '.pak': ('فحص الحزمة واستخراج النصوص عبر repak', 'Inspect and extract supported resources with repak'),
    '.rpkg': ('يتطلب مسار HITMAN وملف Runtime المناسب', 'Use the HITMAN adapter with its Runtime index'),
    '.locres': ('استخراج جدول Unreal LOCRES', 'Extract the Unreal LOCRES table'),
    '.assets': ('استخراج النصوص المدعومة عبر UnityPy', 'Extract supported Unity text with UnityPy'),
    '.bundle': ('استخراج النصوص المدعومة عبر UnityPy', 'Extract supported Unity text with UnityPy'),
    '.zip': ('استخراج ملفات النص المدعومة داخل ZIP', 'Extract supported text files from ZIP'),
}
for extension in ('.unity3d',):
    ROUTES[extension] = ROUTES['.bundle']
for extension in ('.pk3','.jar'):
    ROUTES[extension] = ROUTES['.zip']
LANGS = {'en':'English','ar':'العربية','fr':'Français','de':'Deutsch','es':'Español','it':'Italiano','pt':'Português','ru':'Русский','ja':'日本語','ko':'한국어','zh':'中文','pl':'Polski','tr':'Türkçe','uk':'Українська'}
ALIASES = dict(english='en',arabic='ar',french='fr',german='de',spanish='es',russian='ru',japanese='ja',chinese='zh',korean='ko',italian='it',portuguese='pt')
MARKS = ((codecs.BOM_UTF32_LE,'utf-32-le'),(codecs.BOM_UTF32_BE,'utf-32-be'),(codecs.BOM_UTF8,'utf-8'),(codecs.BOM_UTF16_LE,'utf-16-le'),(codecs.BOM_UTF16_BE,'utf-16-be'))

def encoding_of(raw):
    for mark, encoding in MARKS:
        if raw.startswith(mark):
            return encoding, mark
    sample=raw[:1024]
    if b'\0' in sample and len(sample)>=4:
        for width in (4,2):
            for offset, byteorder in ((0,'le'),(width-1,'be')):
                lanes=[sample[i::width] for i in range(width)]
                ratios=[lane.count(0)/max(1,len(lane)) for lane in lanes]
                if ratios[offset]<.15 and all(r>=.60 for i,r in enumerate(ratios) if i!=offset):
                    return f'utf-{width*8}-{byteorder}', b''
    return 'utf-8', b''

def legacy_encoding(raw,relative):
    head=raw[:2048]
    match=re.search(rb"""(?:encoding|charset)\s*=\s*["']?((?:windows-|cp)125[26])\b""",head,re.I)
    if match: return codecs.lookup(match[1].decode('ascii')).name
    sample=raw[:8192]
    if not sample or any(byte<32 and byte not in (9,10,13) for byte in sample): return None
    hints={name for name,_ in language_hints(relative,'')}
    if 'العربية' in hints:
        candidate=sample.decode('cp1256',errors='replace')
        if '�' not in candidate and re.search(r'[ء-ي]{3}',candidate): return 'cp1256'
    western={LANGS[k] for k in ('en','fr','de','es','it','pt')}
    if hints and not hints <= western: return None
    candidate=sample.decode('cp1252',errors='replace')
    if '�' in candidate: return None
    # Ambiguous byte strings must retain a diagnostic. Require actual Western words.
    if re.search(r'\b(?:the|you|your|this|hello|with|continue|welcome)\b',candidate,re.I) or hints & western:
        if re.search(r'[A-Za-z]{3}',candidate) and sum(byte<128 for byte in sample)>=len(sample)*.72:
            return 'cp1252'
    return None

def read_text(raw, partial=False, relative=""):
    encoding,mark=encoding_of(raw)
    try:
        text=codecs.getincrementaldecoder(encoding)().decode(raw[len(mark):],final=not partial)
    except UnicodeDecodeError as exc:
        legacy=legacy_encoding(raw,relative) if encoding=='utf-8' and not mark else None
        if legacy:
            return raw.decode(legacy),legacy
        raise ValueError(f'تعذّرت قراءة {encoding} عند البايت {len(mark)+exc.start}. الترميز غير مدعوم أو البيانات تالفة.') from exc
    if '\0' in text:
        raise ValueError('يحتوي الملف على بايتات صفرية غير متوقعة. قد تكون الصيغة ثنائية.')
    return text, ('utf-8-sig' if encoding=='utf-8' and mark else encoding+'+bom' if mark else encoding)

def encode_text(text, encoding):
    if encoding.endswith('+bom'):
        codec=encoding[:-4]
        return next(mark for mark,name in MARKS if name==codec)+text.encode(codec)
    return text.encode(encoding)

def language_hints(rel,text):
    hints=set()
    for part in Path(rel).parts:
        for token in re.split(r'[._\s-]+',part.casefold()):
            code=ALIASES.get(token,token)
            if code in LANGS: hints.add((LANGS[code],'path'))
    for match in re.finditer(r'''(?:source-language|srcLang|xml:lang|locale|language)["']?\s*[:=]\s*["']([a-z]{2})(?:[-_][a-zA-Z]+)?["']''',text,re.I):
        code=match[1].lower()
        if code in LANGS: hints.add((LANGS[code],'metadata'))
    if not hints:
        if re.search(r'[ء-ي]{3,}\s+[ء-ي]{2,}',text):
            hints.add((LANGS['ar'],'text'))
        if len(set(re.findall(r'\b(?:the|your|with|you|this|that|press|choose|hello|welcome|from|have)\b',text.lower())))>=3:
            hints.add((LANGS['en'],'text'))
    return hints

def inspect(root,cancel=lambda:False):
    import core
    root=Path(root)
    rows=[]
    def error(exc): rows.append((str(exc.filename or root),'—','—','—',str(exc)))
    for base,dirs,names in os.walk(root,onerror=error):
        dirs[:]=sorted(d for d in dirs if not d.startswith('.') and d.lower() not in core.SKIP and not (Path(base)/d).is_symlink() and not getattr(Path(base)/d,'is_junction',lambda:False)())
        for name in sorted(names):
            if cancel(): return rows
            path=Path(base)/name
            ext=path.suffix.lower()
            if path.is_symlink() or ext not in TEXT|BINARY|IMAGES: continue
            rel=path.relative_to(root).as_posix()
            fmt=ext[1:].upper(); enc='—'; text=''; status='container' if ext in BINARY else 'sample'
            if ext in IMAGES:
                status='image_conversion'
            if ext in ROUTES:
                status=ext
            try:
                if ext in TEXT:
                    with path.open('rb') as f: sample=f.read(65537)
                    text,enc=read_text(sample[:65536],partial=len(sample)>65536,relative=rel)
                    if ext in {'.srt','.vtt'} and text.strip():
                        if text.startswith('WEBVTT'): fmt='WebVTT'
                        elif any(core.SRT_TIME.fullmatch(line.strip()) for line in text.splitlines()[:32]): fmt='SubRip'
                        else: status='no_cues'
            except (OSError,ValueError) as exc: status=str(exc)
            hints=language_hints(rel,text)
            rows.append((rel,fmt,enc,', '.join(f'{name} ({kind})' for name,kind in sorted(hints)) or '—',status))
    return rows

def show_report(app):
    import tkinter as tk
    import core
    from tkinter import ttk
    if not app.root_path: return app.choose_root()
    ar=app.language=='ar'
    title='فحص لغة اللعبة' if ar else 'Game language inspection'
    def done(rows):
        win=tk.Toplevel(app); win.title(title); win.geometry('1000x570')
        counts=Counter(r[1] for r in rows)
        summary=' · '.join(f'{k}: {v}' for k,v in sorted(counts.items()))
        ttk.Label(win,text=summary or ('لم تُكتشف موارد لغة معروفة' if ar else 'No known localization resources found'),wraplength=900).pack(fill='x',padx=12,pady=8)
        ttk.Label(win,text=('دليل اللغة من المسار أو البيانات أو تقدير النص. — تعني أن اللغة لم تُحدّد.' if ar else 'Language evidence comes from the path, metadata, or a text estimate. A dash means undetermined.')).pack(fill='x',padx=12)
        panel=ttk.Frame(win); panel.pack(fill='both',expand=True,padx=12,pady=10)
        tree=ttk.Treeview(panel,columns=('file','format','encoding','language','status'),show='headings')
        scroll=ttk.Scrollbar(panel,command=tree.yview); tree.configure(yscrollcommand=scroll.set)
        scroll.pack(side='right',fill='y'); tree.pack(fill='both',expand=True)
        headings=('الملف','الصيغة','الترميز','دليل اللغة','نتيجة الفحص') if ar else ('File','Format','Encoding','Language evidence','Inspection')
        for col,label,width in zip(tree['columns'],headings,(330,75,95,160,270)):
            tree.heading(col,text=label); tree.column(col,width=width)
        labels={'container':('حاوية؛ يلزم فحص محتواها','Container; inspect its contents'),'sample':('عينة نصية مقروءة','Readable text sample'),'no_cues':('تعذّر تحديد بنية توقيت الترجمة','Subtitle timing structure not recognized')}
        labels.update(ROUTES)
        labels['image_conversion']=('صورة. احفظ نسخة PNG لاستخراج النص','Image. Save a PNG copy for text extraction')
        def extract_selected():
            selected=tree.selection()
            if not selected or app.busy or app.root_path != root:
                return
            relative=tree.item(selected[0],'values')[0]
            extension=Path(relative).suffix.lower()
            if extension not in TEXT | (ROUTES.keys() - {'.rpkg'}):
                return
            core.safe_path(root,relative)
            win.destroy()
            all_strings=app.all_strings.get()
            app.work(title,lambda:core.extract_files(root,[relative],all_strings,app.cancel.is_set),
                     lambda result:app.extracted(result,1,1,app.all_strings.get()))
        ttk.Button(win,text='استخراج الملف المحدد' if ar else 'Extract selected file',
                   command=extract_selected).pack(anchor='e',padx=12,pady=(0,10))
        def fill(offset=0):
            if not win.winfo_exists(): return
            for path,fmt,enc,lang,status in rows[offset:offset+150]:
                if ar: lang=lang.replace('(path)','(المسار)').replace('(metadata)','(البيانات)').replace('(text)','(النص؛ تقدير)')
                tree.insert('','end',values=(path,fmt,enc,lang,labels.get(status,(status,status))[0 if ar else 1]))
            if offset+150<len(rows): win.after(1,fill,offset+150)
        fill()
    root=app.root_path
    app.work(title,lambda:inspect(root,app.cancel.is_set),done)
