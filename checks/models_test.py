"""Validate model snapshots without a remote server or model weights."""
import json
import sys
import tempfile
import unittest
from unittest.mock import patch
from types import SimpleNamespace
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts'))
from collect_models import collect
import sync_models


class ModelSnapshotTest(unittest.TestCase):
    def setUp(self):
        tree = tempfile.TemporaryDirectory()
        self.addCleanup(tree.cleanup)
        self.root = Path(tree.name)
        self.train = self.root / 'mono_depth/my_zipdepth/s04_train'
        record = dict(split='test',test_loaded=True,manifest_sha256='fixture',checkpoint_step=20,
                      counts=dict(rolling_camera=10,skipped_unreadable=0),
                      protocol=dict(camera='rolling_camera_only',input_wh=[512,288],
                                    reduce='per_image_mean',raw='unclipped_eps_1e-4'),
                      metrics=dict(raw=dict(le3m=dict(n=10,absrel=.2,rmse=1)),
                                   affine=dict(le3m=dict(n=10,absrel=.05))),
                      rolling_by_qc_state=dict(not_flagged=dict(raw=dict(le3m=dict(n=8,absrel=.1))),
                                               severe=dict(raw=dict(le3m=dict(n=2,absrel=.6)))),
                      checkpoint='never-publish')
        for run in range(901,913):
            self.path=self.train / ('run_%s_fixture' % run) / 'vis/test/metrics.json'
            self.path.parent.mkdir(parents=True)
            self.path.write_text(json.dumps(record))

    def test_projection(self):
        report = collect(self.root)
        self.assertEqual(len(report['runs']),12)
        self.assertEqual(report['projects'],[dict(group='mono_depth',model='zipdepth',stages=[4])])
        self.assertNotIn('never-publish',json.dumps(report))

    def test_bad_collection_preserves_snapshot(self):
        settings=self.root/'config.json'
        settings.write_text(json.dumps(dict(host='tester@example.org',root='/project')))
        settings.chmod(0o600)
        snapshot=self.root/'snapshot.json'
        snapshot.write_bytes(b'original')
        for result in (SimpleNamespace(returncode=1,stdout=b''), SimpleNamespace(returncode=0,stdout=b'broken')):
            with patch.multiple(sync_models,SETTINGS=settings,DEST=snapshot,verify=lambda s:None), \
                    patch.object(sync_models.subprocess,'run',return_value=result), \
                    patch.object(sync_models.os,'umask'), self.assertRaises((ValueError,RuntimeError)):
                sync_models.sync()
            self.assertEqual(snapshot.read_bytes(),b'original')

    def test_mixed_manifest(self):
        record=json.loads(self.path.read_text())
        record['manifest_sha256']='different'
        self.path.write_text(json.dumps(record))
        with self.assertRaises(ValueError):
            collect(self.root)

    def test_missing_and_symlink(self):
        self.path.unlink()
        with self.assertRaises(ValueError):
            collect(self.root)
        self.path.symlink_to(self.train/'run_901_fixture/vis/test/metrics.json')
        with self.assertRaises(ValueError):
            collect(self.root)


if __name__ == '__main__':
    unittest.main()
