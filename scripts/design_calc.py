"""硬件参数初算。单位见各参数后缀，输出只覆盖所列模型和输入条件。"""

import argparse
from decimal import Decimal, InvalidOperation
import math
import sys


def finite(text):
    value = float(text)
    if not math.isfinite(value):
        raise argparse.ArgumentTypeError('需为有限数值')
    return value


def positive(text):
    value = finite(text)
    if value <= 0:
        raise argparse.ArgumentTypeError('需大于零')
    return value


def tolerance(text):
    value = finite(text)
    if not 0 <= value < 100:
        raise argparse.ArgumentTypeError('百分比应在 0 至 100 之间，不含 100')
    return value / 100


def rc(args):
    # 无负载的一阶低通，按两路元件偏差方向相反求相位失配上界。
    tau = args.r_ohm * args.c_nf * 1e-9
    lo = tau * (1 - args.r_pct) * (1 - args.c_pct)
    hi = tau * (1 + args.r_pct) * (1 + args.c_pct)
    print(f'理想一阶 RC 低通，标称截止频率 {1 / (math.tau * tau):.7g} Hz')
    for hz in args.hz:
        w = math.tau * hz
        gain = 1 / math.hypot(1, w * tau)
        phase = -math.degrees(math.atan(w * tau))
        skew = math.degrees(math.atan(w * hi) - math.atan(w * lo))
        print(f'{hz:g} Hz  幅值比 {gain:.8g}  相位 {phase:.7g}°  通道最大相差 {skew:.7g}°')
        if args.gain_bounds:
            # 同一频率下，时间常数越大幅值越小。通带看下限，阻带看上限。
            gain_min = 1 / math.hypot(1, w * hi)
            gain_max = 1 / math.hypot(1, w * lo)
            print(f'  容差幅值比 {gain_min:.8g} 至 {gain_max:.8g}')
    return 0


def i2c(args):
    if not 0 <= args.vol_v < args.vcc_v:
        raise ValueError('需满足 0 ≤ VOL < VCC')
    # 确保最弱器件可拉低，同时满足无源上拉 30% 至 70% 的上升时间。
    lower = (args.vcc_v - args.vol_v) * 1000 / args.iol_ma
    upper = args.tr_ns * 1000 / (0.8473 * args.cb_pf)
    print(f'等效上拉下限 {lower:.7g} Ω，上限 {upper:.7g} Ω')
    if lower > upper:
        print('没有可行阻值，需调整总线负载、速率或驱动条件')
        return 1
    if args.pull_ohm is None:
        if args.r_pct:
            raise ValueError('给出电阻容差时需指定 --pull-ohm')
        return 0
    equivalent = 1 / sum(1 / r for r in args.pull_ohm)
    lo, hi = equivalent * (1 - args.r_pct), equivalent * (1 + args.r_pct)
    print(f'并联标称 {equivalent:.7g} Ω，最大上升时间估算 {0.8473 * hi * args.cb_pf / 1000:.7g} ns')
    ok = lo >= lower and hi <= upper
    if lo < lower:
        print(f'最小等效阻值 {lo:.7g} Ω 低于灌电流要求，检查已有并联上拉')
    if hi > upper:
        print(f'最大等效阻值 {hi:.7g} Ω 超过上升时间允许值，检查上拉及总线电容')
    print('候选阻值在计算范围内' if ok else '候选阻值超出计算范围')
    return 0 if ok else 1


def divider(args):
    # 上下电阻取相反的容差极值，负载为恒定对地电阻。
    def output(top, bottom):
        if args.load_ohm is not None:
            bottom = 1 / (1 / bottom + 1 / args.load_ohm)
        return args.vin_v * bottom / (top + bottom)

    top, bottom, tol = args.top_ohm, args.bottom_ohm, args.r_pct
    low = output(top * (1 + tol), bottom * (1 - tol))
    high = output(top * (1 - tol), bottom * (1 + tol))
    print(f'直流分压标称 {output(top, bottom):.7g} V，电阻容差范围 {low:.7g} 到 {high:.7g} V')
    return 0


