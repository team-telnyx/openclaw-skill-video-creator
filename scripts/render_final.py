#!/usr/bin/env python3
"""Combine source video stream with final mixed audio into output MP4."""

import argparse
import json
import os
import subprocess
import sys


def get_video_info(path):
    """Get video stream info."""
    cmd = ["ffprobe", "-v", "quiet", "-print_format", "json",
           "-show_streams", "-show_format", path]
    result = subprocess.run(cmd, capture_output=True, text=True)
    return json.loads(result.stdout)


def render(video_path, audio_path, output_path, copy_video=True):
    """Render final video by combining video stream + new audio."""
    print(f"Rendering final video...", file=sys.stderr)
    
    vcodec = "-c:v copy" if copy_video else "-c:v libx264 -crf 18 -preset medium"
    
    cmd = [
        "ffmpeg",
        "-i", video_path,
        "-i", audio_path,
        "-map", "0:v:0",
        "-map", "1:a:0",
    ]
    
    if copy_video:
        cmd.extend(["-c:v", "copy"])
    else:
        cmd.extend(["-c:v", "libx264", "-crf", "18", "-preset", "medium"])
    
    cmd.extend([
        "-c:a", "aac", "-b:a", "192k",
        "-shortest",
        output_path, "-y"
    ])
    
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        print(f"Render error: {result.stderr[-500:]}", file=sys.stderr)
        sys.exit(1)
    
    # Output info
    info = get_video_info(output_path)
    duration = float(info.get("format", {}).get("duration", 0))
    size_mb = os.path.getsize(output_path) / (1024 * 1024)
    
    result_info = {
        "output": os.path.abspath(output_path),
        "duration": round(duration, 2),
        "size_mb": round(size_mb, 2)
    }
    
    print(f"Rendered: {output_path} ({size_mb:.1f} MB, {duration:.1f}s)", file=sys.stderr)
    json.dump(result_info, sys.stdout, indent=2)


def main():
    parser = argparse.ArgumentParser(description="Render final video with mixed audio")
    parser.add_argument("--video", required=True, help="Source video (for video stream)")
    parser.add_argument("--audio", required=True, help="Mixed audio file")
    parser.add_argument("-o", "--output", required=True, help="Output MP4 file")
    parser.add_argument("--reencode", action="store_true", help="Re-encode video (slower but more compatible)")
    args = parser.parse_args()
    
    for f in [args.video, args.audio]:
        if not os.path.exists(f):
            print(f"Error: File not found: {f}", file=sys.stderr)
            sys.exit(1)
    
    os.makedirs(os.path.dirname(os.path.abspath(args.output)) or ".", exist_ok=True)
    render(args.video, args.audio, args.output, copy_video=not args.reencode)


if __name__ == "__main__":
    main()
