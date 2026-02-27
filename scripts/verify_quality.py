#!/usr/bin/env python3
"""Verify quality of rendered video: check sync, duration, audio levels, and VO overlaps."""

import argparse
import json
import os
import subprocess
import sys


def get_info(path):
    """Get media file info."""
    cmd = ["ffprobe", "-v", "quiet", "-print_format", "json", "-show_streams", "-show_format", path]
    result = subprocess.run(cmd, capture_output=True, text=True)
    return json.loads(result.stdout)


def get_duration(path):
    """Get media duration in seconds."""
    cmd = ["ffprobe", "-v", "quiet", "-print_format", "json", "-show_format", path]
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        return 0
    info = json.loads(result.stdout)
    return float(info.get("format", {}).get("duration", 0))


def get_audio_stats(path):
    """Get audio statistics using ffmpeg astats."""
    cmd = ["ffmpeg", "-i", path, "-af", "astats=metadata=1:reset=0,ametadata=print", "-f", "null", "-"]
    result = subprocess.run(cmd, capture_output=True, text=True)

    stats = {}
    for line in result.stderr.split("\n"):
        if "RMS level dB" in line:
            try:
                val = float(line.split(":")[-1].strip().split()[0])
                stats["rms_level_db"] = val
            except: pass
        if "Peak level dB" in line:
            try:
                val = float(line.split(":")[-1].strip().split()[0])
                stats["peak_level_db"] = val
            except: pass
    return stats


def get_segment_loudness(audio_path, start, duration):
    """Get peak and RMS dB for a specific time segment."""
    cmd = [
        "ffmpeg", "-ss", str(start), "-t", str(duration),
        "-i", audio_path,
        "-af", "astats=metadata=1:reset=0,ametadata=print",
        "-f", "null", "-"
    ]
    result = subprocess.run(cmd, capture_output=True, text=True)
    peak_db = None
    rms_db = None
    for line in result.stderr.split("\n"):
        if "Peak level dB" in line:
            try:
                peak_db = float(line.split(":")[-1].strip().split()[0])
            except: pass
        if "RMS level dB" in line:
            try:
                rms_db = float(line.split(":")[-1].strip().split()[0])
            except: pass
    return peak_db, rms_db


def detect_audio_activity(audio_path, start, duration, threshold_db=-30):
    """Check if there's significant audio in a segment using silencedetect."""
    cmd = [
        "ffmpeg", "-ss", str(start), "-t", str(duration),
        "-i", audio_path,
        "-af", f"silencedetect=noise={threshold_db}dB:d=0.3",
        "-f", "null", "-"
    ]
    result = subprocess.run(cmd, capture_output=True, text=True)
    # If we see silence_start at 0 and silence_end covering the whole duration, it's silent
    silence_total = 0
    for line in result.stderr.split("\n"):
        if "silence_duration:" in line:
            try:
                dur = float(line.split("silence_duration:")[-1].strip())
                silence_total += dur
            except: pass
    # If most of it is silent, consider it inactive
    return silence_total < duration * 0.5


def extract_check_frames(video_path, output_dir, timestamps):
    """Extract frames at specific timestamps for visual verification."""
    os.makedirs(output_dir, exist_ok=True)
    extracted = []

    for i, ts in enumerate(timestamps):
        fname = f"check_{i:03d}_{ts:.1f}s.jpg"
        fpath = os.path.join(output_dir, fname)
        cmd = [
            "ffmpeg", "-ss", str(ts), "-i", video_path,
            "-vframes", "1", "-q:v", "2", fpath, "-y"
        ]
        subprocess.run(cmd, capture_output=True)
        if os.path.exists(fpath):
            extracted.append({"timestamp": ts, "filename": fname})

    return extracted


def check_vo_overlaps(script, video_duration):
    """Check for VO-to-VO temporal overlaps from script segments."""
    issues = []
    segments = script.get("segments", [])

    for i in range(len(segments)):
        seg = segments[i]
        seg_end = seg.get("end_time", seg["start_time"])

        # Check if segment extends past video
        if seg_end > video_duration + 1:
            issues.append({
                "severity": "error",
                "message": f"Segment {seg['id']} ends at {seg_end:.1f}s but video is only {video_duration:.1f}s"
            })

        # Check overlap with next segment
        if i + 1 < len(segments):
            next_seg = segments[i + 1]
            if seg_end > next_seg["start_time"]:
                overlap = seg_end - next_seg["start_time"]
                issues.append({
                    "severity": "error",
                    "message": f"Segments {seg['id']} and {next_seg['id']} overlap by {overlap:.1f}s "
                               f"(seg {seg['id']} ends at {seg_end:.1f}s, seg {next_seg['id']} starts at {next_seg['start_time']:.1f}s)"
                })

    return issues


