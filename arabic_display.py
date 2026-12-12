"""Visual-order export for engines that draw Arabic glyphs left to right."""
import ctypes as C
from functools import lru_cache
import re
import sys
import unicodedata

_ARABIC = re.compile(r"[\u0600-\u06ff\u0750-\u077f\u08a0-\u08ff\ufb50-\ufdff\ufe70-\ufeff]")


@lru_cache(maxsize=1)
def _icu():
    if sys.platform != "win32":
        raise RuntimeError("Visual Arabic export requires Windows ICU")
    library = C.WinDLL("icu.dll")
    pointer = C.POINTER(C.c_uint16)
    status = C.POINTER(C.c_int32)
    signatures = {
        "u_shapeArabic": ([pointer, C.c_int32, pointer, C.c_int32, C.c_uint32, status], C.c_int32),
        "ubidi_open": ([], C.c_void_p),
        "ubidi_close": ([C.c_void_p], None),
        "ubidi_setPara": ([C.c_void_p, pointer, C.c_int32, C.c_uint8, C.c_void_p, status], None),
        "ubidi_writeReordered": ([C.c_void_p, pointer, C.c_int32, C.c_uint16, status], C.c_int32),
    }
    for name, (arguments, result) in signatures.items():
        function = getattr(library, name)
        function.argtypes = arguments
        function.restype = result
    return library


@lru_cache(maxsize=8192)
def visual_run(text):
    if not _ARABIC.search(text):
        return text
    library = _icu()
    encoded = text.encode("utf-16-le")
    units = len(encoded) // 2
    original = (C.c_uint16 * units).from_buffer_copy(encoded)
    shaped = (C.c_uint16 * (units + 1))()
    status = C.c_int32()
    # Logical direction, letter shaping and variable-length lam-alef ligatures.
    length = library.u_shapeArabic(original, units, shaped, len(shaped), 8, C.byref(status))
    if status.value > 0:
        raise ValueError(f"Arabic shaping failed (ICU {status.value})")
    bidi = library.ubidi_open()
    if not bidi:
        raise MemoryError("ICU bidirectional context")
    try:
        library.ubidi_setPara(bidi, shaped, length, 1, None, C.byref(status))
        if status.value > 0:
            raise ValueError(f"Arabic direction failed (ICU {status.value})")
        visual = (C.c_uint16 * (length * 2 + 1))()
        count = library.ubidi_writeReordered(bidi, visual, len(visual), 2 | 8 | 1, C.byref(status))
        if status.value > 0:
            raise ValueError(f"Arabic direction failed (ICU {status.value})")
        return bytes(visual)[:count * 2].decode("utf-16-le")
    finally:
        library.ubidi_close(bidi)


def visual_text(text, *, omit_marks=False):
    # Formatting tokens remain byte-identical and in the same sequence.
    import core
    def convert(run):
        if omit_marks:
            run = ''.join(ch for ch in run if not (_ARABIC.fullmatch(ch) and unicodedata.category(ch) == 'Mn'))
        return visual_run(run)

    result = []
    cursor = 0
    for match in core.TOKEN.finditer(text):
        result.extend((convert(text[cursor:match.start()]), match[0]))
        cursor = match.end()
    result.append(convert(text[cursor:]))
    return "".join(result)



def arabic_characters(text):
    import core
    return {ch for ch in core.TOKEN.sub('', text) if _ARABIC.fullmatch(ch)}


def remap_visible(text, mapping):
    import core
    parts = []
    start = 0
    for match in core.TOKEN.finditer(text):
        parts.extend((text[start:match.start()].translate(mapping), match[0]))
        start = match.end()
    parts.append(text[start:].translate(mapping))
    return ''.join(parts)


def wrap_logical_lines(text, measure, maximum):
    """Wrap logical Arabic at word boundaries before converting each line to visual order."""
    import core

    fragments=re.split(r'(\r\n|\r|\n)',text)
    for index in range(0,len(fragments),2):
        line=fragments[index]
        if not _ARABIC.search(line) or core.TOKEN.search(line) or measure(line)<=maximum:
            continue
        words=re.findall(r'[^ ]+ +|[^ ]+| +',line)
        result=[]
        current=''
        for word in words:
            if current.strip() and measure((current+word).rstrip(' '))>maximum:
                result.append(current.rstrip(' '))
                current=word
            else:
                current+=word
        result.append(current)
        fragments[index]='\n'.join(result)
    return ''.join(fragments)


# Reorder one display line at a time. Font tags and game control codes keep
# their positions. Keyboard prompts, variables and URLs move as single items.
STRUCTURAL = re.compile(r'(<[^<>]+>|\\r\\n|\\[nr](?![A-Za-z])|\r\n|\r|\n)')
ARABIC_MARKS = re.compile(r'[\u0610-\u061a\u064b-\u065f\u0670\u06d6-\u06ed]')


def display_text(text,*,omit_marks=False):
    import core
    if not core.ARABIC.search(text):
        return text

    def orient(fragment):
        if not core.ARABIC.search(fragment):
            return fragment
        tokens={}
        markers=(chr(cp) for cp in range(0xe000,0xf900) if chr(cp) not in fragment)
        def protect(match):
            key=next(markers)
            tokens[key]=match[0]
            return key
        masked=core.TOKEN.sub(protect,fragment)
        visual=visual_run(ARABIC_MARKS.sub('',masked) if omit_marks else masked)
        return ''.join(tokens.get(char,char) for char in visual)

    fragments=STRUCTURAL.split(text)
    return ''.join(fragment if index%2 else orient(fragment)
                   for index,fragment in enumerate(fragments))

