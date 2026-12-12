"""Read cooked Texture2D and replace only the existing mip payload bytes."""
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
import struct

from PIL import Image, ImageChops

import image_text
from ue_dds.unreal.uasset import Uasset

EXTENSIONS = ('.uasset', '.uexp', '.ubulk', '.uptnl')
FORMATS = {'PF_DXT1': ('DXT1', 8), 'PF_DXT3': ('DXT3', 16),
           'PF_DXT5': ('DXT5', 16), 'PF_B8G8R8A8': (None, 4)}
VERSIONS = ('4.27', '5.4', '5.2', '5.1', '4.25', '4.24', '4.23', '4.22', '4.21', '4.20', '4.19',
            '4.16', '4.14', '4.10', '4.0')


@dataclass
class Texture:
    parts: dict
    mips: list
    pixel_format: str
    version: str
    png: bytes


def decode(parts, versions=VERSIONS):
    header = parts['.uasset']
    if not header.startswith(Uasset.TAG) or b'Texture2D\0' not in header:
        raise ValueError('Package has no supported Texture2D class.')
    with TemporaryDirectory(prefix='br-texture-') as folder:
        base = Path(folder)/'Texture'
        for ext, data in parts.items():
            base.with_suffix(ext).write_bytes(data)
        for version in versions:
            try:
                asset = Uasset(str(base.with_suffix('.uasset')), version=version)
                textures = asset.get_texture_list() if asset.has_textures() else []
                if len(textures) != 1 or asset.get_main_class_name() != 'Texture2D':
                    raise ValueError('Only a single Texture2D export is supported.')
                texture = textures[0]
                if not texture.is_2d() or texture.pixel_format not in FORMATS:
                    raise ValueError('Texture2D pixel format is unsupported.')
                mips = locate_mips(asset, texture, parts)
                width, height = mips[0][2:4]
                if width*height > 6_000_000:
                    raise ValueError('Texture2D exceeds the six megapixel limit.')
                dds = base.with_suffix('.dds')
                texture.get_dds().save(str(dds))
                with Image.open(dds, formats=['DDS']) as image:
                    if image.size != (width, height):
                        raise ValueError('Texture2D dimensions disagree.')
                    png = image_text.png(image.convert('RGBA'))
                return Texture(parts, mips, texture.pixel_format, version, png)
            except (ValueError, OSError, RuntimeError, IndexError, KeyError, AttributeError,
                    TypeError, OverflowError, struct.error) as exc:
                last = str(exc)
    raise ValueError('Unsupported Texture2D layout: ' + last)


def locate_mips(asset, texture, parts):
    mips = []
    codec, unit = FORMATS[texture.pixel_format]
    for mip in texture.mipmaps:
        ext = '.uexp' if asset.has_uexp() else '.uasset'
        offset = mip.payload_offset
        if mip.has_ubulk_bulk():
            ext = '.ubulk'
        elif mip.has_uptnl_bulk():
            ext = '.uptnl'
        elif ext == '.uasset':
            offset += asset.header.uasset_size
        width, height = mip.width, mip.height
        blocks = ((width+3)//4)*((height+3)//4) if codec else width*height
        size = blocks*unit
        if (width < 1 or height < 1 or mip.depth != 1 or len(mip.data) != size
                or ext not in parts or offset < 0 or parts[ext][offset:offset+size] != mip.data
                or any(e == ext and max(o, offset) < min(o+n, offset+size)
                       for e, o, _, _, n in mips)):
            raise ValueError('Texture2D mip ranges do not match the source.')
        mips.append((ext, offset, width, height, size))
    if not mips:
        raise ValueError('Texture2D has no mips.')
    return mips


def render(texture, png):
    before = image_text.decode(texture.png)
    after = image_text.decode(png)
    if before.size != after.size:
        raise ValueError('Texture2D cannot change dimensions.')
    codec, unit = FORMATS[texture.pixel_format]
    parts = {ext: bytearray(raw) for ext, raw in texture.parts.items()}
    changed = set()
    for ext, offset, width, height, size in texture.mips:
        original = before.resize((width, height), Image.Resampling.LANCZOS)
        target = after.resize((width, height), Image.Resampling.LANCZOS)
        diff = ImageChops.difference(original, target).getbbox(alpha_only=False)
        if not diff:
            continue
        if codec:
            dds = BytesIO()
            target.save(dds, format='DDS', pixel_format=codec)
            payload = dds.getvalue()[128:]
            stride = (width+3)//4
            x0, y0, x1, y1 = diff
            rows = ((y*stride+x0//4, y*stride+(x1+3)//4)
                    for y in range(y0//4, (y1+3)//4))
        else:
            payload = target.tobytes('raw', 'BGRA')
            x0, y0, x1, y1 = diff
            rows = ((y*width+x0, y*width+x1) for y in range(y0, y1))
        if len(payload) != size:
            raise ValueError('Texture2D encoder changed the mip size.')
        for start, end in rows:
            start *= unit
            end *= unit
            parts[ext][offset+start:offset+end] = payload[start:end]
        if parts[ext] != texture.parts[ext]:
            changed.add(ext)
    if not changed:
        raise ValueError('Texture2D edits did not change the stored pixels.')
    result = {ext: bytes(raw) for ext, raw in parts.items()}
    verified = decode(result, (texture.version,))
    if verified.mips != texture.mips or verified.png == texture.png:
        raise ValueError('Texture2D failed read-back verification.')
    return {ext: result[ext] for ext in changed}
