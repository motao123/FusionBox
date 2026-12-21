#!/usr/bin/env python3
"""Pure-stdlib QR Code encoder (Model 2, byte mode, versions 1-40) and renderers.

No third-party dependencies: Reed-Solomon over GF(256), block interleaving,
mask selection by penalty score, ANSI/ASCII terminal rendering and PNG output.
"""
import argparse
import json
import os
from pathlib import Path
import struct
import sys
import tempfile
import zlib

ECC_LEVELS = ('L', 'M', 'Q', 'H')
ECC_FORMAT_BITS = {'L': 1, 'M': 0, 'Q': 3, 'H': 2}
ECC_CODEWORDS_PER_BLOCK = {
    'L': (
        -1, 7, 10, 15, 20, 26, 18, 20, 24, 30, 18, 20, 24, 26, 30, 22, 24, 28, 30, 28, 28, 28, 28, 30, 30,
        26, 28, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30,
    ),
    'M': (
        -1, 10, 16, 26, 18, 24, 16, 18, 22, 22, 26, 30, 22, 22, 24, 24, 28, 28, 26, 26, 26, 26, 28, 28, 28,
        28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28, 28,
    ),
    'Q': (
        -1, 13, 22, 18, 26, 18, 24, 18, 22, 20, 24, 28, 26, 24, 20, 30, 24, 28, 28, 26, 30, 28, 30, 30, 30,
        30, 28, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30,
    ),
    'H': (
        -1, 17, 28, 22, 16, 22, 28, 26, 26, 24, 28, 24, 28, 22, 24, 24, 30, 28, 28, 26, 28, 30, 24, 30, 30,
        30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30, 30,
    ),
}
NUM_ERROR_CORRECTION_BLOCKS = {
    'L': (
        -1, 1, 1, 1, 1, 1, 2, 2, 2, 2, 4, 4, 4, 4, 4, 6, 6, 6, 6, 7, 8, 8, 9, 9, 10, 12, 12, 12, 13, 14, 15,
        16, 17, 18, 19, 19, 20, 21, 22, 24, 25,
    ),
    'M': (
        -1, 1, 1, 1, 2, 2, 4, 4, 4, 5, 5, 5, 8, 9, 9, 10, 10, 11, 13, 14, 16, 17, 17, 18, 20, 21, 23, 25,
        26, 28, 29, 31, 33, 35, 37, 38, 40, 43, 45, 47, 49,
    ),
    'Q': (
        -1, 1, 1, 2, 2, 4, 4, 6, 6, 8, 8, 8, 10, 12, 16, 12, 17, 16, 18, 21, 20, 23, 23, 25, 27, 29, 34, 34,
        35, 38, 40, 43, 45, 48, 51, 53, 56, 59, 62, 65, 68,
    ),
    'H': (
        -1, 1, 1, 2, 4, 4, 4, 5, 6, 8, 8, 11, 11, 16, 16, 18, 16, 19, 21, 25, 25, 25, 34, 30, 32, 35, 37, 40,
        42, 45, 48, 51, 54, 57, 60, 63, 66, 70, 74, 77, 81,
    ),
}
PENALTY_N1 = 3
PENALTY_N2 = 3
PENALTY_N3 = 40
PENALTY_N4 = 10


class QrTooLongError(ValueError):
    pass


def _gf_multiply(x, y):
    z = 0
    for i in range(7, -1, -1):
        z = (z << 1) ^ ((z >> 7) * 0x11D)
        z ^= ((y >> i) & 1) * x
    return z & 0xFF


def _rs_divisor(degree):
    result = [0] * (degree - 1) + [1]
    root = 1
    for _ in range(degree):
        for j in range(degree):
            result[j] = _gf_multiply(result[j], root)
            if j + 1 < degree:
                result[j] ^= result[j + 1]
        root = _gf_multiply(root, 0x02)
    return result


def _rs_remainder(data, divisor):
    result = [0] * len(divisor)
    for value in data:
        factor = value ^ result.pop(0)
        result.append(0)
        for index, coefficient in enumerate(divisor):
            result[index] ^= _gf_multiply(coefficient, factor)
    return result


