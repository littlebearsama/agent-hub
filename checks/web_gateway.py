"""Validate the local AgentHub service, optionally requesting one inert Web decision."""
import argparse
import http.client
import json
from pathlib import Path
import secrets
import subprocess

UNIT = "openclaw-gateway-agenthub.service"
PORT = 47357
CLI = ["openclaw", "--profile", "agenthub"]


def output(*args, timeout=30):
    result = subprocess.run(args, stdout=subprocess.PIPE, text=True, timeout=timeout, check=True)
    return result.stdout.strip()


def check_service():
    for test, expected in (("is-enabled", "enabled"), ("is-active", "active")):
        if output("systemctl", "--user", test, UNIT) != expected:
            raise SystemExit("AgentHub service is not " + expected)
    config = json.loads((Path.home() / ".openclaw-agenthub/openclaw.json").read_text())
    gateway = config["gateway"]
    auth = gateway["auth"]
    token = auth["mode"] == "token" and auth.get("token")
    password = auth["mode"] == "password" and auth.get("password")
    trusted = (auth["mode"] == "trusted-proxy" and auth.get("password")
               and gateway.get("tailscale", {}).get("mode") == "off"
               and gateway.get("trustedProxies") == ["127.0.0.1"]
               and auth.get("trustedProxy", {}).get("allowUsers")
               and auth.get("allowTailscale") is False)
    if (gateway["mode"] != "local" or gateway["bind"] != "loopback"
            or not (token or password or trusted)):
        raise SystemExit("Expected authenticated loopback mode")
    if gateway.get("tailscale", {}).get("mode") == "funnel":
        if not password or auth.get("allowTailscale") is not False:
            raise SystemExit("Expected password-only Funnel with device checks")
    addresses = {line.split()[3] for line in
                 output("ss", "-H", "-lnt", f"sport = :{PORT}").splitlines()}
    if not addresses or not addresses <= {f"127.0.0.1:{PORT}", f"[::1]:{PORT}"}:
        raise SystemExit("Unexpected listener configuration")
    for route in ("/readyz", "/"):
        client = http.client.HTTPConnection("127.0.0.1", PORT, timeout=5)
        try:
            client.request("GET", route)
            response = client.getresponse()
            body = response.read()
            if response.status != 200 or (route == "/readyz" and not json.loads(body)["ready"]):
                raise SystemExit(f"Not ready: {route}")
            if route == "/" and b"data-openclaw-control-ui" not in body:
                raise SystemExit("Missing Control UI")
        finally:
            client.close()
    status = json.loads(output(*CLI, "gateway", "status", "--json"))
    if not status["rpc"].get("ok") or status["gateway"].get("port") != PORT:
        raise SystemExit("AgentHub RPC check failed")
    print("AgentHub: enabled, active, loopback only, ready, UI assets and CLI RPC OK")
    if trusted:
        print("浏览器请通过 HTTPS 登录代理访问。网关端口 47357 仅用于后端连接。")
    else:
        print(f"本机控制台 http://127.0.0.1:{PORT}/")


def approval_test(expected):
    # This is a decision request only. No command executor is attached.
    marker = "echo AGENTHUB_WEB_" + secrets.token_hex(6)
    print("Review this simulated request in the connected browser:", marker, flush=True)
    params = {"command": marker, "host": "gateway", "ask": "always", "timeoutMs": 120000,
              "agentId": "main", "sessionKey": "agent:main:agenthub-check"}
    result = json.loads(output(*CLI, "gateway", "call", "exec.approval.request",
                               "--params", json.dumps(params), "--json",
                               "--timeout", "130000", timeout=145))
    record = json.loads(output(*CLI, "gateway", "call", "approval.get", "--admin",
                               "--params", json.dumps({"id": result["id"]}), "--json"))["approval"]
    if (result["decision"] != expected or record.get("reason") != "user"
            or record.get("decision") != expected
            or record["presentation"]["commandText"] != marker):
        raise SystemExit(f"Unexpected outcome: {record.get('reason')} / {record.get('decision')}")
    print("Recorded decision:", expected)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--request", choices=["deny", "allow-once"])
    args = parser.parse_args()
    check_service()
    if args.request:
        approval_test(args.request)
