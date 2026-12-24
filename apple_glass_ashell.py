#!/usr/bin/env python3
"""One-command Apple Liquid Glass (Day/Evening/Night) installer for iPhone a-Shell.

Usage (inside a-Shell over Personal Hotspot or same Wi-Fi):
  python3 apple_glass_ashell.py 172.20.10.2
  python3 apple_glass_ashell.py 172.20.10.2 --theme-only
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
        print("Usage: python3 apple_glass_ashell.py <TV_IP> [--theme-only]")
        print("Example: python3 apple_glass_ashell.py 172.20.10.2")
        sys.exit(2)

    os.environ["TV_HOST"] = tv_ip
    theme_only = "--theme-only" in flags

    print(f"==> [1/5] Checking TV connection at {tv_ip}...")
    print("    (If your TV asks 'Allow USB debugging?', check 'Always allow' and press OK)")
    model = tv_shell("getprop ro.product.model")
    sdk = "".join(c for c in tv_shell("getprop ro.build.version.sdk") if c.isdigit())
    print(f"    Connected to: {model} (Android SDK {sdk})")
    if sdk and int(sdk) < 26:
        print(f"ERROR: TV runs Android SDK {sdk}, but CleanYourTV launcher needs SDK 26+ (Android 8.0+).")
        sys.exit(1)

    if not theme_only:
        print("==> [2/5] Downloading prebuilt launcher.apk from GitHub Releases...")
        if not APK_LOCAL.exists() or APK_LOCAL.stat().st_size < 100_000:
            urllib.request.urlretrieve(APK_URL, APK_LOCAL)
        print(f"    Ready: {APK_LOCAL.name} ({APK_LOCAL.stat().st_size // 1024} KB)")

        print("==> [3/5] Installing Apple-style launcher on TV...")
        run_tool("b64push.py", str(APK_LOCAL), "/data/local/tmp/tvhome.apk")
        inst = tv_shell("pm install -r /data/local/tmp/tvhome.apk; rm -f /data/local/tmp/tvhome.apk")
        if "Success" not in inst:
            raise RuntimeError(f"APK install did not report Success: {inst}")
        tv_shell(f"cmd package set-home-activity --user 0 {PKG}/.MainActivity", check=False)
        tv_shell(f"am start -W -a android.intent.action.MAIN -c android.intent.category.HOME -n {PKG}/.MainActivity", check=False)
    else:
        print("==> [2-3/5] Skipping launcher install (--theme-only).")

    print("==> [4/5] Pushing Apple Liquid Glass Day/Evening/Night theme...")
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

    print("==> [5/5] Restarting TV Home screen...")
    run_tool("theme_restart.py", check=False)
    tv_shell(f"am start -W -a android.intent.action.MAIN -c android.intent.category.HOME -n {PKG}/.MainActivity", check=False)

    print("\nALL DONE! Your TV now has the Apple Liquid Glass Day/Evening/Night theme.")
    print("  - Morning (07:00-12:00): Bright Liquid Glass Day mode")
    print("  - Evening (12:00-19:00): Golden Hour Sunset Glass mode")
    print("  - Night   (19:00-07:00): Midnight OLED Glass mode")
    print("\nTip: Press Home on your remote -> pick CleanYourTV -> Always, then turn USB/ADB debugging OFF.")


if __name__ == "__main__":
    main()
