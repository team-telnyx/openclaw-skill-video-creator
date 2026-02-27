# Video Creator

> Create narrated demo videos with AI-generated voiceovers, background music, and synchronized audio.

**Triggers:** video narration, voiceover, voice over, video creation, demo video, narrate video, add narration, video with voiceover, create demo, screen recording narration

## Overview

Takes an input video (typically a screen recording or demo), analyzes its visual content frame-by-frame, generates a professional narration script, creates voice-over audio via Telnyx TTS, and produces a polished final video with synchronized VO, preserved original audio, and background music.

## Prerequisites

- `ffmpeg` installed (`brew install ffmpeg`)
- Python 3.9+
- Vision model available for frame analysis (Claude, Gemini, or GPT-4V)
- `TELNYX_API_KEY` — Telnyx API key for TTS voice generation (auto-discovered from env or `~/.openclaw/openclaw.json`)
- **Optional:** `ELEVENLABS_API_KEY` — ElevenLabs API key for premium AI voices (only needed if using ElevenLabs provider)
- Background music auto-downloads from Telnyx Cloud Storage via Demo Portal — no extra keys needed

### TTS Providers (via Telnyx REST API)

All voices accessed through a single REST endpoint — 7 providers:

| Provider | Voices | Notes |
|----------|--------|-------|
| **Minimax** | ~996 | Best quality, natural sounding |
| **Azure** | ~634 | Wide variety, reliable |
| **Telnyx** | ~268 | KokoroTTS + NaturalHD, fast |
| **Resemble** | ~205 | Voice cloning |
| **AWS Polly** | ~123 | Most predictable timing |
| **Rime** | ~63 | ArcanaV3 — expressive, modern |
| **ElevenLabs** | varies | ⚠️ Requires separate API key |

## User Preferences (Default Settings)

Preferences are stored in `skills/video-creator/user_preferences.json`. On **first use**, walk the user through setup. On subsequent runs, offer: *"Want to use your saved defaults, or configure fresh?"*

### First-Run Setup Flow

If `user_preferences.json` does not exist, run this dialogue before starting any video:

1. **Voice Selection**
   - Show 5-7 recommended voices across providers (mix male/female, different styles)
   - Ask user's preference: male/female? American/British? Provider preference?
   - Narrow down to 5 candidates, generate samples of the same line, send to user
   - User picks their favorite → save as default voice
   
2. **Background Music**
   - Ask: "Would you like background music in your videos?"
   - If yes: show available categories (dynamic, calm, chill, epic, corporate)
   - Let user browse tracks per category, send samples to listen
   - User picks default track (or "no music" or "ask me each time")
   - Save preference

3. **Other Settings**
   - Music volume (default 0.08 = subtle)
   - VO speed (default 1.0)
   - Source audio ducking level (default -15dB)

### Preferences File Format

```json
{
  "voice": "Telnyx.KokoroTTS.af_jessica",
  "voice_label": "Jessica (Telnyx KokoroTTS) — natural, modern US female",
  "music": {
    "enabled": true,
    "mode": "auto",
    "default_track": "corporate_03",
    "default_category": "corporate",
    "volume": 0.08
  },
  "vo_speed": 1.0,
  "source_duck_db": -15,
  "created": "2026-02-19",
  "updated": "2026-02-19"
}
```

- `music.mode`: `"auto"` (agent picks based on video tone), `"fixed"` (always use default_track), `"ask"` (ask each time), `"none"` (no music)
- User can say "just use my defaults" or "use my default settings" to skip all configuration

### Updating Preferences

User can update at any time: "change my default voice to X", "turn off background music", etc. Update the file and confirm.

## Quick Workflow

1. **Check preferences** → **Get source video** → **Extract frames** → **Analyze visually** → **Generate script** → **User review** → **Generate TTS** → **Detect original audio** → **Choose music** → **Mix audio** → **Render** → **Verify quality**

## Detailed Workflow

### Step 0: Check Preferences & Configuration

1. Check if `skills/video-creator/user_preferences.json` exists
2. If **NO** → run First-Run Setup Flow (see above), then continue
3. If **YES** → greet user and ask: *"I have your saved settings (voice: X, music: Y). Want to use those, or configure fresh for this video?"*
4. If user says "use defaults" / "my defaults" / similar → load prefs and skip voice/music selection

### Step 1: Get Source Video

Ask the user for the source video path. Probe the file and report:
- Duration, resolution, size
- Whether it has audio

### Step 2: Setup Output Directory

Create a working directory for all generated files:
```
<video_name>_narrated/
├── frames/          # Extracted video frames
├── vo_clips/        # Individual VO audio files
├── script.md        # Generated narration script
├── script.json      # Parsed structured script
├── audio_map.json   # Original audio activity map
├── mixed_audio.mp3  # Final mixed audio
├── quality/         # Quality verification frames
└── final.mp4        # Output video
```

