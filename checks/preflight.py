"""Offline checks of the example contract and optional host CLI versions."""
import argparse
import json
import re
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def package_checks():
    config = json.loads((ROOT / 'templates/profile.example.json').read_text(encoding='utf-8'))
    errors = []
    if (config.get('format') != 1 or config.get('authentication') != 'owner-chatgpt'
            or config.get('apiFallback') is not False
            or config.get('approval') != {'reviewer': 'human', 'onTimeout': 'deny'}):
        errors.append('默认身份、审批策略或模板版本有误')
    roles = config['roles']
    if roles.get('reviewer') != 'read-only' or roles.get('implementer') != 'build':
        errors.append('请分离实现角色和只读审查角色')
    if not set(roles.values()).issubset(config['nodes']):
        errors.append('存在未映射的角色')
    for name in ('codex', 'openclaw'):
        if not re.fullmatch(r'\d+\.\d+\.\d+', config['baseline'][name]):
            errors.append('缺少版本基线 ' + name)
    for doc in [ROOT / 'README.md', *(ROOT / 'docs').rglob('*.md'),
                *(ROOT / 'templates').rglob('*.md'), *(ROOT / 'checks').rglob('*.md')]:
        for link in re.findall(r'\]\(([^)]+)\)', doc.read_text(encoding='utf-8')):
            if link.startswith(('https://', '#')):
                continue
            target = (doc.parent / link.split('#')[0]).resolve()
            if not target.is_relative_to(ROOT) or not target.is_file():
                errors.append(f'{doc.name} 无效链接 {link}')
    return config['baseline'], errors


def host_checks(baseline):
    errors = []
    cli = shutil.which('openclaw')
    node = shutil.which('node')
    if cli and Path(cli).resolve().name == 'agenthub-openclaw':
        node = str(Path(cli).resolve().parent / 'bin' / 'node')
        print('使用 OpenClaw 启动器配套的 Node.js')
    for name in ('node', 'codex', 'openclaw'):
        exe = node if name == 'node' else shutil.which(name)
        if not exe:
            errors.append(f'PATH 未找到 {name}')
            continue
        try:
            result = subprocess.run([exe, '--version'], capture_output=True, text=True,
                                    timeout=12, check=True)
        except (OSError, subprocess.SubprocessError):
            errors.append(f'无法获取 {name} 版本')
            continue
        match = re.search(r'\b[vV]?(\d+\.\d+\.\d+)\b(?!-)', result.stdout)
        if not match:
            errors.append(f'未识别 {name} 正式版本')
            continue
        version = match.group(1)
        print(name, version)
        if name == 'node':
            nums = tuple(map(int, version.split('.')))
            if not ((24, 16, 0) <= nums < (25, 0, 0) or nums >= (26, 1, 0)):
                errors.append('Node 需要 >=24.16.0 <25 或 >=26.1.0')
        elif version != baseline[name]:
            errors.append(f'{name} 与复现基线 {baseline[name]} 不同，请重新核验兼容性')
    return errors


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--host', action='store_true')
    args = parser.parse_args()
    versions, issues = package_checks()
    if not issues:
        print('示例约定和文档链接检查通过')
    if args.host:
        issues.extend(host_checks(versions))
    for issue in issues:
        print('待处理', issue)
    raise SystemExit(1 if issues else 0)
