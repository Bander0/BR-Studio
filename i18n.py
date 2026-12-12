"""Presentation-only localization; never translate game data or internal identifiers."""
import re
AR = {
'Game Translator Studio | Localization Workspace':'استوديو تعريب الألعاب | مساحة العمل',
'GAME TRANSLATOR  /  STUDIO':'استوديو تعريب الألعاب',
'LOCALIZATION WORKSPACE     •     ARABIC EDITION     •     V1.5':'مساحة عمل التعريب  •  الإصدار 1.5',
'Open project':'فتح مشروع','Save project':'حفظ المشروع','New game':'لعبة جديدة','WORKSPACE':'مساحة العمل',
'01  Game files':'01  ملفات اللعبة','02  Translation':'02  الترجمة','03  AI & glossary':'03  الذكاء والقاموس','04  Export / restore':'04  التصدير والاستعادة',
'SAFE WORKFLOW\n\nScan → Translate\nReview → Export\n\nNo game changes\nuntil you install.':'آلية عمل آمنة\n\nالفحص ثم الترجمة\nالمراجعة ثم التصدير\n\nلا تتغير ملفات اللعبة\nحتى تثبيت التعريب.',
'Stop':'إيقاف','Game files':'ملفات اللعبة','Discover localization files; select only files that contain player-visible text.':'اكتشف ملفات التعريب واختر الملفات التي تحتوي على نصوص تظهر للاعب.',
'Rescan':'إعادة الفحص','Select visible':'تحديد الظاهر','Clear selection':'إلغاء التحديد','Extract selected':'استخراج المحدد',
'Advanced: all eligible JSON strings (riskier; review carefully)':'متقدم: كل نصوص JSON المؤهلة (راجعها بعناية)',
'Double-click a row or press Space to toggle. Packed/encrypted files are not modified.':'انقر مرتين أو اضغط المسافة للتحديد. لا تعدّل الملفات المحزّمة أو المشفرة.',
'Translation desk':'مساحة الترجمة','Translate in context, inspect warnings, and explicitly approve the final Arabic text.':'ترجم حسب السياق، وافحص التحذيرات، واعتمد النص العربي النهائي.',
'TOTAL':'الإجمالي','DRAFTS':'المسودات','APPROVED':'معتمد','NEEDS REVIEW':'تحتاج مراجعة','Approve clean drafts':'اعتماد المسودات السليمة','Translate pending':'ترجمة النصوص المعلقة',
'Include menus, interface & other game text':'تضمين القوائم والواجهة وبقية نصوص اللعبة',
'Dialogue only • menus and unidentified text excluded from translation and export':'الحوارات فقط • استبعاد القوائم والنصوص غير المصنفة من الترجمة والتصدير',
'ORIGINAL':'النص الأصلي','ARABIC / EDITABLE':'النص العربي / قابل للتعديل','Reset to pending':'إعادة إلى معلّق','Save draft':'حفظ المسودة','Approve':'اعتماد',
'AI & glossary':'الذكاء الاصطناعي والقاموس','Connect a local or cloud OpenAI-compatible model. The application does not include a model.':'اربط نموذجًا محليًا أو سحابيًا متوافقًا مع OpenAI. النموذج غير مرفق.',
'PROVIDER PRESETS':'مزودو النماذج','Base URL':'عنوان API','Exact model ID':'معرّف النموذج','API key (session only)':'مفتاح API (للجلسة فقط)','Translation quality':'جودة الترجمة','Batch size':'حجم الدفعة','Test connection':'اختبار الاتصال',
'Maximum = translation + two AI review passes; quality depends on the model. Remote providers receive source text.':'أقصى جودة = ترجمة ومراجعتان آليتان. الجودة تعتمد على النموذج. يتلقى المزود السحابي النص الأصلي.',
'Glossary & game context':'القاموس وسياق اللعبة','Example: Joel = جويل | Fireflies = اليراعات | tone = gritty, mature, post-apocalyptic':'مثال: Joel = جويل | Fireflies = اليراعات | الأسلوب = واقعي، ناضج، ما بعد الكارثة','Save settings':'حفظ الإعدادات',
'Export & restore':'التصدير والاستعادة','Only approved translations are exported. Original files stay unchanged until you choose Install.':'تصدّر الترجمات المعتمدة فقط. تبقى الملفات الأصلية دون تغيير حتى تختار التثبيت.',
'01  Export translation':'01  تصدير التعريب','Create a separate folder containing translated files and a SHA-256 manifest.':'إنشاء مجلد مستقل للملفات المترجمة وسجل التحقق SHA-256.','Export patch':'تصدير التعريب',
'02  Install with backup':'02  التثبيت مع نسخة احتياطية','Apply a previously exported patch after validating original files and creating a full backup of affected files.':'تثبيت تعريب مصدّر سابقًا بعد التحقق من الملفات الأصلية ونسخ الملفات المتأثرة احتياطيًا.','Install patch':'تثبيت التعريب',
'03  Restore original files':'03  استعادة الملفات الأصلية','Restore from a backup only when game files match the installed translation.':'الاستعادة من النسخة الاحتياطية فقط عند تطابق ملفات اللعبة مع التعريب المثبّت.','Restore backup':'استعادة النسخة',
'Engine compatibility':'توافق المحركات',
'Native: RPG Maker MV/MZ JSON • Generic JSON • CSV/TSV • Singular PO • Existing Ren’Py translations.\nDetection only: Unreal PAK/LOCRES/IoStore, Unity assets, Godot PCK, Telltale, GameMaker.\nArabic in-game rendering, fonts and text fitting depend on the game. Use offline/single-player games and verify on a copy.':'الدعم الفعلي: RPG Maker MV/MZ وJSON وCSV/TSV وPO المفردة وترجمات Ren’Py الموجودة.\nاكتشاف فقط: Unreal PAK/LOCRES/IoStore وUnity وGodot PCK وTelltale وGameMaker.\nعرض العربية والخطوط وملاءمة النص تعتمد على اللعبة. استخدم ألعابًا فردية واختبر على نسخة.',
'SELECTED':'محدد','FILE':'الملف','ADAPTER':'الصيغة','STATUS':'الحالة','CATEGORY':'التصنيف','SOURCE':'الأصل','ARABIC':'العربية',
'All':'الكل','pending':'معلق','draft':'مسودة','existing':'موجود','approved':'معتمد','error':'خطأ','Warnings':'التحذيرات','Fast':'سريع','Professional':'احترافي','Maximum':'أقصى جودة',
'Dialogue':'حوارات','Other / UI':'أخرى / واجهة','Unclassified':'غير مصنف',
'Ready • Original game files are protected':'جاهز • ملفات اللعبة الأصلية محمية','No game folder selected':'لم يتم اختيار مجلد اللعبة','No scan yet':'لم يتم الفحص بعد','0 entries':'0 نصوص','Select an entry to review':'اختر نصًا للمراجعة','0 selected':'0 محدد',
'Settings saved • API key is not stored':'تم حفظ الإعدادات • لم يُحفظ مفتاح API','Operation failed':'فشلت العملية','Game Translator Studio':'استوديو تعريب الألعاب','Unsaved work':'عمل غير محفوظ','Discard unsaved translation changes?':'هل تريد تجاهل تغييرات الترجمة غير المحفوظة؟','Select game installation folder':'اختر مجلد تثبيت اللعبة','Scanning game folder…':'جارٍ فحص مجلد اللعبة…','Loose localization files / unknown engine':'ملفات تعريب منفصلة / محرك غير معروف',
'Select at least one file first.':'اختر ملفًا واحدًا على الأقل.','Extracting localization strings…':'جارٍ استخراج نصوص التعريب…','Extraction report':'تقرير الاستخراج','… more files skipped':'… تم تخطي ملفات أخرى','Full translation':'تعريب كامل','Dialogue only':'الحوارات فقط','Unsaved edit':'تعديل غير محفوظ','Save previous edit as draft?':'هل تريد حفظ التعديل السابق كمسودة؟','Not translated':'غير مترجم','Review warning':'تحذير المراجعة','Approve anyway?':'هل تريد الاعتماد رغم ذلك؟','Ready':'جاهز',
'Approve all drafts with no automatic warnings? Automatic checks cannot guarantee translation accuracy.':'هل تريد اعتماد كل المسودات الخالية من التحذيرات الآلية؟ الفحوص الآلية لا تضمن دقة الترجمة.',
'Testing API with a short translation…':'جارٍ اختبار الاتصال بترجمة قصيرة…','API responded':'استجاب النموذج','API response':'استجابة النموذج','Extract game files first.':'استخرج ملفات اللعبة أولًا.','Batch size must be 1–30':'حجم الدفعة يجب أن يكون من 1 إلى 30','Batch size must be 1–128 locally or 1–30 for cloud':'حجم الدفعة من 1 إلى 128 محليًا أو 1 إلى 30 سحابيًا','Remote AI':'نموذج سحابي','Game text and context will be sent to the selected API. This may incur costs. Continue?':'سيتم إرسال نصوص اللعبة وسياقها إلى المزود المحدد. قد تترتب تكاليف. هل تريد المتابعة؟','No pending entries. Reset an entry to translate it again.':'لا توجد نصوص معلقة. أعد نصًا إلى حالة معلق لترجمته مجددًا.','Translating…':'جارٍ الترجمة…','Translation stopped • drafts retained':'توقفت الترجمة • تم الاحتفاظ بالمسودات','Translation finished • review drafts before export':'اكتملت الترجمة • راجع المسودات قبل التصدير',
'No extracted project to save.':'لا يوجد مشروع مستخرج لحفظه.','Opening project…':'جارٍ فتح المشروع…','Saved project • rescan to find additional files':'مشروع محفوظ • أعد الفحص للعثور على ملفات إضافية','Project opened':'تم فتح المشروع','No project to export.':'لا يوجد مشروع للتصدير.','Choose parent folder for a NEW patch folder':'اختر المجلد الذي سيُنشأ فيه مجلد التعريب الجديد','Exporting approved translations…':'جارٍ تصدير الترجمات المعتمدة…','Select the original game folder first.':'اختر مجلد اللعبة الأصلية أولًا.','Select exported GTS patch folder':'اختر مجلد التعريب المصدّر','Choose parent folder for backup':'اختر مكان إنشاء النسخة الاحتياطية','Install translation':'تثبيت التعريب','Verifying and installing patch…':'جارٍ التحقق وتثبيت التعريب…','Select GTS backup folder':'اختر مجلد النسخة الاحتياطية','Restore original':'استعادة الأصل','Close the game first. Restore verified original files?':'أغلق اللعبة أولًا. هل تريد استعادة الملفات الأصلية التي تم التحقق منها؟','Restoring originals…':'جارٍ استعادة الملفات الأصلية…','Operation active':'عملية قيد التنفيذ','Stop requested. Wait for the current operation to finish before closing.':'تم طلب الإيقاف. انتظر انتهاء العملية الحالية قبل الإغلاق.','GTS project':'مشروع GTS',
'Empty translation':'ترجمة فارغة','Placeholders / line breaks changed':'تغيرت المتغيرات أو فواصل الأسطر','No Arabic — check names or untranslated text':'لا توجد عربية — تحقق من الأسماء أو النص غير المترجم','Unchanged source':'النص مطابق للأصل',
}
AR.update({
'Attack on Titan 3 / Katana Engine (ARC extraction not supported)':'Attack on Titan 3 / محرك Katana (استخراج ARC غير مدعوم)',
'Packed game archives (detected only)':'حاويات اللعبة (اكتشاف فقط)',
'AOT3 uses packed ARC text. This version cannot extract it.':'نصوص AOT3 داخل حاويات ARC. هذا الإصدار لا يدعم استخراجها.',
'No supported text files found. Detected formats may need a game-specific extractor.':'لم توجد ملفات نصية مدعومة. قد تحتاج الصيغ المكتشفة أداة استخراج خاصة باللعبة.',
'No supported text files found in this folder.':'لم توجد ملفات نصية مدعومة في هذا المجلد.',
})
PATTERNS = [(r'(\d+) selected / (\d+) files',r'\1 محدد / \2 ملفات'),(r'(Full translation|Dialogue only) • (\d+) included / (\d+) excluded • applies to translation and export',None),(r'Scan complete • (\d+) candidate files',r'اكتمل الفحص • \1 ملفات مرشحة'),(r'Extracted (\d+) strings • (\d+) skipped files',r'تم استخراج \1 نصوص • تخطي \2 ملفات'),(r'Translating • (\d+) processed',r'جارٍ الترجمة • تمت معالجة \1'),(r'(\d+) clean drafts approved',r'تم اعتماد \1 مسودات سليمة'),(r'Exported (\d+) files',r'تم تصدير \1 ملفات'),(r'Installed (\d+) files • backup saved',r'تم تثبيت \1 ملفات • حفظ النسخة الاحتياطية'),(r'Restored (\d+) files',r'تمت استعادة \1 ملفات'),(r'Project saved • (.*)',r'تم حفظ المشروع • \1'),(r'Detected: (.*)',r'تم اكتشاف: \1')]

