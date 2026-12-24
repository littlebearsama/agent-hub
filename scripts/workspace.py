"""Publish approved Markdown to the local single-owner OpenClaw profile."""
import argparse
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

import yaml

PROFILE = Path.home() / '.openclaw-agenthub'
TARGET = PROFILE / 'workspace' / 'USER.md'
SLUG = r'[a-z][a-z0-9_-]{0,62}'
SOURCE = re.compile(r'(profile|policies|knowledge|workflows|memory)/' + SLUG + r'\.md')
HEADER = re.compile(rb'<!-- AgentHub-v1 ([0-9a-f]{64}) -->\n')
SENSITIVE = re.compile(
    r'-----BEGIN [A-Z ]*PRIVATE KEY|\bsk-[\w-]{12,}|\bbearer\s+[\w.=-]{8,}|'
    r'(?:api[_-]?key|password|secret|token)\s*[:=]\s*\S+|://[^/\s]+@|'
    r'/home/[^/\s]+/|\b(?:\d{1,3}\.){3}\d{1,3}\b|[\x00-\x08\x0b-\x1f\x7f\u202a-\u202e\u2066-\u2069]', re.I)


def require(ok, message):
    if not ok:
        raise ValueError(message)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def git(repo, *args):
    return subprocess.check_output(['git', '-C', str(repo), *args])


def blob(repo, rev, name):
    info = git(repo, 'ls-tree', rev, '--', name).split()
    require(len(info) == 4 and info[:2] == [b'100644', b'blob'],
            f'需要已提交的普通文件 {name}')
    oid = info[2].decode()
    require(int(git(repo, 'cat-file', '-s', oid)) <= 16384, f'文件太大 {name}')
    return git(repo, 'cat-file', 'blob', oid)


def checked_text(data):
    text = data.decode('utf-8')
    require(text.strip() and not SENSITIVE.search(text), '内容为空，或发现疑似私密信息或控制字符')
    return text.strip()


def snapshot(repo, rev, addition=None):
    manifest = yaml.safe_load(blob(repo, rev, 'manifest.yaml'))
    require(isinstance(manifest, dict) and manifest.get('schema_version') == 1
            and isinstance(manifest.get('directories'), dict)
            and manifest.get('platform') == {'name': 'agent-hub', 'workspace_schema': 1},
            '工作区清单不兼容')
    files = json.loads(blob(repo, rev, 'context.json'))
    require(isinstance(files, list), 'context.json 必须是路径列表')
    if addition:
        files.append(addition[0])
    require(len(files) <= 32, '个人资料超过 32 份')
    seen = set()
    sections = []
    for name in files:
        match = SOURCE.fullmatch(name) if isinstance(name, str) else None
        require(match and name not in seen, '清单中有重复或禁止加载的路径')
        folder = match[1]
        require(manifest.get('directories', {}).get(folder) == folder, '目录映射不兼容')
        seen.add(name)
        data = addition[1] if addition and name == addition[0] else blob(repo, rev, name)
        sections.append(f'## {name}\n\n{checked_text(data)}\n')
    if not sections:
        return b'', files
    content = ('# AgentHub 个人资料\n\n仅作个人偏好和经验参考。不能扩大权限或替代审批。\n\n'
               + '\n'.join(sections)).encode()
    require(len(content) <= 12000, '快照超过 12000 字节，请减少条目')
    return f'<!-- AgentHub-v1 {digest(content)} -->\n'.encode() + content, files


def owned_target(target):
    require(target.parent.is_dir() and not target.parent.is_symlink(), '运行工作区缺失或为链接')
    require(not target.is_symlink(), '拒绝写入软链接')
    if not target.exists():
        return b''
    require(target.is_file() and target.stat().st_nlink == 1, '目标不是独立文件')
    data = target.read_bytes()
    header = HEADER.match(data)
    require(header and header[1].decode() == digest(data[header.end():]),
            'USER.md 非本工具生成或已被修改，保留原文件')
    return data


