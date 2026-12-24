"""Inspect effective ingress without printing the network map, device IDs or secrets."""
from ipaddress import ip_address, ip_network
import json
import subprocess
from pathlib import Path

CLI = Path.home() / '.local/bin/agenthub-ts'


def check_ports(addresses, rules):
    local = [ip_address(addr) for addr in addresses]
    if not local or rules is None:
        raise ValueError('缺少节点地址或有效网络规则')
    web = False
    for rule in rules:
        for dst in rule.get('Dsts') or []:
            net = ip_network(dst['Net'])
            if not any(addr in net for addr in local):
                continue
            proto = set(rule.get('IPProto') or [])
            if proto and proto <= {1, 58}:
                continue  # ICMP is not a local port.
            if proto != {6} or dst.get('Ports') != {'First': 443, 'Last': 443}:
                raise ValueError('存在 HTTPS 专用端口之外的入站规则')
            web = True
    if not web:
        raise ValueError('尚未确认本节点收到 TCP 443 授权')


def query(*args):
    return json.loads(subprocess.check_output([CLI, *args], timeout=15))


def main():
    status = query('status', '--json')
    if status['BackendState'] != 'Running' or not status['Self']['Online']:
        raise ValueError('节点不在线')
    check_ports(status['TailscaleIPs'], query('debug', 'netmap')['PacketFilter'])
    print('当前节点的入站端口仅 TCP 443，请在管理台另行核实源身份')
    dns = status['Self']['DNSName'].rstrip('.')
    if not dns or dns not in (status.get('CertDomains') or []):
        raise ValueError('此节点尚未获得 HTTPS 证书签发权限')
    print('MagicDNS 节点名可申请 HTTPS 证书')


if __name__ == '__main__':
    try:
        main()
    except (ValueError, KeyError, TypeError, OSError, subprocess.SubprocessError) as exc:
        raise SystemExit(f'未通过预检，保持禁止入站。{exc}') from None
