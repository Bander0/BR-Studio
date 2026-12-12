"""Append Arabic outlines to the matching HITMAN English GFx font library."""
from io import BytesIO
from pathlib import Path
import re
from tempfile import TemporaryDirectory
from struct import pack, unpack_from

FONT_HASH='00B8A5288E3707E1'
FONT_TAG=75
EM=20480
ARABIC_FONT=Path(__file__).resolve().parent/'branding'/'fonts'/'NotoSansArabic.ttf'


class Bits:
    def __init__(self):
        self.bits=[]

    def write(self,value,width):
        self.bits.extend((value>>i)&1 for i in range(width-1,-1,-1))

    def packed(self):
        while len(self.bits)%8: self.bits.append(0)
        return bytes(sum(self.bits[j+i]<<(7-i) for i in range(8))
                     for j in range(0,len(self.bits),8))


def signed_width(*values):
    return max(1,max((v if v>=0 else ~v).bit_length()+1 for v in values))


def bounds(xmin,xmax,ymin,ymax):
    b=Bits()
    n=signed_width(xmin,xmax,ymin,ymax)
    if n>31: raise ValueError('Font bounds are too large')
    b.write(n,5)
    for value in (xmin,xmax,ymin,ymax): b.write(value,n)
    return b.packed()


def glyphs(font_path):
    from fontTools.pens.basePen import BasePen
    from fontTools.pens.boundsPen import BoundsPen
    from fontTools.ttLib import TTFont
    font=TTFont(font_path)
    glyph_set=font.getGlyphSet()
    scale=EM/font['head'].unitsPerEm

    class ShapePen(BasePen):
        def __init__(self):
            super().__init__(glyph_set)
            self.b=Bits()
            self.b.write(1,4)
            self.b.write(0,4)
            self.position=(0,0)
            self.start=None

        def coordinates(self,p):
            return round(p[0]*scale),round(-p[1]*scale)

        def _moveTo(self,p):
            self.position=self.start=self.coordinates(p)
            n=signed_width(*self.position)
            self.b.write(3,6)  # New move and FillStyle0.
            self.b.write(n,5)
            for value in self.position: self.b.write(value,n)
            self.b.write(1,1)

        def edge(self,deltas,straight):
            n=max(2,signed_width(*deltas))
            if n>17: raise ValueError('Arabic glyph segment exceeds SWF limit')
            self.b.write(3 if straight else 2,2)
            self.b.write(n-2,4)
            if straight: self.b.write(1,1)  # General line, both deltas.
            for d in deltas: self.b.write(d,n)

        def _lineTo(self,p):
            self.line(self.coordinates(p))

        def line(self,end):
            x,y=self.position
            if end!=(x,y): self.edge((end[0]-x,end[1]-y),True)
            self.position=end

        def _qCurveToOne(self,p,end):
            x,y=self.position
            cx,cy=self.coordinates(p)
            self.position=self.coordinates(end)
            self.edge((cx-x,cy-y,self.position[0]-cx,self.position[1]-cy),False)

        def _curveToOne(self,*points):
            raise ValueError('Expected a quadratic TrueType font')

        def _closePath(self):
            self.line(self.start)

        def _endPath(self):
            self._closePath()

        def encoded(self):
            self.b.write(0,6)
            return self.b.packed()

    cmap=font.getBestCmap()
    keep=lambda cp: 0x0600<=cp<=0x06ff or 0xfb50<=cp<=0xfdff or 0xfe70<=cp<=0xfefc
    result={}
    for cp,name in cmap.items():
        if not keep(cp): continue
        glyph=glyph_set[name]
        advance=round(glyph.width*scale)
        if not -32768<=advance<=32767: continue
        shape=ShapePen()
        glyph.draw(shape)
        box=BoundsPen(glyph_set)
        glyph.draw(box)
        x0,y0,x1,y1=box.bounds or (0,0,0,0)
        result[cp]=(shape.encoded(),round(glyph.width*scale),
                    bounds(round(x0*scale),round(x1*scale),round(-y1*scale),round(-y0*scale)))
    font.close()
    return result


def read_rect(data,offset):
    bits=data[offset]>>3
    return (5+bits*4+7)//8