### Step 3: Extract Frames

```bash
python3 skills/video-creator/scripts/extract_frames.py <input_video> -o <output_dir>/frames/ --interval 1
```

Outputs numbered JPG frames and `frames_metadata.json` with timestamps.

### Step 4: Analyze Frames & Create Script

Using your vision model, analyze the extracted frames to understand what's happening in the video. Group frames into logical scenes.

**⚠️ CRITICAL: Scene Boundary Verification**

After initial analysis with sampled frames (every 2-5s), go back and check **transition zones** more carefully:
- For each identified scene change, examine frames 1s before and after the transition
- Verify the exact second where UI changes (e.g., modal opens, page switches, new section loads)
- Adjust segment timestamps to match actual visual content, not estimated positions
- Common mistake: estimating scene timing from frame thumbnails without checking intermediate frames

**Script format** — use `## [start - end] Title` headers:

```markdown
# Video Title — Voice Over Script

## [0.0 - 8.0] Introduction
Welcome to the product. This is a walkthrough of the main features.

## [10.0 - 18.0] Dashboard
The dashboard shows key metrics at a glance — calls, agents, and performance.
```

**Rules for script writing:**
- Each VO segment should be 3-10 seconds of speech
- Leave generous time slots — exact VO duration is measured after generation, not estimated
- **Leave minimum 1-2s gaps between segments** to avoid overlap after placement
- Don't narrate over visually busy transitions
- Match narration to what's actually visible on screen at that exact timestamp
- Professional, clear, concise tone
- The mix script will auto-adjust placement to prevent overlaps, but wider slots = better sync

### Step 5: User Review

**ALWAYS** present the script to the user before proceeding:
- Show scene list with timestamps and narration text
- Wait for approval or edits
- This is a creative process — the user should have final say

### Step 6: Voice Selection (if not using saved defaults)

If defaults are loaded, confirm and skip. Otherwise:

1. Ask user preference: gender, accent, style
2. Propose 5 voices matching their criteria
3. Generate sample clips (same line for comparison) and **send to user on channel**
4. User picks → proceed (and offer to save as default)

**Sending samples:** Generate MP3, re-encode to 44.1kHz stereo (`ffmpeg -i input.mp3 -ar 44100 -ac 2 -codec:a libmp3lame -b:a 128k output.mp3`), then send via message tool. Files must be in `~/.openclaw/media/` for WhatsApp delivery.

### Step 7: Generate Voice-Over Clips (Iterative Fitting)

**7a. Generate all clips:**
```bash
python3 skills/video-creator/scripts/generate_tts.py <output_dir>/script.json -o <output_dir>/vo_clips/ --voice VOICE [--speed 1.0]
```

**7b. Check manifest for overflows:**
The manifest (`vo_clips/vo_manifest.json`) shows each clip's actual duration vs its slot. Check `overflow_count`.

**7c. Fix overflows iteratively:**
For each clip where `"overflow": true`:
1. Rewrite the text to be shorter (target `max_allowed` seconds)
2. Regenerate just that clip:
   ```bash
   python3 skills/video-creator/scripts/generate_tts.py <output_dir>/script.json -o <output_dir>/vo_clips/ --retry-clip ID "shortened text" --voice VOICE
   ```
3. Check the output — if still overflowing, shorten again
4. Max 3 retries per clip. If still overflowing, consider:
   - Increasing speed slightly (`--speed 1.1` or `--speed 1.2`)
   - Widening the time slot in the script
   - Splitting into two shorter segments

**Re-encode all clips** after generation for compatibility:
```bash
for f in vo_clips/vo_*.mp3; do
  ffmpeg -i "$f" -ar 44100 -ac 2 -codec:a libmp3lame -b:a 128k -y "${f%.mp3}_hq.mp3" 2>/dev/null
  mv "${f%.mp3}_hq.mp3" "$f"
done
```

**Tell the user** how many clips are being generated and estimated time.

### Step 8: Detect Original Audio

```bash
python3 skills/video-creator/scripts/detect_audio.py <input_video> -o <output_dir>/audio_map.json
```

Identifies segments with existing speech/sound so VO doesn't overlap.

### Step 9: Background Music Selection (if not using saved defaults)

If user preferences say `music.mode = "none"` → skip. If `"fixed"` → use saved track. If `"ask"` or first time:

1. **Ask:** *"Would you like background music? I have tracks in 5 styles: dynamic, calm, chill, epic, and corporate."*
2. If yes, show categories:
   ```bash
   python3 skills/video-creator/scripts/list_music.py
   ```