def tr(text,language):
    if language!='ar' or not isinstance(text,str): return text
    if text in AR: return AR[text]
    if text.startswith('Detected: '): return 'تم اكتشاف: '+'  •  '.join(AR.get(part,part) for part in text[10:].split('  •  '))
    if text.lower() in ('pending','draft','existing','approved','error'): return AR[text.lower()]
    for pattern,replacement in PATTERNS:
        m=re.fullmatch(pattern,text)
        if m:
            if replacement is None: return f'{AR[m[1]]} • {m[2]} مشمول / {m[3]} مستبعد • ينطبق على الترجمة والتصدير'
            return m.expand(replacement)
    # Preserve diagnostics, paths and identifiers. Translate only recognized fragments.
    for part in ('\nApprove anyway?','\n… more files skipped'):
        if text.endswith(part): return tr(text[:-len(part)],language)+'\n'+AR[part[1:]]
    if '; ' in text and all(x in AR for x in text.split('; ')): return '؛ '.join(AR[x] for x in text.split('; '))
    if text.startswith('Close the game first. Install into:\n'):
        return text.replace('Close the game first. Install into:\n','أغلق اللعبة أولًا. التثبيت في:\n',1).replace('\nBackup: ','\nالنسخة الاحتياطية: ',1).removesuffix('\nProceed?')+'\nهل تريد المتابعة؟'
    return text