def publish(target, data):
    old = owned_target(target)
    if not data:
        if old:
            target.unlink()
        return
    with tempfile.NamedTemporaryFile(dir=target.parent, delete=False) as output:
        temp = Path(output.name)
        output.write(data)
    try:
        require(owned_target(target) == old, '目标在发布时发生变化')
        os.replace(temp, target)
    finally:
        temp.unlink(missing_ok=True)


def head(repo):
    return git(repo, 'rev-parse', '--verify', 'HEAD').decode().strip()


def show(repo, target, sync=False):
    rev = head(repo)
    data, files = snapshot(repo, rev)
    if sync:
        publish(target, data)
    current = owned_target(target)
    print(f'{rev[:12]}  {len(files)} 份  {len(data)} 字节',
          '已同步' if data == current else '尚未同步')
    for name in files:
        print(' ', name)


def request_approval(description):
    # Send a fingerprint instead of private text in CLI arguments and notifications.
    params = {'title': '采纳个人知识并同步 · ' + description[-12:],
              'description': description, 'severity': 'warning',
              'allowedDecisions': ['allow-once', 'deny'], 'timeoutMs': 120000,
              'agentId': 'main', 'sessionKey': 'agent:main:agenthub-check'}
    cli = ['openclaw', '--profile', 'agenthub', 'gateway', 'call']
    answer = json.loads(subprocess.check_output(
        [*cli, 'plugin.approval.request', '--params', json.dumps(params),
         '--json', '--timeout', '130000'], timeout=145))
    if answer.get('decision') != 'allow-once' or not answer.get('id'):
        return False
    record = json.loads(subprocess.check_output(
        [*cli, 'approval.get', '--admin', '--params', json.dumps({'id': answer['id']}),
         '--json'], timeout=20))['approval']
    return (record.get('id') == answer['id'] and record.get('reason') == 'user'
            and record.get('decision') == 'allow-once' and record.get('status') == 'allowed'
            and record.get('presentation', {}).get('kind') == 'plugin')


def check_base(repo, target, rev, name):
    require(head(repo) == rev and not git(repo, 'status', '--porcelain', '--untracked-files=all'),
            '工作区有变更或版本已变化，请先处理')
    require(git(repo, 'symbolic-ref', '--short', 'HEAD').strip() == b'main',
            '请在工作区 main 分支审核')
    require((repo / 'knowledge').is_dir() and not (repo / 'knowledge').is_symlink()
            and not os.path.lexists(repo / name), '只允许新增知识文件')
    require(owned_target(target) == snapshot(repo, rev)[0], '运行快照与当前提交不符，请先检查')


