"""Check the active SSO route and anonymous public responses without logging in."""
import argparse
import http.client
import json
from pathlib import Path
import subprocess
from urllib.parse import parse_qs, urlsplit

from office_routes import CHAT, OFFICE, google_start, office_routes
from tailscale_policy import query
from tailscale_serve import require

PRIVATE = Path.home() / '.config/agenthub-google'


def check_portal(host):
    folder = PRIVATE.parent / 'agenthub-portal'
    source = Path(__file__).resolve().parents[1] / 'templates/portal'
    for name in ('', 'configuration.yml', 'users.yml', 'db.sqlite3', 'password'):
        path = folder / name
        require(not path.is_symlink() and not path.stat().st_mode & 0o077,
                'Check portal directory and private files')
    config = json.loads((folder / 'configuration.yml').read_bytes())
    users = json.loads((folder / 'users.yml').read_bytes())['users']
    rules = config['access_control']
    require(set(users) == {'agenthub'} and config['server']['address'] == 'tcp://127.0.0.1:47445/authelia'
            and rules['default_policy'] == 'deny' and rules['rules'] == [
                {'domain': host, 'subject': ['user:agenthub'], 'policy': 'two_factor'}],
            'Check Authelia listener, user and mandatory second factor')
    template = (source / 'Caddyfile').read_text()
    target = config['session']['cookies'][0]['default_redirection_url']
    landing = OFFICE if target == 'https://' + host + OFFICE else CHAT
    require(target == 'https://' + host + landing, 'Wrong Authelia landing')
    expected = office_routes(template) if landing == OFFICE else template
    require((folder / 'Caddyfile').read_text() == expected
            and all((folder / 'www' / name).read_bytes() == (source / name).read_bytes()
                    for name in ('index.html', 'login-nav.js', 'login-nav.css')),
            'Installed Caddy configuration or homepage differs from template')
    conn = http.client.HTTPConnection('127.0.0.1', 47444, timeout=5)
    try:
        conn.request('GET', '/')
        resp = conn.getresponse()
        require(resp.status == 303 and resp.getheader('Location') == f'https://{host}/login/resume',
                'Local shortcut must redirect to HTTPS session validation')
    finally:
        conn.close()

    return landing


