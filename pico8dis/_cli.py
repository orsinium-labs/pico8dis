from pathlib import Path
import sys
from argparse import ArgumentParser
from typing import NoReturn, TextIO
from ._core import convert_flags_py, convert_map, convert_sprite, extract_data, decompress_lua, extract_flags, extract_map


def run(stdin: TextIO) -> int:
    parser = ArgumentParser()
    parser.add_argument('-o', '--output', default='game')
    args = parser.parse_args(sys.argv[1:])
    out = Path(args.output)

    js = stdin.read()
    if '_cartdat' in js:
        data = extract_data(js)
    else:
        data = js.encode(encoding='utf8')

    # A file path is given; extract only matching game component.
    if out.suffix == '.bin':
        out.write_bytes(data)
        return 0
    if out.suffix == '.lua':
        lua = decompress_lua(data)
        out.write_text(lua)
        return 0
    if out.suffix == '.png':
        with out.open('wb') as stream:
            convert_sprite(data, stream)
        return 0

    # A directory path is given; extract all game components.
    out.mkdir(exist_ok=True)
    lua = decompress_lua(data)
    (out / 'code.lua').write_text(lua)
    with (out / 'sprites.png').open('wb') as stream:
        convert_sprite(data, stream)
    with (out / 'map.png').open('wb') as stream:
        convert_map(data, stream)
    (out / 'data.bin').write_bytes(data)
    (out / 'map.bin').write_bytes(extract_map(data))
    (out / 'flags.bin').write_bytes(extract_flags(data))
    with (out / 'flags.py').open('w') as stream:
        convert_flags_py(data, stream)

    return 0


def entrypoint() -> NoReturn:
    sys.exit(run(sys.stdin))