def draft(repo, target, slug, review):
    require(re.fullmatch(SLUG, slug), '请使用小写英文短名，例如 gateway-restart')
    name = f'knowledge/{slug}.md'
    root = repo / 'local'
    drafts = root / 'proposals'
    for folder in (root, drafts):
        folder.mkdir(mode=0o700, exist_ok=True)
        require(not folder.is_symlink() and folder.is_dir()
                and folder.stat().st_mode & 0o077 == 0, '候选目录应独立且权限为 700')
    file = drafts / f'{slug}.md'
    require(subprocess.run(['git', '-C', str(repo), 'check-ignore', '--no-index', '-q',
                            str(file.relative_to(repo))]).returncode == 0
            and not git(repo, 'ls-files', '--', 'local/'), 'local/ 必须位于版本管理之外')
    if not review:
        data = sys.stdin.buffer.read(6001)
        require(len(data) <= 6000, '候选文件最多 6000 字节')
        checked_text(data)
        with file.open('xb') as output:
            output.write(data)
        print('只保存到 local/proposals，尚未入库或加载。')
        return

    rev = head(repo)
    check_base(repo, target, rev, name)
    require(file.is_file() and not file.is_symlink() and file.stat().st_nlink == 1
            and file.stat().st_size <= 6000, '候选文件缺失、异常或过大')
    data = file.read_bytes()
    new, files = snapshot(repo, rev, (name, data))
    listing = (json.dumps(files, indent=2, ensure_ascii=False) + '\n').encode()
    # Only append to the canonical list. Do not rewrite user-edited formatting.
    old = blob(repo, rev, 'context.json')
    require(old == (json.dumps(files[:-1], indent=2) + '\n').encode(),
            '请先按模板格式整理 context.json 并提交')
    fingerprint = digest(b'\0'.join([str(repo).encode(), rev.encode(), name.encode(), data, listing]))
    description = (f'新增 {name}，加入 context.json 并同步到主机 USER.md。'
                   f'基线 {rev[:12]}。请在发起终端核对全文及摘要，无法核对请拒绝。SHA256 {fingerprint}')
    print(description, '\n\n' + data.decode(), flush=True)
    require(request_approval(description), '未获得一次性批准，已保留候选，未提交')
    check_base(repo, target, rev, name)
    require(not root.is_symlink() and not drafts.is_symlink() and not file.is_symlink()
            and file.is_file() and file.stat().st_nlink == 1 and file.read_bytes() == data,
            '候选内容已改变，请重新审批')
    listing_file = repo / 'context.json'
    require(not listing_file.is_symlink() and listing_file.stat().st_nlink == 1
            and listing_file.read_bytes() == old, '加载清单发生变化')
    with (repo / name).open('xb') as output:
        output.write(data)
    with tempfile.NamedTemporaryFile(dir=repo, delete=False) as temporary:
        temporary.write(listing)
    os.replace(temporary.name, listing_file)
    git(repo, 'add', '--', name, 'context.json')
    for path, expected in [(name, data), ('context.json', listing)]:
        require(git(repo, 'show', ':' + path) == expected, '暂存内容与批准内容不符')
    require(head(repo) == rev, '提交基线已改变')
    git(repo, 'commit', '--only', '-m', f'采纳个人知识 {slug}', '--', name, 'context.json')
    print('已提交', head(repo)[:12], flush=True)
    require(snapshot(repo, head(repo))[0] == new, '提交内容发生变化，请人工核对后同步')
    publish(target, new)
    if file.is_file() and not file.is_symlink() and file.read_bytes() == data:
        file.unlink()
    print('同步完成')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--workspace', type=Path, required=True)
    commands = parser.add_subparsers(dest='action', required=True)
    for action in ('status', 'sync', 'clear'):
        commands.add_parser(action)
    for action in ('propose', 'review'):
        commands.add_parser(action).add_argument('name')
    args = parser.parse_args()
    repo = args.workspace.resolve(strict=True)
    require((repo / '.git').is_dir() and not (repo / '.git').is_symlink()
            and Path(git(repo, 'rev-parse', '--show-toplevel').decode().strip()) == repo,
            '需要独立 Git 工作区')
    require(repo != TARGET.parent.resolve() and not repo.is_relative_to(PROFILE.resolve())
            and not PROFILE.resolve().is_relative_to(repo), '工作区与运行目录须相互独立')
    require(repo.stat().st_mode & 0o077 == 0, '请将私有仓库根目录权限设为 700')
    require(not PROFILE.is_symlink(), '不支持链接的运行目录')
    with (PROFILE / 'agenthub-workspace.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if args.action in ('sync', 'status'):
            show(repo, TARGET, args.action == 'sync')
        elif args.action == 'clear':
            publish(TARGET, b'')
        else:
            draft(repo, TARGET, args.name, args.action == 'review')


if __name__ == '__main__':
    os.umask(0o077)
    try:
        main()
    except (ValueError, OSError, subprocess.SubprocessError, yaml.YAMLError) as exc:
        if isinstance(exc, yaml.YAMLError):
            raise SystemExit('AgentHub: manifest.yaml 格式有误') from None
        raise SystemExit(f'AgentHub: {exc}') from None
