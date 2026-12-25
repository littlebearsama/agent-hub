"""Exercise upgrade rollback and full rollback against disposable files only."""
import sys
import tempfile
from io import BytesIO
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import office


def test():
    with tempfile.TemporaryDirectory() as d:
        root = Path(d)
        backup = root / 'backups/before-test'
        backup.mkdir(parents=True)
        plugin = root / 'extensions/hub-office'
        plugin.mkdir(parents=True)
        config, auth, caddy = (root / name for name in ['openclaw.json', 'configuration.yml', 'Caddyfile'])
        stock = {'gateway': {'auth': {'mode': 'trusted-proxy'}, 'controlUi': {}},
                 'plugins': {'entries': {'hub-office': {'enabled': True}}}}
        config.write_bytes(office.encode(stock))
        auth.write_bytes(b'auth after')
        caddy.write_bytes(b'routes after')
        for path in (config, auth, caddy):
            (backup / path.name).write_bytes(b'before')
            (backup / (path.name+'.installed')).write_bytes(path.read_bytes())

        def build_fixture(_, target):
            (target / 'assets').mkdir(parents=True)
            (target / 'assets' / office.REVISION).touch()

        with patch.multiple(office, BACKUPS=backup.parent, CONFIG=config, CADDY=caddy, AUTH=auth,
                            PLUGIN=plugin, build=build_fixture, ready=lambda: None,
                            restart=lambda *args: None, cli=lambda *args, **kwargs: None), \
                patch.object(office, 'urlopen', side_effect=[BytesIO(office.REVISION.encode()),
                                                             BytesIO(b'stock'), BytesIO(b'wrong')]):
            office.toggle_retry(backup, True)
            assert config.read_bytes() == (backup / 'openclaw.json.retry').read_bytes()
            office.toggle_retry(backup, False)
            assert config.read_bytes() == office.encode(stock)
            try:
                office.toggle_retry(backup, True)
            except RuntimeError as error:
                assert 'Unexpected active UI' in str(error)
            else:
                raise AssertionError('Wrong client build accepted')
            assert config.read_bytes() == office.encode(stock)
            caddy.write_bytes(b'later edits')
            try:
                office.restore(backup)
            except RuntimeError as error:
                assert 'Configuration changed' in str(error)
            else:
                raise AssertionError('Later changes overwritten')
            assert caddy.read_bytes() == b'later edits' and plugin.exists()
            caddy.write_bytes(b'routes after')
            config.write_bytes((backup / 'openclaw.json.retry').read_bytes())
            office.restore(backup)
            assert all(path.read_bytes() == b'before' for path in (config, auth, caddy))
            assert not plugin.exists() and (backup / 'removed-plugin').is_dir()


if __name__ == '__main__':
    test()
