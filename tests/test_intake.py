"""用临时目录从公开命令行验证混合资料接收、只读索引和分类副本。"""

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import zipfile


ROOT = Path(__file__).resolve().parents[1]


class IntakeTest(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root = Path(work.name)
        self.batch = self.root / '一批 资料'
        self.batch.mkdir()
        self.target = self.root / '整理结果'

    def file(self, name, data=b'content'):
        path = self.batch / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return path

    def invoke(self, *args, code=0):
        result = subprocess.run([sys.executable, '-X', 'utf8', '-B', ROOT / 'scripts/intake.py', '--json', *args],
                                capture_output=True, encoding='utf-8')
        self.assertEqual(result.returncode, code, result.stdout + result.stderr)
        self.assertNotIn('Traceback', result.stderr)
        if result.stdout:
            return json.loads(result.stdout)

    def test_only_listed_attachments_and_real_pin_tables(self):
        ex = ROOT / 'examples'
        first = self.file('扩展板B_V1.0_SCH.pdf')
        self.file('未指定的.pdf')
        report = self.invoke(first, ex / 'pairs.csv', ex / 'host.csv', ex / 'module.csv')
        self.assertEqual(report['counts'], {'触点配对': 1, '网表': 2, '原理图': 1})
        item = next(i for i in report['files'] if i['source'] == str(first))
        self.assertEqual((item['boards'], item['versions']), (['扩展板B'], ['V1.0']))
        # 先用清单分出触点和网表，再按用户指定方向从原有核对入口走完一次。
        data = {Path(i['source']).stem: i['source'] for i in report['files']}
        result = subprocess.run([sys.executable, '-X', 'utf8', '-B', ROOT / 'scripts/check_pins.py', 'mate',
                                 data['host'], 'J1', data['module'], 'P1', data['pairs']], capture_output=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_path_association_candidates(self):
        path = self.file('扩展板B/RevB/U3_反馈电路_数据手册.pdf')
        item = self.invoke(path)['files'][0]
        self.assertEqual(item['purpose'], '设计依据')
        self.assertEqual(item['associations']['board_candidates'], ['扩展板B'])
        self.assertEqual(item['associations']['version_candidates'], ['RevB'])
        self.assertEqual(set(item['associations']['object_candidates']), {'U3', '反馈'})
        folder_item = self.invoke(self.batch)['files'][0]
        self.assertEqual(folder_item['associations'], item['associations'])

    def test_module_name_candidates(self):
        # 文件、目录和 ZIP 成员共用识别规则，保留旧索引字段与候选字段的一致性。
        module = self.file('RF模块/RevB/原理图.pdf')
        item = self.invoke(module)['files'][0]
        self.assertEqual(item['boards'], ['RF模块'])
        self.assertEqual(item['associations']['board_candidates'], item['boards'])
        archive = self.batch / '示例.zip'
        with zipfile.ZipFile(archive, 'w') as z:
            z.writestr('RS485模块2/原理图.pdf', 'example')
            z.writestr('器件与模块资料/数据手册.pdf', 'example')
        entries = self.invoke(archive)['files'][0]['entries']
        self.assertEqual(entries[0]['associations']['board_candidates'], ['RS485模块2'])
        self.assertEqual(entries[1]['associations']['board_candidates'], [])

    def test_single_file_ignores_unrelated_workspace_names(self):
        path = self.root / '工作区项目' / '工程资料' / 'RevC' / 'U4_数据手册.pdf'
        path.parent.mkdir(parents=True)
        path.write_bytes(b'content')
        item = self.invoke(path)['files'][0]
        self.assertEqual(item['associations']['version_candidates'], ['RevC'])
        self.assertEqual(item['associations']['board_candidates'], [])

    def test_tables_and_ambiguous_extensions(self):
        self.file('1.csv', '位号,数量,封装\nR1,1,0603'.encode('gb18030'))
        self.file('2.tsv', 'Time(s)\tCH1\tCH2\n'.encode('utf-8-sig'))
        self.file('3.asc', b'!PADS-POWERPCB-V9.5!\n*PCB*')
        self.file('4.txt', b'*PADS-LOGIC-V9.0*\n*SCH*')
        self.file('5.asc', b'Version 4\nSHEET 1 512 256\n')
        self.file('6.pdf')
        self.file('7.zip', b'Rar!\x1a\x07\x01\x00')
        self.file('8.png')
        report = self.invoke(self.batch)
        self.assertEqual(report['counts'], {'物料清单': 1, '测试与日志': 1, 'PCB与封装': 1, '原理图': 2,
                                           '待确认': 1, '压缩包': 1, '图片待看': 1})
        self.assertIn('RAR', next(i['basis'] for i in report['files'] if i['category'] == '压缩包'))

    def test_excel_header_conflicts_with_name(self):
        path = self.batch / 'board-B_rev2_bom.xlsx'
        with zipfile.ZipFile(path, 'w') as z:
            z.writestr('xl/sharedStrings.xml', '<sst><si><t>Designator</t></si><si><t>Mid X</t></si></sst>')
            z.writestr('xl/worksheets/sheet1.xml', '<worksheet><sheetData><row><c t="s"><v>0</v></c>'
                       '<c t="s"><v>1</v></c><c t="inlineStr"><is><t>Mid Y</t></is></c></row></sheetData></worksheet>')
        item = self.invoke(path)['files'][0]
        self.assertEqual((item['category'], item['name_suggests']), ('制造与贴装', '物料清单'))
        self.assertEqual(item['versions'], ['rev2'])

    def test_zip_catalogue_no_extraction_or_private_names(self):
        path = self.batch / '参考.zip'
        with zipfile.ZipFile(path, 'w') as z:
            z.writestr('电源板/RevA/a.kicad_sch', 'example')
            z.writestr('b.gtl', 'example')
            z.writestr('password.txt', 'example')
            z.writestr('../outside.txt', 'example')
        report = self.invoke(self.batch, '--copy-to', self.target, code=1)
        item = report['files'][0]
        self.assertEqual(item['members'], {'原理图': 1, '制造与贴装': 1, '已排除': 1, '待确认': 1})
        self.assertEqual(item['entries'][0]['versions'], ['RevA'])
        self.assertEqual(item['entries'][0]['associations']['board_candidates'], ['电源板'])
        self.assertNotIn('password', json.dumps(report))
        self.assertTrue(item['copy_skipped'])
        self.assertFalse(list(self.root.rglob('outside.txt')))
        self.assertFalse((self.target / item['destination']).exists())

    def test_duplicates_not_merged_and_read_only(self):
        a = self.file('主板/v1.1/BOM.csv', b'same')
        self.file('主板/v1.2/BOM.csv', b'diff')
        self.file('备份/BOM.csv', b'same')
        self.file('密码.jpg')
        self.file('.git/ignored.schdoc')
        before = {p: p.read_bytes() for p in self.batch.rglob('*') if p.is_file()}
        report = self.invoke(a, self.batch, a)
        self.assertEqual(len(report['files']), 3)
        self.assertEqual(sum(report['skipped'].values()), 2)
        self.assertEqual(sum('same_as' in f for f in report['files']), 1)
        self.assertTrue(all(i['name_collision'] for i in report['files']))
        self.assertEqual(before, {p: p.read_bytes() for p in self.root.rglob('*') if p.is_file()})

    def test_project_and_copies(self):
        self.file('硬件/board.kicad_pro')
        self.file('硬件/board.kicad_pcb', b'pcb')
        self.file('硬件/lib/device.kicad_sym', b'symbol')
        self.file('其他/board.kicad_pcb', b'other')
        self.file('其他/board.step', b'step')
        unknown = self.file('123.pdf')
        report = self.invoke(self.batch, '--assign', '器件与模块资料', unknown, '--copy-to', self.target)
        for item in report['files']:
            self.assertTrue(item['copied'])
            dest = self.target / item['destination']
            self.assertEqual(dest.read_bytes(), Path(item['source']).read_bytes())
        self.assertEqual(report['counts']['器件与模块资料'], 1)
        self.assertTrue((self.target / '工程原目录/一批 资料/硬件/lib/device.kicad_sym').exists())
        self.assertTrue((self.target / 'PCB与封装/一批 资料/其他/board.kicad_pcb').exists())
        self.assertTrue((self.target / '分类索引.md').exists())
        self.assertEqual(json.loads((self.target / 'index.json').read_text(encoding='utf-8')), report)
        self.invoke(self.batch, '--copy-to', self.target, code=2)
        self.invoke(self.batch, '--copy-to', self.batch / '不允许', code=2)
        self.assertFalse((self.batch / '不允许').exists())

    def test_linked_index_without_copies(self):
        from urllib.parse import quote
        path = self.file('电源板/Review (1).pdf')
        report = self.invoke(self.batch, '--index-to', self.target)
        self.assertFalse(report['files'][0]['versions'])
        self.assertEqual({p.name for p in self.target.iterdir()}, {'分类索引.md', 'index.json'})
        self.assertIn(quote('../一批 资料/电源板/Review (1).pdf'),
                      (self.target / '分类索引.md').read_text(encoding='utf-8'))
        self.assertEqual(path.read_bytes(), b'content')
        self.invoke(self.batch, '--index-to', self.target, code=2)

    def test_same_name_attachments(self):
        a, b = self.file('a/x.pdf', b'a'), self.file('b/x.pdf', b'b')
        report = self.invoke(a, b, '--copy-to', self.target)
        self.assertEqual({(self.target / i['destination']).read_bytes() for i in report['files']}, {b'a', b'b'})

    def test_unavailable_and_bad_inputs(self):
        self.invoke(self.batch, code=2)
        p = self.file('1.pdf')
        self.invoke(p, '--assign', '../test', p, code=2)
        self.invoke(p, '--assign', '网表', self.root / 'other', code=2)
        self.file('broken.zip', b'broken')
        report = self.invoke(self.batch, self.root / 'missing', code=1)
        self.assertEqual(len(report['errors']), 2)
        self.assertEqual(len(report['files']), 2)


if __name__ == '__main__':
    unittest.main()