def ldo(args):
    if args.vin_min_v > args.vin_max_v or args.dropout_v < 0 or args.iq_ma < 0:
        raise ValueError('检查输入电压上下限、压差与静态电流')
    # 以十进制比较临界压差，避免将零余量显示为极小的正值或负值。
    required = Decimal(str(args.vout_v)) + Decimal(str(args.dropout_v))
    margin = Decimal(str(args.vin_min_v)) - required
    print(f'最低输入下的压差余量 {margin:.7g} V')
    if Decimal(str(args.vin_max_v)) >= required:
        power = (args.vin_max_v - args.vout_v) * args.load_ma + args.vin_max_v * args.iq_ma
        print(f'最高输入下的稳态耗散估算 {power:.7g} mW，未核算结温')
    if margin < 0:
        print('低输入条件下压差不足')
        return 1
    if not margin:
        print('临界条件，无额外压差余量')
    return 0


def nonnegative_decimal(text):
    # 直接从原始十进制参数取值，避免临界条件先经过二进制浮点舍入。
    try:
        value = Decimal(text)
    except InvalidOperation:
        raise argparse.ArgumentTypeError('需为十进制数') from None
    if not value.is_finite() or value < 0:
        raise argparse.ArgumentTypeError('需为非负有限数值')
    return value


def positive_decimal(text):
    value = nonnegative_decimal(text)
    if not value:
        raise argparse.ArgumentTypeError('需大于零')
    return value


def shunt(args):
    low, high, check = args.i_min_ma, args.i_max_ma, args.i_check_ma
    if not low < high <= check:
        raise ValueError('需满足 0 ≤ 量程下端 < 量程上端 ≤ 校核电流')
    tol = args.r_pct / 100
    # 恒流源、低端无增益采样。最小跨度取低阻，压降和功耗取高阻。
    r_min = 1000 * args.span_min_v / ((high - low) * (1 - tol))
    r_max = min(1000 * args.input_max_v / check, 1000 * args.burden_max_v / check,
                1000 * args.power_max_mw / check**2) / (1 + tol)
    print(f'理想低端采样，标称电阻下限 {r_min:.8g} Ω，上限 {r_max:.8g} Ω')
    if r_min > r_max:
        print('约束无交集，复核压降和功耗预算，或评估小阻值加放大')
    best = None
    for r in args.r_ohm:
        span = (high - low) * r * (1 - tol) / 1000
        voltage = check * r * (1 + tol) / 1000
        power = voltage * check
        errors = []
        if span < args.span_min_v:
            errors.append('跨度不足')
        if voltage > args.input_max_v:
            errors.append('输入电压超限')
        if voltage > args.burden_max_v:
            errors.append('回路压降超限')
        if power > args.power_max_mw:
            errors.append('耗散超限')
        print(f'{r} Ω  最小跨度 {span:.9g} V  最大压降 {voltage:.9g} V  '
              f'最大耗散 {power:.9g} mW  {"、".join(errors) or "满足初算"}')
        if not errors and (best is None or r > best):
            best = r
    if best is None:
        print('给定候选均不满足，未选值')
        return 1
    print(f'按有效跨度最大选 {best} Ω，量程两端标称 {low * best / 1000:.9g} V 至 '
          f'{high * best / 1000:.9g} V，校核点标称 {check * best / 1000:.9g} V')
    print('未计输入负载、保护、热漂移及采样动态')
    return 0