def extend_font(data,extra):
    flags=data[2]
    if flags&0x8c!=0x8c: raise ValueError('Unexpected HITMAN font flags')
    count_at=5+data[4]
    count,=unpack_from('<H',data,count_at)
    start=count_at+2
    offsets=unpack_from(f'<{count+1}I',data,start)
    code_at=start+offsets[-1]
    codes=unpack_from(f'<{count}H',data,code_at)
    layouts=code_at+count*2
    metrics=data[layouts:layouts+6]
    advances=unpack_from(f'<{count}h',data,layouts+6)
    cursor=layouts+6+count*2
    rows={}
    for i,code in enumerate(codes):
        size=read_rect(data,cursor)
        rows[code]=(data[start+offsets[i]:start+offsets[i+1]],
                    advances[i],data[cursor:cursor+size])
        cursor+=size
    if len(rows)!=count: raise ValueError('Duplicate original font code point')
    kerning=data[cursor:]
    if len(kerning)!=2+6*unpack_from('<H',kerning)[0]:
        raise ValueError('Invalid HITMAN kerning table')
    for code,row in extra.items():
        if code not in rows: rows[code]=row
    shape_data=BytesIO()
    shape_offsets=[]
    records=sorted(rows.items())
    base=4*(len(rows)+1)
    for _,(shape,_,_) in records:
        shape_offsets.append(base+shape_data.tell())
        shape_data.write(shape)
    shape_offsets.append(base+shape_data.tell())
    return (data[:count_at]+pack('<H',len(rows))+pack(f'<{len(shape_offsets)}I',*shape_offsets)
            +shape_data.getvalue()+pack(f'<{len(rows)}H',*(code for code,_ in records))+metrics
            +pack(f'<{len(rows)}h',*(row[1] for _,row in records))
            +b''.join(row[2] for _,row in records)+kerning)


def patch_resource(data,font_path):
    if data[:4]!=b'BIN1' or data[84:87]!=b'GFX': raise ValueError('Unsupported HITMAN font container')
    length,=unpack_from('<I',data,24)
    if int.from_bytes(data[8:12],'big')!=length+68: raise ValueError('Unexpected BIN1 resource length')
    body=data[92:84+length]
    start=read_rect(body,0)+4
    extra=glyphs(font_path)
    if ord('ع') not in extra or 0xfecb not in extra:
        raise ValueError('Arabic font is missing required basic or contextual glyphs')
    output=bytearray(body[:start])
    offset=start
    fonts=0
    while offset<len(body):
        tag,=unpack_from('<H',body,offset)
        offset+=2
        tag_id,size=tag>>6,tag&63
        if size==63:
            size,=unpack_from('<I',body,offset)
            offset+=4
        value=body[offset:offset+size]
        offset+=size
        if tag_id==FONT_TAG:
            value=extend_font(value,extra)
            fonts+=1
        output+=pack('<H',(tag_id<<6)|min(63,len(value)))
        if len(value)>=63: output+=pack('<I',len(value))
        output+=value
    if fonts!=5: raise ValueError('Unsupported HITMAN font inventory')
    size=len(output)+8
    tail=data[84+length:]
    wrapper=bytearray(data[:92])
    wrapper[8:12]=(size+68).to_bytes(4,'big')
    for field in (24,80,88): wrapper[field:field+4]=pack('<I',size)
    return bytes(wrapper)+output+tail

def add_to_mod(runtime,mod,cancel=lambda:False):
    import core
    import hitman

    def revision(package):
        match=re.fullmatch(r'chunk0(?:patch(\d+))?\.rpkg',package.name,re.I)
        return int(match[1] or '0') if match else 300

    sources=sorted((path for path in runtime.glob('chunk0*.rpkg') if revision(path)<300),
                   key=revision,reverse=True)
    with TemporaryDirectory(prefix='br-hitman-font-') as temporary:
        scratch=Path(temporary)
        for package in sources:
            hitman.tool('-extract_from_rpkg',package,'-filter',FONT_HASH,'-output_path',scratch,cancel=cancel)
            path=scratch/package.stem/'GFXF'/(FONT_HASH+'.GFXF')
            if not path.is_file():
                continue
            meta=path.with_suffix('.GFXF.meta').read_bytes()
            if len(meta)<44 or meta[20:24]!=b'GFXF':
                raise ValueError('Invalid HITMAN font resource metadata')
            raw=patch_resource(path.read_bytes(),ARABIC_FONT)
            target=mod/'content'/'chunk0'/path.name
            core.atomic_write(target,raw)
            core.atomic_write(target.with_suffix('.GFXF.meta'),meta[:28]+pack('<I',len(raw))+meta[32:])
            return
    raise ValueError('HITMAN English interface font was not found in the stock archives')