3. Let user pick a category, then list tracks in that category
4. **Send sample clips** of 2-3 top picks to user on channel (first 15-20s of each track)
   ```bash
   # Extract 20s preview
   ffmpeg -i music/corporate_03.mp3 -t 20 -ar 44100 -ac 2 -codec:a libmp3lame -b:a 128k ~/.openclaw/media/music_preview_corporate_03.mp3
   ```
5. User picks → proceed (offer to save as default)
6. User can also **send their own music file** on the channel — save it and use it

If `music.mode = "auto"` → agent picks best match based on video tone, tells user which track and why.

### Step 10: Mix Audio

```bash
python3 skills/video-creator/scripts/mix_audio.py \
  --source <input_video> \
  --vo-manifest <output_dir>/vo_clips/vo_manifest.json \
  --audio-map <output_dir>/audio_map.json \
  --music <music_file> \
  --music-volume 0.08 \
  --duck-volume -15 \
  --min-gap 0.3 \
  -o <output_dir>/mixed_audio.mp3
```

### Step 11: Render Final Video

```bash
python3 skills/video-creator/scripts/render_final.py \
  --video <input_video> \
  --audio <output_dir>/mixed_audio.mp3 \
  -o <output_dir>/final.mp4
```

### Step 12: Quality Verification

```bash
python3 skills/video-creator/scripts/verify_quality.py \
  --video <output_dir>/final.mp4 \
  --placement <output_dir>/mixed_audio_placement.json
```

Review the quality report. If issues found, iterate (adjust script timing, re-mix, re-render). **Max 5 iterations.**

### Step 13: Deliver

Copy final video to user's Desktop (or requested location). Send the user:
- Path to final video
- Summary: duration, number of VO segments, voice used, music used
- Any quality notes
- Ask for feedback — offer to iterate on specific segments

## Voice Selection Reference

See `references/voices.md` for all available voices. 7 providers with 2000+ voices total:
**Minimax** · **Azure** · **AWS Polly** · **Telnyx** (KokoroTTS + NaturalHD) · **Rime** · **Resemble**

**ElevenLabs** voices are also available but require a separate API key. If the user requests ElevenLabs and no key is configured, inform them they need to set `ELEVENLABS_API_KEY` or add it to skill config.

## Background Music Setup

Music tracks are **not bundled** with the skill (they're ~80MB of MP3 files). Instead, they're downloaded on first use via Pixabay's free API.

### Automatic Download (recommended)
Music is hosted on Telnyx Cloud Storage and served via the Demo Portal media proxy:
```bash
bash skills/video-creator/music/download_music.sh
```
This downloads all 20 royalty-free tracks (~80MB). No API keys needed — the portal proxies the download from Telnyx media storage.

### Without Music
Music is optional — the skill works fine without it. If no music tracks are available and user requests music, the agent will:
- Run the download script automatically (if `TELNYX_API_KEY` is available)
- Suggest the user provides their own music file as alternative

## Music Selection Reference

Background music tracks are in `skills/video-creator/music/`. Categories:

| Category | Style | Best for |
|----------|-------|----------|
| **corporate** | Professional, clean | Product demos, presentations |
| **calm** | Relaxed, ambient | Tutorials, walkthroughs |
| **chill** | Lo-fi, mellow | Casual demos, dev content |
| **dynamic** | Energetic, upbeat | Feature highlights, trailers |
| **epic** | Cinematic, powerful | Launch videos, keynotes |

Use `list_music.py` to browse. User can also provide their own music file.

## Tips

- For screen recordings, 1 frame/second is usually enough
- For action-heavy videos, try 2 frames/second (`--interval 0.5`)
- Keep VO segments under 10 seconds each for natural pacing
- Duck (reduce volume of) original audio during VO, don't remove it
- Background music should be barely noticeable — 5-10% volume
- **Always verify scene boundaries** by checking intermediate frames before finalizing the script
- **Re-encode TTS output** to 44.1kHz stereo before mixing/sending — some providers output 32kHz mono which causes playback issues

## References

- `references/workflow.md` — Detailed workflow with edge cases and ffmpeg commands
- `references/voices.md` — Available TTS voices with descriptions

## Scripts

All in `skills/video-creator/scripts/`:

| Script | Purpose |
|--------|---------|
| `extract_frames.py` | Extract video frames at interval |
| `generate_script.py` | Parse/validate narration script markdown → JSON |
| `generate_tts.py` | Generate VO clips via Telnyx TTS REST API |
| `detect_audio.py` | Detect speech/sound in source video |
| `mix_audio.py` | Mix source audio + VO + background music |
| `render_final.py` | Combine video + mixed audio → final MP4 |
| `verify_quality.py` | Quality check output video |
| `list_music.py` | Browse available background music |
