
from dataclasses import dataclass
import struct
from typing import BinaryIO, TextIO
import zlib
from pathlib import Path


ROOT = Path(__file__).parent


def extract_data(js: str) -> bytes:
    raw_arr = js.split('var _cartdat=[')[1].split(']')[0]
    raw_arr = raw_arr.replace('\n', '')
    arr = [int(b) for b in raw_arr.split(',')]
    data = bytes(arr)
    assert len(data) == 0x8000
    return data


def convert_sprite(data: bytes, out: BinaryIO, flag: int | None = None) -> None:
    palette = bytes.fromhex('0000001d2b537e2553008751ab52365f574fc2c3c7fff1e8ff004dffa300ffec2700e43629adff83769cff77a8ffccaa')
    out.write(b'\x89PNG\r\n\x1a\n')
    out.write(png_chunk(b'IHDR', struct.pack('>IIBBBBB', 128, 128, 8, 3, 0, 0, 0)))
    out.write(png_chunk(b'PLTE', palette))
    pixels = get_sprite_pixels(data)

    if flag is not None:
        pixels_arr = bytearray(pixels)
        mask = 1 << flag
        flags = extract_flags(data)
        for y in range(128):
            for x in range(128):
                tile_id = y//8*16 + x//8
                if flags[tile_id] & mask == 0:
                    pixels_arr[y*128+x] = 0
        pixels = bytes(pixels_arr)

    pixels = b''.join(b'\0' + pixels[y*128:(y+1)*128] for y in range(128))
    out.write(png_chunk(b'IDAT', zlib.compress(pixels)))
    out.write(png_chunk(b'IEND', b''))


def convert_map_png(data: bytes, out: BinaryIO) -> None:
    COLS = 128  # Tiles per row (horizontally).
    ROWS = 32  # Tiles per column (vertically).

    palette = bytes.fromhex('0000001d2b537e2553008751ab52365f574fc2c3c7fff1e8ff004dffa300ffec2700e43629adff83769cff77a8ffccaa')
    out.write(b'\x89PNG\r\n\x1a\n')
    out.write(png_chunk(b'IHDR', struct.pack('>IIBBBBB', COLS*8, ROWS*8, 8, 3, 0, 0, 0)))
    out.write(png_chunk(b'PLTE', palette))

    map_pixels = bytearray()
    sprite_pixels = get_sprite_pixels(data)
    map_data = extract_map(data)
    for row in range(ROWS):
        tiles = map_data[row*COLS:(row+1)*COLS]
        for pixel_y in range(8):
            map_pixels.append(0)  # PNG scanline filter: None.
            for tile in tiles:
                sprite_y, sprite_x = divmod(tile, 16)
                start = (sprite_y*8 + pixel_y)*128 + sprite_x*8
                map_pixels.extend(sprite_pixels[start:start+8])

    out.write(png_chunk(b'IDAT', zlib.compress(map_pixels)))
    out.write(png_chunk(b'IEND', b''))


