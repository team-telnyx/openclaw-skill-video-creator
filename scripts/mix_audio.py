#!/usr/bin/env python3
"""Mix source audio + VO clips + background music into final audio track.

Key features:
- Smart VO placement: clips never overlap each other (0.3s min gap)
- Clips avoid active audio segments (0.5s buffer)
- Source audio ducked by -15dB during VO playback
- Music ducked further during VO segments
- loudnorm applied as final filter
- Detailed placement report
"""

import argparse
import json
import os
import subprocess
import sys
import tempfile


def get_duration(path):
    """Get media duration in seconds."""
    cmd = ["ffprobe", "-v", "quiet", "-print_format", "json", "-show_format", path]
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        return 0
    info = json.loads(result.stdout)
    return float(info.get("format", {}).get("duration", 0))


def extract_source_audio(video_path, output_path):
    """Extract audio from source video."""
    cmd = ["ffmpeg", "-i", video_path, "-vn", "-acodec", "pcm_s16le",
           "-ar", "44100", "-ac", "2", output_path, "-y"]
    result = subprocess.run(cmd, capture_output=True, text=True)
    return result.returncode == 0


def compute_placement(clips, active_segments, video_duration, min_gap=0.3, active_buffer=0.5):
    """Compute non-overlapping VO placement.
    
    Rules:
    1. A clip CANNOT start until the previous clip has ended (+ min_gap)
    2. A clip CANNOT overlap any active audio segment (+ active_buffer before/after)
    3. If shifted, shift FORWARD to next available silent window
    4. If clip extends past video duration, warn and skip
    5. If shifted >10s from intended timestamp, warn
    
    Returns list of clips with 'placed_start' and 'placement_notes'.
    """
    # Build forbidden zones from active segments (with buffer)
    forbidden = []
    for seg in active_segments:
        forbidden.append((seg["start"] - active_buffer, seg["end"] + active_buffer))
    # Merge overlapping forbidden zones
    forbidden.sort()
    merged_forbidden = []
    for start, end in forbidden:
        if merged_forbidden and start <= merged_forbidden[-1][1]:
            merged_forbidden[-1] = (merged_forbidden[-1][0], max(merged_forbidden[-1][1], end))
        else:
            merged_forbidden.append((start, end))

    def is_clear(start, end):
        """Check if [start, end] doesn't overlap any forbidden zone."""
        for fs, fe in merged_forbidden:
            if start < fe and end > fs:
                return False
        return True

    def find_next_clear(start, duration):
        """Find the earliest start >= given start where clip fits without hitting forbidden zones."""
        s = start
        max_attempts = 200
        for _ in range(max_attempts):
            end = s + duration
            if is_clear(s, end):
                return s
            # Find the forbidden zone we're hitting and jump past it
            for fs, fe in merged_forbidden:
                if s < fe and end > fs:
                    s = fe + 0.1
                    break
            else:
                break
        return s

    placed = []
    earliest_allowed = 0.0

    for clip in clips:
        desired_start = clip["start_time"]
        dur = clip["duration"]
        notes = []

        # Respect sequential ordering: can't start before previous ended + gap
        candidate = max(desired_start, earliest_allowed)

        # Find a clear window
        candidate = find_next_clear(candidate, dur)

        # Check if extends past video
        if candidate + dur > video_duration:
            if candidate >= video_duration:
                notes.append(f"SKIPPED: would start at {candidate:.1f}s, past video end ({video_duration:.1f}s)")
                placed.append({**clip, "placed_start": None, "placement_notes": notes, "skipped": True})
                continue
            else:
                notes.append(f"WARNING: clip extends {candidate + dur - video_duration:.1f}s past video end, will be truncated")

        shift = candidate - desired_start
        if abs(shift) > 0.05:
            notes.append(f"Shifted {shift:+.1f}s (from {desired_start:.1f}s to {candidate:.1f}s)")
        if shift > 10:
            notes.append(f"WARNING: shifted >10s from intended timestamp")

        placed.append({
            **clip,
            "placed_start": round(candidate, 3),
            "placement_notes": notes,
            "skipped": False
        })
        earliest_allowed = candidate + dur + min_gap

    return placed


