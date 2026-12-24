"""Start a short-lived, clean-room Gateway and check both HTTP health endpoints."""
import http.client
import os
from pathlib import Path
import secrets
import shutil
import socket
import subprocess
import tempfile
import time


def test_gateway():
    cli = shutil.which("openclaw")
    if not cli:
        raise SystemExit("PATH 未找到 openclaw")
    with tempfile.TemporaryDirectory(prefix="agenthub-test-") as home:
        env = {"PATH": os.environ["PATH"], "HOME": home, "TMPDIR": home,
               "LANG": "C.UTF-8", "OPENCLAW_DISABLE_BONJOUR": "1",
               "OPENCLAW_GATEWAY_TOKEN": secrets.token_hex(32)}
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        log = Path(home) / "gateway.log"
        args = [cli, "gateway", "run", "--allow-unconfigured", "--port", str(port),
                "--bind", "loopback", "--auth", "token", "--tailscale", "off"]
        with log.open("wb") as output:
            proc = subprocess.Popen(args, env=env, cwd=home, stdin=subprocess.DEVNULL,
                                    stdout=output, stderr=subprocess.STDOUT)
            try:
                for endpoint in ("/healthz", "/readyz"):
                    deadline = time.monotonic() + 75
                    while proc.poll() is None and time.monotonic() < deadline:
                        client = http.client.HTTPConnection("127.0.0.1", port, timeout=2)
                        try:
                            client.request("GET", endpoint)
                            response = client.getresponse()
                            if response.status == 200:
                                print(endpoint, response.status, flush=True)
                                break
                        except (OSError, http.client.HTTPException):
                            pass
                        finally:
                            client.close()
                        time.sleep(0.5)
                    else:
                        raise SystemExit(f"Gateway 检查失败 {endpoint}，退出状态 {proc.poll()}")
            finally:
                if proc.poll() is None:
                    proc.terminate()
                    try:
                        proc.wait(timeout=30)
                    except subprocess.TimeoutExpired:
                        proc.kill()
                        proc.wait()
        with socket.socket() as sock:
            sock.settimeout(2)
            if sock.connect_ex(("127.0.0.1", port)) == 0:
                raise SystemExit("临时端口仍然处于监听状态")
        print("临时 Gateway 已退出，回环端口已关闭")


if __name__ == "__main__":
    test_gateway()
