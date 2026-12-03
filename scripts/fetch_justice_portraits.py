"""Download the reviewed Commons thumbnails once for static publication. Python 3.9+."""
import hashlib
import json
import sys
import tempfile
import time
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import unquote, urlsplit
from urllib.request import Request, urlopen

CATALOG = Path(__file__).resolve().parents[1] / "docs" / "catalog"
AGENT = "SCOTUS-Atlas/1.0 (https://github.com/caninecrew/scotus-atlas; historical portraits)"
LIMIT = 3 * 1024 * 1024


def plan():
    data = json.loads((CATALOG / "portraits.json").read_text(encoding="utf8"))
    # 9 represents Rutledge. Hughes's second code (75) uses portrait 63.
    expected = {str(i) for i in range(1, 119)} - {"2", "75"}
    if set(data) != expected or len({v["url"] for v in data.values()}) != len(expected):
        raise ValueError("Unexpected portrait roster or duplicate URL")
    for key, entry in data.items():
        url = entry["url"]
        parts = urlsplit(url)
        path = unquote(parts.path).split("/")
        thumb = parts.netloc == "thumb.wikimedia.org"
        file = path[-2] if thumb else path[-1]
        digest = hashlib.md5(file.encode("utf8"), usedforsecurity=False).hexdigest()
        base = "/wikipedia/commons/" + ("thumb/" if thumb else "")
        target = base + digest[0] + "/" + digest[:2] + "/" + file
        if thumb:
            target += "/250px-" + file
        if (parts.scheme != "https" or parts.netloc not in ("upload.wikimedia.org", "thumb.wikimedia.org")
                or unquote(parts.path) != target or parts.query or parts.fragment
                or not file.endswith((".jpg", ".jpeg", ".png")) or not entry["rights"]):
            raise ValueError("Invalid Commons URL for " + entry["name"])
        dest = CATALOG / "portraits" / (key + (".png" if file.endswith(".png") else ".jpg"))
        yield dest, url, entry["name"]


def dimensions(data, png):
    if png and data.startswith(b"\x89PNG\r\n\x1a\n") and data.endswith(b"IEND\xaeB\x60\x82"):
        return int.from_bytes(data[16:20], "big"), int.from_bytes(data[20:24], "big")
    if not png and data.startswith(b"\xff\xd8") and data.rstrip().endswith(b"\xff\xd9"):
        offset = 2
        while offset + 9 < len(data) and data[offset] == 255:
            marker = data[offset + 1]
            if marker in (192, 193, 194, 195):
                return (int.from_bytes(data[offset+7:offset+9], "big"),
                        int.from_bytes(data[offset+5:offset+7], "big"))
            if marker == 218:
                break
            offset += 2 + int.from_bytes(data[offset+2:offset+4], "big")
    raise ValueError("Expected a complete JPEG or PNG")


def verify(data, dest):
    width, height = dimensions(data, dest.suffix == ".png")
    if len(data) > LIMIT or not (100 <= width <= 800 and 100 <= height <= 1600):
        raise ValueError("Unexpected dimensions or file size")
    return hashlib.sha256(data).hexdigest()


def download(url, dest):
    candidates = [url]
    if url.startswith("https://thumb."):
        candidates.append(url.replace("https://thumb.", "https://upload.", 1))
    for attempt in range(4):
        time.sleep(1 if attempt == 0 else 2 ** attempt)
        try:
            req = Request(candidates[attempt % len(candidates)], headers={"User-Agent": AGENT})
            with urlopen(req, timeout=30) as response:
                data = response.read(LIMIT + 1)
            verify(data, dest)
            return data
        except (OSError, ValueError) as exc:
            if attempt == 3:
                raise
            if isinstance(exc, HTTPError) and exc.code == 429:
                pause = exc.headers.get("Retry-After", "")
                time.sleep(int(pause) if pause.isdigit() else 60)


def main():
    jobs = list(plan())
    seen = {}
    failed = 0
    for index, (dest, url, name) in enumerate(jobs, 1):
        try:
            exists = dest.exists()
            data = dest.read_bytes() if exists else download(url, dest)
            digest = verify(data, dest)
            if digest in seen:
                raise ValueError("Duplicate of " + seen[digest])
            if not exists:
                dest.parent.mkdir(exist_ok=True)
                with tempfile.TemporaryDirectory(dir=dest.parent) as work:
                    staged = Path(work) / dest.name
                    staged.write_bytes(data)
                    if dest.exists():
                        raise FileExistsError(dest)
                    staged.rename(dest)
            seen[digest] = name
            print(f"{index}/{len(jobs)}  {name}", flush=True)
        except (ValueError, OSError) as exc:
            failed += 1
            print(f"{name} ({dest.name}) failed: {exc}", file=sys.stderr, flush=True)
            if failed >= 5:
                break
    print(f"Verified {len(seen)} of {len(jobs)} distinct portraits.")
    if len(seen) != len(jobs):
        raise SystemExit("Incomplete. Review errors and rerun this command to resume.")


if __name__ == "__main__":
    main()
