#!/usr/bin/env python3
"""Install or uninstall the EADK SSH Bridge release on Windows/Linux.

Stdlib-only. Prints a single JSON object with --json.
"""
from __future__ import annotations

import argparse
import base64
import json
import os
import platform
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
import zipfile
from pathlib import Path

DEFAULT_MANIFEST = "https://raw.githubusercontent.com/EADK-SSH/ssh-bridge-releases/{branch}/UPDATE.json"
PRODUCT_DIR = "ssh-bridge"
VERSION_FILE = "VERSION.txt"
CONFIG_NAME = "ssh_bridge_config.json"
LINUX_PACKAGE = "ssh-bridge"
LINUX_SERVICE = "ssh-bridge-manager.service"
LINUX_CONFIG = Path("/etc/ssh-bridge") / CONFIG_NAME
RELEASE_DOWNLOAD = "https://github.com/EADK-SSH/ssh-bridge-releases/releases/download"


def mirror_url(url: str) -> str:
    """Optional, explicitly configured mirror; never use an implicit third-party proxy."""
    mirror = os.environ.get("EADK_SSH_BRIDGE_MIRROR", "").strip()
    return mirror.rstrip("/") + "/" + url if mirror else ""


def emit(obj, as_json):
    if as_json:
        print(json.dumps(obj, ensure_ascii=False, indent=2))
    else:
        for k, v in obj.items():
            print(f"{k}: {v}")


def fail(msg, as_json, **extra):
    obj = {"ok": False, "error": msg}
    obj.update(extra)
    emit(obj, as_json)
    return 1


def norm_arch(machine: str) -> str:
    m = (machine or "").lower()
    if m in ("amd64", "x86_64", "x64"):
        return "x86_64"
    if m in ("arm64", "aarch64"):
        return "aarch64"
    if m in ("x86", "i386", "i686"):
        return "x86"
    return m


def is_windows() -> bool:
    return os.name == "nt"


def branch_for(system: str, arch: str) -> str:
    return f"{system}_{arch}"


def version_key(value: str) -> str:
    """Normalize deb/rpm version spellings: 20261212-082122 == 20261212.082122."""
    return str(value or "").strip().replace(".", "-")


def linux_package_kind() -> str:
    """Choose the native package manager; deb on Debian/Ubuntu, rpm on Fedora/RHEL/SUSE."""
    if shutil.which("apt-get") and shutil.which("dpkg"):
        return "deb"
    if shutil.which("rpm") and (shutil.which("dnf") or shutil.which("yum") or shutil.which("zypper")):
        return "rpm"
    raise RuntimeError("no supported Linux package manager (need apt/dpkg or dnf/yum/rpm)")


def linux_package_asset(version: str, arch: str, kind: str) -> tuple[str, str]:
    if kind == "deb":
        pkg_arch = "arm64" if arch == "aarch64" else "amd64"
        name = f"ssh-bridge_{version}_{pkg_arch}.deb"
    else:
        pkg_arch = "aarch64" if arch == "aarch64" else "x86_64"
        name = f"ssh-bridge-{version.replace('-', '.')}-1.{pkg_arch}.rpm"
    return name, f"{RELEASE_DOWNLOAD}/v{version}/{name}"


def run_capture(cmd: list[str], timeout: int = 600, env: dict | None = None) -> tuple[int, str]:
    proc = subprocess.run(
        cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        text=True, errors="replace", timeout=timeout, env=env,
    )
    return proc.returncode, proc.stdout or ""


def linux_package_installed(kind: str) -> bool:
    try:
        if kind == "deb":
            rc, out = run_capture(
                ["dpkg-query", "-W", "-f=${Status}", LINUX_PACKAGE], timeout=10
            )
            return rc == 0 and "install ok installed" in out
        rc, out = run_capture(["rpm", "-q", LINUX_PACKAGE], timeout=10)
        return rc == 0 and out.strip().startswith(LINUX_PACKAGE)
    except Exception:
        return False


def linux_service_status() -> tuple[bool, bool]:
    if not shutil.which("systemctl"):
        return False, False
    active = run_capture(["systemctl", "is-active", "--quiet", LINUX_SERVICE], timeout=10)[0] == 0
    enabled = run_capture(["systemctl", "is-enabled", "--quiet", LINUX_SERVICE], timeout=10)[0] == 0
    return active, enabled


