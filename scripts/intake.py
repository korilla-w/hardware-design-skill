"""按硬件用途整理本次提供的资料。默认只读，指定 --copy-to 时另建分类副本。"""

import argparse
import codecs
from collections import Counter, defaultdict
import csv
import hashlib
import html
import json
import os
from pathlib import Path
import re
import shutil
import stat
import sys
import zlib
from urllib.parse import quote
import xml.etree.ElementTree as ET
import zipfile


# 优先识别专用格式。通用文档和表格另按内容或文件名判断。
FORMATS = {
    'EDA工程': '.kicad_pro .prjpcb .eprj .eprj3 .epro .epro2 .dsn',
    '原理图': '.kicad_sch .schdoc .sch .esch',
    'PCB与封装': '.kicad_pcb .pcbdoc .pcb .epcb .kicad_mod .pcblib .brd',
    '元件库': '.kicad_sym .schlib .intlib',
    '网表': '.enet .net .tel',
    '制造与贴装': '.gbr .ger .gbl .gtl .gto .gbo .gts .gbs .gtp .gbp .gko .gm1 .gbrjob .drl .xln .pos .ipc',
    '结构与装配': '.stp .step .iges .igs .stl .3mf .dxf .dwg .sldprt .sldasm .slddrw .fcstd .f3d',
    '固件与调试': '.uvprojx .uvproj .ewp .ioc .c .cpp .h .hpp .s .ld .elf .axf .hex .map',
    '仿真模型': '.cir .spice .sub .asy',
    '测试与日志': '.vcd .wfm .sal .sr .log .pcap .pcapng',
    '压缩包': '.zip .7z .rar .tar .gz .tgz',
}
BY_EXT = {ext: role for role, group in FORMATS.items() for ext in group.split()}
PROJECT = {'.kicad_pro', '.prjpcb', '.uvprojx', '.uvproj', '.ewp', '.ioc', '.sldasm', '.eprj3'}
SKIP = {'.git', '.svn', '.venv', '__pycache__', 'node_modules', '.agents', '.codex'}
PRIVATE = re.compile(r'密码|口令|私钥|账号密钥|password|credential|private[ _-]?key|^\.env(?:\.|$)|\.(pem|pfx|key)$', re.I)
# 兼容带编号的板名和字母数字缩写（如 RF模块、RS485模块），不把单独的“模块”当作板名。
BOARD = re.compile(
    r'(?:主控板|主板|采集板|电源板|显示板|接口板|核心板|底板|扩展板|控制板|转接板|背板|子板|'
    r'(?<![a-z0-9])[a-z]{2}[a-z0-9]*模块|mainboard|baseboard|board)'
    r'(?:[ _-]?(?:[A-Z](?![a-z0-9])|\d+))?', re.I)
REV = re.compile(r'(?<![a-z0-9])(?:v(?:er(?:sion)?)?[ _-]?\d+(?:\.\d+)*[a-z]?|rev[ ._-]?(?:[a-z]\d*|\d+[a-z]?)(?:\.\d+)*)(?![a-z0-9])', re.I)
NAMES = [
    ('通信协议', r'通信协议|通讯协议|协议说明|寄存器表|protocol|modbus|register map'),
    ('物料清单', r'物料清单|物料表|采购清单|bill of materials|(?<![a-z])bom(?![a-z])'),
    ('制造与贴装', r'gerber|贴片坐标|贴装|钢网|装配图|pick.?and.?place|centroid'),
    ('网表', r'网表|netlist'),
    ('原理图', r'原理图|schematic|(?<![a-z])sch(?![a-z])'),
    ('PCB与封装', r'封装图|焊盘图|布线图|footprint|(?<![a-z])pcb(?![a-z])'),
    ('参考电路', r'参考设计|参考电路|典型应用|应用笔记|评估板|reference design|application note|evaluation board'),
    ('器件与模块资料', r'数据手册|规格书|规格说明书|技术手册|硬件设计手册|勘误|data[ -]?sheet|errata|hardware design guide'),
    ('结构与装配', r'外壳|装配|机械图|尺寸图|mechanical|enclosure'),
    ('测试与日志', r'测试报告|串口日志|波形|实测|示波器|调试日志|waveform|test report|oscilloscope'),
    ('需求与说明', r'需求|任务书|设计要求|readme|requirements|常见问题|q&a'),
]

