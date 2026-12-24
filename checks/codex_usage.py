"""Read the native Codex subscription without exporting credentials or making a turn."""
import json
import signal
import subprocess
from datetime import datetime


def read_usage():
    proc = subprocess.Popen(['codex', 'app-server', '--forced-login-method', 'chatgpt'],
                            stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                            stderr=subprocess.DEVNULL, text=True)
    def send(method, params, number=None):
        message = dict(method=method, params=params)
        if number is not None:
            message['id'] = number
        print(json.dumps(message), file=proc.stdin, flush=True)
        if number is None:
            return
        for line in proc.stdout:
            result = json.loads(line)
            if result.get('id') == number and 'method' not in result:
                if 'error' in result:
                    raise SystemExit(f"{method} failed ({result['error'].get('code')})")
                return result['result']
        raise SystemExit('Codex app-server ended unexpectedly')
    try:
        send('initialize', {'clientInfo': {'name':'agenthub_preflight','version':'0.1.0'}}, 1)
        send('initialized', {})
        account = send('account/read', {'refreshToken': False}, 2).get('account') or {}
        if account.get('type') != 'chatgpt':
            raise SystemExit('No native ChatGPT subscription login detected')
        print('Auth: ChatGPT, plan:', account.get('planType'), flush=True)
        usage = send('account/rateLimits/read', {}, 3)
        limits = usage.get('rateLimits') or {}
        for key in ('primary', 'secondary'):
            window = limits.get(key)
            if window:
                reset = window.get('resetsAt')
                print(key, window.get('windowDurationMins'), 'min, used',
                      window['usedPercent'], '%, reset',
                      datetime.fromtimestamp(reset).astimezone().isoformat() if reset else 'unknown')
        if not (limits.get('primary') or limits.get('secondary')):
            raise SystemExit('Usage windows unavailable')
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=4)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()


if __name__ == '__main__':
    def timeout(*args):
        raise SystemExit('Timeout contacting Codex')
    signal.signal(signal.SIGALRM, timeout)
    signal.alarm(45)
    read_usage()
