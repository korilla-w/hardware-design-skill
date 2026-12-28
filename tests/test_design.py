"""用合成装配数据及已知计算结果，检查公开命令行和退出码。"""

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
EX = ROOT / 'examples'


class CommandCase(unittest.TestCase):
    def invoke(self, expected, script, *args):
        result = subprocess.run([sys.executable, '-X', 'utf8', '-B', ROOT / 'scripts' / script, *args],
                                capture_output=True, encoding='utf-8')
        text = result.stdout + result.stderr
        self.assertEqual(result.returncode, expected, text)
        self.assertNotIn('Traceback', text)
        return text


class DesignCheck(CommandCase):
    def calc(self, code, command):
        return self.invoke(code, 'design_calc.py', *command.split())

    def test_trace_pair_parallel(self):
        # B 反向绘制，且比 A 短。铜边间距应扣掉两条不同线宽的一半。
        pair = 'trace-pair --a-mm 0 0 12 0 --b-mm 10 0.6 2 0.6 --widths-mm 0.2 0.4'
        output = self.calc(0, pair)
        self.assertIn('夹角 0°', output)
        self.assertIn('间距 0.3 mm', output)
        self.assertIn('并行长度 8 mm', output)
        diagonal = self.calc(0, 'trace-pair --a-mm 0 0 3 4 --b-mm 2.2 4.6 -0.8 0.6 --widths-mm 0.2 0.4')
        self.assertIn('夹角 0°', diagonal)
        self.assertIn('间距 0.7 mm', diagonal)
        self.assertIn('并行长度 5 mm', diagonal)
        # 端点相距 5 mm，沿轴向没有重合。
        output = self.calc(0, 'trace-pair --a-mm 0 0 3 0 --b-mm 6 4 10 4 --widths-mm 1 1')
        self.assertIn('并行长度 0 mm', output)
        self.assertIn('间距 4 mm', output)

    def test_trace_pair_crossing_and_skew(self):
        base = 'trace-pair --a-mm -4 0 4 0 --widths-mm 0.2 0.3 --b-mm '
        crossing = self.calc(0, base + '0 -3 0 3')
        self.assertIn('夹角 90°', crossing)
        self.assertIn('间距 0 mm', crossing)
        self.assertNotIn('并行长度', crossing)
        self.assertIn('间距 0.75 mm', self.calc(0, base + '5 -3 5 3'))
        skew = self.calc(0, base + '0 1 3 4')
        self.assertIn('夹角 45°', skew)
        self.assertIn('间距 0.75 mm', skew)
        self.assertNotIn('并行长度', skew)
        self.calc(2, base + '1 1 1 1')
        self.calc(2, base.replace('0.2', '0') + '0 -3 0 3')

    def test_rc_gain_phase(self):
        output = self.calc(0, 'rc --r-ohm 1000 --c-nf 10 --r-pct 1 --c-pct 5 --hz 50 2500')
        for number in ['15915.49', '0.99999507', '-8.927055', '1.053941']:
            self.assertIn(number, output)

    def test_rc_pass_and_stop_bands(self):
        base = 'rc --r-ohm 454 --c-nf 470 --r-pct 1 --c-pct 10 --hz 10 10000'
        self.assertNotIn('容差幅值比', self.calc(0, base))
        output = self.calc(0, base + ' --gain-bounds')
        self.assertIn('0.99988908 至 0.99992866', output)
        self.assertIn('0.066984734 至 0.083420409', output)
        self.assertIn('0.36612808', self.calc(0, base.replace('470', '100') + ' --gain-bounds'))

    def test_rc_corner(self):
        output = self.calc(0, 'rc --r-ohm 1000 --c-nf 10 --r-pct 0 --c-pct 0 --hz 15915.494309')
        self.assertIn('0.70710678', output)
        self.assertIn('-45°', output)
        self.assertIn('0°', output)

    def test_i2c_reference_and_parallel(self):
        base = 'i2c --vcc-v 3.3 --vol-v 0.4 --iol-ma 3 --cb-pf 200 --tr-ns 300'
        output = self.calc(0, base)
        for number in ['966.6667', '1770.329']:
            self.assertIn(number, output)
        self.assertIn('796.462', self.calc(1, base + ' --pull-ohm 4700'))
        self.assertIn('1650', self.calc(0, base + ' --pull-ohm 3300 3300 --r-pct 1'))
        self.calc(1, base + ' --pull-ohm 1750 --r-pct 5')
        self.calc(1, base + ' --pull-ohm 1200 1200')
        self.calc(1, base.replace('200', '500'))

    def test_divider_loaded(self):
        base = 'divider --vin-v 5 --top-ohm 10000 --bottom-ohm 10000 --r-pct 1'
        self.assertIn('2.475 到 2.525', self.calc(0, base))
        self.assertIn('1.666667', self.calc(0, base + ' --load-ohm 10000'))

    def test_ldo_corners(self):
        base = 'ldo --vin-min-v 3.5 --vin-max-v 5.25 --vout-v 3.3 --dropout-v 0.2 --load-ma 200 --iq-ma 1'
        output = self.calc(0, base)
        self.assertIn('临界条件', output)
        self.assertIn('395.25 mW', output)
        self.calc(1, base.replace('3.5', '3.4'))
        self.calc(2, base.replace('3.5', '5.6'))

    def test_shunt_tradeoff(self):
        base = ('shunt --i-min-ma 4 --i-max-ma 20 --i-check-ma 24 --input-max-v 3.10 '
                '--burden-max-v 3.2 --power-max-mw 100 --span-min-v 1.9 --r-pct 0.1 --r-ohm ')
        result = self.calc(0, base + '130 124 120 100')
        for value in ('1.982016 V', '2.978976 V', '71.495424 mW', '3.12312 V', '选 124 Ω',
                      '0.496 V 至 2.48 V', '2.976 V', '跨度不足', '输入电压超限'):
            self.assertIn(value, result)
        self.assertIn('选 120 Ω', self.calc(0, base.replace('3.10', '2.90') + '120 124'))
        self.assertIn('回路压降超限', self.calc(1, base.replace('3.2', '2.9') + '124'))
        self.assertIn('耗散超限', self.calc(1, base.replace('mw 100', 'mw 70') + '124'))
        self.assertIn('约束无交集', self.calc(1, base.replace('1.9', '2.2') + '100 120 130'))
        self.assertNotIn('约束无交集', self.calc(1, base + '100 150'))

    def test_shunt_boundaries(self):
        # 校核点、两项电压上限、功耗、跨度同时落在边界，仍应满足闭区间。
        base = ('shunt --i-min-ma 0 --i-max-ma 20 --i-check-ma 20 --input-max-v 2.02 '
                '--burden-max-v 2.02 --power-max-mw 40.4 --span-min-v 1.98 --r-pct 1 --r-ohm 100')
        self.calc(0, base)
        self.calc(1, base.replace('40.4', '40.3999'))
        for old, new in [('min-ma 0', 'min-ma 20'), ('check-ma 20', 'check-ma 19'),
                         ('pct 1', 'pct 100'), ('pct 1', 'pct -1'), ('1.98', 'NaN'),
                         ('ohm 100', 'ohm 0'), ('ohm 100', 'ohm inf'), ('ohm 100', 'ohm 10k')]:
            self.calc(2, base.replace(old, new))

    def test_feedback_tolerance_and_reselection(self):
        base = ('feedback --fb-min-v 1.188 --fb-max-v 1.212 --out-min-v 3.234 --out-max-v 3.366 '
                '--bias-na 50 --bottom-ohm 10000 --r-pct 0.1 --top-ohm 16900 17400 17800')
        output = self.calc(0, base)
        for value in ('3.25012076 至 3.32597285', '选上臂 17400 Ω', '低于下限', '高于上限'):
            self.assertIn(value, output)
        self.calc(1, base.replace('pct 0.1', 'pct 1'))
        # 加入裕量更大的阻值后，即使排在列表末尾也要被选中。
        self.assertIn('选上臂 17500 Ω', self.calc(0, base + ' 17500'))
        for old, new in [('1.188', '1.22'), ('3.234', '3.4'), ('10000', '0'), ('na 50', 'na -1')]:
            self.calc(2, base.replace(old, new))

    def test_feedback_bias_and_limits(self):
        # 上下臂各 10 kΩ，100 nA 偏置带来 ±1 mV 误差。
        base = ('feedback --fb-min-v 1 --fb-max-v 1 --out-min-v 1.999 --out-max-v 2.001 '
                '--bias-na 100 --bottom-ohm 10000 --r-pct 0 --top-ohm 10000')
        self.assertIn('1.999 至 2.001', self.calc(0, base))
        self.calc(1, base.replace('na 100', 'na 101'))
        self.calc(0, base.replace('na 100', 'na 0').replace('1.999', '2').replace('2.001', '2'))

    def test_i2c_retained_module(self):
        base = 'i2c --vcc-v 3.465 --vol-v 0.4 --iol-ma 3 --tr-ns 300 --r-pct 1 --cb-pf '
        self.assertIn('1020.938 Ω 低于灌电流要求', self.calc(1, base + '200 --pull-ohm 1500 3300'))
        self.calc(0, base + '200 --pull-ohm 1800 3300')
        self.calc(0, base + '120 --pull-ohm 1800')

    def test_invalid_parameters(self):
        base = 'rc --r-ohm 1000 --c-nf 10 --r-pct 1 --c-pct 5 --hz 50'
        for value in ['0', '-1', 'nan', 'inf']:
            self.calc(2, base.replace('1000', value))
        self.calc(2, base.replace('pct 5', 'pct 100'))