def install_linux_package(version: str, arch: str, args) -> dict:
    if os.geteuid() != 0:
        raise PermissionError("Linux deb/rpm install requires root; rerun with sudo")
    kind = linux_package_kind()
    pkg_name, url = linux_package_asset(version, arch, kind)
    work = Path(tempfile.mkdtemp(prefix="eadk-package-"))
    log_tail = ""
    try:
        pkg_path = work / pkg_name
        download(url, pkg_path)
        if kind == "deb":
            rc, out = run_capture(["dpkg-deb", "-f", str(pkg_path), "Version"], timeout=30)
            if rc != 0:
                raise RuntimeError(f"invalid deb package: {out[-500:]}")
            pkg_version = (out.strip().splitlines() or [""])[0]
        else:
            rc, out = run_capture(["rpm", "-qp", "--qf", "%{VERSION}", str(pkg_path)], timeout=30)
            if rc != 0:
                raise RuntimeError(f"invalid rpm package: {out[-500:]}")
            pkg_version = out.strip()
        if version_key(pkg_version) != version_key(version):
            raise RuntimeError(f"version mismatch: manifest={version}, package={pkg_version}")

        env = os.environ.copy()
        env["DEBIAN_FRONTEND"] = "noninteractive"
        if kind == "deb":
            rc, out = run_capture(["apt-get", "install", "-y", str(pkg_path)], timeout=900, env=env)
            log_tail = out[-3000:]
            if rc != 0:
                rc, out = run_capture(["dpkg", "-i", str(pkg_path)], timeout=600, env=env)
                log_tail += "\n" + out[-2000:]
                rc2, out2 = run_capture(["apt-get", "-f", "install", "-y"], timeout=600, env=env)
                log_tail += "\n" + out2[-2000:]
                if rc != 0 and rc2 != 0:
                    raise RuntimeError(f"deb install failed: {log_tail[-2000:]}")
        else:
            if shutil.which("dnf"):
                cmd = ["dnf", "install", "-y", str(pkg_path)]
            elif shutil.which("yum"):
                cmd = ["yum", "localinstall", "-y", str(pkg_path)]
            else:
                cmd = ["rpm", "-Uvh", "--replacepkgs", str(pkg_path)]
            rc, out = run_capture(cmd, timeout=900, env=env)
            log_tail = out[-3000:]
            if rc != 0:
                raise RuntimeError(f"rpm install failed: {log_tail[-2000:]}")

        if not linux_package_installed(kind):
            raise RuntimeError(f"package manager reported success but {LINUX_PACKAGE} is not installed")

        config_path = LINUX_CONFIG
        config_backup = None
        if config_path.is_file() and (args.port or args.inbound_port):
            data = load_json(config_path)
            changed = False
            if args.port:
                data.setdefault("default", {})["http_port"] = int(args.port)
                changed = True
            if args.inbound_port:
                data.setdefault("inbound_ssh", {})["port"] = int(args.inbound_port)
                changed = True
            if changed:
                config_backup = config_path.with_name(
                    config_path.name + ".bak-install-" + time.strftime("%Y%m%d-%H%M%S")
                )
                shutil.copy2(config_path, config_backup)
                save_json(config_path, data)

        # The package postinst enables/starts ssh-bridge-manager.service. For a
        # no-start test, stop it again; for no-enable, disable without masking it.
        if args.no_start:
            if shutil.which("systemctl"):
                run_capture(["systemctl", "stop", LINUX_SERVICE], timeout=30)
                if args.no_enable:
                    run_capture(["systemctl", "disable", LINUX_SERVICE], timeout=30)
            active, enabled = linux_service_status()
        else:
            if shutil.which("systemctl"):
                run_capture(["systemctl", "daemon-reload"], timeout=30)
                if not args.no_enable:
                    run_capture(["systemctl", "enable", LINUX_SERVICE], timeout=30)
                run_capture(["systemctl", "restart", LINUX_SERVICE], timeout=60)
                if args.no_enable:
                    run_capture(["systemctl", "disable", LINUX_SERVICE], timeout=30)
                active, enabled = linux_service_status()
                if not active:
                    raise RuntimeError("ssh-bridge-manager.service is not active after package install")
            else:
                # Non-systemd containers are outside the packaged service model.
                raise RuntimeError("systemd is required for deb/rpm service installation")

        config_data = load_json(config_path) if config_path.is_file() else {}
        port = int(config_data.get("default", {}).get("http_port") or 18081)
        health = wait_health(port, 40) if not args.no_start else None
        home_status, home_body, home_error = None, b"", "skipped by --no-start"
        if not args.no_start:
            if not health:
                home_error = "health check failed"
            else:
                try:
                    home_status, home_body = http_get(f"http://127.0.0.1:{port}/", timeout=8)
                    home_error = None
                except Exception as exc:  # noqa: BLE001
                    home_error = repr(exc)
        home_ok = bool(home_status == 200 and len(home_body) > 100)
        html_marker = b"EADK" in home_body or b"<!doctype" in home_body.lower() or b"<html" in home_body.lower()
        ok = bool(args.no_start or (health and home_ok and html_marker))
        if not args.no_enable and not enabled:
            ok = False
        if not ok:
            log_tail = (log_tail + "\n" + (home_error or "")).strip()
        result = {
            "ok": ok,
            "system": "linux",
            "arch": arch,
            "version": version,
            "install_method": kind,
            "package_manager": kind,
            "package_name": pkg_name,
            "package_path": None,
            "package_asset": pkg_name,
            "install_dir": "/usr/bin",
            "config_path": str(config_path),
            "config_backup": str(config_backup) if config_backup else None,
            "http_port": port,
            "url": f"http://127.0.0.1:{port}/",
            "lan_url": f"http://{lan_ip()}:{port}/" if lan_ip() else None,
            "health_ok": bool(health),
            "homepage_status": home_status,
            "homepage_ok": home_ok and html_marker,
            "homepage_error": home_error,
            "enabled": enabled,
            "enable_kind": "systemd system (package service)",
            "service": LINUX_SERVICE,
            "service_active": active,
            "service_enabled": enabled,
            "desktop_shortcut": None,
            "shortcuts_created": [],
            "shortcut_error": None,
            "started_pid": None,
            "stopped_pids": [],
            "fallback_reason": None,
            "manager": "/usr/bin/ssh_bridge_manager",
        }
        if not ok and log_tail:
            result["log_tail"] = log_tail[-3000:]
        return result
    finally:
        shutil.rmtree(work, ignore_errors=True)


