"""Run capture control on loopback and optional mobile signaling on TLS."""
import argparse
import asyncio
from ipaddress import IPv4Address, IPv4Network
import json
import os
from pathlib import Path
from urllib.parse import urlsplit

import uvicorn

from apps.api.gymvision_api.database import BackendSettings
from apps.api.gymvision_api.settings import WEB_PORT_KEY, get_project_port

from .mobile import mobile_app, Pairing
from .operator import operator_app
from .network import PRIVATE_NETWORKS
from .session import Session


async def serve(options):
    session = Session()
    pairing = Pairing()
    origin = None
    if options.lan:
        address = IPv4Address(options.lan)
        subnet = IPv4Network(options.subnet)
        if address not in subnet or not any(subnet.subnet_of(network) for network in PRIVATE_NETWORKS):
            raise ValueError("L'indirizzo di ascolto deve appartenere alla LAN privata configurata")
        origin = f"https://{options.lan_name or address}:{options.lan_port}"
        if urlsplit(origin).netloc != origin[8:]:
            raise ValueError("Nome HTTPS non valido")
    endpoints = {}
    if options.ip_config:
        for alias, item in json.loads(options.ip_config.read_text(encoding="utf-8")).items():
            endpoints[alias] = (item["url"], {(item["ip"], int(item["port"]))})
    operator = operator_app(session, pairing, options.port, options.output, options.model,
                            origin, options.fixture, endpoints, options.rtmp_port,
                            dashboard_origin=f"http://127.0.0.1:{options.web_port}")
    servers = [uvicorn.Server(uvicorn.Config(operator, host="127.0.0.1", port=options.port,
                                              proxy_headers=False, access_log=False))]
    if origin:
        servers.append(uvicorn.Server(uvicorn.Config(
            mobile_app(session, pairing, origin, options.subnet), host=options.lan, port=options.lan_port,
            ssl_certfile=options.certificate, ssl_keyfile=options.key, proxy_headers=False,
            access_log=False, limit_concurrency=16)))
    tasks = [asyncio.create_task(server.serve()) for server in servers]
    try:
        completed, _ = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
        for task in completed:
            task.result()
    finally:
        pairing.revoke()
        session.close()
        for server in servers:
            server.should_exit = True
        await asyncio.gather(*tasks, return_exceptions=True)
        await asyncio.to_thread(session.join)


def main():
    parser = argparse.ArgumentParser(description="Cattura live GymVision")
    parser.add_argument("--port", type=int, default=8016)
    parser.add_argument("--web-port", type=int, default=get_project_port(WEB_PORT_KEY))
    parser.add_argument("--lan")
    parser.add_argument("--lan-name")
    parser.add_argument("--subnet")
    parser.add_argument("--lan-port", type=int, default=8446)
    parser.add_argument("--certificate", type=Path)
    parser.add_argument("--key", type=Path)
    parser.add_argument("--fixture", type=Path)
    parser.add_argument("--ip-config", type=Path)
    parser.add_argument("--rtmp-port", type=int)
    parser.add_argument("--output", type=Path,
                        default=BackendSettings.load().storage / "live")
    parser.add_argument("--model", type=Path,
                        default=Path(os.getenv("GYMVISION_POSE_MODELS", ".runtime/pose-models"))
                        / "pose_landmarker_lite.task")
    options = parser.parse_args()
    if options.lan and not all((options.subnet, options.certificate, options.key)):
        parser.error("Per la LAN servono subnet, certificato e chiave TLS")
    asyncio.run(serve(options))


if __name__ == "__main__":
    main()