# 这些值只表示分类后的用途提示。它们来自文件类别和路径线索，不能替代内容核对。
PURPOSES = {
    '器件与模块资料': '设计依据',
    '参考电路': '设计依据',
    '通信协议': '接口依据',
    '需求与说明': '需求与约束',
    '原理图': '设计对象',
    'PCB与封装': '设计对象',
    'EDA工程': '设计对象',
    '网表': '连接依据',
    '触点配对': '连接依据',
    '物料清单': '物料与装配',
    '制造与贴装': '物料与装配',
    '结构与装配': '机械约束',
    '固件与调试': '实现与调试',
    '仿真模型': '仿真依据',
    '元件库': '符号与封装',
    '实物照片': '实装核对',
    '压缩包': '资料包',
    '测试与日志': '验证证据',
    '图片待看': '待看资料',
    '待确认': '待确认',
}
OBJECT_REF = re.compile(
    r'(?<![A-Za-z0-9])(?:TP|R|C|L|D|Q|U|J|P|F|Y)\d+[A-Za-z]?(?![A-Za-z0-9])', re.I)
OBJECT_WORDS = ('电源', '采样', '接口', '通信', '时钟', '反馈', '滤波', '保护', '隔离', '结构', '外壳', '调试', '固件')


def by_name(name):
    ext = Path(name).suffix.lower()
    if ext in BY_EXT:
        return BY_EXT[ext], '扩展名 ' + ext
    for role, pattern in NAMES:
        if re.search(pattern, Path(name).stem, re.I):
            return role, '文件名推测'
    if ext in {'.jpg', '.jpeg', '.png', '.webp', '.bmp', '.tif', '.tiff'}:
        return '图片待看', '需看图'
    return '待确认', '需读内容'


def classification(category, relative):
    """普通文件和包内成员共用分类字段。路径只提供候选关联，归属需核对正文。"""
    boards = sorted(set(BOARD.findall(relative)))
    versions = sorted(set(REV.findall(relative)))
    objects = set(OBJECT_REF.findall(relative))
    objects.update(word for word in OBJECT_WORDS if word in relative)
    # 保留旧索引字段，并用候选键明确路径关联仍需核实。
    return {
        'category': category, 'purpose': PURPOSES.get(category, '待确认'),
        'boards': boards, 'versions': versions,
        'associations': {'board_candidates': boards, 'version_candidates': versions,
                         'object_candidates': sorted(objects)},
    }


def single_file_hint(path):
    """为单独指定的文件保留有限的路径线索，避免泄露工作区名称。"""
    # 单文件可能来自临时目录或工作区深层路径，只保留最多两层且确实像板卡、版次或功能的目录。
    relevant = []
    for parent in list(path.parents)[:4]:
        name = parent.name
        if (BOARD.search(name) or REV.search(name) or
                any(word in name for word in OBJECT_WORDS)):
            relevant.append(name)
        if len(relevant) >= 2:
            break
    return Path(*reversed(relevant), path.name).as_posix()


def table_role(columns):
    # 逐脚表与配对表保持 check_pins.py 要求的字段和顺序。这里只识别用途，不验证数据行。
    if columns == ['ref', 'pin', 'net']:
        return '网表'
    if columns == ['pin_a', 'net_a', 'pin_b', 'net_b']:
        return '触点配对'
    fields = {v.lower().strip().replace(' ', '') for v in columns}
    if fields & {'位号', '元件位号', 'designator', 'refdes', 'ref', 'reference', 'references'}:
        if fields & {'x', 'x(mm)', 'midx', 'center-x'} and fields & {'y', 'y(mm)', 'midy', 'center-y'}:
            return '制造与贴装'
        if fields & {'数量', '规格', '型号', '物料编码', '封装', 'qty', 'quantity', 'footprint', 'mpn', 'value', 'partnumber'}:
            return '物料清单'
    if fields & {'时间', '时间(s)', 'time', 'time(s)', 'timestamp'} and any(
            re.match(r'ch\d|channel\d|电压|电流|volt|current', v) for v in fields):
        return '测试与日志'
    return None


