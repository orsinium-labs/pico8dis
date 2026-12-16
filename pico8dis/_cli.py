from pathlib import Path
import sys
from argparse import ArgumentParser
from typing import NoReturn, TextIO
from . import _core as core


def run(stdin: TextIO) -> int:
    parser = ArgumentParser()
    parser.add_argument('-o', '--output', default='game')
    args = parser.parse_args(sys.argv[1:])
    out = Path(args.output)

    js = stdin.read()
    if '_cartdat' in js:
        data = core.extract_data(js)
    else:
        data = js.encode(encoding='utf8')

    # A file path is given; extract only matching game component.
    if out.suffix == '.bin':
        out.write_bytes(data)
        return 0
    if out.suffix == '.lua':
        lua = core.decompress_lua(data)
        out.write_text(lua)
        return 0
    if out.suffix == '.png':
        with out.open('wb') as stream:
            core.convert_sprite(data, stream)
        return 0

    # A directory path is given; extract all game components.
    out.mkdir(exist_ok=True)

    lua = core.decompress_lua(data)
    (out / 'code.lua').write_text(lua)

    with (out / 'sprites.png').open('wb') as stream:
        core.convert_sprite(data, stream)
    for flag in range(8):
        with (out / f'flag-{flag}.png').open('wb') as stream:
            core.convert_sprite(data, stream, flag=flag)

    (out / 'data.bin').write_bytes(data)
    (out / 'flags.bin').write_bytes(core.extract_flags(data))
    with (out / 'flags.py').open('w') as stream:
        core.convert_flags_py(data, stream)

    with (out / 'map.png').open('wb') as stream:
        core.convert_map_png(data, stream)
    (out / 'map.tiled-project').write_text((core.ROOT / 'project_template.json').read_text())
    (out / 'sprites.tsx').write_text((core.ROOT / 'sprites_template.xml').read_text())
    (out / 'map.tmx').write_text(core.extract_map_tiled(data))
    (out / 'map.bin').write_bytes(core.extract_map(data))

    return 0


def entrypoint() -> NoReturn:
    sys.exit(run(sys.stdin))
