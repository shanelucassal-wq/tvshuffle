"""Zip the Roku channel for sideloading, and optionally install it on a Roku in Developer Mode.

Usage:
  python scripts/roku_package.py                         -> roku/out/tvshuffle-roku.zip
  python scripts/roku_package.py --install 192.168.1.60  -> also uploads via the Roku's developer web installer
                                                            (password from ROKU_DEV_PASSWORD; user is rokudev)
This uses Roku's own developer installer on your Roku. It does not use ECP and is only for development.
"""

import argparse
import os
import sys
import urllib.request
import uuid
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ROKU = ROOT / "roku"
OUT = ROKU / "out" / "tvshuffle-roku.zip"
INCLUDE = ("manifest", "source", "components", "images")


def package() -> Path:
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(OUT, "w", zipfile.ZIP_DEFLATED) as z:
        for name in INCLUDE:
            path = ROKU / name
            files = [path] if path.is_file() else sorted(p for p in path.rglob("*") if p.is_file())
            for f in files:
                z.write(f, f.relative_to(ROKU).as_posix())
    return OUT


def install(host: str, password: str) -> None:
    boundary = uuid.uuid4().hex
    data = OUT.read_bytes()
    body = (
        f"--{boundary}\r\nContent-Disposition: form-data; name=\"mysubmit\"\r\n\r\nInstall\r\n"
        f"--{boundary}\r\nContent-Disposition: form-data; name=\"archive\"; filename=\"{OUT.name}\"\r\n"
        f"Content-Type: application/zip\r\n\r\n"
    ).encode() + data + f"\r\n--{boundary}--\r\n".encode()
    url = f"http://{host}/plugin_install"
    mgr = urllib.request.HTTPPasswordMgrWithDefaultRealm()
    mgr.add_password(None, url, "rokudev", password)
    opener = urllib.request.build_opener(urllib.request.HTTPDigestAuthHandler(mgr))
    req = urllib.request.Request(url, data=body, headers={"Content-Type": f"multipart/form-data; boundary={boundary}"})
    with opener.open(req, timeout=60) as resp:
        text = resp.read().decode(errors="replace")
    ok = "Install Success" in text or "Identical to previous version" in text
    print("Installed." if ok else "Upload finished; check the TV. Response did not confirm success.")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--install", metavar="ROKU_IP")
    args = ap.parse_args()
    print(f"Packaged {package().relative_to(ROOT)}")
    if args.install:
        pw = os.environ.get("ROKU_DEV_PASSWORD")
        if not pw:
            sys.exit("Set ROKU_DEV_PASSWORD to the password you chose when enabling Developer Mode.")
        install(args.install, pw)