def feedback(args):
    if args.fb_min_v > args.fb_max_v or args.out_min_v > args.out_max_v:
        raise ValueError('基准和输出的下限不能高于上限')
    tol = args.r_pct / 100
    bias = args.bias_na / 1_000_000_000
    bottom_min = args.bottom_ohm * (1 - tol)
    bottom_max = args.bottom_ohm * (1 + tol)
    best = None
    print('正基准反馈分压，仅核算稳态设定值，未检查环路稳定性和器件阻值限制')
    for top in args.top_ohm:
        # 流入 FB 为正。最低输出时偏置项为负，不能假定上臂越小输出一定越低。
        ends = (top * (1 - tol), top * (1 + tol))
        lo = min(args.fb_min_v * (bottom_max + r) / bottom_max - bias * r for r in ends)
        hi = args.fb_max_v * (bottom_min + ends[1]) / bottom_min + bias * ends[1]
        margin = min(lo - args.out_min_v, args.out_max_v - hi)
        errors = []
        if lo < args.out_min_v:
            errors.append('低于下限')
        if hi > args.out_max_v:
            errors.append('高于上限')
        print(f'上臂 {top} Ω  输出 {lo.normalize():.9g} 至 {hi.normalize():.9g} V  '
              f'最小余量 {margin.normalize():.7g} V  {"、".join(errors) or "满足初算"}')
        if not errors and (best is None or margin > best[0]):
            best = margin, top
    if best is None:
        print('给定候选均不满足，复核基准误差、电阻容差、偏置及分压电流')
        return 1
    print(f'按最小余量最大选上臂 {best[1]} Ω，下臂 {args.bottom_ohm} Ω')
    return 0


def trace_projection(axis, other):
    """以第一段的起点为原点，将另一段两端投影到切向和法向。"""
    x, y, end_x, end_y = axis
    length = math.hypot(end_x - x, end_y - y)
    if length == 0 or not math.isfinite(length):
        raise ValueError('走线两端须不同且长度有限')
    ux, uy = (end_x - x) / length, (end_y - y) / length
    points = []
    for px, py in (other[:2], other[2:]):
        dx, dy = px - x, py - y
        along, normal = dx * ux + dy * uy, dy * ux - dx * uy
        if not math.isfinite(along) or not math.isfinite(normal):
            raise ValueError('走线坐标超出投影计算范围')
        points.append((along, normal))
    return length, (ux, uy), points


def endpoint_distance(length, points):
    # 投影落在段外时，最近点是端点，不能用两条无限延长线的间距。
    return min(math.hypot(max(0, -s, s - length), h) for s, h in points)


