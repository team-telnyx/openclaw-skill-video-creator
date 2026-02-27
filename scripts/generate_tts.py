#!/usr/bin/env python3
"""Generate individual VO MP3 clips from a structured script JSON via Telnyx TTS REST API.

Uses POST /v2/text-to-speech/speech — supports all providers:
  AWS Polly, Azure, Minimax, Resemble, Rime, Telnyx (KokoroTTS/NaturalHD)
  + ElevenLabs (requires separate API key)
"""

import argparse
import json
import os
import subprocess
import sys
import urllib.request
import urllib.error

REST_URL = "https://api.telnyx.com/v2/text-to-speech/speech"
VOICES_URL = "https://api.telnyx.com/v2/text-to-speech/voices"
DEFAULT_VOICE = "Minimax.speech-2.8-turbo.English_magnetic_voiced_man"

# Provider info for display
PROVIDERS = {
    "AWS":       {"name": "AWS Polly",     "note": "Reliable, consistent pacing"},
    "Azure":     {"name": "Azure Neural",  "note": "Wide variety, good SSML"},
    "Minimax":   {"name": "Minimax",       "note": "Best quality, natural but variable pacing"},
    "Resemble":  {"name": "Resemble AI",   "note": "Custom voice cloning"},
    "Rime":      {"name": "Rime ArcanaV3", "note": "High quality, expressive"},
    "Telnyx":    {"name": "Telnyx",        "note": "KokoroTTS + NaturalHD, fast"},
    "ElevenLabs":{"name": "ElevenLabs",    "note": "Premium quality — requires API key"},
}


def get_api_key():
    """Get Telnyx API key from env or OpenClaw config."""
    key = os.environ.get("TELNYX_API_KEY")
    if key:
        return key
    # Try OpenClaw config
    config_path = os.path.expanduser("~/.openclaw/openclaw.json")
    if os.path.exists(config_path):
        try:
            with open(config_path) as f:
                cfg = json.load(f)
            return cfg["skills"]["entries"]["telnyx-tts"]["apiKey"]
        except (KeyError, json.JSONDecodeError):
            pass
    print("Error: TELNYX_API_KEY not found in env or ~/.openclaw/openclaw.json", file=sys.stderr)
    sys.exit(1)


def get_elevenlabs_key():
    """Get ElevenLabs API key from env or config."""
    key = os.environ.get("ELEVENLABS_API_KEY")
    if key:
        return key
    # Try skill config
    config_path = os.path.expanduser("~/.openclaw/openclaw.json")
    if os.path.exists(config_path):
        try:
            with open(config_path) as f:
                cfg = json.load(f)
            return cfg["skills"]["entries"]["video-creator"]["elevenLabsApiKey"]
        except (KeyError, json.JSONDecodeError):
            pass
    return None


def tts_generate(text, voice, api_key, elevenlabs_key=None):
    """Generate TTS audio via REST API. Returns bytes or None."""
    payload = {"text": text, "voice": voice}

    if voice.startswith("ElevenLabs."):
        if not elevenlabs_key:
            print(f"Error: ElevenLabs voice '{voice}' requires an API key.", file=sys.stderr)
            print("  Set ELEVENLABS_API_KEY env var or configure in skill settings.", file=sys.stderr)
            return None
        payload["elevenlabs"] = {"api_key": elevenlabs_key}

    req = urllib.request.Request(
        REST_URL,
        data=json.dumps(payload).encode(),
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json"
        },
        method="POST"
    )
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            return resp.read()
    except urllib.error.HTTPError as e:
        body = e.read().decode()[:300]
        print(f"TTS API error ({e.code}): {body}", file=sys.stderr)
        return None
    except Exception as e:
        print(f"TTS request error: {e}", file=sys.stderr)
        return None


