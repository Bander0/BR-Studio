import struct
import unicodedata
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFont

TILE = 64
EDGE_GRADIENT = 52


def pack_rows(pixels, width):
    if pixels.shape != (TILE, TILE) or pixels.dtype != np.uint8 or not 1 <= width <= TILE:
        raise ValueError("Invalid G1N tile dimensions")
    packed = bytearray(pixels.tobytes())
    packed[:width*TILE] = pixels[:, :width].tobytes()
    return bytes(packed)


def glyphs_for(characters, ttf):
    face=ImageFont.truetype(str(ttf),43,layout_engine=ImageFont.Layout.BASIC)
    missing=bytes(face.getmask("\uffff"))
    glyphs={}
    positions=np.arange(TILE,dtype=np.float32)
    squared=(positions[:,None]-positions[None,:])**2

    def distance(boundary):
        costs=np.where(boundary,0.0,np.inf).astype(np.float32)
        horizontal=np.min(costs[:,None,:]+squared[None,:,:],axis=2)
        return np.sqrt(np.min(horizontal.T[:,None,:]+squared[None,:,:],axis=2).T)
    for character in sorted(characters):
        if bytes(face.getmask(character))==missing:
            raise ValueError(f"Font missing U+{ord(character):04X}")
        left,top,right,bottom=face.getbbox(character,anchor="ls")
        advance=round(face.getlength(character))
        width=max(right+14,advance+14,16)
        if left < -7 or width>64 or top < -49 or bottom>13 or not 0<=advance<=64:
            raise ValueError(f"Unsupported metrics for U+{ord(character):04X}")
        mask=Image.new("L",(64,64))
        ImageDraw.Draw(mask).text((7,53),character,font=face,fill=255,anchor="ls")
        coverage=np.asarray(mask,dtype=np.float32)/255
        name=unicodedata.name(character,'')
        # Extend only the joining stroke near the baseline. Dots and outer contours
        # retain their original spacing.
        band=coverage[47:54].copy()
        if name.endswith((' INITIAL FORM',' MEDIAL FORM')):
            coverage[47:54,4:9]=np.maximum(band[:,4:9],band[:,5:10])
        if name.endswith((' FINAL FORM',' MEDIAL FORM')):
            join=7+advance
            coverage[47:54,join-2:join+3]=np.maximum(band[:,join-2:join+3],band[:,join-3:join+2])
        inside=coverage>=0.5
        if not inside.any():
            raise ValueError(f"Empty glyph U+{ord(character):04X}")
        signed=distance(~inside)-distance(inside)
        signed-=np.where(inside,0.5,-0.5)
        antialiased=(coverage>0)&(coverage<1)
        signed[antialiased]=coverage[antialiased]-0.5
        field=np.rint(128+signed*EDGE_GRADIENT).clip(0,255).astype(np.uint8)
        glyphs[character]=(width,advance,pack_rows(field,width))
    return glyphs


def replace_carriers(font, glyphs, mapping, atlas_flag, font_tables):
    atlas,tables=font_tables(font)
    result=bytearray(font)
    for _,records,_,table in tables:
        for character,(width,advance,pixels) in glyphs.items():
            ordinal=table[mapping[ord(character)]]
            if ordinal==0: raise ValueError("Missing G1N carrier slot")
            record=records+12*ordinal
            pointer=struct.unpack_from("<I",result,record+8)[0]
            tile=atlas+pointer-atlas_flag
            if not atlas<=tile<=len(result)-4096: raise ValueError("Carrier tile out of bounds")
            result[tile:tile+4096]=pixels
            struct.pack_into("<BBbbB",result,record,width,64,0,81,advance+14)
    return bytes(result)
