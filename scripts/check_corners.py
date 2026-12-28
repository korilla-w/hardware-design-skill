"""只读筛查 PCB 直线走线的方向、转角、分支和共线回折。"""

import argparse
from collections import Counter, defaultdict
from dataclasses import dataclass
from itertools import product
import math
from pathlib import Path
import sys

from check_pins import field
from check_vias import MIL_MM, numbers, read_snapshot
from design_calc import trace_projection


# 只吸收坐标导出舍入。与线宽、焊盘大小、制造公差无关。
XY_EPS = 0.0002  # mm
ANGLE_EPS = 0.01  # 度


@dataclass(frozen=True)
class Segment:
    label: str
    start: tuple
    end: tuple
    width: float
    angle: float

    @property
    def xy(self):
        return self.start + self.end


def load_board(path, plan):
    data = read_snapshot(path)
    line_key, via_key, scale = ('wires', 'vias', 1) if plan else ('lines', 'holes', MIL_MM)
    lines = data.get(line_key)
    if not isinstance(lines, list) or not lines:
        raise ValueError(f'缺少非空直线数组 {line_key}')
    groups = defaultdict(list)
    ids = set()
    for index, row in enumerate(lines):
        label = f'{line_key}[{index}]'
        if not isinstance(row, list) or len(row) < 7:
            raise ValueError(f'{label} 缺少网络、层、端点或线宽')
        net, layer, x, y, u, v, width = row[:7]
        field(net, f'{label} 网络')
        numbers(x, y, u, v, width)
        if type(layer) is not int or layer <= 0 or width <= 0:
            raise ValueError(f'{label} 层号须为正整数，线宽须为正数')
        if not plan and layer not in (1, 2) and not 15 <= layer <= 46:
            raise ValueError(f'{label} 层 {layer} 不是支持的嘉立创铜层')
        if not plan and len(row) >= 9:
            label = field(row[8], f'{label} 图元 ID')
            if label in ids:
                raise ValueError(f'走线图元 ID 重复 {label}')
            ids.add(label)
        start, end = (x * scale, y * scale), (u * scale, v * scale)
        length = math.dist(start, end)
        if not math.isfinite(length) or length <= XY_EPS:
            raise ValueError(f'{label} 线段长度无效或小于等于坐标合并容差')
        angle = math.degrees(math.atan2(end[1] - start[1], end[0] - start[0])) % 360
        groups[net, layer].append(Segment(label, start, end, width * scale, angle))

    vias = defaultdict(list)
    rows = data.get(via_key, [])
    if not isinstance(rows, list):
        raise ValueError(f'{via_key} 应为数组')
    for index, row in enumerate(rows):
        if not isinstance(row, list) or len(row) < 3:
            raise ValueError(f'{via_key}[{index}] 缺少网络或孔心坐标')
        net, x, y = row[:3]
        field(net, '过孔网络', allow_empty=True)
        numbers(x, y)
        vias[net].append((x * scale, y * scale))
    return groups, vias


def grid_key(point):
    return tuple(math.floor(value / XY_EPS) for value in point)


def node_at(nodes, point):
    # 邻格也要找，避免同一个交点因舍入落在网格线两侧而拆成两个弯。
    x, y = grid_key(point)
    for dx, dy in product((-1, 0, 1), repeat=2):
        for node in nodes.get((x + dx, y + dy), ()):
            if math.dist(node[0], point) <= XY_EPS:
                return node
    node = (point, set())
    nodes[x, y].append(node)
    return node


def nearby_pairs(segments):
    # 按 X 扫描，包围框计入圆头铜宽，保留中心线未接上但铜边相触的候选。
    active = []
    def left(s):
        return min(s.start[0], s.end[0]) - s.width / 2

    for line in sorted(segments, key=left):
        x_min = left(line) - XY_EPS
        active = [s for s in active if max(s.start[0], s.end[0]) + s.width / 2 >= x_min]
        low, high = sorted((line.start[1], line.end[1]))
        for other in active:
            bottom, top = sorted((other.start[1], other.end[1]))
            margin = (line.width + other.width) / 2 + XY_EPS
            if top >= low - margin and bottom <= high + margin:
                yield other, line
        active.append(line)


def intersections(a, b):
    """返回同层两线的接点及共线重叠长度。仅比较端点会漏掉 T 形和中段交叉。"""
    length, (ux, uy), projections = trace_projection(a.xy, b.xy)
    (s0, h0), (s1, h1) = projections
    if max(abs(h0), abs(h1)) <= XY_EPS:
        lo = max(0, min(s0, s1))
        hi = min(length, max(s0, s1))
        if hi - lo > XY_EPS:
            return [p for p, s in zip((a.start, a.end, b.start, b.end), (0, length, s0, s1))
                    if lo - XY_EPS <= s <= hi + XY_EPS], hi - lo

    other_length, _, reverse = trace_projection(b.xy, a.xy)
    points = []
    for line, limit, offsets in ((b, length, projections), (a, other_length, reverse)):
        for point, (along, normal) in zip((line.start, line.end), offsets):
            if math.hypot(normal, max(0, -along, along - limit)) <= XY_EPS:
                points.append(point)
    if not points and h0 * h1 < 0:
        along = s0 + (s1 - s0) * h0 / (h0 - h1)
        if 0 < along < length:
            points.append((a.start[0] + along * ux, a.start[1] + along * uy))
    return points, 0


