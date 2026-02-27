#!/usr/bin/env python3
"""Parse and validate a narration script markdown file into structured JSON."""

import argparse
import json
import re
import sys


def parse_timestamp(ts_str):
    """Parse M:SS or H:MM:SS to seconds."""
    parts = ts_str.strip().split(":")
    if len(parts) == 2:
        return int(parts[0]) * 60 + float(parts[1])
    elif len(parts) == 3:
        return int(parts[0]) * 3600 + int(parts[1]) * 60 + float(parts[2])
    raise ValueError(f"Invalid timestamp: {ts_str}")


def parse_script(md_text):
    """Parse markdown script into structured segments."""
    segments = []
    current_scene = None
    errors = []
    
    lines = md_text.split("\n")
    i = 0
    while i < len(lines):
        line = lines[i].strip()
        
        # Scene header: ### Scene N: Title (start - end)
        scene_match = re.match(r'^###\s+Scene\s+(\d+):\s*(.+?)\s*\((.+?)\s*-\s*(.+?)\)', line)
        if scene_match:
            current_scene = {
                "number": int(scene_match.group(1)),
                "title": scene_match.group(2).strip(),
                "start": scene_match.group(3).strip(),
                "end": scene_match.group(4).strip()
            }
            i += 1
            continue
        
        # Timestamp line: **Timestamp: M:SS - M:SS**
        ts_match = re.match(r'^\*\*Timestamp:\s*(.+?)\s*-\s*(.+?)\*\*', line)
        if ts_match:
            start_str = ts_match.group(1).strip()
            end_str = ts_match.group(2).strip()
            
            try:
                start_sec = parse_timestamp(start_str)
                end_sec = parse_timestamp(end_str)
            except ValueError as e:
                errors.append(str(e))
                i += 1
                continue
            
            # Look for quoted text on next lines
            text = ""
            i += 1
            while i < len(lines):
                tline = lines[i].strip()
                quote_match = re.match(r'^>\s*"?(.+?)"?\s*$', tline)
                if quote_match:
                    text = quote_match.group(1).strip().strip('"')
                    i += 1
                    break
                elif tline == "":
                    i += 1
                    continue
                else:
                    break
            
            if not text:
                errors.append(f"No narration text found for timestamp {start_str} - {end_str}")
                continue
            
            segments.append({
                "id": len(segments) + 1,
                "start_time": round(start_sec, 2),
                "end_time": round(end_sec, 2),
                "start_formatted": start_str,
                "end_formatted": end_str,
                "text": text,
                "scene": current_scene["title"] if current_scene else "Unknown",
                "scene_number": current_scene["number"] if current_scene else 0
            })
            continue
        
        i += 1
    
    return segments, errors


def main():
    parser = argparse.ArgumentParser(description="Parse/validate narration script markdown to JSON")
    parser.add_argument("script", help="Input markdown script file")
    parser.add_argument("-o", "--output", help="Output JSON file (default: stdout)")
    parser.add_argument("--strict", action="store_true", help="Fail on any validation error")
    args = parser.parse_args()
    
    with open(args.script, "r") as f:
        md_text = f.read()
    
    segments, errors = parse_script(md_text)
    
    if errors:
        for e in errors:
            print(f"Warning: {e}", file=sys.stderr)
        if args.strict:
            print(f"Strict mode: {len(errors)} errors found", file=sys.stderr)
            sys.exit(1)
    
    if not segments:
        print("Error: No segments found. Check script format.", file=sys.stderr)
        sys.exit(1)
    
    # Validate ordering
    for i in range(1, len(segments)):
        if segments[i]["start_time"] < segments[i-1]["start_time"]:
            print(f"Warning: Segment {segments[i]['id']} starts before segment {segments[i-1]['id']}", file=sys.stderr)

    warnings_count = 0

    # Check for out-of-bounds segments
    for seg in segments:
        slot_duration = seg["end_time"] - seg["start_time"]
        if slot_duration <= 0:
            print(f"Warning: Segment {seg['id']} has invalid duration ({slot_duration:.1f}s)", file=sys.stderr)
            warnings_count += 1

    # Check gaps between consecutive segments
    for i in range(1, len(segments)):
        gap = segments[i]["start_time"] - segments[i-1]["end_time"]
        if gap < 0:
            print(f"Warning: Segments {segments[i-1]['id']} and {segments[i]['id']} overlap by {-gap:.1f}s", file=sys.stderr)
            warnings_count += 1
        elif gap < 1.0:
            print(f"Warning: Only {gap:.1f}s gap between segments {segments[i-1]['id']} and {segments[i]['id']} "
                  f"(recommend ≥1s)", file=sys.stderr)
            warnings_count += 1

    if warnings_count > 0:
        print(f"\n⚠️  {warnings_count} timing warnings found. Consider widening time slots.", file=sys.stderr)

    result = {
        "segment_count": len(segments),
        "total_duration": max(s["end_time"] for s in segments),
        "segments": segments
    }
    
    output = json.dumps(result, indent=2)
    
    if args.output:
        with open(args.output, "w") as f:
            f.write(output)
        print(f"Wrote {len(segments)} segments to {args.output}", file=sys.stderr)
    else:
        print(output)
    
    return 0


if __name__ == "__main__":
    sys.exit(main() or 0)
