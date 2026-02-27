#!/usr/bin/env python3
"""List available background music tracks from assets/music/."""

import argparse
import json
import os
import sys

MUSIC_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets", "music")
CATALOG_PATH = os.path.join(MUSIC_DIR, "music_catalog.json")


def load_catalog():
    """Load music catalog."""
    if not os.path.exists(CATALOG_PATH):
        print(f"Warning: Catalog not found at {CATALOG_PATH}", file=sys.stderr)
        return {"tracks": []}
    with open(CATALOG_PATH) as f:
        return json.load(f)


def main():
    parser = argparse.ArgumentParser(description="List available background music tracks")
    parser.add_argument("--category", help="Filter by category (dynamic, calm, chill, epic, corporate)")
    parser.add_argument("--json", action="store_true", help="Output as JSON")
    args = parser.parse_args()
    
    catalog = load_catalog()
    tracks = catalog.get("tracks", [])
    
    if args.category:
        tracks = [t for t in tracks if t.get("category") == args.category]
    
    if args.json:
        json.dump({"tracks": tracks, "count": len(tracks)}, sys.stdout, indent=2)
        return
    
    categories = {}
    for t in tracks:
        cat = t.get("category", "uncategorized")
        categories.setdefault(cat, []).append(t)
    
    print(f"Available Music Tracks ({len(tracks)} total)")
    print("=" * 60)
    
    for cat in sorted(categories.keys()):
        print(f"\n📁 {cat.upper()}")
        for t in categories[cat]:
            dur = t.get("duration_seconds", 0)
            mins = int(dur // 60)
            secs = int(dur % 60)
            exists = "✓" if os.path.exists(os.path.join(MUSIC_DIR, t["filename"])) else "✗"
            print(f"  {exists} {t['id']:20s}  {mins}:{secs:02d}  {t['title']}")
            if t.get("description"):
                print(f"    {t['description']}")
    
    print(f"\nMusic directory: {MUSIC_DIR}")


if __name__ == "__main__":
    main()
