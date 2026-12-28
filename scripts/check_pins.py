"""离线核对原理图逐脚网络和两侧连接器定义。仅从本地文件读取数据。"""

import argparse
import csv
import json
import sys
from pathlib import Path


def field(value, label, *, allow_empty=False):
    # 保留前导零、大小写和字母脚号。不做可能掩盖差异的隐式转换。
    if not isinstance(value, str) or (not value and not allow_empty):
        raise ValueError(f"{label} 缺失或不是有效字符串")
    if value != value.strip() or any(ord(char) < 32 for char in value):
        raise ValueError(f"{label} 含首尾空白或控制字符")
    return value


def mapping(value, label):
    if not isinstance(value, dict):
        raise ValueError(f"{label} 应为对象")
    return value


def unique_object(pairs):
    # 常规 JSON 解析会静默覆盖重名键，可能恰好丢掉重复引脚。
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"JSON 重复键 {key!r}")
        result[key] = value
    return result


def csv_rows(stream, columns):
    rows = csv.reader(stream, strict=True)
    if next(rows, []) != columns:
        raise ValueError(f"表头应为 {','.join(columns)}")
    for row in rows:
        if len(row) != len(columns):
            raise ValueError(f"CSV 第 {rows.line_num} 行列数有误")
        yield tuple(field(v, k, allow_empty=k.startswith('net')) for k, v in zip(columns, row))


def enet_rows(stream):
    doc = mapping(json.load(stream, object_pairs_hook=unique_object), '根节点')
    if doc.get('version') != '2.0.0':
        raise ValueError('仅支持 JLCEDA .enet 2.0.0，其他格式请核对后导出 CSV')
    for uid, obj in mapping(doc.get('components'), 'components').items():
        part = mapping(obj, uid)
        props = mapping(part.get('props'), f'{uid}.props')
        ref = field(props.get('Designator'), f'{uid}.Designator')
        pins = mapping(part.get('pinInfoMap'), f'{ref}.pinInfoMap')
        for key, info in pins.items():
            pin = mapping(info, f'{ref}.{key}')
            number = field(pin.get('number', key), f'{ref} 引脚号')
            if key != number:
                raise ValueError(f'{ref} 脚号 {number!r} 与键 {key!r} 不符')
            yield ref, number, field(pin.get('net'), f'{ref}.{number}.net', allow_empty=True)


def read_pins(path):
    pins = {}
    with path.open(encoding='utf-8-sig', newline='') as stream:
        if path.suffix.lower() == '.csv':
            rows = csv_rows(stream, ['ref', 'pin', 'net'])
        elif path.suffix.lower() == '.enet':
            rows = enet_rows(stream)
        else:
            raise ValueError('网表应为 .csv 或 .enet')
        for ref, number, net in rows:
            if (ref, number) in pins:
                raise ValueError(f'{path.name} 中 {ref}.{number} 重复，请核实多分部或层级位号')
            pins[ref, number] = net
    if not pins:
        raise ValueError(f'{path.name} 未找到引脚，无法判断')
    return pins


def display(net):
    if net is None:
        return '[引脚不存在]'
    return repr(net) if net else '[无网名]'


def diff(before, after):
    # 对并集做比较，避免只检查共有脚而漏报新增或删除。
    keys = before.keys() | after.keys()
    changes = []
    for key in sorted(keys):
        left, right = before.get(key), after.get(key)
        if left != right:
            changes.append(f'{key[0]}.{key[1]}  {display(left)} -> {display(right)}')
    return f'逐脚网名比较，共 {len(keys)} 个引脚', changes


def mate(a, ref_a, b, ref_b, path):
    # 对接表来自独立的配对件图纸和接口定义。两侧可有不同的脚号和网名。
    expected = [{}, {}]
    with path.open(encoding='utf-8-sig', newline='') as stream:
        for pa, na, pb, nb in csv_rows(stream, ['pin_a', 'net_a', 'pin_b', 'net_b']):
            for side, pin, net in [(0, pa, na), (1, pb, nb)]:
                if pin in expected[side]:
                    raise ValueError(f'配对表 {"AB"[side]} 侧重复引脚 {pin}')
                expected[side][pin] = net
    if not expected[0]:
        raise ValueError('配对表为空')
    changes = []
    for side, ref, pins, spec in [('A', ref_a, a, expected[0]), ('B', ref_b, b, expected[1])]:
        actual = {p: n for (r, p), n in pins.items() if r == ref}
        if not actual:
            raise ValueError(f'{side} 侧未找到位号 {ref}')
        for pin in sorted(actual.keys() | spec.keys()):
            label = f'{side}/{ref}.{pin}'
            if pin not in spec:
                changes.append(f'{label} 未列入配对表，实际 {display(actual[pin])}')
            elif actual.get(pin) != spec[pin]:
                changes.append(f'{label} 预期 {display(spec[pin])}，实际 {display(actual.get(pin))}')
    return f'两侧网名对照，共 {len(expected[0])} 对声明的触点', changes


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest='mode', required=True)
    compare = modes.add_parser('diff', help='按位号和脚号比对两份网表')
    compare.add_argument('before', type=Path)
    compare.add_argument('after', type=Path)
    pair = modes.add_parser('mate', help='按独立配对表检查两个连接器')
    pair.add_argument('board_a', type=Path)
    pair.add_argument('ref_a')
    pair.add_argument('board_b', type=Path)
    pair.add_argument('ref_b')
    pair.add_argument('pairs', type=Path)
    args = parser.parse_args()
    try:
        if args.mode == 'diff':
            result = diff(read_pins(args.before), read_pins(args.after))
        else:
            result = mate(read_pins(args.board_a), args.ref_a, read_pins(args.board_b),
                          args.ref_b, args.pairs)
    except (OSError, ValueError, csv.Error) as error:
        print(f'无法完成检查，{error}', file=sys.stderr)
        return 2
    scope, changes = result
    print(f'{scope}，发现 {len(changes)} 项差异')
    for change in changes:
        print(change)
    return 1 if changes else 0


if __name__ == '__main__':
    sys.exit(main())