def list_voices_offline():
    """Print curated English voice recommendations."""
    print("Recommended English TTS Voices for Video Narration")
    print("=" * 65)
    print()
    voices = [
        ("Minimax.speech-2.8-turbo.English_magnetic_voiced_man", "Professional male narrator [DEFAULT]"),
        ("Minimax.speech-2.8-turbo.English_confident_male", "Confident, energetic male"),
        ("Minimax.speech-2.8-turbo.English_sweet_lady", "Warm, friendly female"),
        ("Minimax.speech-2.8-turbo.English_gentle_female", "Soft, calming female"),
        ("AWS.Polly.Matthew-Neural", "American male, clear"),
        ("AWS.Polly.Joanna-Neural", "American female, professional"),
        ("AWS.Polly.Ruth-Neural", "British female, polished"),
        ("Azure.en-US-GuyNeural", "American male, versatile"),
        ("Azure.en-US-JennyNeural", "American female, friendly"),
        ("Azure.en-GB-RyanNeural", "British male, professional"),
        ("Rime.ArcanaV3.albion", "Expressive, natural"),
        ("Rime.ArcanaV3.arcade", "Clear, modern"),
        ("Telnyx.NaturalHD.benjamin", "American male, HD quality"),
        ("Telnyx.KokoroTTS.am_fenrir", "Fast, expressive"),
        ("ElevenLabs.Rachel", "⚠️ Requires API key — Female, calm narrator"),
        ("ElevenLabs.Drew", "⚠️ Requires API key — Male, warm storyteller"),
    ]
    for vid, desc in voices:
        print(f"  {vid:<55s} {desc}")
    print()
    print("Use --list-voices-api for the full list from Telnyx API.")


def list_voices_api(api_key):
    """Fetch and display all voices from Telnyx API."""
    req = urllib.request.Request(
        VOICES_URL,
        headers={"Authorization": f"Bearer {api_key}"}
    )
    try:
        with urllib.request.urlopen(req) as resp:
            data = json.loads(resp.read().decode())
    except Exception as e:
        print(f"Error fetching voices: {e}", file=sys.stderr)
        sys.exit(1)

    voices = data.get("voices", [])
    if not voices:
        print("No voices returned.")
        return

    by_provider = {}
    for v in voices:
        p = v.get("provider", v["id"].split(".")[0] if "." in v["id"] else "Unknown")
        by_provider.setdefault(p, []).append(v)

    elevenlabs_key = get_elevenlabs_key()

    for provider in sorted(by_provider.keys()):
        pvoices = by_provider[provider]
        pinfo = PROVIDERS.get(provider, {"name": provider, "note": ""})
        note = pinfo["note"]
        print(f"\n{'=' * 75}")
        print(f"  {pinfo['name']} ({len(pvoices)} voices) — {note}")
        print(f"{'=' * 75}")

        # Filter English voices if many
        eng = [v for v in pvoices if "en" in v.get("language", "").lower()
               or "english" in v.get("name", "").lower()
               or v.get("language", "") == ""]
        show = eng if len(pvoices) > 20 else pvoices
        if len(show) != len(pvoices):
            print(f"  (showing {len(show)} English voices of {len(pvoices)} total)")

        print(f"  {'Voice ID':<50s} {'Gender':<8s} {'Language'}")
        print(f"  {'-'*50} {'-'*7} {'-'*15}")
        for v in sorted(show, key=lambda x: x["id"]):
            vid = v["id"]
            gender = v.get("gender", "-")
            lang = v.get("language", "-")
            print(f"  {vid:<50s} {gender:<8s} {lang}")

    # ElevenLabs note
    print(f"\n{'=' * 75}")
    el_status = "✅ Key configured" if elevenlabs_key else "❌ No API key configured"
    print(f"  ElevenLabs — Premium quality voices ({el_status})")
    print(f"{'=' * 75}")
    if not elevenlabs_key:
        print("  To use ElevenLabs voices, set ELEVENLABS_API_KEY env var")
        print("  or add to ~/.openclaw/openclaw.json → skills.entries.video-creator.elevenLabsApiKey")
    else:
        print("  Use voice IDs like: ElevenLabs.Rachel, ElevenLabs.Drew, ElevenLabs.Clyde")

    print(f"\nTotal: {len(voices)} voices across {len(by_provider)} providers")


