"""通过用户实际使用的命令行验证正常、差异和输入不完整三种结果。"""

import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest


ROOT = Path(__file__).resolve().parents[1]
EX = ROOT / 'examples'


class PinCheck(unittest.TestCase):
    def setUp(self):
        work = TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.work = Path(work.name)

    def write(self, name, contents):
        path = self.work / name
        path.write_text(contents, encoding='utf-8-sig')
        return path

    def check(self, expected, *args):
        run = subprocess.run([sys.executable, '-X', 'utf8', '-B', ROOT / 'scripts' / 'check_pins.py', *args],
                             cwd=self.work, capture_output=True, encoding='utf-8')
        self.assertEqual(run.returncode, expected, run.stdout + run.stderr)
        self.assertNotIn('Traceback', run.stderr)
        return run.stdout + run.stderr

    def pair(self, code, b='module.csv', pairs=EX / 'pairs.csv'):
        return self.check(code, 'mate', EX / 'host.csv', 'J1', EX / b, 'P1', pairs)

    def test_reversed_pin_order_and_different_names(self):
        self.pair(0)

    def test_two_swapped_signals(self):
        for result in (self.pair(1, 'module-swapped.csv'),
                       self.check(1, 'diff', EX / 'module.csv', EX / 'module-swapped.csv')):
            self.assertIn('P1.2', result)
            self.assertIn('P1.3', result)

    def test_unknown_connector(self):
        self.check(2, 'mate', EX / 'host.csv', 'J9', EX / 'module.csv', 'P1', EX / 'pairs.csv')

    def test_incomplete_or_duplicate_pairs(self):
        header = 'pin_a,net_a,pin_b,net_b\n'
        output = self.pair(1, pairs=self.write('partial.csv', header + '1,VIO,4,VDD_IO\n'))
        self.assertIn('J1.4', output)
        self.assertIn('P1.1', output)
        for second in ['1,VIO,3,UART_RX', '2,TX,4,VDD_IO']:
            self.pair(2, pairs=self.write('duplicate.csv', header + '1,VIO,4,VDD_IO\n' + second))
        self.pair(2, pairs=self.write('empty.csv', header))

    def test_missing_is_different_from_blank(self):
        a = self.write('a.csv', 'ref,pin,net\nU1,01,\nU1,1,GND\n')
        b = self.write('b.csv', 'ref,pin,net\nU1,1,GND\nU1,A1,\n')
        output = self.check(1, 'diff', a, b)
        self.assertIn('U1.01', output)
        self.assertIn('U1.A1', output)

    def test_invalid_csv(self):
        for rows in ['', 'R,1', 'R,1,V\nR,1,V', 'R,1, GND', 'R,1,GND,X']:
            with self.subTest(rows=rows):
                invalid = self.write('bad.csv', 'ref,pin,net\n' + rows)
                self.check(2, 'diff', invalid, invalid)

    def test_enet_to_csv(self):
        info = {'01': {'number': '01', 'net': '数据'}, 'A2': {'net': ''}}
        part = {'props': {'Designator': 'U1'}, 'pinInfoMap': info}
        doc = {'version': '2.0.0', 'components': {'uid': part}}
        csv = self.write('对照.csv', 'ref,pin,net\nU1,A2,\nU1,01,数据\n')
        self.check(0, 'diff', self.write('芯片.enet', json.dumps(doc)), csv)
        info['01']['net'] = '电源'
        self.assertIn('U1.01', self.check(1, 'diff', self.write('改版.enet', json.dumps(doc)), csv))
        for bad in [{'number': '2', 'net': ''}, {}, {'net': None}]:
            info['01'] = bad
            self.check(2, 'diff', self.write('bad.enet', json.dumps(doc)), csv)

    def test_invalid_enet(self):
        for data in ['{', '{"components":{},"components":{}}', '{"version":"2.0.0","components":{}}',
                     '{"version":"1.0","components":{}}']:
            invalid = self.write('bad.enet', data)
            self.check(2, 'diff', invalid, invalid)


if __name__ == '__main__':
    unittest.main()
