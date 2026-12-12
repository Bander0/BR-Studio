"""Read and extend the AOT3 build's G1N bitmap fonts from local game data."""
from pathlib import Path
import struct
import zlib

FONT_TYPE = 0x786DCD84
CHUNK_SIZE = 16384
GLYPH_MAP_SIZE = 65536 * 2
TILE_SIZE = 64 * 64
ATLAS_FLAG = 0x20000000
FONT_LIMIT = 96 * 1024 * 1024
INDEX = Path("asset/fdata/release/root.rdb")
RDX = INDEX.with_suffix(".rdx")


def font_locations(index, rdx):
    if index[:8] != b"_DRK0000" or len(rdx) % 8:
        raise ValueError("Unsupported Katana font index")
    count = struct.unpack_from("<I", index, 16)[0]
    offset = struct.unpack_from("<I", index, 8)[0]
    for _ in range(count):
        magic, size, file_size, kind, type_id = struct.unpack_from("<8sQ8xQ I4xI", index, offset)
        if magic != b"IDRK0000" or size < 48 or offset + size > len(index):
            raise ValueError("Invalid Katana index entry")
        if type_id == FONT_TYPE:
            if kind != 0 or size != 69 or not 0 < file_size <= FONT_LIMIT:
                raise ValueError("Unsupported Katana font reference")
            start, length, slot = struct.unpack_from("<IIH", index, offset + 58)
            slot_id, mount, _, file_id = struct.unpack_from("<HBBI", rdx, slot * 8)
            if slot_id != slot or mount != 255:
                raise ValueError("Unsupported Katana font mount")
            yield offset, start, length, file_id
        offset += (size + 3) & ~3


def unpack_font(block):
    if block[:8] != b"IDRK0000":
        raise ValueError("Invalid Katana font block")
    block_size, compressed_size, font_size = struct.unpack_from("<QQQ", block, 8)
    if block_size != len(block) or not 0 < font_size <= FONT_LIMIT or compressed_size + 56 != block_size:
        raise ValueError("Invalid Katana font size")
    if compressed_size == font_size:
        return block[56:]
    font = bytearray()
    position = 56
    while len(font) < font_size:
        length = struct.unpack_from("<H", block, position)[0]
        position += 10
        packet = zlib.decompressobj()
        remaining = min(CHUNK_SIZE, font_size - len(font))
        decoded = packet.decompress(block[position:position + length], remaining + 1)
        if not packet.eof or packet.unused_data or len(decoded) != remaining:
            raise ValueError("Invalid Katana font compression")
        font.extend(decoded)
        position += length
    if len(block) - position != 2:
        raise ValueError("Invalid Katana font padding")
    return bytes(font)


def font_tables(font):
    if font[:8] != b"_N1G0000":
        raise ValueError("Unsupported G1N signature")
    length, header, variant, atlas, palette, count = struct.unpack_from("<6I", font, 8)
    if length != len(font) or (header, variant, palette, count) != (44, 10, 0, 3):
        raise ValueError("Unsupported G1N variant")
    offsets = (*struct.unpack_from("<3I", font, 32), atlas)
    tables = []
    for start, end in zip(offsets, offsets[1:]):
        records = start + GLYPH_MAP_SIZE
        if not header <= start < records < end <= len(font) or (end - records) % 12:
            raise ValueError("Invalid G1N glyph table")
        mapping = struct.unpack_from("<65536H", font, start)
        if max(mapping) + 1 != (end - records) // 12:
            raise ValueError("Invalid G1N glyph ordinals")
        tables.append((start, records, end, mapping))
    return atlas, tables


def missing_glyphs(font, characters):
    _, tables = font_tables(font)
    return [set(ch for ch in characters if ord(ch) > 65535 or not mapping[ord(ch)])
            for _, _, _, mapping in tables]


def read_font_package(root, read_source):
    original_index = read_source(INDEX)
    locations = list(font_locations(original_index, (root / RDX).read_bytes()))
    if len(locations) != 5 or len({location[3] for location in locations}) != 1:
        raise ValueError("Unsupported AOT3 font package")
    path = INDEX.parent / f"0x{locations[0][3]:08x}.fdata"
    package = read_source(path)
    if any(start % 16 or start + length > len(package) for _, start, length, _ in locations):
        raise ValueError("Invalid AOT3 font block location")
    return original_index, locations, path, package


def common_slots(locations, package):
    slots = set(range(0x390, 0x460)) | set(range(0x2200, 0x2600))
    for _, start, length, _ in locations:
        _, tables = font_tables(unpack_font(package[start:start+length]))
        for _, _, _, mapping in tables:
            slots = {value for value in slots if mapping[value]}
    return slots


def prepare_font_patch(resources, characters, ttf, mapping):
    from aot3_glyph_tiles import glyphs_for, replace_carriers

    original_index, locations, path, original_package = resources
    if original_package[:16] != b"PDRK0000\x10" + b"\0" * 7:
        raise ValueError("Unsupported AOT3 package header")
    index = bytearray(original_index)
    package = bytearray(original_package)
    glyphs = glyphs_for(characters, ttf)
    for entry, start, length, _ in locations:
        if start % 16 or start + length > len(original_package):
            raise ValueError("Invalid AOT3 font block location")
        block = original_package[start:start + length]
        font = replace_carriers(unpack_font(block), glyphs, mapping, ATLAS_FLAG, font_tables)
        new_block = bytearray(block[:56])
        struct.pack_into("<QQQ", new_block, 8, 56 + len(font), len(font), len(font))
        flags = struct.unpack_from("<I", new_block, 44)[0] & ~0x400000
        struct.pack_into("<I", new_block, 44, flags)
        new_block.extend(font)
        if unpack_font(new_block) != font:
            raise ValueError("AOT3 font block verification failed")
        package.extend(b"\0" * (-len(package) % 16))
        struct.pack_into("<Q", index, entry + 24, len(font))
        index_flags = struct.unpack_from("<I", index, entry + 44)[0] & ~0x400000
        struct.pack_into("<I", index, entry + 44, index_flags)
        struct.pack_into("<II", index, entry + 58, len(package), len(new_block))
        package.extend(new_block)
    package.extend(b"\0" * (-len(package) % 16))
    return [(INDEX.as_posix(), original_index, index), (path.as_posix(), original_package, package)]