def get_audio_duration(path):
    """Get audio file duration in seconds."""
    cmd = ["ffprobe", "-v", "quiet", "-print_format", "json", "-show_format", path]
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode == 0:
        info = json.loads(result.stdout)
        return float(info.get("format", {}).get("duration", 0))
    return 0


def apply_speed(input_path, speed):
    """Apply atempo speed adjustment via ffmpeg. Modifies file in-place."""
    if speed == 1.0:
        return input_path

    base, ext = os.path.splitext(input_path)
    tmp_path = f"{base}_speed{ext}"

    # Build atempo filter chain (each limited to 0.5-2.0)
    filters = []
    remaining = speed
    if remaining > 1.0:
        while remaining > 2.0:
            filters.append("atempo=2.0")
            remaining /= 2.0
        filters.append(f"atempo={remaining:.4f}")
    else:
        while remaining < 0.5:
            filters.append("atempo=0.5")
            remaining /= 0.5
        filters.append(f"atempo={remaining:.4f}")

    cmd = [
        "ffmpeg", "-i", input_path,
        "-filter:a", ",".join(filters),
        "-codec:a", "libmp3lame", "-q:a", "2",
        "-y", tmp_path
    ]
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        print(f"ffmpeg speed error: {result.stderr}", file=sys.stderr)
        return input_path

    os.replace(tmp_path, input_path)
    return input_path


def process_segment(seg, voice, output_dir, speed, max_slot_buffer, api_key, elevenlabs_key,
                    text_override=None):
    """Generate and process a single segment clip. Returns result dict."""
    clip_name = f"vo_{seg['id']:03d}.mp3"
    clip_path = os.path.join(output_dir, clip_name)
    text = text_override if text_override else seg["text"]

    audio_data = tts_generate(text, voice, api_key, elevenlabs_key)
    if not audio_data or len(audio_data) < 100:
        return None

    with open(clip_path, "wb") as f:
        f.write(audio_data)

    # Apply speed adjustment
    if speed != 1.0:
        apply_speed(clip_path, speed)

    duration = get_audio_duration(clip_path)
    slot_duration = seg["end_time"] - seg["start_time"]
    max_allowed = slot_duration - max_slot_buffer
    overflow = duration > max_allowed
    overflow_by = round(duration - max_allowed, 2) if overflow else 0

    if overflow:
        print(f"  ⚠️  OVERFLOW: clip {duration:.1f}s > max_allowed {max_allowed:.1f}s (over by {overflow_by:.1f}s)",
              file=sys.stderr)

    return {
        "id": seg["id"],
        "filename": clip_name,
        "path": os.path.abspath(clip_path),
        "text": text,
        "start_time": seg["start_time"],
        "end_time": seg["end_time"],
        "slot_duration": round(slot_duration, 2),
        "max_allowed": round(max_allowed, 2),
        "duration": round(duration, 2),
        "overflow": overflow,
        "overflow_by": overflow_by,
        "speed": speed
    }


