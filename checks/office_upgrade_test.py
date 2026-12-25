"""Roll forward/back using synthetic files only. No system services or real credentials."""
import json
import sys
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import upgrade_office as office


class OfficeUpgradeTest(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        base=Path(tmp.name)
        self.live=base/'current'
        self.live.mkdir()
        (self.live/'index.mjs').write_text('old')
        src=base/'source'
        src.mkdir()
        (src/'index.mjs').write_text('new')
        self.config=base/'config'
        self.backups=base/'backups'
        self.config.write_text(json.dumps({
            'gateway':{'bind':'loopback','auth':{'mode':'trusted-proxy','trustedProxy':{'allowUsers':['one','two']}}},
            'plugins':{'entries':{'hub-office':{'enabled':True,'config':{
                'team':office.TEAM,'cards':office.TASKS,'sessions':['first']}}},'load':{'paths':[str(self.live)]}}
        }))
        self.original=self.config.read_bytes()
        fixture=patch.multiple(office,PROFILE=base,CONFIG=self.config,PLUGIN=self.live,SOURCE=src,
            BACKUPS=self.backups,rpc=lambda *a:dict(sessions=[dict(key='second')]),
            activate=lambda:None,ready=lambda:None,restart=lambda *a:None)
        fixture.start()
        self.addCleanup(fixture.stop)

    def verify(self):
        self.assertEqual(self.config.read_bytes(),self.original)
        self.assertEqual((self.live/'index.mjs').read_text(),'old')

    def test_upgrade(self):
        with self.assertRaises(RuntimeError):
            office.upgrade(['unknown'],True)
        self.verify()
        office.upgrade(['second'],True)
        self.assertEqual((self.live/'index.mjs').read_text(),'new')
        cfg=json.loads(self.config.read_text())
        self.assertEqual(cfg['plugins']['entries']['hub-office']['config']['sessions'],['first','second'])
        self.assertEqual(cfg['gateway'],json.loads(self.original)['gateway'])
        office.restore(next(self.backups.iterdir()))
        self.verify()

    def test_failed_start(self):
        with patch.object(office,'activate',side_effect=RuntimeError('start failed')):
            with self.assertRaisesRegex(RuntimeError,'start failed'):
                office.upgrade(['second'],True)
        self.verify()


if __name__=='__main__':
    unittest.main()
