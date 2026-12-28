"""对照网表和独立装配记录，检查尺寸极值与电源、地引出记录覆盖情况。"""

import argparse
import csv
from decimal import Decimal
import json
from pathlib import Path
import sys

from check_pins import field, mapping, read_pins, unique_object


REQUIRED = {'edge': {'thickness', 'insertion'}, 'stack': {'spacing', 'engagement'}}


def keys(obj, required, label, optional=()):
    mapping(obj, label)
    missing = set(required) - obj.keys()
    extra = obj.keys() - set(required) - set(optional)
    if missing or extra:
        raise ValueError(f'{label} 缺少 {sorted(missing)}，未知字段 {sorted(extra)}')


def mm(value, label):
    # JSON 数值以十进制读取，避免临界尺寸因二进制浮点误差误报。
    if not isinstance(value, Decimal) or not value.is_finite() or value < 0:
        raise ValueError(f'{label} 需为非负有限毫米数')
    return value


def bounds(values, label):
    if not isinstance(values, list) or len(values) != 2:
        raise ValueError(f'{label} 需给出最小值和最大值')
    lo, hi = (mm(v, label) for v in values)
    if lo > hi:
        raise ValueError(f'{label} 上下限颠倒')
    return lo, hi


def margins(spec):
    kind = field(spec['kind'], 'kind')
    if kind not in REQUIRED:
        raise ValueError('kind 仅支持 edge 和 stack')
    fits = mapping(spec['fits'], 'fits')
    missing = REQUIRED[kind] - fits.keys()
    if missing:
        raise ValueError(f'缺少装配尺寸 {sorted(missing)}')
    for name, fit in fits.items():
        field(name, '尺寸名称')
        keys(fit, ('actual_mm', 'allowed_mm', 'source'), name)
        field(fit['source'], f'{name} 来源')
        lo, hi = bounds(fit['actual_mm'], name)
        lower, upper = bounds(fit['allowed_mm'], name)
        if name in REQUIRED[kind] and lo == 0:
            raise ValueError(f'{name} 的实际最小值不能为零')
        # 整个实际区间均需落入允许范围。只看中心值会漏报极限干涉。
        yield f'{name} 下限', lo - lower
        yield f'{name} 上限', upper - hi

    gaps = spec.get('gaps', [])
    if not isinstance(gaps, list):
        raise ValueError('gaps 需为列表')
    dims = ['space_min_mm', 'a_max_mm', 'b_max_mm', 'reserve_mm', 'required_mm']
    for gap in gaps:
        keys(gap, ['name', 'source', *dims], 'gaps')
        name = field(gap['name'], '局部净距名称')
        field(gap['source'], f'{name} 来源')
        space, a, b, reserve, required = (mm(gap[k], k) for k in dims)
        yield f'{name} 净距', space - a - b - reserve - required


def review(pins, spec):
    keys(spec, ('kind', 'ref', 'fits', 'rails', 'escapes'), '根节点', ('gaps',))
    ref = field(spec['ref'], 'ref')
    nets = {pin: net for (r, pin), net in pins.items() if r == ref}
    if not nets:
        raise ValueError(f'未找到位号 {ref}')
    rails = spec['rails']
    if not isinstance(rails, list) or not rails:
        raise ValueError('rails 需列出待检查的电源和地网')
    if len({field(n, 'rails') for n in rails}) != len(rails):
        raise ValueError('rails 中有重复网络')
    records = mapping(spec['escapes'], 'escapes')
    notes, problems = [], []
    for label, value in margins(spec):
        notes.append(f'{label}余量 {value} mm')
        if value < 0:
            problems.append(f'{label}超限 {-value} mm')
    if 'gaps' not in spec or not spec['gaps']:
        notes.append('未提供相向凸起数据，未核对局部净距')

    # 同一电源网可能有多个触点，按脚号取并集以发现遗漏及多余记录。
    expected = {p: n for p, n in nets.items() if n in rails}
    for rail in sorted(set(rails) - set(nets.values())):
        problems.append(f'{ref} 未找到声明的网络 {rail}')
    for pin in sorted(expected.keys() | records.keys()):
        field(pin, '引出脚号')
        label = f'{ref}.{pin}'
        if pin not in records:
            problems.append(f'{label} {expected[pin]} 缺少引出记录')
            continue
        entry = records[pin]
        keys(entry, ('route', 'net', 'evidence'), label, ('approval',))
        net = field(entry['net'], f'{label} 网名')
        route = field(entry['route'], f'{label} 引出方式')
        field(entry['evidence'], f'{label} 引出依据')
        if route not in ('via', 'copper', 'special'):
            raise ValueError(f'{label} 未知引出方式 {route}')
        if route == 'special':
            field(entry.get('approval'), f'{label} 特殊工艺批准依据')
        if expected.get(pin) != net:
            problems.append(f'{label} 引出记录 {net} 与网表 {nets.get(pin)!r} 或 rails 范围不符')
    notes.append(f'{ref} 涉及 {len(expected)} 个声明电源或地引脚，仅核对记录，未检查真实铜和实物插合')
    return notes, problems


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('board', type=Path, help='逐脚 CSV 或 JLCEDA .enet 2.0.0')
    parser.add_argument('spec', type=Path, help='独立的 JSON 装配与引出记录')
    args = parser.parse_args()
    try:
        with args.spec.open(encoding='utf-8-sig') as stream:
            spec = json.load(stream, object_pairs_hook=unique_object, parse_int=Decimal, parse_float=Decimal)
        notes, problems = review(read_pins(args.board), spec)
    except (OSError, ValueError, ArithmeticError, csv.Error) as exc:
        print(f'无法完成检查，{exc}', file=sys.stderr)
        return 2
    print(*notes, *problems, f'发现 {len(problems)} 项差异', sep='\n')
    return 1 if problems else 0


if __name__ == '__main__':
    sys.exit(main())
