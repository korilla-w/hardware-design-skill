"""只读筛查嘉立创快照中双焊盘贴片阻容之间及触及焊盘的普通过孔。"""

import argparse
import json
import math
import re
from pathlib import Path
import sys

from check_pins import field, mapping, unique_object


MIL_MM = 0.0254


def read_snapshot(path):
    with path.open(encoding='utf-8-sig') as stream:
        return mapping(json.load(stream, object_pairs_hook=unique_object), path.name)


def numbers(*values):
    if any(type(value) not in (int, float) or not math.isfinite(value) for value in values):
        raise ValueError('坐标、旋转角和尺寸必须是有限数值')


def check_vias(holes):
    if not isinstance(holes, list):
        raise ValueError('缺少过孔数组 holes')
    for row in holes:
        if not isinstance(row, list) or len(row) < 5:
            raise ValueError('过孔记录字段不足')
        net, x, y, drill, diameter = row[:5]
        field(net, '过孔网络', allow_empty=True)
        numbers(x, y, drill, diameter)
        if not 0 < drill < diameter:
            raise ValueError('需满足 0 < 钻孔直径 < 过孔外径')


def pad_distance(pad, x, y):
    # 将过孔中心旋转回焊盘局部坐标，以矩形的真实半宽、半高求边距。
    _, px, py, _, _, angle, shape = pad[:7]
    radians = math.radians(angle)
    c, s = math.cos(radians), math.sin(radians)
    u = abs((x - px) * c + (y - py) * s)
    v = abs((y - py) * c - (x - px) * s)
    return math.hypot(max(0, u - shape[1] / 2), max(0, v - shape[2] / 2))


def inspect_pair(ref, pads, holes):
    first, second = pads
    dx, dy = second[1] - first[1], second[2] - first[2]
    length = math.hypot(dx, dy)
    if not length:
        raise ValueError(f'{ref} 两焊盘中心重合')
    # 以两焊盘连心线为纵轴。横向取两矩形在法线方向较大的投影半宽，
    # 仅作为疑似本体下孔位的筛查范围，真实本体和装配边界另查厂图。
    ux, uy = dx / length, dy / length
    axis = math.atan2(dy, dx)
    half_span = 0
    for pad in pads:
        angle = math.radians(pad[5]) - axis
        width, height = pad[6][1:3]
        half_span = max(half_span, (abs(width * math.sin(angle)) + abs(height * math.cos(angle))) / 2)
    findings = 0
    for hole in holes:
        net, x, y, drill, diameter = hole[:5]
        distances = [pad_distance(pad, x, y) for pad in pads]
        offset_x, offset_y = x - first[1], y - first[2]
        along = offset_x * ux + offset_y * uy
        across = abs(offset_y * ux - offset_x * uy)
        # 边界接触也需复核，微小容差仅吸收旋转带来的舍入误差。
        nearest = min(distances)
        if nearest <= drill / 2 + 1e-9:
            kind = '钻孔触及焊盘'
        elif nearest <= diameter / 2 + 1e-9:
            kind = '孔环触及焊盘'
        elif 0 <= along <= length and across <= half_span + 1e-9:
            kind = '两焊盘之间'
        else:
            continue
        gaps = []
        for pad, distance in zip(pads, distances):
            gap = max(0, distance - diameter / 2) * MIL_MM
            gaps.append(f'{ref}.{pad[0]}({pad[3] or "无网"}) {gap:.4f} mm')
        layer = '顶层' if first[4] == 1 else '底层'
        print(f'{ref} {layer} {kind}  {net or "无网"}  XY ({x:.4f}, {y:.4f}) mil  '
              f'孔环至焊盘铜边 {"，".join(gaps)}')
        findings += 1
    return findings


def review(pins, holes, all_pairs):
    check_vias(holes)
    checked = findings = 0
    for ref, pads in pins.items():
        field(ref, '位号')
        # 默认按常用阻容位号筛查，避免把 CN 等连接器或保护器件误当作阻容。
        if not all_pairs and not re.match(r'(?:Rf?|C)[0-9]', ref, re.IGNORECASE):
            continue
        if not isinstance(pads, list):
            raise ValueError(f'{ref} 的引脚应为数组')
        if len(pads) != 2:
            continue
        if any(not isinstance(pad, list) or len(pad) < 8 for pad in pads):
            raise ValueError(f'{ref} 引脚记录不完整')
        if all(pad[4] == 12 for pad in pads):
            continue
        if pads[0][4] not in (1, 2) or pads[0][4] != pads[1][4] or any(p[7] is not None for p in pads):
            raise ValueError(f'{ref} 贴片焊盘层别不受支持')
        for pin, x, y, net, _, rotation, shape, *_ in pads:
            field(pin, '脚号')
            field(net, '焊盘网络', allow_empty=True)
            if not isinstance(shape, list) or len(shape) < 3 or shape[0] != 'RECT' or any(shape[3:]):
                raise ValueError(f'{ref}.{pin} 需用实际轮廓另查，此工具只支持直角矩形')
            numbers(x, y, rotation, shape[1], shape[2])
            if min(shape[1:3]) <= 0:
                raise ValueError(f'{ref}.{pin} 焊盘尺寸需为正数')
        checked += 1
        findings += inspect_pair(ref, pads, holes)
    if not checked:
        raise ValueError('缺少可检查的同面双矩形贴片器件')
    print(f'已查 {checked} 件、{len(holes)} 个过孔，候选 {findings} 处。按快照几何初筛，需核对实际本体和制造层。')
    return 1 if findings else 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('prefix', help='同版 .pins.json 和 .cu.json 的公共路径前缀，坐标及长度单位 mil')
    parser.add_argument('--all-pairs', action='store_true', help='扩展检查其他位号的同面双矩形贴片器件')
    args = parser.parse_args()
    try:
        pins = read_snapshot(Path(args.prefix + '.pins.json'))
        copper = read_snapshot(Path(args.prefix + '.cu.json'))
        return review(pins, copper.get('holes'), args.all_pairs)
    except (OSError, ValueError, ArithmeticError) as exc:
        print(f'无法完成筛查，{exc}', file=sys.stderr)
        return 2


if __name__ == '__main__':
    sys.exit(main())