def mix(source_video, vo_manifest, audio_map, music_path, music_volume, duck_volume, output_path):
    """Perform the full audio mix."""
    tmpdir = tempfile.mkdtemp(prefix="videocreator_mix_")
    video_duration = get_duration(source_video)

    clips = vo_manifest.get("clips", [])
    active_segments = audio_map.get("active_segments", []) if audio_map else []

    # Get actual durations for all clips (don't trust manifest blindly)
    for clip in clips:
        actual_dur = get_duration(clip["path"])
        if actual_dur > 0:
            clip["duration"] = actual_dur

    # Compute smart placement
    placed = compute_placement(clips, active_segments, video_duration)

    # Print placement report
    print("\n=== VO Placement Report ===", file=sys.stderr)
    active_clips = []
    for p in placed:
        status = "SKIP" if p.get("skipped") else "OK"
        start_str = f"{p['placed_start']:.1f}s" if p['placed_start'] is not None else "N/A"
        print(f"  [{status}] clip {p['id']:3d}: desired={p['start_time']:.1f}s → placed={start_str} (dur={p['duration']:.1f}s)", file=sys.stderr)
        for note in p.get("placement_notes", []):
            print(f"         {note}", file=sys.stderr)
        if not p.get("skipped"):
            active_clips.append(p)
    print(f"  Total: {len(active_clips)}/{len(placed)} clips placed\n", file=sys.stderr)

    # Step 1: Extract source audio
    src_audio = os.path.join(tmpdir, "source.wav")
    print("Extracting source audio...", file=sys.stderr)
    has_source = extract_source_audio(source_video, src_audio)
    if not has_source:
        cmd = ["ffmpeg", "-f", "lavfi", "-i", f"anullsrc=r=44100:cl=stereo",
               "-t", str(video_duration), src_audio, "-y"]
        subprocess.run(cmd, capture_output=True)

    # Step 2: Build VO timeline with adelay
    print("Building VO timeline...", file=sys.stderr)
    vo_timeline = os.path.join(tmpdir, "vo_timeline.wav")

    if active_clips:
        inputs = ["-f", "lavfi", "-i", f"anullsrc=r=44100:cl=stereo"]
        for clip in active_clips:
            inputs.extend(["-i", clip["path"]])

        # Build filter: delay each clip, then amix
        filter_parts = [f"[0]atrim=0:{video_duration},asetpts=PTS-STARTPTS[base]"]
        for i, clip in enumerate(active_clips):
            idx = i + 1
            delay_ms = int(clip["placed_start"] * 1000)
            filter_parts.append(f"[{idx}]adelay={delay_ms}|{delay_ms},apad=whole_dur={video_duration}[vo{i}]")

        vo_labels = "".join(f"[vo{i}]" for i in range(len(active_clips)))
        filter_parts.append(f"[base]{vo_labels}amix=inputs={len(active_clips)+1}:duration=first:normalize=0[vo_mix]")
        filter_str = ";".join(filter_parts)

        cmd = ["ffmpeg"] + inputs + ["-filter_complex", filter_str, "-map", "[vo_mix]",
               "-ar", "44100", "-ac", "2", vo_timeline, "-y"]
        result = subprocess.run(cmd, capture_output=True, text=True)
        if result.returncode != 0:
            print(f"VO mix error: {result.stderr[-500:]}", file=sys.stderr)
            sys.exit(1)
    else:
        cmd = ["ffmpeg", "-f", "lavfi", "-i", f"anullsrc=r=44100:cl=stereo",
               "-t", str(video_duration), vo_timeline, "-y"]
        subprocess.run(cmd, capture_output=True)

    # Step 3: Prepare background music
    print("Preparing background music...", file=sys.stderr)
    music_track = os.path.join(tmpdir, "music.wav")
    if music_path and os.path.exists(music_path):
        # Build volume expression: base volume, duck further during VO
        music_duck_vol = music_volume * 0.3  # Duck to 30% of normal during VO
        vol_expr_parts = []
        for clip in active_clips:
            s = clip["placed_start"]
            e = s + clip["duration"]
            vol_expr_parts.append(f"between(t,{s},{e})")
        if vol_expr_parts:
            conditions = "+".join(vol_expr_parts)
            vol_filter = f"volume='{music_volume} - ({music_volume - music_duck_vol}) * ({conditions})':eval=frame"
        else:
            vol_filter = f"volume={music_volume}"

        cmd = [
            "ffmpeg", "-stream_loop", "-1", "-i", music_path,
            "-af", f"{vol_filter},afade=t=in:d=3,afade=t=out:st={max(0, video_duration-3)}:d=3",
            "-t", str(video_duration), "-ar", "44100", "-ac", "2", music_track, "-y"
        ]
        result = subprocess.run(cmd, capture_output=True, text=True)
        if result.returncode != 0:
            # Fallback: simple volume
            cmd = [
                "ffmpeg", "-stream_loop", "-1", "-i", music_path,
                "-af", f"volume={music_volume},afade=t=in:d=3,afade=t=out:st={max(0, video_duration-3)}:d=3",
                "-t", str(video_duration), "-ar", "44100", "-ac", "2", music_track, "-y"
            ]
            subprocess.run(cmd, capture_output=True)
    else:
        cmd = ["ffmpeg", "-f", "lavfi", "-i", f"anullsrc=r=44100:cl=stereo",
               "-t", str(video_duration), music_track, "-y"]
        subprocess.run(cmd, capture_output=True)

    # Step 4: Duck source audio during VO segments (-15dB = ~0.18 linear)
    print("Ducking source audio during VO...", file=sys.stderr)
    ducked_src = os.path.join(tmpdir, "src_ducked.wav")

    if active_clips and has_source:
        # Use volume expression for smooth ducking
        duck_linear = 10 ** (duck_volume / 20) if duck_volume < 0 else duck_volume
        # duck_volume from CLI is linear (e.g. 0.15), convert to approach:
        # during VO, multiply by duck_volume; outside VO, multiply by 1.0
        vol_expr_parts = []
        for clip in active_clips:
            s = clip["placed_start"]
            e = s + clip["duration"]
            vol_expr_parts.append(f"between(t,{s},{e})")

        if vol_expr_parts:
            conditions = "+".join(vol_expr_parts)
            vol_filter = f"volume='1.0 - (1.0 - {duck_volume}) * min(1,{conditions})':eval=frame"
        else:
            vol_filter = "volume=1.0"

        cmd = ["ffmpeg", "-i", src_audio, "-af", vol_filter,
               "-ar", "44100", "-ac", "2", ducked_src, "-y"]
        result = subprocess.run(cmd, capture_output=True, text=True)
        if result.returncode != 0:
            ducked_src = src_audio
    else:
        ducked_src = src_audio

    # Step 5: Final mix with loudnorm as final filter
    print("Final mix with normalization...", file=sys.stderr)
    cmd = [
        "ffmpeg",
        "-i", ducked_src, "-i", vo_timeline, "-i", music_track,
        "-filter_complex",
        "[0][1][2]amix=inputs=3:duration=first:normalize=0,loudnorm=I=-16:TP=-1.5:LRA=11[out]",
        "-map", "[out]", "-ar", "44100", "-ac", "2",
        "-codec:a", "libmp3lame", "-b:a", "192k",
        output_path, "-y"
    ]
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        print(f"Final mix error: {result.stderr[-500:]}", file=sys.stderr)
        sys.exit(1)

    print(f"Mixed audio saved to {output_path}", file=sys.stderr)

    # Save placement report as JSON
    report_path = output_path.rsplit(".", 1)[0] + "_placement.json"
    placement_data = []
    for p in placed:
        placement_data.append({
            "id": p["id"],
            "desired_start": p["start_time"],
            "placed_start": p.get("placed_start"),
            "duration": p["duration"],
            "skipped": p.get("skipped", False),
            "notes": p.get("placement_notes", [])
        })
    with open(report_path, "w") as f:
        json.dump(placement_data, f, indent=2)
    print(f"Placement report saved to {report_path}", file=sys.stderr)

    # Cleanup temp files
    for f_path in [src_audio, vo_timeline, music_track]:
        if os.path.exists(f_path) and f_path != ducked_src:
            try: os.unlink(f_path)
            except: pass
    if ducked_src != src_audio and os.path.exists(ducked_src):
        try: os.unlink(ducked_src)
        except: pass


