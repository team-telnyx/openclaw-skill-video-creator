# 🎬 OpenClaw Skill: Video Creator

> Create professional narrated demo videos with AI-generated voiceovers, background music, and perfectly synchronized audio — powered by [Telnyx TTS](https://telnyx.com/products/voice-api).

## What it does

Takes any screen recording or demo video and produces a polished narrated version:

1. **Extracts frames** at configurable intervals for scene analysis
2. **Detects existing audio** segments so voiceovers never collide with original sound
3. **Generates a narration script** — you write it per scene, or let the AI draft it from frames
4. **Creates voice-over clips** via Telnyx TTS (1000+ voices, 7 providers)
5. **Mixes audio** — original audio + VO + background music with automatic ducking
6. **Renders final video** and runs a quality gate (collision checks, sync validation)

## Prerequisites

- `ffmpeg` installed (`brew install ffmpeg`)
- Python 3.9+
- `TELNYX_API_KEY` in environment or `~/.openclaw/openclaw.json`
- OpenClaw with a connected AI agent (for frame analysis and script generation)

## Installation

Install via [ClawHub](https://clawhub.com) or manually:

```bash
# Via OpenClaw portal (recommended)
# Skills → Catalog → search "video creator" → Deploy

# Or clone directly
git clone https://github.com/team-telnyx/openclaw-skill-video-creator.git \
  ~/.openclaw/skills/video-creator
```

## Background Music

Music files are not included in this repo (83 MB). Download them:

```bash
cd music && bash download_music.sh
```

Available categories: `calm`, `chill`, `corporate`, `dynamic`, `epic` (4 tracks each).

## Workflow

See [`workflow.md`](./workflow.md) for the full step-by-step production guide.

**Quick example — narrate a screen recording:**

```
You: Narrate this demo video with a professional voiceover
     [attach: demo.mp4]

Agent: I'll analyze the video, generate a script, and produce a narrated version.
       → Extracting frames...
       → Detecting audio segments...
       → Generating TTS clips...
       → Mixing audio...
       → Rendering final video...
       Done! demo_narrated.mp4 ready (161 MB, 7:52)
```

## Scripts

| Script | Purpose |
|--------|---------|
| `extract_frames.py` | Pull frames from video at N-second intervals |
| `detect_audio.py` | Find active audio segments (avoid VO collisions) |
| `generate_script.py` | Parse `script.md` into timed JSON segments |
| `generate_tts.py` | Generate TTS clips with overflow detection and retry |
| `mix_audio.py` | Mix VO + source audio + music with ducking |
| `render_final.py` | Replace video audio track with final mix |
| `verify_quality.py` | Quality gate — detect overlaps and sync errors |
| `list_music.py` | Browse available background music tracks |

## Voices

See [`voices.md`](./voices.md) for a curated reference of the best Telnyx TTS voices across 7 providers (Minimax, Azure, AWS Polly, Telnyx, Resemble, Google, ElevenLabs).

**Recommended voices:**
- 🎙️ English narrator (male): `Minimax.speech-2.8-turbo.English_magnetic_voiced_man`
- 🎙️ English narrator (female): `Minimax.speech-2.8-turbo.English_elegant_toned_lady`
- 🎙️ Polish narrator (male): `Minimax.speech-02-turbo.Polish_male_2_sample3`

## License

MIT — built by [Telnyx](https://telnyx.com) for the OpenClaw ecosystem.