# Tk/X11 paints glyphs in logical order; use the platform bidi library for
# read-only UI strings. Windows uses native text rendering. Editable content,
# game files, and model identifiers remain logical Unicode on every platform.
def x11_visual(text):
    if not isinstance(text,str) or not re.search(r'[\u0600-\u06ff]',text): return text
    if _fribidi is None: return text
    def line_visual(line):
        if not line: return line
        n=len(line); source=(_ct.c_uint32*n)(*map(ord,line)); dest=(_ct.c_uint32*n)(); base=_ct.c_uint32(0x40)
        if not _fribidi(source,n,_ct.byref(base),dest,None,None,None): return line
        return ''.join(chr(c) for c in dest if c!=0xfeff)
    return '\n'.join(map(line_visual,text.split('\n')))

import ctypes as _ct
try:
    _lib=_ct.CDLL('libfribidi.so.0'); _fribidi=_lib.fribidi_log2vis
    _fribidi.argtypes=[_ct.POINTER(_ct.c_uint32),_ct.c_int,_ct.POINTER(_ct.c_uint32),_ct.POINTER(_ct.c_uint32),_ct.c_void_p,_ct.c_void_p,_ct.c_void_p]
    _fribidi.restype=_ct.c_uint8
except (OSError,AttributeError): _fribidi=None

