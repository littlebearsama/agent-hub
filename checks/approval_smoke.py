"""Request an inert Gateway decision. Reject only our unique test, never execute."""
import json
import secrets
import subprocess
import time

CLI = ['openclaw', '--profile', 'agenthub']
marker = 'echo AGENTHUB_INERT_' + secrets.token_hex(12)


def invoke(*args):
    return json.loads(subprocess.check_output([*CLI, *args, '--json'], timeout=25))


def pending():
    return [a for a in invoke('approvals', 'pending')['approvals']
            if a['summary'] == marker]


def main():
    # Only this synthetic request may wait for CLI polling without a push route.
    params = {'command': marker, 'host': 'gateway', 'ask': 'always',
              'timeoutMs': 60000, 'requireDeliveryRoute': False}
    with subprocess.Popen([*CLI, 'gateway', 'call', 'exec.approval.request',
                           '--params', json.dumps(params), '--json', '--timeout', '70000'],
                          stdout=subprocess.PIPE, text=True) as requester:
        deadline = time.monotonic() + 35
        found = []
        while time.monotonic() < deadline and requester.poll() is None:
            found = pending()
            if found:
                break
            time.sleep(0.5)
        if len(found) == 1:
            print('Test request visible on second client', flush=True)
            decision = invoke('approvals', 'resolve', found[0]['id'], 'deny')
            if not decision.get('applied'):
                raise SystemExit('The test was already resolved')
        raw, _ = requester.communicate(timeout=76)
        result = json.loads(raw)
    record = invoke('gateway', 'call', 'approval.get', '--admin', '--params',
                    json.dumps({'id': result['id']}))['approval']
    print('Status:', record['status'], 'reason:', record.get('reason'))
    if (len(found) != 1 or found[0]['id'] != result['id'] or
            result['decision'] != 'deny' or record['status'] != 'denied' or
            record.get('reason') != 'user' or pending()):
        raise SystemExit('Interactive denial not confirmed. Verify Gateway availability.')
    print('Second client denial delivered and test removed from pending list')


if __name__ == '__main__':
    main()