def near_ends(a, b):
    # 仅把未接入其他线段的近接端点列为目检提示，不能凭线宽合并两个节点。
    for p, alpha in ((a.start, a.angle), (a.end, a.angle + 180)):
        for q, beta in ((b.start, b.angle), (b.end, b.angle + 180)):
            distance = math.dist(p, q)
            if XY_EPS < distance <= (a.width + b.width) / 2:
                angle = abs(math.remainder(alpha - beta, 360))
                if angle <= 90 + ANGLE_EPS:
                    yield p, q, distance, angle


def classify(point, segments):
    # 射线一律从接点向外。端点贡献一条，穿过接点的线贡献相反两条。
    # 保留方向正负才能区分 135° 内角与 45° 尖角，线段保存顺序无关。
    rays = []
    for line in segments:
        if math.dist(point, line.start) > XY_EPS:
            rays.append((line.angle + 180) % 360)
        if math.dist(point, line.end) > XY_EPS:
            rays.append(line.angle)
    if len(rays) < 2:
        raise ValueError('接点附近有无法区分方向的极短线段')
    rays.sort()
    gaps = [end - start for start, end in zip(rays, rays[1:] + [rays[0] + 360])
            if end - start > ANGLE_EPS]
    angle = min(gaps)
    if angle < 90 - ANGLE_EPS:
        return '锐角', angle
    if len(gaps) > 2:
        return '分支或交叉', angle
    if abs(angle - 90) <= ANGLE_EPS:
        return '直角转弯', angle
    if abs(angle - 135) <= ANGLE_EPS:
        return '正常转弯', angle
    return '直通或其他', angle


def xy(point):
    return f'({point[0]:.5f}, {point[1]:.5f}) mm'


def review(groups, vias):
    counts = Counter()
    for (net, layer), segments in sorted(groups.items()):
        nodes = defaultdict(list)
        joined = set()
        near = []
        location = f'{net} 层 {layer}'
        for line in segments:
            if abs(math.remainder(line.angle, 45)) > ANGLE_EPS:
                counts['非八方向'] += 1
                print(f'{location} 非八方向 {line.angle:.4f}°  XY {xy(line.start)} → {xy(line.end)}  {line.label}')
        for a, b in nearby_pairs(segments):
            points, overlap = intersections(a, b)
            if overlap:
                counts['共线重叠'] += 1
                print(f'{location} 共线重叠 {overlap:.5f} mm  XY {xy(points[0])}  {a.label} / {b.label}')
            if not points:
                for p, q, distance, angle in near_ends(a, b):
                    near.append((p, q, distance, angle, a.label, b.label))
            for point in points:
                _, incident = node_at(nodes, point)
                incident.update((a, b))
                joined.add(point)
        for p, q, distance, angle, label_a, label_b in near:
            if p not in joined and q not in joined:
                counts['端点近接'] += 1
                print(f'{location} 端点近接提示  XY {xy(p)} / {xy(q)}  中心距 {distance:.5f} mm  '
                      f'外向夹角 {angle:.2f}°  {label_a} / {label_b}，叠看实际铜形')
        for bucket in nodes.values():
            for point, incident in bucket:
                kind, angle = classify(point, incident)
                counts[kind] += 1
                if kind in ('锐角', '直角转弯'):
                    at_via = any(math.dist(point, p) <= XY_EPS for p in vias[net])
                    labels = ' / '.join(sorted(s.label for s in incident))
                    via_info = ' 同网孔心' if at_via else ''
                    print(f'{location} {kind} {angle:.2f}°  XY {xy(point)}{via_info}  {labels}')
    print(f'已查 {sum(map(len, groups.values()))} 段直线，正常转弯 {counts["正常转弯"]}，'
          f'分支或交叉 {counts["分支或交叉"]}，锐角 {counts["锐角"]}，直角转弯 {counts["直角转弯"]}，'
          f'非八方向 {counts["非八方向"]}，共线重叠 {counts["共线重叠"]}，另有端点近接提示 {counts["端点近接"]}')
    return int(any(counts[key] for key in ('锐角', '直角转弯', '非八方向', '共线重叠')))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('path', type=Path, help='同版 .cu.json 或其路径前缀，单位 mil')
    parser.add_argument('--plan', action='store_true', help='读取试排 JSON 的 wires、vias，单位 mm')
    args = parser.parse_args()
    path = args.path
    if not args.plan and not path.name.endswith('.cu.json'):
        path = Path(str(path) + '.cu.json')
    try:
        return review(*load_board(path, args.plan))
    except (OSError, ValueError, ArithmeticError) as exc:
        print(f'无法完成转角筛查，{exc}', file=sys.stderr)
        return 2


if __name__ == '__main__':
    sys.exit(main())