def check_local_return(host, port=443, landing=CHAT):
    # The route preference conveys no authentication. Use a fresh anonymous request.
    origin = 'https://' + host
    conn = (http.client.HTTPSConnection(host, timeout=18) if port == 443 else
            http.client.HTTPConnection('127.0.0.1', port, timeout=5))
    try:
        conn.request('GET', landing, headers={'Host': host, 'Accept': 'text/html',
                                                   'Cookie': '__Host-ah-route=local'})
        resp = conn.getresponse()
        dest = urlsplit(resp.getheader('Location', ''))
        require(resp.status == 302 and dest.scheme == 'https' and dest.netloc == host
                and dest.path == '/authelia/'
                and parse_qs(dest.query).get('rd') == [origin + landing],
                'Expected Authelia to return to the protected page after login')
        return dest.query
    finally:
        conn.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--session-admin', action='store_true',
                        help='Require the single allowlisted account to have session admin')
    parser.add_argument('--portal', action='store_true',
                        help='Require the Caddy homepage and the extra Authelia identity')
    args = parser.parse_args()
    upstream = 'http://127.0.0.1:47444' if args.portal else 'http://127.0.0.1:47443'
    host = query('status', '--json')['Self']['DNSName'].rstrip('.')
    origin = 'https://' + host
    key = host + ':443'
    routes = query('funnel', 'status', '--json')
    require(set(routes) == {'Foreground'} and len(routes['Foreground']) == 1,
            'Expected a single foreground route')
    route = next(iter(routes['Foreground'].values()))
    require(route.get('TCP') == {'443': {'HTTPS': True}}
            and route.get('AllowFunnel') == {key: True}
            and route.get('Web') == {key: {'Handlers': {'/': {'Proxy': upstream}}}},
            'Unexpected Funnel destination or port')
    for name in ('', 'client-secret', 'client.env', 'cookie-secret', 'emails', 'gateway.batch.json'):
        path = PRIVATE / name
        require(not path.is_symlink() and not path.stat().st_mode & 0o077, 'Check private file permissions')
    g = json.loads((Path.home() / '.openclaw-agenthub/openclaw.json').read_text())['gateway']
    email = (PRIVATE / 'emails').read_text().splitlines()
    require(len(email) == 1 and '@' in email[0] and '*' not in email[0], 'Expected one account')
    expected = {email[0]: ['operator.admin']} if args.session_admin else {}
    require(g['auth'].get('identityScopes', {}) == expected,
            'Unexpected identity grants. Check the account and intended --session-admin mode')
    proxy = g['auth']['trustedProxy']
    require(g['auth'].get('password') == dict(source='file', provider='agenthub', id='value')
            and g['auth'].get('allowTailscale') is False and not g['auth'].get('token')
            and set(proxy.get('requiredHeaders', [])) == {'x-forwarded-for', 'x-forwarded-proto'}
            and set(g['controlUi']['allowedOrigins']) == {origin, 'http://127.0.0.1:47357',
                                                        'http://localhost:47357', 'http://[::1]:47357'}
            and not any(g['controlUi'].get(flag) for flag in ('dangerouslyDisableDeviceAuth',
                        'dangerouslyAllowHostHeaderOriginFallback', 'allowInsecureAuth')),
            'Check local credentials, headers, origins and device verification')
    identities = email + (['agenthub-local'] if args.portal else [])
    require(proxy['allowUsers'] == identities and proxy['userHeader'] == 'x-forwarded-email'
            and proxy['allowLoopback'] and g['publicOrigin'] == origin
            and g['trustedProxies'] == ['127.0.0.1'] and g['auth']['mode'] == 'trusted-proxy'
            and g['tailscale']['mode'] == 'off' and g['bind'] == 'loopback'
            and proxy['deviceAutoApprove'] == dict(enabled=True, scopes=[
                'operator.read', 'operator.write', 'operator.approvals', 'operator.questions']),
            'Check proxy trust, identity and device scope policy')
    units = ['agenthub-google']
    routes_to_check = ['/', '/oauth2/auth', '/oauth2/start?rd=%2F']
    if args.portal:
        landing = check_portal(host)
        return_query = check_local_return(host, landing=landing)
        if landing == OFFICE:
            routes_to_check.extend([OFFICE, google_start(landing)])
            check_local_return(host, landing='/chat/main/agenthub-check')
        units.extend(['agenthub-caddy', 'agenthub-authelia', 'agenthub-portal-funnel'])
        bookmarks = ('/authelia', '/authelia/', '/authelia/2fa/one-time-password')
        routes_to_check += ['/login/resume', '/login', '/login/local', '/login/google', *bookmarks,
                            '/authelia?' + return_query, '/authelia/?' + return_query, '/chat/main']
    else:
        units.append('agenthub-google-funnel')
    for unit in units:
        subprocess.run(['systemctl', '--user', 'is-active', '--quiet', unit], check=True)
    for path in routes_to_check:
        conn = http.client.HTTPSConnection(host, timeout=18)
        try:
            conn.request('GET', path, headers={'Accept': 'text/html'})
            resp = conn.getresponse()
            body = resp.read()
            if path in ('/', '/login') and args.portal:
                require(resp.status == 200 and b'href="/login/local"' in body
                        and b'href="/login/google"' in body and b'data-openclaw-control-ui' not in body,
                        'Expected both sign-in options')
                require(b'href="http://127.0.0.1:47444/"' in body and b':47357' not in body,
                        'Expected the local portal shortcut, not the direct gateway')
            elif path in ('/login/local', '/login/google'):
                local = path.endswith('/local')
                dest = landing if local else google_start(landing)
                cookie = resp.getheader('Set-Cookie', '')
                require(resp.status == 303 and resp.getheader('Location') == dest
                        and cookie.startswith('__Host-ah-route=' + path.split('/')[-1] + ';')
                        and 'Secure' in cookie and 'HttpOnly' in cookie, 'Invalid login route')
            elif args.portal and path in bookmarks:
                require(resp.status == 303 and resp.getheader('Location') == '/login/local',
                        'Authelia bookmark without rd should restart the local login route')
            elif path.startswith('/authelia?'):
                require(resp.status == 303 and resp.getheader('Location') == '/authelia/?' + return_query,
                        'Adding a slash must preserve the complete Authelia return query')
            elif path.startswith('/authelia/?'):
                require(resp.status == 200 and b'./static/js/index.CH9gMMud.js' in body, 'Missing Authelia portal')
            elif path in (CHAT, OFFICE, '/login/resume'):
                require(resp.status == 303 and resp.getheader('Location') == '/login',
                        'Expected sign-in before chat')
            elif path == '/':
                require(resp.status == 403 and b'Google' in body and b'data-openclaw-control-ui' not in body,
                        'Expected Google sign-in page only')
            elif path == '/oauth2/auth':
                require(resp.status == 401, 'Expected anonymous session denied')
            else:
                dest = urlsplit(resp.getheader('location', ''))
                q = parse_qs(dest.query)
                require(resp.status == 302 and dest.scheme == 'https' and dest.hostname == 'accounts.google.com'
                        and q.get('redirect_uri') == [origin + '/oauth2/callback']
                        and set(q['scope'][0].split()) == {'openid', 'email'}
                        and q.get('code_challenge_method') == ['S256'] and q.get('nonce') and q.get('state'),
                        'Check Google callback and scope')
        finally:
            conn.close()
    print('HTTPS 443, anonymous access denied, Google authorization redirect OK')
    if args.portal:
        print('Dual sign-in homepage, Authelia account and login routes OK')


if __name__ == '__main__':
    main()