AR.update({
'Choose a provider. Model and address are automatic; cloud API key is required.':'اختر المزود. العنوان والنموذج تلقائيان؛ المزود السحابي يحتاج مفتاح API.',
'Model (auto or advanced)':'النموذج (تلقائي أو متقدم)',
'Provider selected • ready for API key or local server':'تم اختيار المزود • أدخل المفتاح أو شغّل الخادم المحلي',
'OpenAI requires an API key. Enter it in AI & glossary.':'يتطلب OpenAI مفتاح API. أدخله في قسم الذكاء والقاموس.',
'Native: RPG Maker, JSON, CSV/TSV, PO, SRT/VTT, Ren’Py translations, ZIP-based text archives.\nExperimental: AOT3 Katana ARC (English slot; Arabic fonts unverified).\nExperimental: Unity bundles, TextAsset and English StringTable.\nExperimental: loose English Unreal LOCRES v1–3. Packed Unreal, Godot, Telltale, GameMaker: detection only. Test on a copy.':'الدعم: RPG Maker وJSON وCSV/TSV وPO وSRT/VTT وترجمات Ren’Py وحاويات ZIP النصية.\nتجريبي: AOT3 Katana ARC (اللغة الإنجليزية؛ الخطوط العربية غير مختبرة).\nتجريبي: حزم Unity وTextAsset وجداول StringTable الإنجليزية.\nتجريبي: ملفات Unreal LOCRES الإنجليزية المكشوفة v1–3. الحزم المغلقة وGodot وTelltale وGameMaker: اكتشاف فقط. اختبر على نسخة.',
'AOT3 / Katana Engine (experimental ARC adapter)':'AOT3 / محرك Katana (قارئ ARC تجريبي)',
'Packed game archives (some formats supported)':'حاويات اللعبة (دعم بعض الصيغ)',
})

AR['Auto extract']='استخراج تلقائي'