def main():
    parser = argparse.ArgumentParser(
        description="Generate VO clips from structured script JSON via Telnyx TTS REST API"
    )
    parser.add_argument("script", nargs="?", help="Input script JSON file")
    parser.add_argument("-o", "--output", default="./vo_clips", help="Output directory")
    parser.add_argument("--voice", default=DEFAULT_VOICE,
                        help=f"TTS voice (default: {DEFAULT_VOICE})")
    parser.add_argument("--speed", type=float, default=1.0,
                        help="Playback speed multiplier (e.g. 1.2 = 20%% faster, via ffmpeg atempo)")
    parser.add_argument("--max-slot-buffer", type=float, default=1.0,
                        help="Buffer seconds subtracted from slot for overflow check (default: 1.0)")
    parser.add_argument("--list-voices", action="store_true",
                        help="List recommended English voices (offline)")
    parser.add_argument("--list-voices-api", action="store_true",
                        help="Fetch and list ALL voices from Telnyx API")
    parser.add_argument("--retry-clip", nargs=2, metavar=("ID", "TEXT"),
                        help="Regenerate a single clip by ID with new text")
    args = parser.parse_args()

    if args.list_voices:
        list_voices_offline()
        return 0

    if args.list_voices_api:
        api_key = get_api_key()
        list_voices_api(api_key)
        return 0

    if not args.script:
        parser.error("script is required (unless using --list-voices or --list-voices-api)")

    if args.speed < 0.25 or args.speed > 4.0:
        parser.error("--speed must be between 0.25 and 4.0")

    api_key = get_api_key()
    elevenlabs_key = get_elevenlabs_key()

    with open(args.script) as f:
        script = json.load(f)

    segments = script["segments"]
    os.makedirs(args.output, exist_ok=True)

    # --retry-clip mode
    if args.retry_clip:
        retry_id = int(args.retry_clip[0])
        retry_text = args.retry_clip[1]

        seg = next((s for s in segments if s["id"] == retry_id), None)
        if not seg:
            print(f"Error: No segment with id {retry_id}", file=sys.stderr)
            return 1

        print(f"Retrying clip {retry_id} with new text: {retry_text[:60]}...", file=sys.stderr)
        result = process_segment(seg, args.voice, args.output, args.speed,
                                 args.max_slot_buffer, api_key, elevenlabs_key,
                                 text_override=retry_text)
        if not result:
            print(f"FAILED to regenerate clip {retry_id}", file=sys.stderr)
            return 1

        manifest_path = os.path.join(args.output, "vo_manifest.json")
        if os.path.exists(manifest_path):
            with open(manifest_path) as f:
                manifest = json.load(f)
            manifest["clips"] = [
                result if c["id"] == retry_id else c
                for c in manifest["clips"]
            ]
            with open(manifest_path, "w") as f:
                json.dump(manifest, f, indent=2)

        json.dump(result, sys.stdout, indent=2)
        print()
        return 0

    # Full generation
    results = []
    failed = 0

    for seg in segments:
        print(f"[{seg['id']}/{len(segments)}] Generating: vo_{seg['id']:03d}.mp3 ...", file=sys.stderr)
        result = process_segment(seg, args.voice, args.output, args.speed,
                                 args.max_slot_buffer, api_key, elevenlabs_key)
        if result:
            results.append(result)
        else:
            failed += 1
            print(f"  FAILED: vo_{seg['id']:03d}.mp3", file=sys.stderr)

    overflow_count = sum(1 for r in results if r["overflow"])
    print(f"\nGenerated {len(results)}/{len(segments)} clips ({failed} failed, {overflow_count} overflows)",
          file=sys.stderr)

    if overflow_count > 0:
        print(f"\n⚠️  {overflow_count} clips overflow their slots:", file=sys.stderr)
        for r in results:
            if r["overflow"]:
                print(f"  Clip {r['id']}: {r['duration']:.1f}s > {r['max_allowed']:.1f}s "
                      f"(over by {r['overflow_by']:.1f}s)", file=sys.stderr)

    manifest = {
        "voice": args.voice,
        "speed": args.speed,
        "max_slot_buffer": args.max_slot_buffer,
        "clip_count": len(results),
        "overflow_count": overflow_count,
        "clips": results
    }

    manifest_path = os.path.join(args.output, "vo_manifest.json")
    with open(manifest_path, "w") as f:
        json.dump(manifest, f, indent=2)

    json.dump(manifest, sys.stdout, indent=2)
    return 1 if failed > 0 else 0


if __name__ == "__main__":
    sys.exit(main() or 0)