def check_placement_overlaps(placement_path):
    """Check placement report for VO-to-VO overlaps (uses actual placed timestamps)."""
    issues = []
    if not placement_path or not os.path.exists(placement_path):
        return issues

    with open(placement_path) as f:
        placements = json.load(f)

    active = [p for p in placements if not p.get("skipped")]
    for i in range(len(active)):
        p = active[i]
        p_end = p["placed_start"] + p["duration"]

        if i + 1 < len(active):
            next_p = active[i + 1]
            if p_end > next_p["placed_start"]:
                overlap = p_end - next_p["placed_start"]
                issues.append({
                    "severity": "error",
                    "message": f"Placed clips {p['id']} and {next_p['id']} overlap by {overlap:.2f}s"
                })

        # Check large shift warnings
        shift = abs(p["placed_start"] - p["desired_start"])
        if shift > 10:
            issues.append({
                "severity": "warning",
                "message": f"Clip {p['id']} shifted {shift:.1f}s from intended position"
            })

    return issues


def check_audio_levels_during_vo(video_path, script, output_dir):
    """Extract audio and check levels during VO segments."""
    issues = []
    segments = script.get("segments", [])
    if not segments:
        return issues

    # Extract audio for analysis
    audio_path = os.path.join(output_dir, "extracted_audio.wav")
    cmd = ["ffmpeg", "-i", video_path, "-vn", "-acodec", "pcm_s16le",
           "-ar", "44100", "-ac", "2", audio_path, "-y"]
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        issues.append({"severity": "warning", "message": "Could not extract audio for level analysis"})
        return issues

    for seg in segments[:20]:  # Check up to 20 segments
        start = seg["start_time"]
        duration = seg.get("end_time", start + 5) - start
        if duration <= 0:
            duration = 3

        peak_db, rms_db = get_segment_loudness(audio_path, start, duration)

        if peak_db is not None and peak_db < -12:
            issues.append({
                "severity": "warning",
                "message": f"VO segment {seg['id']} at {start:.1f}s may be too quiet (peak: {peak_db:.1f}dB)"
            })

    # Cleanup
    try:
        os.unlink(audio_path)
    except:
        pass

    return issues


