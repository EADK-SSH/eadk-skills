#!/usr/bin/env python3
"""List EADK SSH Bridge boards and SSH links from a local or remote host."""
from __future__ import annotations

import argparse
import json
import shlex
import subprocess
import sys
import urllib.error
import urllib.request

DEFAULT_PORT = 18081


def fetch_http(url: str, timeout: int) -> dict:
    req = urllib.request.Request(url, headers={"Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8", "replace"))


def fetch_ssh(host: str, ssh_port: int, port: int, path: str, timeout: int) -> dict:
    url = f"http://127.0.0.1:{port}{path}"
    cmd = [
        "ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=6",
        "-p", str(ssh_port), host,
        f"curl -fsS --max-time {timeout} {shlex.quote(url)}",
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout + 10)
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr.strip() or f"ssh failed ({proc.returncode})")
    return json.loads(proc.stdout)


def fetch(args, path: str) -> dict:
    if args.ssh:
        return fetch_ssh(args.ssh, args.ssh_port, args.port, path, args.timeout)
    return fetch_http(args.base_url.rstrip("/") + path, args.timeout)


def build_inventory(args) -> dict:
    status = fetch(args, "/status")
    try:
        boards_cfg = fetch(args, "/boards")
    except Exception:  # noqa: BLE001
        boards_cfg = {}

    status_by_name = {
        str(item.get("board_name") or item.get("name") or ""): item
        for item in status.get("bridges", [])
    }
    entries: list[dict] = []
    seen: set[str] = set()

    def add(raw: dict, kind: str) -> None:
        name = str(raw.get("name") or raw.get("board_name") or "")
        if not name or name in seen:
            return
        seen.add(name)
        state = status_by_name.get(name, {})
        is_serial = str(raw.get("type") or state.get("channel_type") or kind) == "serial"
        target = ""
        if is_serial:
            target = str(raw.get("serial_device") or state.get("serial_device") or "")
        else:
            host = raw.get("target_host") or state.get("target_host") or ""
            port = raw.get("target_port") or state.get("target_port") or ""
            user = raw.get("target_username") or state.get("target_username") or ""
            target = f"{user + '@' if user else ''}{host}{':' + str(port) if port else ''}"
        entries.append({
            "name": name,
            "type": "serial" if is_serial else "ssh",
            "kind": "board" if is_serial else "link",
            "enabled": bool(raw.get("enable", state.get("running", False))),
            "running": bool(state.get("running", raw.get("running", False))),
            "device": str(raw.get("serial_device") or state.get("serial_device") or ""),
            "target": target,
            "baudrate": raw.get("baudrate") or state.get("baudrate"),
            "ssh_port": raw.get("port") or state.get("ssh_port"),
        })

    for board in boards_cfg.get("boards", []):
        add(board, "board")
    for link in boards_cfg.get("links", []):
        add(link, "link")
    for bridge in status.get("bridges", []):
        name = str(bridge.get("board_name") or "")
        if bridge.get("channel_type") == "serial":
            add(bridge, "board")
        else:
            add(bridge, "link")

    return {
        "source": f"ssh://{args.ssh}:{args.ssh_port}" if args.ssh else args.base_url.rstrip("/"),
        "http_port": status.get("http_port"),
        "bridge_count": status.get("bridge_count"),
        "boards": [item for item in entries if item["kind"] == "board"],
        "links": [item for item in entries if item["kind"] == "link"],
    }


def emit_text(data: dict) -> None:
    print(f"Source: {data['source']}")
    print(f"HTTP port: {data.get('http_port')}  bridge_count: {data.get('bridge_count')}")
    for kind, label in (("boards", "Boards"), ("links", "Links")):
        items = data.get(kind, [])
        print(f"{label} ({len(items)}):")
        if not items:
            print("  (none)")
            continue
        for item in items:
            detail = item["device"] if item["type"] == "serial" else item["target"]
            extra = ""
            if item["type"] == "serial" and item.get("baudrate"):
                extra = f" @{item['baudrate']}"
            print(
                f"  {item['name']}  [{item['type']}]  {detail}{extra}  "
                f"enabled={'yes' if item['enabled'] else 'no'}  "
                f"running={'yes' if item['running'] else 'no'}"
            )


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="List ssh-bridge boards and SSH links")
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--base-url", help="HTTP base URL, default http://127.0.0.1:18081")
    source.add_argument("--ssh", help="SSH host, e.g. yanggan@10.168.21.168; query its localhost")
    parser.add_argument("--ssh-port", type=int, default=22, help="SSH port for --ssh")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT, help="ssh-bridge HTTP port")
    parser.add_argument("--timeout", type=int, default=8)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    if not args.base_url and not args.ssh:
        args.base_url = f"http://127.0.0.1:{args.port}"
    try:
        data = build_inventory(args)
    except (urllib.error.URLError, OSError, ValueError, RuntimeError) as exc:
        if args.json:
            print(json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False, indent=2))
        else:
            print(f"failed: {exc}", file=sys.stderr)
        return 1
    if args.json:
        print(json.dumps({"ok": True, **data}, ensure_ascii=False, indent=2))
    else:
        emit_text(data)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