def trace_pair(args):
    length_a, (ax, ay), on_a = trace_projection(args.a_mm, args.b_mm)
    length_b, (bx, by), on_b = trace_projection(args.b_mm, args.a_mm)
    (s0, h0), (s1, h1) = on_a
    # 按方向向量的点积和叉积取 0～90° 夹角，调换起止点或平移线段不改变方向。
    angle = math.degrees(math.atan2(abs(ax * by - ay * bx), abs(ax * bx + ay * by)))
    # 容差只吸收旋转和归一化的浮点误差，斜交段的轴向投影不能当作并行长度。
    if math.isclose(angle, 0, abs_tol=1e-10):
        angle = 0.0
    # 两段内点相交时，四个端点到对方的距离都可能大于零。
    if h0 * h1 < 0 and on_b[0][1] * on_b[1][1] < 0:
        distance = 0.0
    else:
        distance = min(endpoint_distance(length_a, on_a), endpoint_distance(length_b, on_b))
    radii = sum(width / 2 for width in args.widths_mm)
    gap = 0.0 if math.isclose(distance, radii, rel_tol=1e-12) else max(0.0, distance - radii)
    print(f'夹角 {angle:.8g}°  XY 投影最小铜边间距 {gap:.8g} mm')
    if angle == 0:
        start, end = sorted((s0, s1))
        overlap = max(0.0, min(length_a, end) - max(0.0, start))
        print(f'中心线并行长度 {overlap:.8g} mm')
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest='mode', required=True)
    filt = modes.add_parser('rc', help='理想低通的幅值、相位和两路最大相差')
    filt.add_argument('--r-ohm', type=positive, required=True)
    filt.add_argument('--c-nf', type=positive, required=True)
    filt.add_argument('--c-pct', type=tolerance, required=True)
    filt.add_argument('--hz', type=positive, nargs='+', required=True)
    filt.add_argument('--gain-bounds', action='store_true', help='同时列出每个频点的幅值比容差范围')
    bus = modes.add_parser('i2c', help='无源上拉窗口，可检查多个并联电阻')
    bus.add_argument('--pull-ohm', type=positive, nargs='+')
    bus.add_argument('--vol-v', type=finite, required=True)
    for opt in ('vcc-v', 'iol-ma', 'cb-pf', 'tr-ns'):
        bus.add_argument('--' + opt, type=positive, required=True)
    div = modes.add_parser('divider', help='正电压分压器，可选固定对地负载')
    div.add_argument('--load-ohm', type=positive)
    for opt in ('vin-v', 'top-ohm', 'bottom-ohm'):
        div.add_argument('--' + opt, type=positive, required=True)
    for sub in (filt, bus, div):
        sub.add_argument('--r-pct', type=tolerance, required=sub is not bus, default=0.0,
                         help='电阻容差百分数，1 表示 ±1%%，I²C 默认只验标称值')
    reg = modes.add_parser('ldo', help='单路 LDO 压差与稳态耗散')
    for opt in ('vin-min-v', 'vin-max-v', 'vout-v', 'load-ma'):
        reg.add_argument('--' + opt, type=positive, required=True)
    reg.add_argument('--dropout-v', type=finite, required=True)
    reg.add_argument('--iq-ma', type=finite, required=True)
    sense = modes.add_parser('shunt', help='低端电流采样，筛选同时满足跨度、压降和功耗的电阻')
    sense.add_argument('--i-min-ma', type=nonnegative_decimal, required=True, help='正常量程下端，mA')
    sense.add_argument('--i-max-ma', type=positive_decimal, required=True, help='正常量程上端，mA')
    sense.add_argument('--i-check-ma', type=positive_decimal, required=True, help='仍需可读的最大持续电流，mA')
    sense.add_argument('--input-max-v', type=positive_decimal, required=True, help='留余量后的输入上限，V')
    sense.add_argument('--burden-max-v', type=positive_decimal, required=True, help='回路分给采样电阻的压降，V')
    sense.add_argument('--power-max-mw', type=positive_decimal, required=True, help='降额后的持续功耗上限，mW')
    sense.add_argument('--span-min-v', type=nonnegative_decimal, required=True, help='正常量程的最小跨度，V')
    sense.add_argument('--r-ohm', type=positive_decimal, nargs='+', required=True,
                       help='候选采样电阻，逐个比较')
    fb = modes.add_parser('feedback', help='固定下臂，筛选正基准稳压反馈网络的上臂电阻')
    fb.add_argument('--fb-min-v', type=positive_decimal, required=True, help='反馈基准最低值，V')
    fb.add_argument('--fb-max-v', type=positive_decimal, required=True, help='反馈基准最高值，V')
    fb.add_argument('--out-min-v', type=positive_decimal, required=True, help='输出设定下限，V')
    fb.add_argument('--out-max-v', type=positive_decimal, required=True, help='输出设定上限，V')
    fb.add_argument('--bottom-ohm', type=positive_decimal, required=True, help='下臂标称电阻，Ω')
    fb.add_argument('--bias-na', type=nonnegative_decimal, required=True, help='反馈脚偏置电流绝对值上限')
    fb.add_argument('--top-ohm', type=positive_decimal, nargs='+', required=True,
                    help='候选上臂电阻，逐个比较')
    for sub in (sense, fb):
        sub.add_argument('--r-pct', type=nonnegative_decimal, required=True,
                         help='电阻容差百分数，0.1 表示 ±0.1%%')
    pair = modes.add_parser('trace-pair', help='两段等截面直走线的夹角、投影间距及并行长度')
    for option in ('--a-mm', '--b-mm'):
        pair.add_argument(option, type=finite, nargs=4, required=True, metavar=('X1', 'Y1', 'X2', 'Y2'),
                          help='同一板坐标系下的中心线端点，mm')
    pair.add_argument('--widths-mm', type=positive, nargs=2, required=True, metavar=('WA', 'WB'),
                      help='两段走线的铜宽，mm')
    args = parser.parse_args()
    if args.mode in ('shunt', 'feedback') and args.r_pct >= 100:
        parser.error('电阻容差应小于 100%')
    try:
        return {'rc': rc, 'i2c': i2c, 'divider': divider, 'ldo': ldo,
                'shunt': shunt, 'feedback': feedback, 'trace-pair': trace_pair}[args.mode](args)
    except (ArithmeticError, ValueError) as exc:
        parser.error(str(exc))


if __name__ == '__main__':
    sys.exit(main())
