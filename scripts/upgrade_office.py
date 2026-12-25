"""Update an existing single-owner Office plugin without changing login settings."""
import argparse
import hashlib
import json
import os
import shutil
import tempfile
from pathlib import Path

from office import (BACKUPS, CONFIG, GATEWAY, PLUGIN, PROFILE, SOURCE, cli, encode,
                    ready, replace, require, restart)
from workboard import TEAM, TASKS, rpc


def digest(folder):
    result = {}
    for file in sorted(folder.rglob('*')):
        require(not file.is_symlink(), 'Unexpected symlink')
        if file.is_file():
            result[str(file.relative_to(folder))] = hashlib.sha256(file.read_bytes()).hexdigest()
    return result


def activate():
    cli('config', 'validate', read_json=False)
    restart(GATEWAY)
    ready()
    report = cli('plugins', 'inspect', 'hub-office', '--runtime')
    require('hub-office.resolve' in json.dumps(report), 'Office unavailable')


def restore(folder):
    require(folder.resolve().parent == BACKUPS.resolve() and folder.name.startswith('upgrade-'),
            'Unknown upgrade backup')
    require(CONFIG.read_bytes() == (folder / 'upgraded.json').read_bytes() and
            digest(PLUGIN) == json.loads((folder / 'files.json').read_bytes()),
            'Review later changes before restoring')
    require((folder / 'previous').is_dir(), 'Missing original plugin')
    PLUGIN.rename(folder / 'removed')
    (folder / 'previous').rename(PLUGIN)
    replace(CONFIG, (folder / 'original.json').read_bytes())
    activate()


def upgrade(keys, apply, workers=()):
    old = CONFIG.read_bytes()
    cfg = json.loads(old)
    entry = cfg['plugins']['entries']['hub-office']
    require(entry['enabled'] and str(PLUGIN) in cfg['plugins']['load']['paths'] and
            not PLUGIN.is_symlink() and PLUGIN.is_dir(), 'Check installed plugin')
    require(cfg['gateway']['auth']['mode'] == 'trusted-proxy' and
            cfg['gateway']['bind'] == 'loopback' and
            len(cfg['gateway']['auth']['trustedProxy']['allowUsers']) == 2,
            'Expected a single-owner dual-login gateway')
    project = entry['config']
    require((project['team'], project['cards']) == (TEAM, TASKS), 'Unexpected project')
    if workers:
        require(set(workers) <= set(keys), 'Bind each worker explicitly')
        project['workers'] = sorted(set(workers))
    available = rpc('workboard.sessionsBoard.read', {'boardId': TEAM})['sessions']
    require(set(keys) <= {s['key'] for s in available if not s.get('archived')},
            'Session is not currently visible')
    project['sessions'] = sorted(set(project['sessions']) | set(keys))
    require(digest(SOURCE) != digest(PLUGIN) or cfg != json.loads(old), 'Already current')
    print('Office ready for upgrade. Bound session count', len(project['sessions']))
    if not apply:
        return
    BACKUPS.mkdir(parents=True, exist_ok=True, mode=0o700)
    folder = Path(tempfile.mkdtemp(prefix='upgrade-', dir=BACKUPS))
    print('Rollback directory', folder, flush=True)
    require(PROFILE.stat().st_dev == folder.stat().st_dev, 'Use a backup on the same volume')
    shutil.copytree(SOURCE, folder / 'stage')
    (folder / 'stage').chmod(0o700)
    (folder / 'files.json').write_bytes(encode(digest(folder / 'stage')))
    (folder / 'original.json').write_bytes(old)
    (folder / 'upgraded.json').write_bytes(encode(cfg))
    require(CONFIG.read_bytes() == old, 'Concurrent configuration edit')
    PLUGIN.rename(folder / 'previous')
    try:
        (folder / 'stage').rename(PLUGIN)
        replace(CONFIG, encode(cfg))
        activate()
    except BaseException:
        if PLUGIN.exists():
            PLUGIN.rename(folder / 'failed')
        (folder / 'previous').rename(PLUGIN)
        if CONFIG.read_bytes() == encode(cfg):
            replace(CONFIG, old)
        restart(GATEWAY)
        ready()
        raise
    print('Office upgraded')


if __name__ == '__main__':
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--apply', action='store_true')
    mode.add_argument('--rollback',type=Path)
    parser.add_argument('--session',action='append',default=[])
    parser.add_argument('--worker',action='append',default=[])
    args=parser.parse_args()
    if args.rollback:
        restore(args.rollback)
    else:
        upgrade(args.session,args.apply,args.worker)
