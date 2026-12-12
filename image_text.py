"""OCR and in-place rendering for game PNG labels in supported image assets."""
import json
from io import BytesIO
from math import ceil, floor

from PIL import Image, ImageDraw, ImageFont

import arabic_display
import screen_ocr
from display_font import FONT


def decode(raw):
    with Image.open(BytesIO(raw), formats=['PNG']) as source:
        if source.n_frames!=1 or source.width*source.height>6_000_000:
            raise ValueError('Select a single-frame PNG no larger than six megapixels.')
        source.load()
        return source.convert('RGBA')


def background(image, box):
    a,b,c,d=box
    px=image.load()
    edge=[px[x,y] for x in range(a,c) for y in (b,d-1)]
    edge.extend(px[x,y] for x in (a,c-1) for y in range(b,d))
    if len(set(edge))!=1:
        return None
    return edge[0]


def extract(rel,raw):
    import core
    image=decode(raw)
    entries=[]
    capture=image
    if image.getchannel('A').getextrema()[0]<255:
        capture=Image.new('RGBA',image.size,'black')
        capture.alpha_composite(image)
        capture=capture.convert('RGB')
    for line in json.loads(screen_ocr.read_english(capture,regions=True)):
        source=line['text']
        a,b,c,d=line['box']
        box=(max(0,floor(a)-3),max(0,floor(b)-3),
             min(image.width,ceil(c)+3),min(image.height,ceil(d)+3))
        if box[2]<=box[0] or box[3]<=box[1] or not core.candidate(source):
            continue
        if box[2]-box[0]>=10 and box[3]-box[1]>=10:
            entries.append(core.entry(rel,list(box),source,'Image label'))
    if not entries:
        raise ValueError('No readable English text in the image.')
    return core.Document(rel,'image_text',core.digest(raw),entries,raw,{})


def png(image):
    result=BytesIO()
    image.save(result,format='PNG')
    return result.getvalue()


def replace_background(image,box):
    a,b,c,d=box
    if image.getchannel('A').getextrema()[0]<255:
        import cv2
        import numpy as np
        region=np.array(image.crop(box))
        if float((region[:,:,3]<24).mean())>=0.10:
            pixels=np.array(image)
            alpha=pixels[:,:,3]
            _,labels,stats,centers=cv2.connectedComponentsWithStats((alpha>16).astype(np.uint8))
            local_counts=np.bincount(labels[b:d,a:c].ravel(),minlength=len(stats))
            selected=[i for i in range(1,len(stats))
                      if a<=centers[i,0]<c and b<=centers[i,1]<d
                      and int(local_counts[i])>=int(stats[i,4])*.55]
            if selected:
                mask=np.isin(labels,selected)
                radius=max(2,min(32,round((d-b)*.09)))
                kernel=cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(2*radius+1,2*radius+1))
                fringe=cv2.dilate(mask.astype(np.uint8),kernel).astype(bool)
                pixels[mask | (fringe & (alpha<=16))]=0
                image.paste(Image.fromarray(pixels))
                return (0,0,0,0)
    base=background(image,box)
    if base is not None:
        a,b,c,d=box
        ImageDraw.Draw(image).rectangle((a,b,c-1,d-1),fill=base)
        return base
    import cv2
    import numpy as np
    a,b,c,d=box
    margin=12
    outer=(max(0,a-margin),max(0,b-margin),min(image.width,c+margin),min(image.height,d+margin))
    pixels=np.array(image.crop(outer))
    x,y=a-outer[0],b-outer[1]
    mask=np.zeros(pixels.shape[:2],dtype=np.uint8)
    mask[y:y+d-b,x:x+c-a]=255
    if not np.any(mask==0):
        raise ValueError('Image text has no surrounding background to reconstruct.')
    rgb=cv2.inpaint(np.ascontiguousarray(pixels[:,:,:3]),mask,3,cv2.INPAINT_TELEA)
    alpha=cv2.inpaint(np.ascontiguousarray(pixels[:,:,3]),mask,3,cv2.INPAINT_TELEA)
    repaired=np.dstack((rgb,alpha))[y:y+d-b,x:x+c-a]
    image.paste(Image.fromarray(repaired),(a,b))
    return tuple(map(int,np.median(repaired.reshape(-1,4),axis=0)))


def render(doc,active):
    image=decode(doc.data)
    draw=ImageDraw.Draw(image)
    visited=[]
    for entry in active:
        a,b,c,d=entry.path
        if any(max(a,x)<min(c,w) and max(b,y)<min(d,h) for x,y,w,h in visited):
            raise ValueError('Image text regions overlap.')
        visited.append((a,b,c,d))
        base=replace_background(image,(a,b,c,d))
        visual=arabic_display.display_text(entry.target,omit_marks=True)
        for size in range(min(240,d-b),7,-1):
            font=ImageFont.truetype(str(FONT),size,layout_engine=ImageFont.Layout.BASIC)
            x0,y0,x1,y1=font.getbbox(visual)
            if x1-x0<=c-a-2 and y1-y0<=d-b-2:
                break
        else:
            raise ValueError('Arabic text is too long to fit in the PNG label.')
        color=(0,0,0,255) if base[3]>0 and sum(base[:3])>390 else (255,255,255,255)
        draw.text((a+(c-a-x1+x0)//2-x0,b+(d-b-y1+y0)//2-y0),visual,font=font,fill=color)
    result=BytesIO()
    image.save(result,format='PNG')
    return result.getvalue(),len(active)
