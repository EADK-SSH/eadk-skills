#!/usr/bin/env python3
"""Fetch one board's ssh-bridge control help (Markdown/text) and optionally save it."""
from __future__ import annotations

import argparse
import shlex
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request

DEFAULT_PORT = 18081


def fetch_http(url: str, timeout: int) -> str:
    req = urllib.request.Request(url, headers={"Accept": "text/plain"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read().decode("utf-8", "replace")


def fetch_ssh(host: str, ssh_port: int, port: int, path: str, timeout: int) -> str:
    url = f"http://127.0.0.1:{port}{path}"
    cmd = [
        "ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=6",
        "-p", str(ssh_port), host,
        f"curl -fsS --max-time {timeout} {shlex.quote(url)}",
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout + 10)
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr.strip() or f"ssh failed ({proc.returncode})")
    return proc.stdout


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Fetch ssh-bridge per-board control help")
    parser.add_argument("--board", required=True, help="board/channel name, e.g. ok3568")
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--base-url", help="HTTP base URL, default http://127.0.0.1:18081")
    source.add_argument("--ssh", help="SSH host, e.g. yanggan@10.168.21.168; query its localhost")
    parser.add_argument("--ssh-port", type=int, default=22)
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    parser.add_argument("--timeout", type=int, default=10)
    parser.add_argument("--out", help="write UTF-8 Markdown to this path; default stdout")
    args = parser.parse_args(argv)
    if not args.base_url and not args.ssh:
        args.base_url = f"http://127.0.0.1:{args.port}"
    path = "/agent-help/" + urllib.parse.quote(args.board, safe="")
    try:
        if args.ssh:
            text = fetch_ssh(args.ssh, args.ssh_port, args.port, path, args.timeout)
        else:
            text = fetch_http(args.base_url.rstrip("/") + path, args.timeout)
    except (urllib.error.URLError, OSError, ValueError, RuntimeError) as exc:
        print(f"failed: {exc}", file=sys.stderr)
        return 1
    if args.out:
        with open(args.out, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
        print(f"saved: {args.out} ({len(text.encode('utf-8'))} bytes)")
    else:
        sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
