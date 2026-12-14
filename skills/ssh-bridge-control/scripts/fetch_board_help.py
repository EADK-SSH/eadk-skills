#!/usr/bin/env python3
"""List boards/links and fetch one board's control help.

The request order is /agent-help, /boards, then /agent-help/<board>. The board
name is checked against the global manual and /boards first. If the name matches
one board/link exactly (or only one partial match exists), its help is saved to
<board>-控制方法.md in the current directory by default. When Python is being
used, eadk_board.py and eadk_board.md are downloaded to the current directory
(use --no-tools to skip). Without --board, the inventory is printed.
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
import shlex
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request

DEFAULT_PORT = 18081
TOOL_FILES = ("eadk_board.py", "eadk_board.md")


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


def fetch_text(args, path: str) -> str:
    if args.ssh:
        return fetch_ssh(args.ssh, args.ssh_port, args.port, path, args.timeout)
    return fetch_http(args.base_url.rstrip("/") + path, args.timeout)


def fetch_json(args, path: str) -> dict:
    return json.loads(fetch_text(args, path))


def inventory(data: dict):
    entries = []
    seen = set()
    for kind, key in (("board", "boards"), ("link", "links")):
        for item in data.get(key, []) or []:
            name = str(item.get("name") or item.get("board_name") or "")
            if name and name not in seen:
                seen.add(name)
                entries.append((name, kind))
    return entries


def help_names(text: str):
    names = []
    for match in re.finditer(r"/agent-help/([^\s)|`<>]+)", text or ""):
        name = urllib.parse.unquote(match.group(1)).strip(".,;")
        if name and name not in names:
            names.append(name)
    return names


def print_inventory(entries) -> None:
    for kind, label in (("board", "Boards"), ("link", "Links")):
        items = [name for name, item_kind in entries if item_kind == kind]
        print(f"{label} ({len(items)}):")
        if not items:
            print("  (none)")
            continue
        for name in items:
            print(f"  {name}")


def resolve_board(name: str, entries):
    lowered = name.lower()
    exact = [item for item in entries if item[0].lower() == lowered]
    if exact:
        return exact[0][0], []
    partial = [
        item for item in entries
        if lowered in item[0].lower() or item[0].lower() in lowered
    ]
    if len(partial) == 1:
        return partial[0][0], []
    return None, [item[0] for item in partial]


def default_output(board: str) -> Path:
    safe = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", board).strip(" .") or "board"
    return Path.cwd() / f"{safe}-控制方法.md"


def download_tools(args):
    out_dir = Path(args.tools_dir)
    try:
        out_dir.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        print(f"warning: could not create tools dir {out_dir}: {exc}", file=sys.stderr)
        return []
    downloaded = []
    for name in TOOL_FILES:
        try:
            text = fetch_text(args, f"/share/tools/{name}")
        except (urllib.error.URLError, OSError, ValueError, RuntimeError) as exc:
            print(f"warning: could not download {name}: {exc}", file=sys.stderr)
            continue
        path = out_dir / name
        try:
            with path.open("w", encoding="utf-8", newline="\n") as f:
                f.write(text)
        except OSError as exc:
            print(f"warning: could not save {path}: {exc}", file=sys.stderr)
            continue
        downloaded.append(path)
        print(f"downloaded: {path} ({len(text.encode('utf-8'))} bytes)")
    return downloaded


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        description="List ssh-bridge boards/links and fetch one board's control help"
    )
    parser.add_argument("--board", help="board/link name; omit to only list boards and links")
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--base-url", help="HTTP base URL, default http://127.0.0.1:18081")
    source.add_argument("--ssh", help="SSH host, e.g. yanggan@10.168.21.168; query its localhost")
    parser.add_argument("--ssh-port", type=int, default=22)
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    parser.add_argument("--timeout", type=int, default=10)
    parser.add_argument(
        "--out",
        help="output path; default: <board>-控制方法.md in current directory; use '-' for stdout",
    )
    parser.add_argument("--tools-dir", default=".", help="directory for eadk_board.py/.md")
    parser.add_argument(
        "--no-tools", dest="download_tools", action="store_false",
        help="do not download eadk_board.py/eadk_board.md",
    )
    parser.set_defaults(download_tools=True)
    args = parser.parse_args(argv)
    if not args.base_url and not args.ssh:
        args.base_url = f"http://127.0.0.1:{args.port}"

    global_help = ""
    try:
        global_help = fetch_text(args, "/agent-help")
        print(f"global-help: {len(global_help.encode('utf-8'))} bytes", file=sys.stderr)
    except (urllib.error.URLError, OSError, ValueError, RuntimeError) as exc:
        print(f"warning: could not fetch /agent-help ({exc})", file=sys.stderr)

    entries = []
    inventory_error = ""
    try:
        entries = inventory(fetch_json(args, "/boards"))
    except (urllib.error.URLError, OSError, ValueError, RuntimeError) as exc:
        inventory_error = str(exc)
    for name in help_names(global_help):
        if not any(name == existing for existing, _ in entries):
            entries.append((name, "board"))

    if not args.board:
        if inventory_error and not entries:
            print(f"failed to list boards: {inventory_error}", file=sys.stderr)
            return 1
        source_text = f"ssh://{args.ssh}:{args.ssh_port}" if args.ssh else args.base_url.rstrip("/")
        print(f"Source: {source_text}")
        print_inventory(entries)
        return 0

    if inventory_error and not entries:
        print(f"warning: could not list boards ({inventory_error}); using exact name",
              file=sys.stderr)
        board = args.board
    else:
        board, candidates = resolve_board(args.board, entries)
        if not board:
            print(f"未发现板子/通道: {args.board}", file=sys.stderr)
            if candidates:
                print("匹配到多个，请使用其中一个完整名称：", file=sys.stderr)
                for name in candidates:
                    print(f"  {name}", file=sys.stderr)
            else:
                print("当前板子/通道：", file=sys.stderr)
                print_inventory(entries)
            return 2
        if board != args.board:
            print(f"resolved: {args.board} -> {board}", file=sys.stderr)
        else:
            print(f"found: {board}", file=sys.stderr)

    path = "/agent-help/" + urllib.parse.quote(board, safe="")
    try:
        text = fetch_text(args, path)
    except (urllib.error.URLError, OSError, ValueError, RuntimeError) as exc:
        print(f"failed: {exc}", file=sys.stderr)
        if args.download_tools:
            download_tools(args)
        return 1
    if args.out == "-":
        out_path = None
    elif args.out:
        out_path = Path(args.out)
    else:
        out_path = default_output(board)
    if out_path:
        try:
            with out_path.open("w", encoding="utf-8", newline="\n") as f:
                f.write(text)
        except OSError as exc:
            print(f"failed to save {out_path}: {exc}", file=sys.stderr)
            return 1
        print(f"saved: {out_path} ({len(text.encode('utf-8'))} bytes)")
    else:
        sys.stdout.write(text)
    if args.download_tools:
        download_tools(args)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
