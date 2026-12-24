#!/usr/bin/env python3
"""One-command Full Apple TV (Liquid Glass Day/Evening/Night) installer for iPhone a-Shell.

Usage (inside a-Shell over Personal Hotspot or same Wi-Fi):
  python3 apple_glass_ashell.py 172.20.10.2
  python3 apple_glass_ashell.py 172.20.10.2 --theme-only
  python3 apple_glass_ashell.py 172.20.10.2 --theme-only --no-adblock
"""
import os
import sys
import uuid
import subprocess
import urllib.request
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent
TOOLS_DIR = REPO_ROOT / "tools"
THEME_DIR = REPO_ROOT / "themes" / "apple-glass-daynight"
APK_URL = "https://github.com/Tejas61900/cleanyourtv/releases/download/apple-glass-latest/launcher.apk"
APK_LOCAL = REPO_ROOT / "launcher.apk"
PKG = "com.gathin.tvhome"
DIR = f"/sdcard/Android/data/{PKG}/files"
URI = f"content://{PKG}.theme"
TMP = "/data/local/tmp/cyt-theme"


def run_tool(script_name, *args, check=True):
    cmd = [sys.executable, str(TOOLS_DIR / script_name), *args]
    res = subprocess.run(cmd, env=os.environ.copy(), text=True, capture_output=True)
    if res.stdout.strip():
        print(res.stdout.strip())
    if res.stderr.strip():
        print(res.stderr.strip(), file=sys.stderr)
    if check and res.returncode != 0:
        raise RuntimeError(f"{script_name} failed (exit {res.returncode})")
    return res.stdout.strip()


def tv_shell(cmd, check=True):
    return run_tool("tv.py", cmd, check=check)


def push_theme_file(local_path, rel_dest):
    staged = f"{TMP}-{rel_dest.replace('/', '-')}"
    print(f"  -> Uploading {rel_dest}...")
    run_tool("b64push.py", str(local_path), staged)
    parent = f"{DIR}/wallpapers" if "/" in rel_dest else DIR
    put_cmd = (
        f"rm -f {DIR}/{rel_dest} 2>/dev/null; w=; "
        f"{{ o=$(content write --uri {URI}/{rel_dest} < {staged} 2>&1) && "
        f"case \"$o\" in *'Unsupported operation'*|*'Error while accessing provider'*) false ;; esac && w=1; }} || "
        f"{{ mkdir -p {parent} 2>/dev/null; cp {staged} {DIR}/{rel_dest} 2>/dev/null && w=1; }}; "
        f"rm -f {staged}; [ -n \"$w\" ] && echo OK || echo NOT_WRITTEN"
    )
    out = tv_shell(put_cmd)
    if "NOT_WRITTEN" in out:
        raise RuntimeError(f"TV refused to write {rel_dest}. Make sure the launcher is installed and opened once.")


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    flags = {a for a in sys.argv[1:] if a.startswith("--")}
    tv_ip = args[0] if args else os.environ.get("TV_HOST", "").strip()
    if not tv_ip:
        print("Usage: python3 apple_glass_ashell.py <TV_IP> [--theme-only] [--no-adblock]")
        print("Example: python3 apple_glass_ashell.py 172.20.10.2 --theme-only")
        sys.exit(2)

    os.environ["TV_HOST"] = tv_ip
    theme_only = "--theme-only" in flags
    no_adblock = "--no-adblock" in flags

    print(f"==> [1/6] Checking TV connection at {tv_ip}...")
    model = tv_shell("getprop ro.product.model")
    sdk = "".join(c for c in tv_shell("getprop ro.build.version.sdk") if c.isdigit())
    print(f"    Connected to: {model} (Android SDK {sdk})")
    if sdk and int(sdk) < 26:
        print(f"ERROR: TV runs Android SDK {sdk}, but CleanYourTV launcher needs SDK 26+ (Android 8.0+).")
        sys.exit(1)

    if not theme_only:
        print("==> [2/6] Downloading prebuilt launcher.apk from GitHub Releases...")
        urllib.request.urlretrieve(APK_URL, APK_LOCAL)
        print(f"    Ready: {APK_LOCAL.name} ({APK_LOCAL.stat().st_size // 1024} KB)")

        print("==> [3/6] Installing Apple-style launcher on TV...")
        run_tool("b64push.py", str(APK_LOCAL), "/data/local/tmp/tvhome.apk")
        inst = tv_shell("pm install -r /data/local/tmp/tvhome.apk; rm -f /data/local/tmp/tvhome.apk")
        if "Success" not in inst:
            raise RuntimeError(f"APK install did not report Success: {inst}")
        tv_shell(f"cmd package set-home-activity --user 0 {PKG}/.MainActivity", check=False)
        svc = f"{PKG}/.HomeKeyService"
        cur_acc = tv_shell("settings get secure enabled_accessibility_services", check=False).strip()
        if svc not in cur_acc:
            new_acc = svc if (not cur_acc or cur_acc == "null") else f"{cur_acc}:{svc}"
            tv_shell(f"settings put secure enabled_accessibility_services '{new_acc}' && settings put secure accessibility_enabled 1", check=False)
        tv_shell(f"am start -W -a android.intent.action.MAIN -c android.intent.category.HOME -n {PKG}/.MainActivity", check=False)
    else:
        print("==> [2-3/6] Skipping launcher install (--theme-only).")

    print("==> [4/6] Pushing Full Apple TV Liquid Glass Day/Evening/Night theme...")
    tv_shell(
        f"rm -f {DIR}/wallpapers/*.[jJ][pP][gG] 2>/dev/null; content delete --uri {URI}/wallpapers 2>/dev/null",
        check=False,
    )
    push_theme_file(THEME_DIR / "config.json", "config.json")
    for wp in ("morning.jpg", "evening.jpg", "night.jpg"):
        push_theme_file(THEME_DIR / "wallpapers" / wp, f"wallpapers/{wp}")

    rev = uuid.uuid4().hex
    rev_file = REPO_ROOT / ".tmp_rev"
    rev_file.write_text(rev, encoding="utf-8")
    try:
        push_theme_file(rev_file, "theme_revision")
    finally:
        rev_file.unlink(missing_ok=True)

    print("==> [5/6] Activating matching Clock screensaver & Private DNS ad-blocking...")
    tv_shell(
        f"settings put secure screensaver_enabled 1 && "
        f"settings put secure screensaver_activate_on_sleep 1 && "
        f"settings put secure screensaver_components {PKG}/.ClockDream",
        check=False,
    )
    if not no_adblock and (not sdk or int(sdk) >= 28):
        tv_shell(
            "settings put global private_dns_mode hostname && "
            "settings put global private_dns_specifier dns.adguard-dns.com",
            check=False,
        )
        print("    Enabled AdGuard Private DNS (undo: settings put global private_dns_mode off)")

    print("==> [6/6] Restarting TV Home screen...")
    run_tool("theme_restart.py", check=False)
    tv_shell(f"am start -W -a android.intent.action.MAIN -c android.intent.category.HOME -n {PKG}/.MainActivity", check=False)

    print("\nALL DONE! Full Apple TV Liquid Glass setup is live:")
    print("  - Floating 5-app frosted dock + uniform Apple-style icon tiles")
    print("  - Top-right Settings gear now opens the dark Quick Settings Control Panel")
    print("  - Auto Morning / Evening / Night Liquid Glass wallpapers")
    print("  - Matching drifting Clock screensaver + Private DNS ad-blocking")


if __name__ == "__main__":
    main()
