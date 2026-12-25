"""Render the optional owner-only office landing on top of the existing dual login."""
from urllib.parse import quote

CHAT = '/chat/main'
OFFICE = '/plugin?plugin=hub-office&id=office'


def google_start(target):
    if target not in (OFFICE, CHAT):
        raise ValueError('Unknown login target')
    return '/oauth2/start?rd=' + quote(target, safe='')


def office_routes(template):
    if template.count(CHAT) != 2 or template.count(google_start(CHAT)) != 1:
        raise ValueError('Unexpected Caddy routing template')
    # Only a routing hint. The destination still goes through the full login proxy.
    resume = '''		@resume {
			path /
			method GET HEAD
			not header Upgrade websocket
			expression `({cookie.__Host-ah-route} == "local" && {cookie.ah_authelia} != "") || ({cookie.__Host-ah-route} != "local" && {cookie.__Host-agenthub} != "")`
		}
		redir @resume ''' + OFFICE + ''' 303
'''
    return (template.replace(CHAT, OFFICE).replace(google_start(CHAT), google_start(OFFICE))
            .replace('original chat URL', 'original office URL')
            .replace('\t\thandle @home {', resume + '\t\thandle @home {'))
