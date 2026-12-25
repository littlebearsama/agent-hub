"""Render the optional owner-only office landing on top of the existing dual login."""
from urllib.parse import quote

CHAT = '/chat/main'
OFFICE = '/plugin?plugin=hub-office&id=office'


def google_start(target):
    if target not in (OFFICE, CHAT):
        raise ValueError('Unknown login target')
    return '/oauth2/start?rd=' + quote(target, safe='')


def office_routes(template):
    if template.count(CHAT) != 1 or template.count(google_start(CHAT)) != 1:
        raise ValueError('Unexpected Caddy routing template')
    # Only explicit provider selection advances to the protected Office.
    return (template.replace(CHAT, OFFICE).replace(google_start(CHAT), google_start(OFFICE))
            .replace('original chat URL', 'original office URL'))