AR['Groq']='Groq'
AR['Groq requires an API key.']='يتطلب Groq مفتاح API.'

AR.update({
'Automatically back up and verify every affected file before installation. Backups are kept outside the game.':'نسخ جميع الملفات المتأثرة والتحقق منها تلقائيًا قبل التثبيت. تحفظ النسخ خارج مجلد اللعبة.',
'Restore the latest backup for this game, or select an older backup manually. Updated files are protected.':'استعد آخر نسخة لهذه اللعبة أو اختر نسخة أقدم يدويًا. تتم حماية الملفات المحدثة.',
'Restore latest backup':'استعادة آخر نسخة', '04  Choose backup':'04  اختيار نسخة احتياطية',
'Select an existing backup from a different location.':'اختر نسخة احتياطية موجودة في مكان آخر.', 'Choose backup':'اختيار نسخة',
'No automatic backup found for this game. Use Choose backup for an older copy.':'لا توجد نسخة تلقائية لهذه اللعبة. استخدم اختيار نسخة لاستعادة نسخة قديمة.'
})

AR.update({
'LOCALIZATION WORKSPACE     •     ARABIC EDITION     •     V1.13':'مساحة التعريب     •     النسخة العربية     •     V1.13',
'Local • Free':'محلي • مجاني',
'Local mode: one-time 3 GB download, then offline. Cloud modes require an API key.':'المحلي: تحميل 3 جيجابايت مرة واحدة ثم دون إنترنت. السحابي يتطلب مفتاح API.',
'Local: Fast / Professional / Maximum = beam 1 / 2 / 4. Cloud: AI review passes. Local mode does not send game text.':'المحلي: سريع / احترافي / أقصى جودة = بحث 1 / 2 / 4. السحابي: مراجعات ذكاء اصطناعي. المحلي لا يرسل النصوص.',
'Local translator selected • no API key':'تم اختيار المحرك المحلي • لا يحتاج مفتاحًا',
'Local translation':'الترجمة المحلية',
'First use downloads about 3 GB of model files. Game text stays on this PC. Download now?':'الاستخدام الأول يحمّل نحو 3 جيجابايت من ملفات النموذج. نصوص اللعبة تبقى على الجهاز. هل تريد التحميل؟',
'Verifying local model files…':'جارٍ التحقق من ملفات النموذج المحلي…',
'Loading local model…':'جارٍ تحميل المحرك المحلي إلى الذاكرة…',
'Local model ready • CPU':'المحرك المحلي جاهز • المعالج CPU',
'Local model ready • CUDA':'المحرك المحلي جاهز • كرت الشاشة CUDA',
'Local runtime missing. Run BUILD-EXE.bat or START.bat again.':'مكتبات المحرك المحلي ناقصة. شغّل BUILD-EXE.bat أو START.bat مجددًا.',
})
PATTERNS.append((r'Downloading local model • (.*) • (\d+)%',r'جارٍ تنزيل النموذج • \1 • \2%'))

AR.update({
'Choose offline translation or an optional cloud provider.':'اختر الترجمة دون إنترنت أو مزودًا سحابيًا اختياريًا.',
'Local: Maximum improves search, not contextual review. Use exact glossary phrases. Cloud: AI review passes.':'المحلي: أقصى جودة يحسن البحث، وليس مراجعة السياق. استخدم عبارات القاموس المطابقة. السحابي: مراجعات آلية.',
})

PATTERNS.extend([
 (r'Model download retry • (.*) • (\d+)% • (\d+)/(\d+)',r'إعادة محاولة التنزيل • \1 • \2% • \3/\4'),
 (r'Model download interrupted • (.*) • (\d+)% saved\. Test connection again to resume\.',r'انقطع تنزيل النموذج • \1 • تم حفظ \2%. اضغط اختبار الاتصال مجددًا للاستكمال.'),
])

AR['Stopping after current batch…']='جارٍ الإيقاف بعد انتهاء الدفعة الحالية…'
PATTERNS.append((r'Translating • (\d+)/(\d+) • (\d+) texts/min • ~(\d+) min remaining',r'جارٍ الترجمة • \1/\2 • \3 نص/دقيقة • المتبقي تقريبًا \4 دقيقة'))

AR.update({'Unity / Addressables (experimental text adapter)':'Unity / Addressables (استخراج النصوص تجريبي)', 'Text was extracted but dialogue-only scope excluded all entries. Enable full scope to inspect them; unclassified text is not assumed to be dialogue.':'تم استخراج نصوص، لكن نطاق الحوارات فقط استبعدها كلها. فعّل النطاق الكامل لفحصها؛ النصوص غير المصنفة لا تُعد حوارات تلقائيًا.'})