def verify(video_path, script_path, output_dir, placement_path=None):
    """Run quality checks."""
    os.makedirs(output_dir, exist_ok=True)
    issues = []

    # Load video info
    info = get_info(video_path)
    duration = float(info.get("format", {}).get("duration", 0))

    # Check video has both streams
    has_video = any(s["codec_type"] == "video" for s in info.get("streams", []))
    has_audio = any(s["codec_type"] == "audio" for s in info.get("streams", []))

    if not has_video:
        issues.append({"severity": "error", "message": "No video stream found"})
    if not has_audio:
        issues.append({"severity": "error", "message": "No audio stream found"})

    # Load script for timing checks
    script = None
    if script_path and os.path.exists(script_path):
        with open(script_path) as f:
            script = json.load(f)

    # Check duration matches script
    if script:
        script_end = script.get("total_duration", 0)
        if abs(duration - script_end) > 5:
            issues.append({
                "severity": "warning",
                "message": f"Video duration ({duration:.1f}s) differs from script end ({script_end:.1f}s) by {abs(duration-script_end):.1f}s"
            })

    # === VO overlap checks ===
    if script:
        # Check script-level overlaps
        vo_issues = check_vo_overlaps(script, duration)
        issues.extend(vo_issues)

    # Check VO manifest for actual clip durations vs slots
    vo_manifest_path = None
    video_dir = os.path.dirname(video_path)
    for candidate in ["vo_clips/vo_manifest.json", "vo_manifest.json"]:
        cpath = os.path.join(video_dir, candidate)
        if os.path.exists(cpath):
            vo_manifest_path = cpath
            break
    if vo_manifest_path:
        with open(vo_manifest_path) as f:
            vo_manifest = json.load(f)
        vo_clips = vo_manifest.get("clips", [])
        for i, clip in enumerate(vo_clips):
            slot_dur = clip.get("end_time", clip["start_time"]) - clip["start_time"]
            actual_dur = clip.get("duration", 0)
            if actual_dur > slot_dur + 0.5:
                issues.append({
                    "severity": "error",
                    "message": f"VO clip {clip['id']} duration ({actual_dur:.1f}s) overflows slot ({slot_dur:.1f}s) by {actual_dur - slot_dur:.1f}s"
                })
            # Check if this clip would overlap the next clip's start time
            if i + 1 < len(vo_clips):
                next_start = vo_clips[i + 1]["start_time"]
                clip_end = clip["start_time"] + actual_dur
                if clip_end > next_start:
                    issues.append({
                        "severity": "error",
                        "message": f"VO clip {clip['id']} (ends {clip_end:.1f}s) would overlap clip {vo_clips[i+1]['id']} (starts {next_start:.1f}s) without placement adjustment"
                    })

    # Check placement report overlaps (if available)
    if placement_path:
        place_issues = check_placement_overlaps(placement_path)
        issues.extend(place_issues)
    else:
        # Try to find placement report automatically
        video_dir = os.path.dirname(video_path)
        for candidate in ["mixed_audio_placement.json", "placement.json"]:
            cpath = os.path.join(video_dir, candidate)
            if os.path.exists(cpath):
                place_issues = check_placement_overlaps(cpath)
                issues.extend(place_issues)
                break

    # === NEW: Audio level checks during VO ===
    if script and has_audio:
        level_issues = check_audio_levels_during_vo(video_path, script, output_dir)
        issues.extend(level_issues)

    # Extract frames at VO timestamps for visual check
    check_timestamps = []
    if script:
        for seg in script.get("segments", [])[:10]:
            check_timestamps.append(seg["start_time"])
    else:
        for t in range(0, int(duration), max(1, int(duration // 10))):
            check_timestamps.append(float(t))

    extracted = extract_check_frames(video_path, output_dir, check_timestamps)

    # Audio level check
    audio_stats = get_audio_stats(video_path)
    if audio_stats.get("rms_level_db", 0) < -40:
        issues.append({"severity": "warning", "message": f"Audio may be too quiet (RMS: {audio_stats.get('rms_level_db', 'N/A')} dB)"})

    errors = [i for i in issues if i["severity"] == "error"]
    warnings = [i for i in issues if i["severity"] == "warning"]

    report = {
        "video": os.path.abspath(video_path),
        "duration": round(duration, 2),
        "has_video": has_video,
        "has_audio": has_audio,
        "audio_stats": audio_stats,
        "issues": issues,
        "error_count": len(errors),
        "warning_count": len(warnings),
        "check_frames": extracted,
        "pass": len(errors) == 0,
        "recommendation": "PASS" if len(errors) == 0 and len(warnings) == 0
                          else ("REVIEW" if len(errors) == 0 else "FAIL")
    }

    report_path = os.path.join(output_dir, "quality_report.json")
    with open(report_path, "w") as f:
        json.dump(report, f, indent=2)

    print(f"\nQuality: {report['recommendation']} — {len(errors)} error(s), {len(warnings)} warning(s)", file=sys.stderr)
    for issue in issues:
        print(f"  [{issue['severity'].upper()}] {issue['message']}", file=sys.stderr)

    json.dump(report, sys.stdout, indent=2)
    return 0 if report["pass"] else 1


def main():
    parser = argparse.ArgumentParser(description="Verify quality of rendered video")
    parser.add_argument("--video", required=True, help="Rendered video to check")
    parser.add_argument("--script", help="Script JSON for timing verification")
    parser.add_argument("--placement", help="Placement report JSON (from mix_audio)")
    parser.add_argument("-o", "--output", default="./quality", help="Output directory for check frames and report")
    args = parser.parse_args()

    if not os.path.exists(args.video):
        print(f"Error: Video not found: {args.video}", file=sys.stderr)
        sys.exit(1)

    sys.exit(verify(args.video, args.script, args.output, args.placement))


if __name__ == "__main__":
    main()
