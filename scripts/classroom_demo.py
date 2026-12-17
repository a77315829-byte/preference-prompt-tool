"""Serve an isolated offline demo on loopback or one explicitly selected LAN address."""
import argparse
from ipaddress import ip_address, ip_network
import os
from pathlib import Path
import socket
import sys

ROOT = Path(__file__).resolve().parents[1]
PRIVATE = tuple(map(ip_network, ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")))


def select_host(host):
    if host == "127.0.0.1":
        return host
    if host == "auto":
        # UDP connect selects the local interface. No datagram is sent.
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.connect(("192.0.2.1", 9))
            host = sock.getsockname()[0]
    if not any(ip_address(host) in subnet for subnet in PRIVATE):
        raise ValueError("학교 공유기 또는 개인 핫스팟의 내부 IPv4 주소를 사용해 주세요.")
    return host


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8018)
    args = parser.parse_args()
    host = select_host(args.host)
    for key in list(os.environ):
        if key.startswith(("OPENAI_", "PPT_")) or key.endswith(("_API_KEY", "_API_TOKEN")):
            del os.environ[key]
    store = ROOT / "tmp" / "classroom"
    store.mkdir(exist_ok=True, parents=True)
    os.environ.update(PYTHON_DOTENV_DISABLED="1", LITELLM_LOCAL_MODEL_COST_MAP="True",
                      PPT_DB_PATH=str(store / "demo.db"), PPT_COOKIE_SECURE="0",
                      PPT_LIVE="0", PPT_MINUTES_AI_LIVE="0", OPENAI_API_KEY="")
    sys.path.insert(0, str(ROOT))
    from hosting_server import HostedServer, make_handler
    handler = make_handler(ROOT / "frontend" / "dist")
    import api_server
    if api_server.LIVE or os.getenv("OPENAI_API_KEY") or os.getenv("PPT_MINUTES_AI_LIVE") != "0":
        raise RuntimeError("데모 모드를 확인할 수 없습니다.")
    with HostedServer((host, args.port), handler) as server:
        print(f"\nRevealed   http://{host}:{server.server_port}/\n"
              "데모 전용 계정을 사용하세요. 실제 회의 내용이나 비밀번호는 입력하지 마세요.\n"
              "종료하려면 Ctrl+C를 누르세요.", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