class ViaCheck(CommandCase):
    def test_two_pad_vias(self):
        with tempfile.TemporaryDirectory() as folder:
            base = Path(folder) / 'board'
            pins = {'R1': [['1', 0, -60, 'A', 2, 90, ['RECT', 40, 60, 0], None],
                           ['2', 0, 60, 'B', 2, 90, ['RECT', 40, 60, 0], None]]}
            pins['U1'] = pins['R1']
            pins['CN1'] = pins['R1']
            base.with_suffix('.pins.json').write_text(json.dumps(pins), encoding='utf-8')
            copper = base.with_suffix('.cu.json')
            # 铜环和钻孔即使同网也要查。外侧过孔作为正常对照。
            holes = [['B', 0, 20, 12, 24], ['A', 0, -32, 12, 24], ['B', 0, 41, 12, 24]]
            copper.write_text(json.dumps({'holes': holes}), encoding='utf-8')
            output = self.invoke(1, 'check_vias.py', base)
            self.assertIn('R1 底层 两焊盘之间', output)
            self.assertIn('R1.2(B) 0.2032 mm', output)
            self.assertIn('孔环触及焊盘', output)
            self.assertIn('钻孔触及焊盘', output)
            self.assertNotIn('U1', output)
            self.assertNotIn('CN1', output)
            extended = self.invoke(1, 'check_vias.py', base, '--all-pairs')
            self.assertIn('U1 底层 两焊盘之间', extended)
            copper.write_text(json.dumps({'holes': [['A', 50, 0, 12, 24]]}), encoding='utf-8')
            self.invoke(0, 'check_vias.py', base)
            copper.write_text('{}', encoding='utf-8')
            self.invoke(2, 'check_vias.py', base)