AR.update({'Experimental Unity support':'دعم Unity التجريبي','Unity bundles may require game-specific CRC/catalog changes and Arabic font support. Test the patch on a separate game copy first. Continue exporting?':'قد تتطلب حزم Unity تعديل كتالوجات أو فحص CRC خاصًا باللعبة ودعم الخطوط العربية. اختبر التعريب على نسخة منفصلة من اللعبة أولًا. هل تتابع التصدير؟'})

AR.update({'OPUS • Turbo':'OPUS • توربو','OPUS: use downloaded files. MADLAD: one-time 3 GB download. GPU cooling protection is automatic.':'OPUS: يستخدم الملفات المحمّلة. MADLAD: تنزيل 3 جيجابايت مرة واحدة. الحماية الحرارية تلقائية.','Unreal Engine / loose LOCRES (experimental)':'Unreal / ملفات LOCRES المكشوفة (تجريبي)','NVIDIA temperature monitor unavailable.':'مراقبة حرارة NVIDIA غير متاحة.','NVIDIA temperature reading failed; GPU processing stopped.':'تعذرت قراءة حرارة كرت الشاشة؛ توقفت معالجة GPU.'})
PATTERNS.extend([(r'GPU cooling • (\d+)°C • resumes at (\d+)°C',r'تبريد كرت الشاشة • \1° • الاستئناف عند \2°'),(r'GPU cooled • (\d+)°C',r'انخفضت حرارة كرت الشاشة • \1°')])

AR.update({'Speed test':'اختبار السرعة','Speed test finished':'انتهى اختبار السرعة','Testing local translation speed…':'جارٍ قياس سرعة الترجمة المحلية…','Speed test is for offline models only.':'اختبار السرعة للمحركات المحلية فقط.','Choose the exported folder containing GTS-MANIFEST.json.':'اختر مجلد التعريب الذي يحتوي على GTS-MANIFEST.json.'})

AR.update({
    'Export Arabic test sample': 'تصدير عينة لاختبار العربية',
    'Verify Arabic in the game': 'التحقق من العربية داخل اللعبة',
    'Export and install the Arabic test sample first. Check for missing letters, joined letters, and right-to-left order in the game. Export the full patch now?': 'صدّر عينة اختبار العربية وثبّتها أولًا. تحقق داخل اللعبة من ظهور الحروف واتصالها واتجاه الكتابة من اليمين إلى اليسار. هل تريد تصدير التعريب الكامل الآن؟',
    'Arabic test sample exported': 'تم تصدير عينة اختبار العربية',
    'Install the sample, then check for missing letters, joined letters, and right-to-left order in the game.': 'ثبّت العينة، ثم تحقق داخل اللعبة من ظهور الحروف واتصالها واتجاهها من اليمين إلى اليسار.',
    'Install Arabic test sample': 'تثبيت عينة اختبار العربية',
    'Use the last exported patch?': 'استخدام آخر تعريب تم تصديره؟',
    'Patch already installed': 'التعريب مثبت بالفعل',
})

AR.update({
    'Arial is required to generate the AOT3 Arabic font.': 'يحتاج البرنامج إلى خط Arial الموجود في ويندوز لإنشاء الخط العربي للعبة AOT3.',
    'Native: RPG Maker, JSON, CSV/TSV, PO, SRT/VTT, Ren’Py translations, ZIP-based text archives.\nAOT3 Katana ARC: Arabic font and shaping for the tested PC build (English slot).\nExperimental: Unity bundles, TextAsset and English StringTable.\nExperimental: English Unreal LOCRES v1–3 and unencrypted PAK. IoStore, Godot PCK, Telltale, GameMaker: detection only.': 'الدعم: RPG Maker وJSON وCSV/TSV وPO وSRT/VTT وترجمات Ren’Py وحاويات ZIP النصية.\nAOT3: خط عربي وتشكيل الحروف في نسخة الكمبيوتر المختبرة عبر خانة اللغة الإنجليزية.\nتجريبي: Unity وملفات Unreal LOCRES الإنجليزية v1–3 وحزم PAK غير المشفرة.\nاكتشاف فقط: حزم IoStore وGodot PCK وTelltale وGameMaker.',
})

