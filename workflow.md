# Video Creator — Detailed Workflow Reference

## Complete Pipeline

```
Input Video → Extract Frames → Analyze → Write Script → User Review
→ Parse Script → Generate TTS → Detect Audio → Mix → Render → Verify → Done
```

## Step-by-Step Details

### 1. Frame Extraction

```bash
# Default: 1 frame per second
python3 scripts/extract_frames.py input.mp4 -o output/frames/

# Higher density for fast-paced video
python3 scripts/extract_frames.py input.mp4 -o output/frames/ --interval 0.5
```

**Output:** `frames/frame_00000.jpg`, `frames/frame_00001.jpg`, ..., `frames/frames_metadata.json`

### 2. Frame Analysis

Use vision model to analyze frames. Strategy:
- Look at frames in batches of 10-20
- Identify scene transitions (UI changes, page navigation, etc.)
- Note what's visible on screen at each timestamp
- Group consecutive similar frames into scenes

### 3. Script Writing

**Format must match exactly** (generate_script.py parser expects this):

```markdown
# Title - Voice Over Script
## Total Duration: M:SS (N seconds)

---

### Scene 1: Scene Name (0:00 - 0:15)
**Timestamp: 0:00 - 0:05**
> "Opening narration text."

**Timestamp: 0:05 - 0:12**
> "Description of what's on screen."
```

**Timing rules:**
- Gap of 0.5-1s between segments for natural breathing
- VO segment should fit within the timestamp window
- Average speaking rate: ~150 words/minute (~2.5 words/second)
- A 5-second segment ≈ 12-15 words max
- Don't overlap with scene transitions

### 4. Audio Detection

```bash
python3 scripts/detect_audio.py input.mp4 -o output/audio_map.json

# Adjust sensitivity
python3 scripts/detect_audio.py input.mp4 --noise-db -25 --min-silence 0.3
```

**Interpreting results:**
- `active_segments`: timestamps where original audio exists (UI clicks, speech, music)
- `silent_segments`: safe zones for VO placement
- If video is all silent (screen recording), audio map will show 100% silence — all timestamps safe

### 5. TTS Generation

```bash
python3 scripts/generate_tts.py output/script.json -o output/vo_clips/ --voice "Minimax.speech-2.8-turbo.English_magnetic_voiced_man"
```

**Timing:** ~2-5 seconds per clip generation. 30 clips ≈ 1-2 minutes total.

The script creates `vo_manifest.json` with actual clip durations (important — TTS duration may differ from estimated).

### 6. Audio Mixing

```bash
python3 scripts/mix_audio.py \
  --source input.mp4 \
  --vo-dir output/vo_clips/ \
  --audio-map output/audio_map.json \
  --music skills/video-creator/assets/music/corporate_01.mp3 \
  --music-volume 0.08 \
  --duck-volume 0.15 \
  -o output/mixed_audio.mp3
```

**What happens:**
1. Source audio extracted to WAV
2. VO clips placed on timeline at script timestamps
3. Clips shifted if they'd overlap existing speech
4. Source audio volume reduced to 15% during VO
5. Background music looped, faded in/out, set to 8% volume
6. All three tracks mixed together
7. loudnorm applied for consistent levels

### 7. Rendering

```bash
python3 scripts/render_final.py --video input.mp4 --audio output/mixed_audio.mp3 -o output/final.mp4
```

Video stream is copied (not re-encoded) by default for speed. Use `--reencode` if codec compatibility issues.

### 8. Quality Check

```bash
python3 scripts/verify_quality.py --video output/final.mp4 --script output/script.json -o output/quality/
```

**Check results:**
- `PASS`: All good
- `REVIEW`: Warnings only (duration mismatch, quiet audio)
- `FAIL`: Missing streams or critical issues

## Edge Cases

### No audio in source video
Common for screen recordings. detect_audio.py will report all-silent. mix_audio.py handles this — just VO + music.

### Very long videos (>10 min)
- Extract frames at 2s interval to reduce count
- Batch frame analysis in groups of 20
- Consider splitting into chapters

### Existing narration in source
If source already has speech, detect_audio.py catches it. mix_audio.py shifts VO to non-speech gaps. If there's too much existing speech, consider:
- Removing source audio entirely (`--duck-volume 0`)
- Only narrating during pauses

### TTS clip too long for time slot
If generated audio exceeds the timestamp window, options:
- Shorten the narration text
- Extend the timestamp window (if possible)
- Accept slight overlap with next segment

## ffmpeg Quick Reference

```bash
# Get video info
ffprobe -v quiet -print_format json -show_format -show_streams video.mp4

# Extract audio only
ffmpeg -i video.mp4 -vn -acodec pcm_s16le -ar 44100 audio.wav

# Replace audio in video
ffmpeg -i video.mp4 -i new_audio.mp3 -map 0:v -map 1:a -c:v copy -c:a aac -shortest output.mp4

# Concatenate audio files
ffmpeg -i "concat:file1.mp3|file2.mp3" -acodec copy output.mp3

# Volume adjustment
ffmpeg -i input.mp3 -af "volume=0.5" output.mp3

# Silence detection
ffmpeg -i video.mp4 -af "silencedetect=noise=-30dB:d=0.5" -f null -

# Loop audio to duration
ffmpeg -stream_loop -1 -i music.mp3 -t 120 -af "afade=t=out:st=117:d=3" looped.mp3

# Audio normalization
ffmpeg -i input.mp3 -af "loudnorm=I=-16:TP=-1.5:LRA=11" normalized.mp3
```
