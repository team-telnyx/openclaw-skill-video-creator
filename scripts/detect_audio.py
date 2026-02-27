#!/usr/bin/env python3
"""Detect speech/sound segments in source video using ffmpeg silencedetect."""

import argparse
import json
import os
import re
import subprocess
import sys


def get_duration(video_path):
    """Get video duration."""
    cmd = ["ffprobe", "-v", "quiet", "-print_format", "json", "-show_format", video_path]
    result = subprocess.run(cmd, capture_output=True, text=True)
    info = json.loads(result.stdout)
    return float(info["format"]["duration"])


def detect_silence(video_path, noise_db=-30, min_duration=0.5):
    """Run ffmpeg silencedetect and parse output."""
    cmd = [
        "ffmpeg", "-i", video_path, "-af",
        f"silencedetect=noise={noise_db}dB:d={min_duration}",
        "-f", "null", "-"
    ]
    result = subprocess.run(cmd, capture_output=True, text=True)
    output = result.stderr
    
    silence_starts = []
    silence_ends = []
    
    for line in output.split("\n"):
        start_match = re.search(r'silence_start:\s*([\d.]+)', line)
        if start_match:
            silence_starts.append(float(start_match.group(1)))
        
        end_match = re.search(r'silence_end:\s*([\d.]+)', line)
        if end_match:
            silence_ends.append(float(end_match.group(1)))
    
    return silence_starts, silence_ends


def build_audio_map(duration, silence_starts, silence_ends):
    """Build activity map: segments where audio IS active (non-silent)."""
    # Build silent intervals
    silent = []
    for i in range(len(silence_starts)):
        end = silence_ends[i] if i < len(silence_ends) else duration
        silent.append((silence_starts[i], end))
    
    # Invert to get active segments
    active = []
    pos = 0.0
    for s_start, s_end in silent:
        if s_start > pos:
            active.append({"start": round(pos, 2), "end": round(s_start, 2), "type": "audio"})
        pos = s_end
    if pos < duration:
        active.append({"start": round(pos, 2), "end": round(duration, 2), "type": "audio"})
    
    return silent, active


def main():
    parser = argparse.ArgumentParser(description="Detect audio activity in source video")
    parser.add_argument("video", help="Input video file")
    parser.add_argument("-o", "--output", help="Output JSON file (default: stdout)")
    parser.add_argument("--noise-db", type=int, default=-30, help="Silence threshold in dB (default: -30)")
    parser.add_argument("--min-silence", type=float, default=0.5, help="Min silence duration in seconds (default: 0.5)")
    args = parser.parse_args()
    
    if not os.path.exists(args.video):
        print(f"Error: Video not found: {args.video}", file=sys.stderr)
        sys.exit(1)
    
    print("Analyzing audio...", file=sys.stderr)
    duration = get_duration(args.video)
    silence_starts, silence_ends = detect_silence(args.video, args.noise_db, args.min_silence)
    silent_intervals, active_segments = build_audio_map(duration, silence_starts, silence_ends)
    
    result = {
        "video": os.path.abspath(args.video),
        "duration": round(duration, 2),
        "settings": {"noise_db": args.noise_db, "min_silence": args.min_silence},
        "silent_segments": [{"start": round(s, 2), "end": round(e, 2)} for s, e in silent_intervals],
        "active_segments": active_segments,
        "summary": {
            "total_silence": round(sum(e - s for s, e in silent_intervals), 2),
            "total_audio": round(sum(a["end"] - a["start"] for a in active_segments), 2),
            "silent_count": len(silent_intervals),
            "active_count": len(active_segments)
        }
    }
    
    output = json.dumps(result, indent=2)
    if args.output:
        with open(args.output, "w") as f:
            f.write(output)
        print(f"Audio map written to {args.output}", file=sys.stderr)
    else:
        print(output)
    
    print(f"Found {len(active_segments)} audio segments, {len(silent_intervals)} silent segments", file=sys.stderr)


if __name__ == "__main__":
    main()
