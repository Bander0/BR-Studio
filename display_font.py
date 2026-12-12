"""Repair missing glyphs in a user-selected, static TrueType game font."""
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
import unicodedata

FONT=Path(__file__).resolve().parent/'branding'/'fonts'/'NotoSansArabic.ttf'
MAX_FONT=24*1024*1024


def arabic_codes(text):
    return {ord(char) for char in text if 'ARABIC' in unicodedata.name(char,'')
            and unicodedata.category(char)[0] in {'L','M','N','P','S'}}


def augment(original,required):
    from fontTools import subset
    from fontTools.merge import Merger
    from fontTools.ttLib import TTFont
    from fontTools.ttLib.scaleUpem import scale_upem
    from fontTools.varLib.instancer import instantiateVariableFont

    if len(original)>MAX_FONT:
        raise ValueError('The game font exceeds the supported size.')
    with TTFont(BytesIO(original)) as base:
        if 'glyf' not in base or 'fvar' in base or 'COLR' in base or 'SVG ' in base:
            raise ValueError('Choose a static TrueType font with conventional outlines.')
        before=base.getBestCmap()
        if not required-set(before):
            return original
        metrics=base['hmtx'].metrics
        units=base['head'].unitsPerEm
        os2=base['OS/2']
        weight=min(900,max(100,os2.usWeightClass))
        font_name=base['name'].getDebugName(6)
        with TemporaryDirectory(prefix='br-arabic-font-') as temporary:
            folder=Path(temporary)
            first=folder/'game.ttf'
            first.write_bytes(original)
            with TTFont(FONT) as donor:
                instance=instantiateVariableFont(donor,{'wght':weight,'wdth':100},inplace=True)
                scale_upem(instance,units)
                supported=set(instance.getBestCmap())
                if missing:=required-set(before)-supported:
                    codes=', '.join(f'U+{n:04X}' for n in sorted(missing)[:8])
                    raise ValueError('The fallback font lacks required glyphs: '+codes)
                additions=arabic_codes(''.join(map(chr,supported-set(before))))
                sub=subset.Subsetter()
                sub.populate(unicodes=additions)
                sub.subset(instance)
                second=folder/'arabic.ttf'
                instance.save(second)
            with Merger().merge([str(first),str(second)]) as combined:
                result=BytesIO()
                combined.save(result)
        raw=result.getvalue()
        with TTFont(BytesIO(raw)) as verify:
            after=verify.getBestCmap()
            if (not (set(before)|required)<=set(after) or verify['head'].unitsPerEm!=units
                    or verify['name'].getDebugName(6)!=font_name
                    or any(verify['hmtx'].metrics[after[cp]]!=metrics[glyph]
                           for cp,glyph in before.items())):
                raise ValueError('The merged font changed original character mappings or metrics.')
        return raw