def uninstall_linux_package(args, kind: str) -> dict:
    if os.geteuid() != 0:
        raise PermissionError("Linux package uninstall requires root; rerun with sudo")
    if shutil.which("systemctl"):
        run_capture(["systemctl", "stop", LINUX_SERVICE], timeout=30)
        run_capture(["systemctl", "disable", LINUX_SERVICE], timeout=30)
    if kind == "deb":
        action = "purge" if args.purge_config else "remove"
        rc, out = run_capture(["apt-get", action, "-y", LINUX_PACKAGE], timeout=600,
                              env={**os.environ, "DEBIAN_FRONTEND": "noninteractive"})
    else:
        if shutil.which("dnf"):
            cmd = ["dnf", "remove", "-y", LINUX_PACKAGE]
        elif shutil.which("yum"):
            cmd = ["yum", "remove", "-y", LINUX_PACKAGE]
        else:
            cmd = ["rpm", "-e", LINUX_PACKAGE]
        rc, out = run_capture(cmd, timeout=600)
        if args.purge_config and LINUX_CONFIG.is_file():
            try:
                LINUX_CONFIG.unlink()
            except OSError:
                pass
    errors = [] if rc == 0 else [f"package remove failed: {out[-1500:]}"]
    config_preserved = LINUX_CONFIG.is_file()
    return {
        "ok": not errors and not linux_package_installed(kind),
        "action": "uninstall",
        "system": "linux",
        "install_method": kind,
        "removed_install": not linux_package_installed(kind),
        "stopped_pids": [],
        "autostart_removed": [LINUX_SERVICE],
        "config_path": str(LINUX_CONFIG),
        "config_preserved": config_preserved,
        "config_removed": [] if config_preserved else [str(LINUX_CONFIG)],
        "errors": errors,
    }


def free_port(start: int, host: str = "127.0.0.1") -> int:
    for port in range(start, start + 200):
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            s.bind((host, port))
            return port
        except OSError:
            continue
        finally:
            s.close()
    raise RuntimeError(f"no free TCP port starting at {start}")


def can_write_dir(path: Path) -> bool:
    """True if we can actually create a file here (or in its nearest existing parent)."""
    p = path
    while not p.exists() and p.parent != p:
        p = p.parent
    if p.is_file():
        p = p.parent
    try:
        fd, name = tempfile.mkstemp(prefix=".eadk-write-", dir=str(p))
        os.close(fd)
        os.unlink(name)
        return True
    except OSError:
        return False


def download(url: str, dest: Path, timeout: int = 900) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    curl = shutil.which("curl")
    urls = [url]
    if url.startswith("https://github.com/") or url.startswith("https://raw.githubusercontent.com/"):
        mirror = mirror_url(url)
        if mirror:
            urls.append(mirror)
    last = None
    for idx, u in enumerate(urls):
        if idx:
            print(f"[download] 直连失败，尝试镜像: {u}", file=sys.stderr)
        if curl:
            cmd = [
                curl, "-L", "--fail", "--retry", "1", "--retry-delay", "2",
                "--connect-timeout", "15", "--max-time", str(timeout),
                "-o", str(dest), u,
            ]
            print(f"[download] {u}", file=sys.stderr)
            proc = subprocess.run(cmd)
            if proc.returncode == 0 and dest.exists() and dest.stat().st_size > 0:
                return
            last = f"curl {proc.returncode}"
            if dest.exists():
                dest.unlink()
            continue
        try:
            req = urllib.request.Request(u, headers={"User-Agent": "eadk-ssh-bridge-installer/1.0"})
            with urllib.request.urlopen(req, timeout=90) as src, dest.open("wb") as out:
                shutil.copyfileobj(src, out, 1024 * 1024)
            if dest.stat().st_size > 0:
                return
        except Exception as exc:  # noqa: BLE001
            last = repr(exc)
            if dest.exists():
                dest.unlink()
    raise RuntimeError(f"download failed: {last}")