def text_hint(path):
    # 限量读取，避免把整个日志或数据表装入内存。报告只保留判别依据，不导出正文。
    with path.open('rb') as stream:
        data = stream.read(16384)
    if data.startswith((b'!PADS-POWERPCB', b'!PADS-PCB')):
        return 'PCB与封装', 'PADS PCB 文件头'
    if data.startswith(b'*PADS-LOGIC'):
        return '原理图', 'PADS Logic 文件头'
    if data.startswith(b'Version ') and b'SHEET ' in data[:150]:
        return '原理图', 'LTspice 文件头'
    for encoding in ('utf-8-sig', 'gb18030'):
        try:
            # 采样上限可能落在多字节汉字中间，保留已完整解码的部分。
            lines = codecs.getincrementaldecoder(encoding)().decode(data).splitlines()
            break
        except UnicodeError:
            continue
    else:
        lines = data.decode('utf-8-sig', errors='replace').splitlines()
    if path.suffix.lower() in {'.csv', '.tsv'}:
        for line in lines[:8]:
            for sep in (',', '\t', ';'):
                role = table_role(next(csv.reader([line], delimiter=sep)))
                if role:
                    return role, '表头'
    else:
        for line in lines[:4]:
            for role, pattern in NAMES:
                if re.search(pattern, line[:160], re.I):
                    return role, '文本开头推测'
    return None


def spreadsheet_hint(path):
    # 仅识别常见工作簿的前几行，不执行公式、宏或外部链接。大表和多表用途交给 Skill 复核。
    with zipfile.ZipFile(path) as book:
        def xml(name):
            if name not in book.namelist() or book.getinfo(name).file_size > 1024 * 1024:
                return None
            data = book.read(name)
            if b'<!DOCTYPE' in data or b'<!ENTITY' in data:
                return None
            return ET.fromstring(data)

        sheet = xml('xl/worksheets/sheet1.xml')
        if sheet is None:
            return None
        shared = xml('xl/sharedStrings.xml')
        strings = [''.join(e.itertext()) for e in shared] if shared is not None else []
        for row in sheet.findall('.//{*}row')[:8]:
            columns = []
            for cell in row.findall('{*}c'):
                value = cell.findtext('{*}v', '')
                if cell.get('t') == 's':
                    value = strings[int(value)] if value.isdecimal() and int(value) < len(strings) else ''
                elif cell.get('t') == 'inlineStr':
                    value = ''.join(cell.itertext())
                columns.append(value)
            role = table_role(columns)
            if role:
                return role, 'XLSX 表头'
    return None


def archive_summary(path):
    # ZIP 中的相对路径只用于索引，不解压、不跟进嵌套包，也不执行其中的脚本。
    with zipfile.ZipFile(path) as archive:
        counts, details = Counter(), []
        for item in archive.infolist():
            if item.is_dir():
                continue
            name = item.filename.replace('\\', '/')
            if any(PRIVATE.search(part) for part in name.split('/')):
                counts['已排除'] += 1
            else:
                role, _ = by_name(name.rsplit('/', 1)[-1])
                counts[role] += 1
                details.append({'name': name, 'encrypted': bool(item.flag_bits & 1),
                                **classification(role, name)})
    return dict(counts), details


def digest(path):
    result = hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            result.update(chunk)
    return result.hexdigest()


def metadata(path, relative, assigned=None):
    category, basis = by_name(path.name)
    ext = path.suffix.lower()
    alternate = None
    if ext in {'.csv', '.tsv', '.txt', '.md', '.asc', '.xlsx'}:
        hint = spreadsheet_hint(path) if ext == '.xlsx' else text_hint(path)
        if hint:
            if basis == '文件名推测' and category != hint[0]:
                alternate = category
            category, basis = hint
    if assigned:
        basis = f'复核指定，初判为{category}（{basis}）'
        category = assigned
    # 按用户选定的目录提取线索。单独指定文件时只分析文件名，避免混入上级项目名。
    item = {'source': str(path), 'basis': basis, **classification(category, relative)}
    if alternate:
        item['name_suggests'] = alternate
    if ext == '.zip':
        with path.open('rb') as stream:
            header = stream.read(8)
        if header.startswith((b'Rar!\x1a\x07', b'7z\xbc\xaf\x27\x1c')):
            kind = 'RAR' if header.startswith(b'Rar!') else '7z'
            item['basis'] = f'{kind} 文件头与 .zip 后缀冲突，未读取包内目录'
        else:
            item['members'], item['entries'] = archive_summary(path)
    return item


