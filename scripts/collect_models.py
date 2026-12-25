"""Read model directory names and comparable ZipDepth test summaries. Python 3.8+, stdlib only."""
import json
import math
from pathlib import Path
import re
import time

GROUPS = ('mono_depth', 'object_pose_estimation', 'stereo', 'slam_net', 'detection')


def collect(root):
    projects = []
    for group in GROUPS:
        base = root / group
        if base.is_symlink():
            continue
        for path in sorted(base.glob('my_*')):
            if path.is_symlink() or not path.is_dir():
                continue
            stages = sorted({int(p.name[1:3]) for p in path.glob('s[0-9][0-9]_*')
                             if not p.is_symlink() and p.is_dir() and 1 <= int(p.name[1:3]) <= 12})
            model = path.name[3:]
            if re.fullmatch(r'[a-zA-Z0-9_.-]{1,90}', model):
                projects.append(dict(group=group, model=model, stages=stages))
    runs = []
    baseline = None
    train = root / 'mono_depth/my_zipdepth/s04_train'
    for run in range(901, 913):
        files = list(train.glob('run_{}_*/vis/test/metrics.json'.format(run)))
        if len(files) != 1:
            raise ValueError('Missing or ambiguous test record for run {}'.format(run))
        path = files[0]
        if any(p.is_symlink() for p in (path,*path.parents)) or not path.is_file() or path.stat().st_size > 2**20:
            raise ValueError('Invalid metrics path')
        j = json.loads(path.read_text(encoding='utf-8'))
        protocol = j['protocol']
        samples = j['counts']['rolling_camera']
        raw = j['metrics']['raw']['le3m']
        aligned = j['metrics']['affine']['le3m']
        normal = j['rolling_by_qc_state']['not_flagged']['raw']['le3m']
        severe = j['rolling_by_qc_state']['severe']['raw']['le3m']
        signature = (j['manifest_sha256'], protocol, samples, severe['n'])
        if baseline is None:
            baseline = signature
        if (signature != baseline or not j['manifest_sha256'] or j['split'] != 'test' or
                not j['test_loaded'] or j['counts']['skipped_unreadable'] != 0 or
                protocol.get('camera') != 'rolling_camera_only' or protocol.get('input_wh') != [512,288] or
                protocol.get('reduce') != 'per_image_mean' or protocol.get('raw') != 'unclipped_eps_1e-4' or
                normal['n']+severe['n'] != samples or raw['n'] != samples or aligned['n'] != samples):
            raise ValueError('Incomparable test records')
        row = dict(run=run,step=j['checkpoint_step'],raw=raw['absrel'],rmse=raw['rmse'],
                   affine=aligned['absrel'],normal=normal['absrel'],severe=severe['absrel'])
        if not all(math.isfinite(v) and v >= 0 for v in row.values()):
            raise ValueError('Invalid scores')
        runs.append(row)
    return dict(projects=projects, runs=runs, samples=samples, flagged=severe['n'],
                collectedAt=int(time.time()*1000))


if __name__ == '__main__':
    print(json.dumps(collect(Path.cwd()), allow_nan=False))