def get_sprite_pixels(data: bytes) -> bytes:
    pixel_arr = bytearray()
    for y in range(128):
        for x in range(128):
            pixel = (data[y*64+x//2] >> (4*(x % 2))) & 0xf
            pixel_arr.append(pixel)
    return bytes(pixel_arr)


def png_chunk(tag: bytes, data: bytes) -> bytes:
    prefix = struct.pack('>I', len(data))
    suffix = struct.pack('>I', zlib.crc32(tag+data) & 0xffffffff)
    return prefix + tag + data + suffix


def extract_map_tiled(data: bytes) -> str:
    map_data = extract_map(data)
    out = ''
    for i, b in enumerate(map_data):
        if i != 0:
            out += ','
        if i % 128 == 0:
            out += '\n      '
        out += f'{int(b)+1}'
    return (ROOT / 'map_template.xml').read_text().format(pixels=out)


def extract_flags(data: bytes) -> bytes:
    assert len(data) == 0x8000
    return data[0x3000:0x30ff+1]


def convert_flags_py(data: bytes, out: TextIO):
    assert len(data) == 0x8000
    flags = data[0x3000:0x3100]
    out.write('FLAGS = [\n    ')
    for i, flag in enumerate(flags):
        if i % 16 == 0:
            out.write(f'# {i}-{i+15}\n    ')
        b = bin(flag)[2:].rjust(8, "0")
        b = b[:4] + '_' + b[4:]
        out.write(f'0b{b},')
        if i % 8 == 7:
            out.write('\n    ')
        else:
            out.write(' ')
    out.write('\n]\n')
    return out


def extract_map(data: bytes) -> bytes:
    assert len(data) == 0x8000
    return data[0x2000:0x3000]


def decompress_lua(data: bytes) -> str:
    assert len(data) == 0x8000
    data = data[0x4300:]
    if data[:4] == b'\x00pxa':
        lua = _decompress_lua_new(data)
    else:
        assert data[:4] == b':c:\x00'
        lua = _decompress_lua_old(data)
    return _decode_lua(lua)


def _decompress_lua_new(data: bytes) -> bytearray:
    raw_len, comp_len = struct.unpack('>HH', data[4:8])
    reader = Reader(data=data[:comp_len])
    out = bytearray()
    mtf = list(range(256))

    while len(out) < raw_len:
        if reader.read(1):
            u = 0
            while reader.read(1):
                u += 1
                assert u <= 4
            idx = reader.read(4+u) + ((1 << u)-1)*16
            assert idx < 256
            v = mtf.pop(idx)
            out.append(v)
            mtf.insert(0, v)
        else:
            width = (5 if reader.read(1) else 10) if reader.read(1) else 15
            d = reader.read(width)
            if width == 10 and d == 0:
                while True:
                    v = reader.read(8)
                    if v == 0:
                        break
                    out.append(v)
            else:
                distance = d+1
                length = 3
                while True:
                    v = reader.read(3)
                    length += v
                    if v != 7:
                        break
                assert distance <= len(out)
                for _ in range(length):
                    out.append(out[-distance])
        assert len(out) <= raw_len
    return out


def _decompress_lua_old(data: bytes) -> bytearray:
    (raw_len,) = struct.unpack('>H', data[4:6])
    lookup = b'\n 0123456789abcdefghijklmnopqrstuvwxyz!#%(){}[]<>+=/*:;.,~_'
    stream = iter(data[8:])
    out = bytearray()
    while len(out) < raw_len:
        b = next(stream)
        if b == 0x00:
            out.append(next(stream))
            continue
        if b <= 0x3b:
            out.append(lookup[b-1])
            continue
        next_byte = next(stream)
        offset = (b - 0x3c) * 16 + (next_byte & 0xf)
        length = (next_byte >> 4) + 2
        assert length <= offset
        start = len(out)-offset
        end = start + length
        out.extend(out[start:end])
    return out


def _decode_lua(raw: bytearray) -> str:
    """Convert raw PICO-8 Lua code into valid UTF-8.

    https://pico-8.fandom.com/wiki/P8SCII
    """
    res = []
    for b in raw:
        if b >= 254:
            res.append('◜◝'[b-254])
        elif b >= 204:
            res.append('アイウエオカキクケコサシスセソタチツテトナニヌネノ'[b-204])
        elif b >= 178:
            res.append('あいうえおかきくけこさしすせそたちつてとなにぬねの'[b-178])
        elif b >= 127:
            res.append('○█▒🐱⬇️░✽●♥☉웃⌂⬅️😐♪🅾️◆…➡️★⧗⬆️ˇ∧❎▤▥'[b-127])
        elif b >= 16 and b < 32:
            res.append('▮■□⁙⁘‖◀▶「」¥•、。゛゜'[b-16])
        else:
            res.append(chr(b))
    return ''.join(res)


@dataclass
class Reader:
    data: bytes
    _bitpos: int = 64

    def read(self, n: int) -> int:
        v = 0
        for i in range(n):
            v |= ((self.data[self._bitpos//8] >> (self._bitpos % 8)) & 1) << i
            self._bitpos += 1
        return v