AR.update({
    'V1.16': 'V1.16',
    'Advanced settings': 'إعدادات متقدمة',
    'File options': 'خيارات الملفات',
    'No extraction issues recorded.': 'لم يسجّل البرنامج مشكلات في الاستخراج.',
    '… more files skipped': '… توجد ملفات أخرى متجاوزة',
    'No supported text extracted. See the extraction report.': 'لم يُستخرج نص مدعوم. اعرض تقرير الاستخراج.',
    'No dialogue identified. Enable other game text to translate the entries shown below.': 'لم يتعرّف البرنامج على حوارات في هذه الملفات. فعّل تضمين بقية نصوص اللعبة لترجمة النصوص المعروضة أدناه.',
})

AR['Choose the current game installation folder']='اختر مجلد تثبيت اللعبة الحالي'

AR.update({
    'V1.17': 'V1.17',
    'Screen translation': 'ترجمة الشاشة',
    'Screen translation is available on Windows.': 'ترجمة الشاشة متاحة على ويندوز.',
    'Drag over the game text • Esc cancels': 'اسحب لتحديد النص داخل اللعبة • Esc للإلغاء',
    'Looking for English text…': 'جارٍ البحث عن نص إنجليزي…',
    'Select a smaller screen area so the overlay fits outside it.': 'اختر منطقة نص أصغر حتى تظهر الترجمة خارجها.',
    'Translating on this PC…': 'تُترجم على جهازك…',
    'Offline • English → Arabic': 'محليًا • من الإنجليزية إلى العربية',
    'No English text found in this area.': 'لم يظهر نص إنجليزي في المنطقة المحددة.',
    'Capture is dark. Try windowed or borderless mode.': 'منطقة الالتقاط مظلمة. جرّب وضع النافذة أو النافذة بلا حدود.',
    'Windows English OCR could not read the capture.': 'تعذّرت قراءة الصورة باستخدام التعرّف على النص الإنجليزي في ويندوز.',
    'The local model returned no translation.': 'لم يُرجع النموذج المحلي ترجمة.',
})

AR['V1.18']='V1.18'

AR['Additional formats: Bethesda STRINGS family, GNU MO, ASS/SSA, XLIFF, RESX, LANG, PROPERTIES.']='صيغ إضافية: Bethesda STRINGS وGNU MO وASS/SSA وXLIFF وRESX وLANG وPROPERTIES.'

AR['V1.19']='V1.19'
AR['Additional formats: Unreal PAK, Bethesda STRINGS, GNU MO, ASS/SSA, XLIFF, RESX, LANG, PROPERTIES.']='صيغ إضافية: Unreal PAK وBethesda STRINGS وGNU MO وASS/SSA وXLIFF وRESX وLANG وPROPERTIES.'

AR.update({
    'V1.20':'V1.20',
    'No extraction run yet.':'لم يتم تشغيل الاستخراج بعد.',
    'Candidate files':'الملفات المرشحة',
    'Selected files':'الملفات المحددة',
    'Attempted files':'الملفات التي فُحصت',
    'Files with text in this run':'الملفات التي أُخذ منها نص في هذه المحاولة',
    'Total strings in project':'إجمالي النصوص في المشروع',
    'Files skipped or partially read':'الملفات المتجاوزة أو المقروءة جزئيًا',
    'Detected formats':'الصيغ المكتشفة',
    'No supported text':'لم يُعثر على نص مدعوم',
    'Bethesda archives (detected only)':'حاويات Bethesda المكتشفة',
    'RPKG archives (detected only)':'حاويات RPKG المكتشفة',
    'RPF archives (detected only)':'حاويات RPF المكتشفة',
})
PATTERNS.append((r'Extracted (\d+) strings • (\d+) file issues',r'تم استخراج \1 نصوص • \2 ملاحظات على الملفات'))

AR.update({
    'Glacier / HITMAN 3 LOCR and RTLV':'Glacier / جداول النصوص والمشاهد في HITMAN 3',
    'Install the HITMAN 3 mod ZIP with Simple Mod Framework.':'ثبّت ملف تعريب HITMAN 3 بصيغة ZIP عبر Simple Mod Framework.',
    'HITMAN 3 localization mod exported':'تم تصدير تعريب HITMAN 3',
})

AR.update({
    'BR Studio':'استوديو BR',
    'BR Studio | Game Localization':'استوديو BR | تعريب الألعاب',
    'Game localization':'استوديو تعريب الألعاب',
    'Game files':'ملفات اللعبة',
    'Translation':'الترجمة',
    'Export / restore':'التصدير والاستعادة',
    'Export translation':'تصدير التعريب',
    'Install with backup':'التثبيت مع نسخة احتياطية',
    'Restore original files':'استعادة الملفات الأصلية',
})

