"""Build a private, version-pinned Control UI copy for the dual-login portal."""
from hashlib import sha256
from pathlib import Path
import shutil

ASSET = 'control-ui-connection-Yz-gsgqh.js'
DIGEST = '41606d47666ce52b2f3fa6567de85e060a6a5d3b20c7424ef47d5a0efb802b29'
REVISION = 'control-ui-connection-agenthub-1.js'


def build(source, target):
    """Keep stock device-token cleanup, then request one normal same-origin reconnect."""
    raw = (source / 'assets' / ASSET).read_bytes()
    if sha256(raw).hexdigest() != DIGEST:
        raise ValueError('Unreviewed Control UI version. Retest the stock UI before updating.')
    js = raw.decode()
    anchor = 'role:t.params.role??`operator`});let i=hn(e);'
    if js.count(anchor) != 1:
        raise ValueError('Unexpected Control UI reconnect handler')
    # The native client has already evicted the rejected operator credential.
    # Use its normal reconnect path, without generating, reading or replaying any token.
    retry = '''
if(r===j.AUTH_DEVICE_TOKEN_MISMATCH && t.selectedAuth.usingStoredDeviceToken &&
   !t.explicitGatewayToken && !t.selectedAuth.authPassword && t.deviceIdentity &&
   t.params.role==="operator" && !this.agentHubRetried &&
   new URL(this.opts.url,location.href).origin===location.origin.replace(/^http/,"ws")){
  this.agentHubRetried=true;
  return {closeCode:xx,closeReason:"refresh proxy session",reconnectDelayMs:100};
}
'''
    js = js.replace(anchor, anchor.replace('let i=hn(e);', retry+'let i=hn(e);'))
    html = (source / 'index.html').read_text()
    if html.count(ASSET) != 2:
        raise ValueError('Unexpected Control UI import map')
    shutil.copytree(source, target)
    (target / 'assets' / REVISION).write_text(js)
    (target / 'index.html').write_text(html.replace(ASSET, REVISION))


if __name__ == '__main__':
    import sys
    build(Path(sys.argv[1]), Path(sys.argv[2]))
