#!/usr/bin/env python3
"""Configure only the dedicated IP Webcam; preserve all other local settings."""
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit
import re
import shlex

def normalize_camera_url(value):
    value = value.strip()
    if not value or any(c.isspace() for c in value):
        raise ValueError("Enter a valid HTTP(S) camera URL, with no whitespace.")
    u = urlsplit(value)
    if u.scheme not in ("http", "https") or not u.hostname or u.fragment:
        raise ValueError("Enter the HTTP(S) address shown by IP Webcam.")
    if not u.path or u.path == "/":
        u = u._replace(path="/video")
    # Accessing port validates malformed ports.
    _ = u.port
    return urlunsplit(u)

def main():
    path = Path(__file__).resolve().parent / ".env"
    if not path.is_file():
        raise SystemExit("Run setup.sh --hardware first.")
    print("Start IP Webcam on the dedicated Android phone.")
    print("Example: http://192.168.1.100:8080/video")
    value = input("Camera URL (Enter to keep existing settings; 'disable' to disable): ").strip()
    if not value:
        print("Camera settings unchanged.")
        return
    try:
        url = "" if value.lower() == "disable" else normalize_camera_url(value)
    except ValueError as exc:
        raise SystemExit(str(exc))
    lines = [line for line in path.read_text().splitlines()
             if not re.match(r"^\s*(?:export\s+)?CAMERA_(?:TYPE|SOURCE)\s*=", line)]
    lines += ["CAMERA_TYPE=" + ("IP_WEBCAM" if url else "DISABLED"),
              "CAMERA_SOURCE=" + shlex.quote(url)]
    temp = path.with_name(".env.camera-tmp")
    try:
        temp.write_text("\n".join(lines) + "\n")
        temp.chmod(0o600)
        temp.replace(path)
    finally:
        if temp.exists():
            temp.unlink()
    print("Dedicated scanner configured." if url else "Dedicated scanner disabled.")

if __name__ == "__main__":
    main()