AR.update({
    'To apply the HITMAN 3 ZIP, use Install patch in BR Studio.':'ثبّت ملف تعريب HITMAN 3 من زر تثبيت التعريب في استوديو BR.',
    'Download Simple Mod Framework 2.33.46 Release.zip, then select it here. Open the official release page?':'حمّل Release.zip لإصدار Simple Mod Framework 2.33.46 ثم اختره هنا. هل تريد فتح صفحة الإصدار الرسمية؟',
    'Select Simple Mod Framework Release.zip':'اختر ملف Release.zip الخاص بـ Simple Mod Framework',
    'Close HITMAN 3 before applying the translation. Deploy now?':'أغلق HITMAN 3 قبل تطبيق التعريب. هل تريد التثبيت الآن؟',
    'Install HITMAN 3 Arabic':'تثبيت تعريب HITMAN 3',
    'Building HITMAN 3 translation with Simple Mod Framework…':'جارٍ تجهيز تعريب HITMAN 3 عبر Simple Mod Framework…',
})

AR.update({
    'Repair Arabic display':'إصلاح عرض العربية',
    'Export joined Arabic':'تصدير نص عربي متصل',
    'Repair a game font':'إصلاح خط اللعبة',
    'For Arabic that is readable but disconnected or reversed.':'للحروف العربية المنفصلة أو المقلوبة.',
    'For boxes or bars, select a static TrueType file already used by the game.':'للمربعات أو الخطوط، اختر ملف TrueType ثابتًا تستخدمه اللعبة.',
    'Also join letters and fix reading direction':'وصل الحروف وضبط اتجاه القراءة أيضًا',
    'Apply to all approved text':'طبّق على كل النصوص المعتمدة',
    'Show saved Arabic':'عرض التعريب المحفوظ',
    'Showing a saved translation':'يعرض نصًا من التعريب المحفوظ',
    'No saved match. Select one original English line.':'لا توجد مطابقة محفوظة. حدّد سطرًا إنجليزيًا أصليًا واحدًا.',
    'For embedded fonts, match visible original English to approved text and draw it above the game.':'للخطوط المدمجة، اعرض التعريب المعتمد فوق اللعبة عند ظهور النص الإنجليزي الأصلي.',
    'Translate new on-screen text using the local model.':'ترجمة نص جديد من الشاشة باستخدام المحرك المحلي.',
    'Open a saved project with approved translations first.':'افتح مشروعًا محفوظًا يحتوي على ترجمات معتمدة أولًا.',
    'Choose the TrueType font used by this game':'اختر خط TrueType الذي تستخدمه اللعبة',
    'Select a static TrueType font inside the game folder.':'اختر ملف TrueType ثابتًا داخل مجلد اللعبة.',
    'This game already has a dedicated Arabic font installer.':'للعبة مسار تثبيت مخصص للخط العربي.',
})

AR.update({
    'Automatically repair embedded Unity fonts':'إصلاح خط Unity المدمج تلقائيًا',
    'Detect the game’s global TextMesh Pro fallback and add missing Arabic glyphs.':'يكتشف الخط الاحتياطي الذي تستخدمه اللعبة ويضيف الحروف العربية الناقصة.',
    'No supported embedded Unity TMP font was found.':'لم يُعثر على خط Unity مدمج يدعم الإصلاح التلقائي.',
    'Choose one font repair method.':'اختر طريقة إصلاح خط واحدة.',
    'Approve Arabic translations before repairing the game font.':'اعتمد نصوص التعريب أولًا ثم أعد إصلاح الخط.',
})

AR.update({
    'Read text in a game image':'استخراج النص من صورة اللعبة',
    'Select a PNG from the game folder to extract visible text.':'اختر صورة PNG من مجلد اللعبة لاستخراج النص الظاهر.',
    'Select a game PNG':'اختر صورة PNG من اللعبة',
    'Select a PNG inside the game folder.':'اختر صورة PNG داخل مجلد اللعبة.',
})

AR.update({
    'Translate and install PAK images':'تعريب صور PAK وتثبيتها',
    'Select an Unreal PAK':'اختر حزمة Unreal PAK',
    'Translating and installing PAK images…':'جارٍ تعريب صور الحزمة وتثبيت الرقعة…',
    'No PAK image translations passed the export checks.':'لم تجتز ترجمات الصور شروط التصدير.',
})