def main():
    parser = argparse.ArgumentParser(description="Mix source audio + VO + music")
    parser.add_argument("--source", required=True, help="Source video file")
    parser.add_argument("--vo-dir", help="Directory with VO clips (reads vo_manifest.json)")
    parser.add_argument("--vo-manifest", help="Direct path to vo_manifest.json")
    parser.add_argument("--script", help="Script JSON (unused if manifest provided)")
    parser.add_argument("--audio-map", help="Audio activity map JSON")
    parser.add_argument("--music", help="Background music file")
    parser.add_argument("--music-volume", type=float, default=0.08, help="Music volume (0-1, default: 0.08)")
    parser.add_argument("--duck-volume", type=float, default=0.18,
                        help="Source audio volume during VO as linear multiplier (default: 0.18 ≈ -15dB)")
    parser.add_argument("--min-gap", type=float, default=0.3, help="Minimum gap between VO clips in seconds (default: 0.3)")
    parser.add_argument("-o", "--output", required=True, help="Output mixed audio file")
    args = parser.parse_args()

    # Load VO manifest
    manifest_path = args.vo_manifest
    if not manifest_path and args.vo_dir:
        manifest_path = os.path.join(args.vo_dir, "vo_manifest.json")

    if manifest_path and os.path.exists(manifest_path):
        with open(manifest_path) as f:
            vo_manifest = json.load(f)
    else:
        vo_manifest = {"clips": []}
        print("Warning: No VO manifest found, mixing without voiceover", file=sys.stderr)

    # Load audio map
    audio_map = None
    if args.audio_map and os.path.exists(args.audio_map):
        with open(args.audio_map) as f:
            audio_map = json.load(f)

    mix(args.source, vo_manifest, audio_map, args.music,
        args.music_volume, args.duck_volume, args.output)


if __name__ == "__main__":
    main()
