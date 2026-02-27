#!/usr/bin/env python3
"""Extract frames from a video at configurable intervals using ffmpeg."""

import argparse
import json
import os
import subprocess
import sys


def get_video_duration(video_path):
    """Get video duration in seconds."""
    cmd = [
        "ffprobe", "-v", "quiet", "-print_format", "json",
        "-show_format", video_path
    ]
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        print(f"Error probing video: {result.stderr}", file=sys.stderr)
        sys.exit(1)
    info = json.loads(result.stdout)
    return float(info["format"]["duration"])


def extract_frames(video_path, output_dir, interval=1.0):
    """Extract frames and return metadata."""
    os.makedirs(output_dir, exist_ok=True)
    duration = get_video_duration(video_path)
    
    print(f"Video duration: {duration:.1f}s, extracting every {interval}s", file=sys.stderr)
    
    cmd = [
        "ffmpeg", "-i", video_path,
        "-vf", f"fps=1/{interval}",
        "-q:v", "2",
        "-start_number", "0",
        os.path.join(output_dir, "frame_%05d.jpg"),
        "-y"
    ]
    
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        print(f"ffmpeg error: {result.stderr}", file=sys.stderr)
        sys.exit(1)
    
    # Build metadata
    frames = []
    idx = 0
    t = 0.0
    while t < duration:
        fname = f"frame_{idx:05d}.jpg"
        fpath = os.path.join(output_dir, fname)
        if os.path.exists(fpath):
            frames.append({
                "index": idx,
                "filename": fname,
                "timestamp": round(t, 2),
                "timestamp_formatted": f"{int(t//60)}:{t%60:05.2f}"
            })
        idx += 1
        t += interval
    
    metadata = {
        "video": os.path.abspath(video_path),
        "duration": round(duration, 2),
        "interval": interval,
        "frame_count": len(frames),
        "frames": frames
    }
    
    meta_path = os.path.join(output_dir, "frames_metadata.json")
    with open(meta_path, "w") as f:
        json.dump(metadata, f, indent=2)
    
    print(f"Extracted {len(frames)} frames to {output_dir}", file=sys.stderr)
    json.dump(metadata, sys.stdout, indent=2)
    return 0


def main():
    parser = argparse.ArgumentParser(description="Extract frames from video at intervals")
    parser.add_argument("video", help="Input video file")
    parser.add_argument("-o", "--output", default="./frames", help="Output directory (default: ./frames)")
    parser.add_argument("--interval", type=float, default=1.0, help="Seconds between frames (default: 1.0)")
    args = parser.parse_args()
    
    if not os.path.exists(args.video):
        print(f"Error: Video not found: {args.video}", file=sys.stderr)
        sys.exit(1)
    
    sys.exit(extract_frames(args.video, args.output, args.interval))


if __name__ == "__main__":
    main()