def _raw_data_modules(version):
    result = (16 * version + 128) * version + 64
    if version >= 2:
        numalign = version // 7 + 2
        result -= (25 * numalign - 10) * numalign - 55
        if version >= 7:
            result -= 36
    return result


def data_codewords(version, ecc='M'):
    return (_raw_data_modules(version) // 8
            - ECC_CODEWORDS_PER_BLOCK[ecc][version] * NUM_ERROR_CORRECTION_BLOCKS[ecc][version])


def max_bytes(ecc='M'):
    return (data_codewords(40, ecc) * 8 - 4 - 16) // 8


def _alignment_positions(version):
    if version == 1:
        return []
    size = version * 4 + 17
    numalign = version // 7 + 2
    step = (version * 8 + numalign * 3 + 5) // (numalign * 4 - 4) * 2
    result = [size - 7 - i * step for i in range(numalign - 1)] + [6]
    return list(reversed(result))


MASK_FUNCTIONS = (
    lambda x, y: (x + y) % 2 == 0,
    lambda x, y: y % 2 == 0,
    lambda x, y: x % 3 == 0,
    lambda x, y: (x + y) % 3 == 0,
    lambda x, y: (x // 3 + y // 2) % 2 == 0,
    lambda x, y: (x * y) % 2 + (x * y) % 3 == 0,
    lambda x, y: ((x * y) % 2 + (x * y) % 3) % 2 == 0,
    lambda x, y: ((x + y) % 2 + (x * y) % 3) % 2 == 0,
)


class _Builder:
    def __init__(self, version, ecc):
        self.version = version
        self.ecc = ecc
        self.size = version * 4 + 17
        self.modules = [[0] * self.size for _ in range(self.size)]
        self.isfunc = [[False] * self.size for _ in range(self.size)]

    def set_func(self, x, y, dark):
        self.modules[y][x] = 1 if dark else 0
        self.isfunc[y][x] = True

    def draw_finder(self, x, y):
        for dy in range(-4, 5):
            for dx in range(-4, 5):
                xx, yy = x + dx, y + dy
                if 0 <= xx < self.size and 0 <= yy < self.size:
                    self.set_func(xx, yy, max(abs(dx), abs(dy)) not in (2, 4))

    def draw_alignment(self, x, y):
        for dy in range(-2, 3):
            for dx in range(-2, 3):
                self.set_func(x + dx, y + dy, max(abs(dx), abs(dy)) != 1)

    def draw_function_patterns(self):
        size = self.size
        for i in range(size):
            self.set_func(6, i, i % 2 == 0)
            self.set_func(i, 6, i % 2 == 0)
        self.draw_finder(3, 3)
        self.draw_finder(size - 4, 3)
        self.draw_finder(3, size - 4)
        positions = _alignment_positions(self.version)
        last = len(positions) - 1
        for i, x in enumerate(positions):
            for j, y in enumerate(positions):
                if (i, j) in ((0, 0), (0, last), (last, 0)):
                    continue
                self.draw_alignment(x, y)
        self.draw_format(0)
        self.draw_version()

    def draw_format(self, mask):
        data = (ECC_FORMAT_BITS[self.ecc] << 3) | mask
        rem = data
        for _ in range(10):
            rem = (rem << 1) ^ ((rem >> 9) * 0x537)
        bits = ((data << 10) | rem) ^ 0x5412
        for i in range(6):
            self.set_func(8, i, (bits >> i) & 1)
        self.set_func(8, 7, (bits >> 6) & 1)
        self.set_func(8, 8, (bits >> 7) & 1)
        self.set_func(7, 8, (bits >> 8) & 1)
        for i in range(9, 15):
            self.set_func(14 - i, 8, (bits >> i) & 1)
        for i in range(8):
            self.set_func(self.size - 1 - i, 8, (bits >> i) & 1)
        for i in range(8, 15):
            self.set_func(8, self.size - 15 + i, (bits >> i) & 1)
        self.set_func(8, self.size - 8, True)

    def draw_version(self):
        if self.version < 7:
            return
        rem = self.version
        for _ in range(12):
            rem = (rem << 1) ^ ((rem >> 11) * 0x1F25)
        bits = (self.version << 12) | rem
        for i in range(18):
            bit = (bits >> i) & 1
            a = self.size - 11 + i % 3
            b = i // 3
            self.set_func(a, b, bit)
            self.set_func(b, a, bit)

    def add_ecc_interleave(self, data):
        version = self.version
        numblocks = NUM_ERROR_CORRECTION_BLOCKS[self.ecc][version]
        blockecclen = ECC_CODEWORDS_PER_BLOCK[self.ecc][version]
        rawcodewords = _raw_data_modules(version) // 8
        numshortblocks = numblocks - rawcodewords % numblocks
        shortblocklen = rawcodewords // numblocks
        blocks = []
        divisor = _rs_divisor(blockecclen)
        offset = 0
        for i in range(numblocks):
            length = shortblocklen - blockecclen + (0 if i < numshortblocks else 1)
            dat = bytearray(data[offset:offset + length])
            offset += length
            ecc_bytes = _rs_remainder(dat, divisor)
            if i < numshortblocks:
                dat.append(0)
            blocks.append(bytes(dat) + bytes(ecc_bytes))
        if offset != len(data):
            raise ValueError('internal error: data split mismatch')
        result = bytearray()
        for i in range(len(blocks[0])):
            for j, block in enumerate(blocks):
                if i != shortblocklen - blockecclen or j >= numshortblocks:
                    result.append(block[i])
        return bytes(result)

    def draw_codewords(self, data):
        bit_index = 0
        size = self.size
        total_bits = len(data) * 8
        for right in range(size - 1, 0, -2):
            if right <= 6:
                right -= 1
            for vert in range(size):
                for j in range(2):
                    x = right - j
                    upward = ((right + 1) & 2) == 0
                    y = (size - 1 - vert) if upward else vert
                    if not self.isfunc[y][x] and bit_index < total_bits:
                        self.modules[y][x] = (data[bit_index >> 3] >> (7 - (bit_index & 7))) & 1
                        bit_index += 1

    def apply_mask(self, mask):
        fn = MASK_FUNCTIONS[mask]
        for y in range(self.size):
            row = self.modules[y]
            func_row = self.isfunc[y]
            for x in range(self.size):
                if not func_row[x] and fn(x, y):
                    row[x] ^= 1


def _add_history(length, history, size):
    if history[0] == 0:
        length += size
    history.insert(0, length)
    del history[7:]


def _count_finder_patterns(history):
    n = history[1]
    core = n > 0 and history[2] == history[4] == history[5] == n and history[3] == n * 3
    return (1 if (core and history[0] >= n * 4 and history[6] >= n) else 0) + \
        (1 if (core and history[6] >= n * 4 and history[0] >= n) else 0)


def _terminate_line(runcolor, runlength, history, size):
    if runcolor:
        _add_history(runlength, history, size)
        runlength = 0
    runlength += size
    _add_history(runlength, history, size)
    return _count_finder_patterns(history)


def _penalty_score(modules, size):
    result = 0
    for y in range(size):
        runcolor = 0
        runx = 0
        history = [0] * 7
        for x in range(size):
            cell = modules[y][x]
            if cell == runcolor:
                runx += 1
                if runx == 5:
                    result += PENALTY_N1
                elif runx > 5:
                    result += 1
            else:
                _add_history(runx, history, size)
                if runcolor == 0:
                    result += _count_finder_patterns(history) * PENALTY_N3
                runcolor = cell
                runx = 1
        result += _terminate_line(runcolor, runx, history, size) * PENALTY_N3
    for x in range(size):
        runcolor = 0
        runy = 0
        history = [0] * 7
        for y in range(size):
            cell = modules[y][x]
            if cell == runcolor:
                runy += 1
                if runy == 5:
                    result += PENALTY_N1
                elif runy > 5:
                    result += 1
            else:
                _add_history(runy, history, size)
                if runcolor == 0:
                    result += _count_finder_patterns(history) * PENALTY_N3
                runcolor = cell
                runy = 1
        result += _terminate_line(runcolor, runy, history, size) * PENALTY_N3
    for y in range(size - 1):
        row_top = modules[y]
        row_bottom = modules[y + 1]
        for x in range(size - 1):
            cell = row_top[x]
            if cell == row_top[x + 1] == row_bottom[x] == row_bottom[x + 1]:
                result += PENALTY_N2
    dark = sum(sum(row) for row in modules)
    total = size * size
    k = (abs(dark * 20 - total * 10) + total - 1) // total - 1
    result += k * PENALTY_N4
    return result


def encode(data, ecc='M', mask=None):
    """Encode text/bytes into a QR Code matrix; returns a dict with matrix/version/ecc/mask/size."""
    if ecc not in ECC_LEVELS:
        raise ValueError('unsupported ECC level: ' + str(ecc))
    if isinstance(data, str):
        data = data.encode('utf-8')
    data = bytes(data)
    version = None
    for candidate in range(1, 41):
        countbits = 8 if candidate <= 9 else 16
        needed = 4 + countbits + 8 * len(data)
        if needed <= data_codewords(candidate, ecc) * 8:
            version = candidate
            break
    if version is None:
        raise QrTooLongError('content too long for a QR code (%d bytes; max %d bytes at ECC %s)'
                             % (len(data), max_bytes(ecc), ecc))
    capacity_bits = data_codewords(version, ecc) * 8
    bits = []

    def append_bits(value, length):
        for i in range(length - 1, -1, -1):
            bits.append((value >> i) & 1)

    append_bits(0x4, 4)
    append_bits(len(data), 8 if version <= 9 else 16)
    for byte in data:
        append_bits(byte, 8)
    append_bits(0, min(4, capacity_bits - len(bits)))
    while len(bits) % 8:
        bits.append(0)
    pad = 0xEC
    while len(bits) < capacity_bits:
        append_bits(pad, 8)
        pad = 0x11 if pad == 0xEC else 0xEC
    data_cw = bytearray()
    for i in range(0, len(bits), 8):
        value = 0
        for j in range(8):
            value = (value << 1) | bits[i + j]
        data_cw.append(value)
    builder = _Builder(version, ecc)
    builder.draw_function_patterns()
    all_codewords = builder.add_ecc_interleave(data_cw)
    builder.draw_codewords(all_codewords)
    chosen = mask
    if chosen is None:
        best_penalty = None
        chosen = 0
        for candidate in range(8):
            builder.apply_mask(candidate)
            builder.draw_format(candidate)
            penalty = _penalty_score(builder.modules, builder.size)
            if best_penalty is None or penalty < best_penalty:
                best_penalty = penalty
                chosen = candidate
            builder.apply_mask(candidate)
    if mask is not None and not 0 <= mask <= 7:
        raise ValueError('mask must be between 0 and 7')
    builder.apply_mask(chosen)
    builder.draw_format(chosen)
    matrix = [[int(cell) for cell in row] for row in builder.modules]
    return {'matrix': matrix, 'version': version, 'ecc': ecc, 'mask': chosen, 'size': builder.size}


def _padded(matrix, border=4):
    if border < 0:
        raise ValueError('border must be non-negative')
    n = len(matrix)
    total = n + border * 2
    grid = [[0] * total for _ in range(total)]
    for y in range(n):
        row = matrix[y]
        target = grid[y + border]
        for x in range(n):
            target[x + border] = 1 if row[x] else 0
    return grid


def render_ascii(matrix, border=4):
    grid = _padded(matrix, border)
    return '\n'.join(''.join('##' if cell else '  ' for cell in row) for row in grid)


def render_ansi(matrix, border=4):
    grid = _padded(matrix, border)
    if len(grid) % 2:
        grid.append([0] * len(grid[0]))
    lines = []
    for y in range(0, len(grid), 2):
        top = grid[y]
        bottom = grid[y + 1]
        chars = []
        for x in range(len(top)):
            t = top[x]
            b = bottom[x]
            if t and b:
                chars.append('█')
            elif t:
                chars.append('▀')
            elif b:
                chars.append('▄')
            else:
                chars.append(' ')
        lines.append(''.join(chars))
    return '\x1b[30;47m' + '\n'.join(lines) + '\x1b[0m'


def render_terminal(matrix, ascii_mode=False, border=4):
    return render_ascii(matrix, border) if ascii_mode else render_ansi(matrix, border)


def png_bytes(matrix, scale=8, border=4):
    if type(scale) is not int or not 1 <= scale <= 64:
        raise ValueError('scale must be between 1 and 64')
    grid = _padded(matrix, border)
    size = len(grid) * scale
    raw = bytearray()
    for row in grid:
        line = bytearray([0])
        for cell in row:
            line.extend((b'\x00' if cell else b'\xff') * scale)
        for _ in range(scale):
            raw.extend(line)

    def chunk(tag, data):
        return struct.pack('>I', len(data)) + tag + data + struct.pack('>I', zlib.crc32(tag + data) & 0xFFFFFFFF)

    return (b'\x89PNG\r\n\x1a\n'
            + chunk(b'IHDR', struct.pack('>IIBBBBB', size, size, 8, 0, 0, 0, 0))
            + chunk(b'IDAT', zlib.compress(bytes(raw), 9))
            + chunk(b'IEND', b''))


def write_png(matrix, path, scale=8, border=4):
    payload = png_bytes(matrix, scale=scale, border=border)
    target = Path(path)
    if not target.parent.is_dir():
        raise OSError('parent directory does not exist: %s' % target.parent)
    fd, temp = tempfile.mkstemp(prefix='.fbtmp-', dir=str(target.parent))
    try:
        with os.fdopen(fd, 'wb') as stream:
            stream.write(payload)
        os.chmod(temp, 0o600)
        os.replace(temp, target)
    except BaseException:
        try:
            os.unlink(temp)
        except OSError:
            pass
        raise


def qr_info(result, ascii_lines=True, png_path=None):
    matrix = result['matrix']
    info = {'version': result['version'], 'ecc': result['ecc'], 'mask': result['mask'],
            'size': result['size'], 'png': png_path}
    if ascii_lines:
        info['ascii'] = render_ascii(matrix).splitlines()
    return info


def build_qr(text, ecc='M', ascii_mode=False, png=None):
    """Encode text, optionally write PNG, return (result, info) for callers (CLIs/tests)."""
    result = encode(text, ecc=ecc)
    if png:
        write_png(result['matrix'], png)
    return result, qr_info(result, ascii_lines=True, png_path=png)


def main(argv=None):
    parser = argparse.ArgumentParser(prog='fusionbox qr')
    parser.add_argument('text', nargs='?', help='Text to encode (omit with --stdin)')
    parser.add_argument('--stdin', action='store_true', help='Read text from standard input')
    parser.add_argument('--ecc', choices=ECC_LEVELS, default='M', help='Error correction level (default: M)')
    parser.add_argument('--ascii', action='store_true', help='Render with plain ASCII characters')
    parser.add_argument('--png', default=None, help='Also write a PNG file (0600)')
    parser.add_argument('--scale', type=int, default=8, help='PNG pixels per module (1-64, default: 8)')
    parser.add_argument('--json', action='store_true', help='Machine-readable JSON output (includes ASCII matrix)')
    parser.add_argument('--no-terminal', action='store_true', help='Do not print the terminal QR')
    args = parser.parse_args(argv)
    if args.stdin and args.text is not None:
        print('Error: --stdin cannot be combined with positional text', file=sys.stderr)
        return 2
    if not args.stdin and args.text is None:
        print('Error: provide TEXT or --stdin', file=sys.stderr)
        return 2
    if args.scale < 1 or args.scale > 64:
        print('Error: --scale must be between 1 and 64', file=sys.stderr)
        return 2
    text = sys.stdin.read() if args.stdin else args.text
    try:
        result = encode(text, ecc=args.ecc)
    except QrTooLongError as error:
        print('Error: ' + str(error), file=sys.stderr)
        return 1
    if args.png:
        try:
            write_png(result['matrix'], args.png, scale=args.scale)
        except (OSError, ValueError) as error:
            print('Error: ' + str(error), file=sys.stderr)
            return 1
    if args.json:
        payload = {'schema_version': 1, 'tool': 'fusionbox', 'action': 'qr',
                   'text_bytes': len(text.encode('utf-8')), 'version': result['version'],
                   'ecc': result['ecc'], 'mask': result['mask'], 'size': result['size'],
                   'ascii': render_ascii(result['matrix']).splitlines(), 'png': args.png}
        print(json.dumps(payload, ensure_ascii=False, sort_keys=True))
        return 0
    if not args.no_terminal:
        print(render_terminal(result['matrix'], ascii_mode=args.ascii))
    return 0


if __name__ == '__main__':
    sys.exit(main())