def collect(inputs):
    files, errors, skipped = {}, [], Counter()
    seen = set()

    def visit(path, index, root, explicit=False):
        if path in seen:
            return
        seen.add(path)
        if PRIVATE.search(path.name) or path.name.startswith('~$'):
            skipped['敏感命名或临时文件'] += 1
            return
        try:
            info = path.lstat()
            if stat.S_ISLNK(info.st_mode) or getattr(info, 'st_file_attributes', 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
                skipped['链接或重解析点'] += 1
            elif stat.S_ISDIR(info.st_mode):
                if not explicit and path.name.lower() in SKIP:
                    skipped['工具和缓存目录'] += 1
                    return
                for child in sorted(path.iterdir(), key=lambda p: p.name.casefold()):
                    visit(child, index, root)
            elif stat.S_ISREG(info.st_mode):
                files[path] = (index, root, info.st_size)
            else:
                skipped['非普通文件'] += 1
        except OSError as exc:
            errors.append({'source': str(path), 'error': type(exc).__name__})

    # 目录优先，避免同时给出附件及其父目录时丢失原有相对路径。
    parents = {}
    for path in sorted(set(inputs), key=lambda p: (len(p.parts), str(p))):
        index = parents.setdefault(path.parent, len(parents) + 1)
        visit(path, index, path.parent, explicit=True)
    return files, errors, skipped


def inventory(inputs, assigned):
    files, errors, skipped = collect(inputs)
    sizes = Counter(t[2] for t in files.values())
    hashes, names, items = {}, defaultdict(list), []
    projects = {path.parent for path in files if path.suffix.lower() in PROJECT or
                path.name.lower() in {'cmakelists.txt', 'platformio.ini'}}
    if assigned.keys() - files.keys():
        raise ValueError('复核分类只能用于此批次已纳入的普通文件')
    multiple_roots = len({t[1] for t in files.values()}) > 1
    project_inputs = {p.parent for p in inputs if p in files and p.parent in projects}
    for path, (index, root, size) in files.items():
        relative = path.relative_to(root)
        hint_relative = relative.as_posix()
        if path in inputs and path.is_file():
            hint_relative = single_file_hint(path)
        try:
            item = metadata(path, hint_relative, assigned.get(path))
            if size and sizes[size] > 1:
                key = digest(path)
                if key in hashes:
                    item['same_as'] = hashes[key]
                else:
                    hashes[key] = str(path)
        except (OSError, ValueError, csv.Error, RuntimeError, ET.ParseError, zlib.error, EOFError,
                zipfile.BadZipFile, zipfile.LargeZipFile) as exc:
            errors.append({'source': str(path), 'error': type(exc).__name__})
            item = {'source': str(path), 'basis': '无法完整读取', 'unreadable': True,
                    **classification('待确认', '')}
        # 工程目录的附属文件随工程放置，禁止按用途拆散相对引用。清单仍逐件列出逻辑类别。
        group = item['category']
        if root in project_inputs or any(root / p in projects for p in relative.parents if p != Path('.')):
            group = '工程原目录'
        folder = Path(group) / f'{index:03}' if multiple_roots else Path(group)
        item.update(bytes=size, destination=(folder / relative).as_posix())
        names[path.name.casefold()].append(item)
        items.append(item)
    for matches in names.values():
        if len(matches) > 1:
            for item in matches:
                item['name_collision'] = True
    return {'counts': dict(Counter(i['category'] for i in items)), 'files': items,
            'skipped': dict(skipped), 'errors': errors}


def copy_groups(report, target):
    # 独占新目录和目标文件。中途失败只记录失败项，不覆盖、回滚或删除任何输入。
    target.mkdir(parents=True, exist_ok=False)
    for item in report['files']:
        if item.get('unreadable') or item.get('members', {}).get('已排除'):
            item['copy_skipped'] = True
            continue
        dest = target / item['destination']
        try:
            dest.parent.mkdir(parents=True, exist_ok=True)
            with Path(item['source']).open('rb') as src, dest.open('xb') as out:
                shutil.copyfileobj(src, out)
            if dest.stat().st_size != item['bytes'] or digest(dest) != digest(Path(item['source'])):
                raise ValueError('复制后内容不一致')
            item['copied'] = True
        except (OSError, ValueError) as exc:
            report['errors'].append({'source': item['source'], 'error': '副本未验证 ' + type(exc).__name__})


def label(value):
    clean = html.escape(re.sub(r'[\x00-\x1f\x7f]', ' ', value))
    return clean.replace('[', '&#91;').replace(']', '&#93;')


def markdown(report, location=None):
    lines = ['# 硬件资料分类', '', f"共 {len(report['files'])} 个文件。用途按类别提示，板卡、版次、位号和功能由路径推测，需核对正文。"]
    for category, count in sorted(report['counts'].items()):
        lines.extend(['', f'## {category}（{count}）', ''])
        for item in report['files']:
            if item['category'] != category:
                continue
            notes = [item['basis'], '用途提示：' + item.get('purpose', '待确认'),
                     *item['boards'], *item['versions']]
            candidates = item.get('associations', {}).get('object_candidates', [])
            if candidates:
                notes.append('关联候选：' + '、'.join(candidates))
            if 'name_suggests' in item:
                notes.append('文件名另指向' + item['name_suggests'] + '，需复核')
            if item.get('name_collision'):
                notes.append('同名，保留各来源')
            if 'same_as' in item:
                notes.append('内容相同 ' + item['same_as'])
            if 'members' in item:
                notes.append('包内 ' + '、'.join(f'{k} {v}' for k, v in item['members'].items()))
            if item.get('copy_skipped'):
                notes.append('未复制')
            title = label(item['source'])
            link = None
            if item.get('copied'):
                link = quote(item['destination'])
            elif location and not item.get('unreadable'):
                # 只写索引时链接指向原件。不同盘符无法生成相对路径，回退到本地 URI。
                try:
                    link = quote(Path(os.path.relpath(item['source'], location)).as_posix())
                except ValueError:
                    link = Path(item['source']).as_uri()
            if link:
                title = f"[{label(Path(item['source']).name)}]({link})"
            lines.append(f"- {title}（{label('，'.join(notes))}）")
    if report['skipped'] or report['errors']:
        lines.extend(['', '## 跳过或未完成', ''])
        lines.extend(f'- {key} {n} 项' for key, n in report['skipped'].items())
        lines.extend(f"- {label(e['source'])}（{e['error']}）" for e in report['errors'])
    return '\n'.join(lines) + '\n'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('inputs', nargs='+', type=Path, help='同一批附件、目录或 ZIP，可混用')
    parser.add_argument('--json', action='store_true', help='输出结构化索引，便于后续选取文件')
    parser.add_argument('--assign', nargs=2, action='append', default=[], metavar=('类别', '文件'),
                        help='按复核结果指定本批内文件类别，可重复')
    output = parser.add_mutually_exclusive_group()
    output.add_argument('--copy-to', type=Path, help='另建分类副本及索引，须在输入目录之外')
    output.add_argument('--index-to', type=Path, help='只在输入目录外新建索引，指向原件')
    args = parser.parse_args()
    inputs = [Path(os.path.abspath(p)) for p in args.inputs]
    try:
        target = args.copy_to or args.index_to
        if target:
            dest = target.resolve()
            if target.exists() or any(dest.is_relative_to(p.resolve()) for p in inputs):
                parser.error('目标必须是输入目录以外的新目录')
        categories = set(FORMATS) | {role for role, _ in NAMES} | {'触点配对', '待确认', '图片待看', '实物照片'}
        assigned = {}
        for role, source in args.assign:
            if role not in categories:
                parser.error('可用分类为 ' + '、'.join(sorted(categories)))
            path = Path(os.path.abspath(source))
            if path in assigned and assigned[path] != role:
                parser.error('同一个文件指定了不同分类')
            assigned[path] = role
        report = inventory(inputs, assigned)
        if target and report['files']:
            if args.copy_to:
                copy_groups(report, target)
            else:
                target.mkdir(parents=True, exist_ok=False)
            with (target / '分类索引.md').open('x', encoding='utf-8') as stream:
                stream.write(markdown(report, target if args.index_to else None))
            with (target / 'index.json').open('x', encoding='utf-8') as stream:
                json.dump(report, stream, ensure_ascii=False, indent=2)
        if not report['files']:
            report['errors'].append({'source': '输入范围', 'error': '无可纳入的普通文件'})
        if args.json:
            print(json.dumps(report, ensure_ascii=False, indent=2))
        else:
            print(markdown(report), end='')
        if not report['files']:
            return 2
        incomplete = target and any(i.get('copy_skipped') for i in report['files'])
        return 1 if report['errors'] or incomplete else 0
    except (OSError, ValueError, RuntimeError) as exc:
        parser.error(str(exc))


if __name__ == '__main__':
    sys.exit(main())