class CornerCheck(CommandCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.copper = Path(folder.name) / '板卡.cu.json'

    def check(self, code, lines, holes=()):
        data = json.dumps({'lines': lines, 'holes': holes})
        self.copper.write_text(data, encoding='utf-8-sig')
        return self.invoke(code, 'check_corners.py', self.copper)

    def test_return_at_via_and_early_fork(self):
        # 来线先到上方过孔再折回。两条线方向都合法，但孔心有 45° 尖角。
        incoming = ['+5V', 2, 0, 0, 100, 100, 25, False, 'incoming']
        returning = ['+5V', 2, 100, -100, 100, 100, 25, True, 'returning']
        holes = [['+5V', 100, 100, 12, 24]]
        result = self.check(1, [returning, incoming], holes)
        self.assertIn('+5V 层 2 锐角 45.00°', result)
        self.assertIn('(2.54000, 2.54000) mm 同网孔心', result)
        self.assertIn('incoming / returning', result)
        self.assertIn('非八方向 0', result)
        # 主干提前分叉，两个 135° 内角和两支之间的 90° 可以共存。
        fixed = [['+5V', 2, 0, 0, -100, 0, 25], incoming, ['+5V', 2, 0, 0, 100, -100, 25],
                 ['+5V', 2, 100, 200, 100, 100, 25], ['+5V', 2, 100, -100, 100, -200, 25]]
        result = self.check(0, fixed, holes)
        self.assertIn('正常转弯 2', result)
        self.assertIn('分支或交叉 1', result)

    def test_midpoint_and_layer_isolation(self):
        trunk = ['A', 1, -100, 0, 100, 0, 10]
        self.check(0, [trunk, ['A', 1, 0, 0, 0, 80, 10]])
        self.check(0, [trunk, ['A', 2, 0, 0, 80, 80, 10], ['B', 1, 0, 0, 80, 80, 10]])
        for start in (0, -100):
            result = self.check(1, [trunk, ['A', 1, start, start, 80, 80, 10]])
            self.assertIn('锐角 1', result)
            self.assertIn('(0.00000, 0.00000)', result)

    def test_straight_right_angle_and_overlap(self):
        trunk = ['A', 15, 0, 0, 100, 0, 10]
        self.check(0, [trunk, ['A', 15, 200, 0, 100, 0, 10]])
        right = self.check(1, [trunk, ['A', 15, 100, 0, 100, 100, 10]])
        self.assertIn('直角转弯 1', right)
        overlap = self.check(1, [trunk, ['A', 15, 150, 0, 50, 0, 10]])
        self.assertIn('共线重叠 1.27000 mm', overlap)
        self.assertIn('非八方向 1', self.check(1, [['A', 1, 0, 0, 100, 95, 10]]))

    def test_plan_rounding_and_near_ends(self):
        plan = self.copper.with_name('试排.json')
        lines = [['A', 1, 0, 0, 2, 0, .254], ['A', 1, 2.0001, 0, 1, 1.0001, .254]]
        plan.write_text(json.dumps({'wires': lines, 'vias': [['A', 2, 0]]}), encoding='utf-8')
        self.assertIn('同网孔心', self.invoke(1, 'check_corners.py', '--plan', plan))
        result = self.check(0, [['A', 1, 0, 0, 100, 0, 10], ['A', 1, 100, .0315, 100, 40, 10]])
        self.assertIn('端点近接提示 1', result)
        self.assertIn('直角转弯 0', result)

    def test_incomplete_data(self):
        for lines in ([], [['A', 1, 0]], [['', 1, 0, 0, 1, 1, 10]], [['A', 1, 1, 1, 1, 1, 10]],
                      [['A', 1, 0, 0, float('nan'), 1, 10]], [['A', 3, 0, 0, 1, 1, 10]]):
            with self.subTest(lines=lines):
                self.check(2, lines)


class ConnectorCheck(CommandCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.directory = Path(work.name)
        self.card = json.loads((EX / 'card.json').read_text(encoding='utf-8'))
        self.stack = json.loads((EX / 'stack.json').read_text(encoding='utf-8'))

    def verify(self, code, spec, board=EX / 'module.csv'):
        path = self.directory / '装配.json'
        path.write_text(json.dumps(spec), encoding='utf-8-sig')
        return self.invoke(code, 'check_connector.py', board, path)

    def test_both_assembly_types(self):
        self.assertIn('未核对局部净距', self.verify(0, self.card))
        self.assertIn('净距余量 0.2 mm', self.verify(0, self.stack, EX / 'host.csv'))

    def test_tolerance_limits(self):
        self.card['fits']['thickness']['actual_mm'] = [1.45, 1.75]
        self.verify(0, self.card)
        self.card['fits']['thickness']['actual_mm'] = [1.4, 1.8]
        self.card['fits']['insertion']['actual_mm'] = [4.65, 5.2]
        output = self.verify(1, self.card)
        self.assertIn('thickness 上限超限 0.05', output)
        self.assertIn('thickness 下限超限 0.05', output)
        self.assertIn('insertion 下限超限 0.15', output)

    def test_local_interference(self):
        self.stack['gaps'][0]['b_max_mm'] = 3.8
        self.assertIn('净距超限 0.2', self.verify(1, self.stack, EX / 'host.csv'))

    def test_parallel_contacts_and_wrong_net(self):
        board = self.directory / 'board.csv'
        board.write_text('ref,pin,net\nP1,1,GND\nP1,4,VDD_IO\nP1,01,GND\n', encoding='utf-8')
        self.assertIn('P1.01 GND 缺少', self.verify(1, self.card, board))
        self.card['escapes']['1']['net'] = 'VDD_IO'
        self.assertIn('P1.1 引出记录', self.verify(1, self.card))

    def test_special_process(self):
        self.card['escapes']['1']['route'] = 'special'
        self.verify(2, self.card)
        self.card['escapes']['1']['approval'] = '演示用工艺单'
        self.verify(0, self.card)

    def test_invalid_record(self):
        for limits in [[1.7, 1.5], [0, 0], [1, True], [1, float('nan')], ['1', 2]]:
            self.card['fits']['thickness']['actual_mm'] = limits
            self.verify(2, self.card)
        del self.card['fits']['thickness']
        self.verify(2, self.card)

    def test_unlisted_rail(self):
        self.card['rails'].append('V_AUX')
        self.assertIn('V_AUX', self.verify(1, self.card))


if __name__ == '__main__':
    unittest.main()
