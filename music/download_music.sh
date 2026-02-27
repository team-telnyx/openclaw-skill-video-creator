#!/bin/bash
# Download background music tracks from Telnyx Demo Portal media proxy
# Usage: ./download_music.sh [--portal-url URL]
#
# Music tracks are hosted on Telnyx Cloud Storage and served via
# the Demo Portal's media proxy. No API keys needed for download.
#
# Tracks are royalty-free from Pixabay (Pixabay License — free, no attribution).

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
CATALOG="$SCRIPT_DIR/music_catalog.json"
MEDIA_PREFIX="video-creator"
PORTAL_URL="${PORTAL_URL:-https://api.tokaj.synology.me}"

# Parse args
while [[ $# -gt 0 ]]; do
  case "$1" in
    --portal-url) PORTAL_URL="$2"; shift 2 ;;
    --help|-h) echo "Usage: $0 [--portal-url URL]"; exit 0 ;;
    *) shift ;;
  esac
done

if [ ! -f "$CATALOG" ]; then
  echo "❌ Catalog not found at $CATALOG"
  exit 1
fi

echo "🎵 Video Creator — Music Downloader"
echo "===================================="
echo "Source: $PORTAL_URL (Telnyx Cloud Storage)"
echo ""

python3 - "$PORTAL_URL" "$SCRIPT_DIR" "$CATALOG" "$MEDIA_PREFIX" << 'PYEOF'
import json, os, sys, time
try:
    from urllib.request import urlopen, Request
    from urllib.error import HTTPError, URLError
except ImportError:
    print("❌ urllib not available")
    sys.exit(1)

portal_url = sys.argv[1].rstrip("/")
music_dir = sys.argv[2]
catalog_path = sys.argv[3]
prefix = sys.argv[4]

with open(catalog_path) as f:
    catalog = json.load(f)

tracks = catalog.get("tracks", [])
missing = []
present = []

for t in tracks:
    path = os.path.join(music_dir, t["filename"])
    if os.path.exists(path) and os.path.getsize(path) > 10000:
        present.append(t)
    else:
        missing.append(t)

print(f"✅ Present: {len(present)} tracks")
print(f"📥 Missing: {len(missing)} tracks")
print()

if not missing:
    print("🎉 All tracks already downloaded!")
    sys.exit(0)

downloaded = 0
failed = 0

for t in missing:
    fname = t["filename"].replace(".mp3", "")
    media_name = f"{prefix}-{fname}"
    out_path = os.path.join(music_dir, t["filename"])

    print(f"  📥 {t['filename']:25s} [{t['category']}]...", end=" ", flush=True)

    url = f"{portal_url}/api/openclaw/skills/media/{media_name}"
    try:
        req = Request(url, headers={"User-Agent": "OpenClaw-VideoCreator/1.0"})
        resp = urlopen(req, timeout=60)
        audio_data = resp.read()

        if len(audio_data) < 10000:
            print(f"❌ Too small ({len(audio_data)} bytes)")
            failed += 1
            continue

        with open(out_path, "wb") as f:
            f.write(audio_data)
        size_mb = len(audio_data) / (1024 * 1024)
        print(f"✅ ({size_mb:.1f} MB)")
        downloaded += 1
    except HTTPError as e:
        if e.code == 404:
            print(f"❌ Not found on storage")
        else:
            print(f"❌ HTTP {e.code}")
        failed += 1
    except (URLError, Exception) as e:
        print(f"❌ {e}")
        failed += 1

    time.sleep(0.2)

print()
print(f"📊 Results: {downloaded} downloaded, {failed} failed, {len(present)} already present")
print(f"📁 Total: {downloaded + len(present)}/{len(tracks)} tracks available")
PYEOF