def http_get(url: str, timeout: int = 5) -> tuple[int, bytes]:
    req = urllib.request.Request(url, headers={"User-Agent": "eadk-ssh-bridge-installer/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return int(getattr(r, "status", 200)), r.read(2 * 1024 * 1024)


def fetch_text(url: str, timeout: int = 30) -> str:
    """Fetch small text, preferring curl (works better through corporate TLS filters)."""
    curl = shutil.which("curl")
    urls = [url]
    if url.startswith("https://github.com/") or url.startswith("https://raw.githubusercontent.com/"):
        mirror = mirror_url(url)
        if mirror:
            urls.append(mirror)
    last = None
    for u in urls:
        if curl:
            proc = subprocess.run(
                [curl, "-fsSL", "--retry", "2", "--retry-delay", "1", "--max-time", str(timeout), u],
                stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            )
            if proc.returncode == 0 and proc.stdout:
                return proc.stdout.decode("utf-8-sig")
            last = proc.stderr.decode("utf-8", "replace")[:300]
        else:
            try:
                req = urllib.request.Request(u, headers={"User-Agent": "eadk-ssh-bridge-installer/1.0"})
                with urllib.request.urlopen(req, timeout=timeout) as r:
                    return r.read().decode("utf-8-sig")
            except Exception as exc:  # noqa: BLE001
                last = repr(exc)
    raise RuntimeError(f"fetch failed: {last}")


def wait_health(port: int, seconds: int = 40) -> dict | None:
    deadline = time.time() + seconds
    last = None
    while time.time() < deadline:
        try:
            status, body = http_get(f"http://127.0.0.1:{port}/health", timeout=3)
            if status == 200:
                data = json.loads(body.decode("utf-8", "replace"))
                if data.get("tool") == "ssh-bridge":
                    return data
        except Exception as exc:  # noqa: BLE001
            last = exc
        time.sleep(0.8)
    if last:
        print(f"[health] last error: {last}", file=sys.stderr)
    return None


def lan_ip() -> str | None:
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        return ip if not ip.startswith("127.") else None
    except Exception:  # noqa: BLE001
        return None
    finally:
        s.close()


def stop_processes_under(install_dir: Path) -> list[int]:
    """Stop only manager/desktop processes whose executable is inside install_dir."""
    if not is_windows():
        pids = []
        for proc in Path("/proc").iterdir():
            if not proc.name.isdigit():
                continue
            try:
                exe = os.readlink(proc / "exe")
            except OSError:
                continue
            if str(install_dir) in exe and Path(exe).name in ("ssh_bridge_manager", "ssh_bridge_desktop"):
                pids.append(int(proc.name))
        for pid in pids:
            try:
                os.kill(pid, 15)
            except OSError:
                pass
        return pids
    ps = (
        "Get-CimInstance Win32_Process | Where-Object { $_.ExecutablePath -and "
        f"$_.ExecutablePath.StartsWith('{str(install_dir).replace(chr(39), chr(39)*2)}') "
        "} | Select-Object -ExpandProperty ProcessId"
    )
    try:
        out = subprocess.check_output(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", ps],
            text=True, stderr=subprocess.DEVNULL, timeout=20,
        )
        pids = [int(x) for x in out.split() if x.strip().isdigit()]
    except Exception:  # noqa: BLE001
        return []
    for pid in pids:
        subprocess.run(["taskkill", "/PID", str(pid), "/F"], stdout=subprocess.DEVNULL,
                       stderr=subprocess.DEVNULL)
    return pids


def find_package_root(extract_dir: Path) -> Path | None:
    if (extract_dir / PRODUCT_DIR / "ssh_bridge_manager.exe").exists():
        return extract_dir / PRODUCT_DIR
    if (extract_dir / PRODUCT_DIR / "ssh_bridge_manager").exists():
        return extract_dir / PRODUCT_DIR
    for child in extract_dir.iterdir():
        if child.is_dir() and (child / "ssh_bridge_manager.exe").exists():
            return child
        if child.is_dir() and (child / "ssh_bridge_manager").exists():
            return child
    return None


def copy_package(src: Path, dst: Path) -> None:
    dst.mkdir(parents=True, exist_ok=True)
    ignore = shutil.ignore_patterns("work", "__MACOSX", "*.log", "*.bak", "*.bak-*")
    for item in src.iterdir():
        if item.name in ("work", "__MACOSX"):
            continue
        target = dst / item.name
        if item.is_dir():
            shutil.copytree(item, target, dirs_exist_ok=True, ignore=ignore)
        else:
            shutil.copy2(item, target)


def load_json(path: Path) -> dict:
    with path.open("r", encoding="utf-8-sig") as f:
        return json.load(f)


def save_json(path: Path, data: dict) -> None:
    tmp = path.with_name(path.name + ".tmp")
    with tmp.open("w", encoding="utf-8", newline="\n") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.write("\n")
    os.replace(tmp, path)


def prepare_config(example: Path, config_path: Path, work_dir: Path, log_dir: Path,
                   requested_port: int | None, requested_inbound: int | None) -> tuple[dict, bool, Path | None]:
    config_path.parent.mkdir(parents=True, exist_ok=True)
    work_dir.mkdir(parents=True, exist_ok=True)
    log_dir.mkdir(parents=True, exist_ok=True)
    backup = None
    created = not config_path.exists()
    if created:
        data = load_json(example)
    else:
        backup = config_path.with_name(config_path.name + ".bak-install-" + time.strftime("%Y%m%d-%H%M%S"))
        shutil.copy2(config_path, backup)
        data = load_json(config_path)

    default = data.setdefault("default", {})
    changed = False
    if requested_port is not None and (created or not default.get("http_port")):
        default["http_port"] = requested_port
        changed = True
    if not default.get("http_port"):
        default["http_port"] = free_port(18081)
        changed = True
    if not default.get("work_dir"):
        default["work_dir"] = str(work_dir)
        changed = True
    if not default.get("log_dir"):
        default["log_dir"] = str(log_dir)
        changed = True

    inbound = data.setdefault("inbound_ssh", {})
    if not inbound.get("port"):
        inbound["port"] = requested_inbound or free_port(2222)
        changed = True
    elif requested_inbound is not None and created:
        inbound["port"] = requested_inbound
        changed = True

    if created or changed:
        save_json(config_path, data)
    return data, created, backup


def _powershell_encoded(script: str, env: dict) -> tuple[int, str]:
    encoded = base64.b64encode(script.encode("utf-16le")).decode("ascii")
    proc = subprocess.run(
        ["powershell", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
         "-EncodedCommand", encoded],
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
        errors="replace", timeout=45, env=env,
    )
    return proc.returncode, proc.stdout or ""


def create_windows_desktop_shortcut(target: Path, install_dir: Path) -> Path:
    """Create the user's Desktop shortcut to ssh_bridge_desktop.exe."""
    if not target.is_file():
        raise RuntimeError(f"desktop executable missing: {target}")
    script = r'''
$ProgressPreference = 'SilentlyContinue'
$desktop = [Environment]::GetFolderPath('Desktop')
if (-not $desktop) { $desktop = Join-Path $env:USERPROFILE 'Desktop' }
if (-not (Test-Path -LiteralPath $desktop)) { New-Item -ItemType Directory -Path $desktop | Out-Null }
$lnk = Join-Path $desktop 'EADK SSH Bridge.lnk'
$ws = New-Object -ComObject WScript.Shell
$s = $ws.CreateShortcut($lnk)
$s.TargetPath = $env:EADK_SHORTCUT_TARGET
$s.WorkingDirectory = $env:EADK_SHORTCUT_WORKDIR
$s.IconLocation = "$env:EADK_SHORTCUT_TARGET,0"
$s.Description = 'EADK SSH Bridge'
$s.Save()
Write-Output $lnk
'''
    env = os.environ.copy()
    env["EADK_SHORTCUT_TARGET"] = str(target)
    env["EADK_SHORTCUT_WORKDIR"] = str(install_dir)
    rc, out = _powershell_encoded(script, env)
    if rc != 0:
        raise RuntimeError(f"desktop shortcut creation failed: {out[-800:]}")
    lines = [line.strip() for line in out.splitlines() if line.strip()]
    if not lines:
        raise RuntimeError("desktop shortcut creation returned no path")
    result = Path(lines[-1])
    if not result.is_file():
        raise RuntimeError(f"desktop shortcut not found after creation: {result}")
    return result


def remove_windows_shortcut(install_dir: Path) -> list[str]:
    """Remove only shortcuts whose target is inside this install directory."""
    script = r'''
$ProgressPreference = 'SilentlyContinue'
$desktop = [Environment]::GetFolderPath('Desktop')
if (-not $desktop) { $desktop = Join-Path $env:USERPROFILE 'Desktop' }
$lnk = Join-Path $desktop 'EADK SSH Bridge.lnk'
if (Test-Path -LiteralPath $lnk) {
  $ws = New-Object -ComObject WScript.Shell
  $target = $ws.CreateShortcut($lnk).TargetPath
  if ($target -and ($target.StartsWith($env:EADK_INSTALL_DIR, [StringComparison]::OrdinalIgnoreCase))) {
    Remove-Item -LiteralPath $lnk -Force
    Write-Output $lnk
  }
}
'''
    env = os.environ.copy()
    env["EADK_INSTALL_DIR"] = str(install_dir)
    rc, out = _powershell_encoded(script, env)
    if rc != 0:
        return []
    return [line.strip() for line in out.splitlines() if line.strip()]


def write_windows_autostart(manager: Path, config: Path) -> Path:
    startup = Path(os.environ["APPDATA"]) / "Microsoft/Windows/Start Menu/Programs/Startup"
    startup.mkdir(parents=True, exist_ok=True)
    vbs = startup / "EADK SSH Bridge.vbs"
    content = (
        'Set sh = CreateObject("WScript.Shell")\r\n'
        'q = Chr(34)\r\n'
        f'sh.Run q & "{str(manager)}" & q & " -c " & q & "{str(config)}" & q, 0, False\r\n'
    )
    vbs.write_text(content, encoding="utf-8")
    return vbs


def start_windows(manager: Path, config: Path, log_dir: Path) -> subprocess.Popen:
    log_dir.mkdir(parents=True, exist_ok=True)
    out = (log_dir / "manager-install.out.log").open("ab")
    flags = 0
    flags |= getattr(subprocess, "CREATE_NO_WINDOW", 0)
    flags |= getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
    proc = subprocess.Popen(
        [str(manager), "-c", str(config)], cwd=str(manager.parent),
        stdin=subprocess.DEVNULL, stdout=out, stderr=out,
        creationflags=flags, close_fds=True,
    )
    out.close()
    return proc


def linux_user() -> tuple[str, str, Path]:
    import pwd
    sudo_user = os.environ.get("SUDO_USER")
    if os.geteuid() == 0 and sudo_user:
        pw = pwd.getpwnam(sudo_user)
        return pw.pw_name, pw.pw_gid, Path(pw.pw_dir)
    pw = pwd.getpwuid(os.getuid())
    return pw.pw_name, pw.pw_gid, Path(pw.pw_dir)


def write_linux_unit(install_dir: Path, manager: Path, config: Path, user: str, group: str,
                     system_level: bool) -> tuple[Path, bool]:
    unit = f"""[Unit]
Description=EADK SSH Bridge
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
User={user}
Group={group}
WorkingDirectory={install_dir}
ExecStart={manager} -c {config}
Restart=on-failure
RestartSec=3

[Install]
WantedBy={'multi-user.target' if system_level else 'default.target'}
"""
    if system_level:
        path = Path("/etc/systemd/system/ssh-bridge.service")
    else:
        path = Path.home() / ".config/systemd/user/ssh-bridge.service"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(unit, encoding="utf-8")
    return path, system_level


def systemctl(args: list[str], system_level: bool) -> int:
    cmd = ["systemctl"] + ([] if system_level else ["--user"]) + args
    return subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode


def write_linux_autostart(install_dir: Path, manager: Path, config: Path) -> Path:
    autostart = Path.home() / ".config/autostart"
    autostart.mkdir(parents=True, exist_ok=True)
    desktop = autostart / "ssh-bridge.desktop"
    desktop.write_text(
        "[Desktop Entry]\nType=Application\nName=EADK SSH Bridge\n"
        f"Exec={manager} -c {config}\nPath={install_dir}\nX-GNOME-Autostart-enabled=true\n",
        encoding="utf-8",
    )
    return desktop


def has_install_marker(path: Path) -> bool:
    return (path / "ssh_bridge_manager.exe").is_file() or (path / "ssh_bridge_manager").is_file() \
        or (path / VERSION_FILE).is_file()


def install_candidates(system: str) -> list[Path]:
    if system == "windows":
        return [
            Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / PRODUCT_DIR,
            Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "Programs" / PRODUCT_DIR,
        ]
    return [Path("/opt") / PRODUCT_DIR, Path.home() / ".local/opt" / PRODUCT_DIR]


def resolve_install_dir(args, system: str) -> Path:
    if args.install_dir:
        p = Path(args.install_dir).expanduser()
        return p.resolve() if p.exists() else p.absolute()
    candidates = install_candidates(system)
    for candidate in candidates:
        if has_install_marker(candidate):
            return candidate
    return candidates[0]


def remove_windows_autostart(install_dir: Path) -> list[str]:
    removed: list[str] = []
    appdata = os.environ.get("APPDATA")
    if appdata:
        vbs = Path(appdata) / "Microsoft/Windows/Start Menu/Programs/Startup/EADK SSH Bridge.vbs"
        if vbs.is_file():
            try:
                text = vbs.read_text(encoding="utf-8", errors="ignore")
                if str(install_dir).lower() in text.lower():
                    vbs.unlink()
                    removed.append(str(vbs))
            except OSError:
                pass
    try:
        import winreg
        key_path = r"Software\Microsoft\Windows\CurrentVersion\Run"
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key_path, 0,
                            winreg.KEY_READ | winreg.KEY_WRITE) as key:
            try:
                value, _ = winreg.QueryValueEx(key, "EADK SSH Bridge")
            except FileNotFoundError:
                value = ""
            if value and str(install_dir).lower() in str(value).lower():
                winreg.DeleteValue(key, "EADK SSH Bridge")
                removed.append(r"HKCU\Software\Microsoft\Windows\CurrentVersion\Run\EADK SSH Bridge")
    except (FileNotFoundError, PermissionError, OSError):
        pass
    return removed


def remove_linux_autostart(install_dir: Path) -> list[str]:
    removed: list[str] = []
    user, _, home = linux_user()
    candidates = [
        (Path("/etc/systemd/system/ssh-bridge.service"), True),
        (Path(home) / ".config/systemd/user/ssh-bridge.service", False),
        (Path(home) / ".config/autostart/ssh-bridge.desktop", None),
    ]
    for path, system_level in candidates:
        if not path.is_file():
            continue
        try:
            text = path.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        if str(install_dir) not in text:
            continue
        if system_level is not None and shutil.which("systemctl"):
            systemctl(["disable", "--now", "ssh-bridge.service"], system_level)
            systemctl(["daemon-reload"], system_level)
        try:
            path.unlink()
            removed.append(str(path))
        except OSError:
            pass
    return removed


def purge_config_files(config_path: Path) -> list[str]:
    candidates = [config_path, config_path.with_name(config_path.name + ".tmp")]
    candidates.extend(config_path.parent.glob(config_path.name + ".bak-install-*"))
    removed: list[str] = []
    for path in candidates:
        if path.is_file():
            try:
                path.unlink()
                removed.append(str(path))
            except OSError:
                pass
    return removed


def uninstall(args) -> dict:
    system = args.system or ("windows" if is_windows() else "linux")
    if system == "linux" and os.name != "nt":
        try:
            kind = linux_package_kind()
        except Exception:
            kind = None
        if kind and linux_package_installed(kind):
            return uninstall_linux_package(args, kind)
    install_dir = resolve_install_dir(args, system)
    if not has_install_marker(install_dir):
        raise RuntimeError(f"not an ssh-bridge install directory: {install_dir}")
    if len(install_dir.parts) < 2:
        raise RuntimeError(f"refusing to remove unsafe path: {install_dir}")
    if not can_write_dir(install_dir):
        raise PermissionError(f"install dir is not writable, run elevated: {install_dir}")

    if system == "windows":
        config_path = Path(args.config_dir).expanduser() / CONFIG_NAME if args.config_dir else \
            Path(os.environ["USERPROFILE"]) / ".ssh-bridge" / CONFIG_NAME
    else:
        _, _, home = linux_user()
        config_path = Path(args.config_dir).expanduser() / CONFIG_NAME if args.config_dir else \
            home / ".ssh-bridge" / CONFIG_NAME

    stopped = stop_processes_under(install_dir)
    if stopped:
        time.sleep(1.5)
    autostart_removed = remove_windows_autostart(install_dir) if system == "windows" \
        else remove_linux_autostart(install_dir)
    shortcuts_removed = remove_windows_shortcut(install_dir) if system == "windows" else []
    config_removed = purge_config_files(config_path) if args.purge_config else []

    errors: list[str] = []
    needs_elevation = False
    removed_install = False
    try:
        shutil.rmtree(install_dir)
        removed_install = True
    except PermissionError as exc:
        errors.append(f"remove install dir: {exc!r}")
        needs_elevation = True
    except OSError as exc:
        errors.append(f"remove install dir: {exc!r}")

    result = {
        "ok": not errors,
        "action": "uninstall",
        "system": system,
        "install_dir": str(install_dir),
        "removed_install": removed_install,
        "stopped_pids": stopped,
        "autostart_removed": autostart_removed,
        "shortcuts_removed": shortcuts_removed,
        "config_path": str(config_path),
        "config_preserved": config_path.is_file(),
        "config_removed": config_removed,
        "errors": errors,
    }
    if needs_elevation:
        result["needs_elevation"] = True
    return result


def install(args) -> dict:
    as_json = args.json
    system = args.system or ("windows" if is_windows() else "linux")
    arch = norm_arch(args.arch or platform.machine())
    if system == "windows" and arch != "x86_64":
        raise RuntimeError(f"Windows release currently supports x86_64, got {arch}")
    branch = branch_for(system, arch)
    manifest_url = args.manifest or DEFAULT_MANIFEST.format(branch=branch)
    manifest = json.loads(fetch_text(manifest_url))
    version = str(manifest.get("version") or "").strip()
    if not version:
        raise RuntimeError("manifest has no version")

    # Linux default is the native deb/rpm package (fixed /usr/bin + /etc and
    # systemd unit). --zip or a custom install/config dir keeps the portable
    # zip path for offline/old-glibc systems.
    if system == "linux" and os.name != "nt" and not args.zip and not args.install_dir and not args.config_dir:
        return install_linux_package(version, arch, args)

    requested_install = Path(args.install_dir).expanduser() if args.install_dir else None
    if requested_install:
        if not can_write_dir(requested_install):
            raise PermissionError(f"install dir is not writable: {requested_install}")
        install_dir = requested_install
        fallback_reason = None
    elif system == "windows":
        pf = Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / PRODUCT_DIR
        if can_write_dir(pf):
            install_dir, fallback_reason = pf, None
        else:
            install_dir = Path(os.environ["LOCALAPPDATA"]) / "Programs" / PRODUCT_DIR
            fallback_reason = f"{pf} 需要管理员权限；已回退到当前用户目录"
    else:
        opt = Path("/opt") / PRODUCT_DIR
        if can_write_dir(opt):
            install_dir, fallback_reason = opt, None
        else:
            install_dir = Path.home() / ".local/opt" / PRODUCT_DIR
            fallback_reason = f"{opt} 需要 root；已回退到当前用户目录"

    if system == "windows":
        config_dir = Path(args.config_dir).expanduser() if args.config_dir else Path(os.environ["USERPROFILE"]) / ".ssh-bridge"
    else:
        user, _, home = linux_user()
        config_dir = Path(args.config_dir).expanduser() if args.config_dir else home / ".ssh-bridge"
    config_path = config_dir / CONFIG_NAME
    work_dir = config_dir / "work"
    log_dir = config_dir / "logs"

    work = Path(tempfile.mkdtemp(prefix="eadk-install-"))
    try:
        zip_path = work / "release.zip"
        if args.zip:
            shutil.copy2(Path(args.zip).expanduser(), zip_path)
        else:
            url = manifest.get("url") or ""
            if not url:
                raise RuntimeError("manifest has no url")
            try:
                download(url, zip_path)
            except Exception:
                mirror = os.environ.get("EADK_SSH_BRIDGE_MIRROR")
                if not mirror:
                    raise
                download(mirror.rstrip("/") + "/" + url, zip_path)

        with zipfile.ZipFile(zip_path) as zf:
            bad = zf.testzip()
            if bad:
                raise RuntimeError(f"corrupt zip member: {bad}")
            zf.extractall(work / "extract")
        pkg = find_package_root(work / "extract")
        if not pkg:
            raise RuntimeError("release zip has no ssh_bridge_manager directory")
        pkg_version = (pkg / VERSION_FILE).read_text(encoding="utf-8").splitlines()[0].strip()
        if pkg_version != version:
            raise RuntimeError(f"version mismatch: manifest={version}, zip={pkg_version}")

        install_dir.mkdir(parents=True, exist_ok=True)
        stopped = stop_processes_under(install_dir)
        copy_package(pkg, install_dir)
        if system == "linux":
            # zipfile.extractall does not restore Unix executable bits; without
            # this the manager/tunnel are 0644 and Popen fails with EACCES.
            for candidate in install_dir.rglob("*"):
                if candidate.is_file() and (
                    candidate.name in ("ssh_bridge_manager", "eadk-tunnel")
                    or candidate.suffix == ".sh"
                ):
                    candidate.chmod(candidate.stat().st_mode | 0o111)
        manager = install_dir / ("ssh_bridge_manager.exe" if system == "windows" else "ssh_bridge_manager")
        if not manager.exists():
            raise RuntimeError(f"manager missing after install: {manager}")

        desktop_shortcut = None
        shortcut_error = None
        if system == "windows" and not args.no_shortcut:
            desktop_exe = install_dir / "ssh_bridge_desktop.exe"
            try:
                desktop_shortcut = create_windows_desktop_shortcut(desktop_exe, install_dir)
            except Exception as exc:  # noqa: BLE001
                shortcut_error = repr(exc)

        config_data, created, backup = prepare_config(
            pkg / "ssh_bridge_config.json.example", config_path, work_dir, log_dir,
            args.port, args.inbound_port,
        )
        port = int(config_data.get("default", {}).get("http_port") or 18081)

        enabled = False
        enable_kind = "none"
        start_proc = None
        if not args.no_enable:
            if system == "windows":
                write_windows_autostart(manager, config_path)
                enabled = True
                enable_kind = "current-user startup (VBS, hidden)"
            else:
                root = os.geteuid() == 0
                unit_path, system_level = write_linux_unit(
                    install_dir, manager, config_path, *linux_user()[:2], root
                )
                if shutil.which("systemctl") and systemctl(["daemon-reload"], system_level) == 0:
                    if systemctl(["enable", "--now", "ssh-bridge.service"], system_level) == 0:
                        enabled = True
                        enable_kind = "systemd " + ("system" if system_level else "user")
                if not enabled:
                    write_linux_autostart(install_dir, manager, config_path)
                    enabled = True
                    enable_kind = "XDG autostart + nohup (systemd unavailable)"
        if not args.no_start:
            health = wait_health(port, 1) if not args.no_enable else None
            if not health:
                if system == "windows":
                    start_proc = start_windows(manager, config_path, log_dir)
                else:
                    log_dir.mkdir(parents=True, exist_ok=True)
                    out = (log_dir / "manager-install.out.log").open("ab")
                    start_proc = subprocess.Popen(
                        [str(manager), "-c", str(config_path)], cwd=str(install_dir),
                        stdin=subprocess.DEVNULL, stdout=out, stderr=out,
                        start_new_session=True,
                    )
                    out.close()

        health = wait_health(port, 40) if not args.no_start else None
        if args.no_start:
            home_status, home_body, home_error = None, b"", "skipped by --no-start"
        else:
            if not health:
                home_status, home_body, home_error = None, b"", "health check failed"
            else:
                try:
                    home_status, home_body = http_get(f"http://127.0.0.1:{port}/", timeout=8)
                    home_error = None
                except Exception as exc:  # noqa: BLE001
                    home_status, home_body, home_error = None, b"", repr(exc)
        if health and port != int(health.get("http_port") or port):
            port = int(health.get("http_port"))
            try:
                home_status, home_body = http_get(f"http://127.0.0.1:{port}/", timeout=8)
                home_error = None
            except Exception as exc:  # noqa: BLE001
                home_status, home_body, home_error = None, b"", repr(exc)

        home_ok = bool(home_status == 200 and len(home_body) > 100)
        html_marker = b"EADK" in home_body or b"<!doctype" in home_body.lower() or b"<html" in home_body.lower()
        result = {
            # --no-start 只验证解包/配置写入；此时没有 health/homepage 可测。
            "ok": bool((args.no_start or (health and home_ok and html_marker)) and not shortcut_error),
            "system": system,
            "install_method": "zip",
            "arch": arch,
            "version": version,
            "install_dir": str(install_dir),
            "config_path": str(config_path),
            "config_created": created,
            "config_backup": str(backup) if backup else None,
            "http_port": port,
            "url": f"http://127.0.0.1:{port}/",
            "lan_url": f"http://{lan_ip()}:{port}/" if lan_ip() else None,
            "health_ok": bool(health),
            "homepage_status": home_status,
            "homepage_ok": home_ok and html_marker,
            "homepage_error": home_error,
            "enabled": enabled,
            "enable_kind": enable_kind,
            "desktop_shortcut": str(desktop_shortcut) if desktop_shortcut else None,
            "shortcuts_created": [str(desktop_shortcut)] if desktop_shortcut else [],
            "shortcut_error": shortcut_error,
            "started_pid": getattr(start_proc, "pid", None),
            "stopped_pids": stopped,
            "fallback_reason": fallback_reason,
            "manager": str(manager),
        }
        if not result["ok"]:
            tail = b""
            try:
                log = log_dir / "manager-install.out.log"
                if log.exists():
                    tail = log.read_bytes()[-2000:]
            except Exception:  # noqa: BLE001
                pass
            if tail:
                result["log_tail"] = tail.decode("utf-8", "replace")
        return result
    finally:
        shutil.rmtree(work, ignore_errors=True)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Install or uninstall EADK SSH Bridge")
    parser.add_argument("--system", choices=["windows", "linux"], help="override OS detection")
    parser.add_argument("--arch", help="override CPU arch (x86_64/aarch64)")
    parser.add_argument("--install-dir")
    parser.add_argument("--config-dir")
    parser.add_argument("--port", type=int, help="HTTP port for a new config")
    parser.add_argument("--inbound-port", type=int)
    parser.add_argument("--manifest", help="override UPDATE.json URL")
    parser.add_argument("--zip", help="use an already downloaded release zip")
    parser.add_argument("--no-start", action="store_true")
    parser.add_argument("--no-enable", action="store_true")
    parser.add_argument("--no-shortcut", action="store_true", help="skip Windows desktop shortcut (tests only)")
    parser.add_argument("--uninstall", action="store_true", help="stop and remove the installed program")
    parser.add_argument("--purge-config", action="store_true",
                        help="with --uninstall, also remove ssh_bridge_config.json and its install backups")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    try:
        result = uninstall(args) if args.uninstall else install(args)
        emit(result, args.json)
        return 0 if result.get("ok") else 1
    except PermissionError as exc:
        return fail(str(exc), args.json, needs_elevation=True)
    except Exception as exc:  # noqa: BLE001
        return fail(repr(exc), args.json)


if __name__ == "__main__":
    raise SystemExit(main())
