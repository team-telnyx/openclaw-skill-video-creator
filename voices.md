# Available TTS Voices (via Telnyx REST API)

All voices are accessed through `POST /v2/text-to-speech/speech` — no WebSocket needed.

## Providers

| Provider | Voices | Notes |
|----------|--------|-------|
| **Minimax** | ~996 | Best quality, natural but variable pacing |
| **Azure** | ~634 | Wide variety, reliable SSML support |
| **Telnyx** | ~268 | KokoroTTS + NaturalHD, fast generation |
| **Resemble** | ~205 | Voice cloning, custom voices |
| **AWS Polly** | ~123 | Most consistent pacing, predictable timing |
| **Rime** | ~63 | ArcanaV3 — high quality, expressive |
| **ElevenLabs** | varies | ⚠️ Requires separate API key (not included in Telnyx subscription) |

## Recommended English Voices for Video Narration

### Minimax (Best quality, natural sounding)
| Voice | Style |
|-------|-------|
| `Minimax.speech-2.8-turbo.English_magnetic_voiced_man` | **Default** — deep, authoritative, great for demos |
| `Minimax.speech-2.8-turbo.English_confident_male` | Confident, energetic male |
| `Minimax.speech-2.8-turbo.English_sweet_lady` | Warm, friendly female |
| `Minimax.speech-2.8-turbo.English_gentle_female` | Soft, calming female |

### AWS Polly Neural (Most reliable timing)
| Voice | Style |
|-------|-------|
| `AWS.Polly.Matthew-Neural` | American male, clear |
| `AWS.Polly.Joanna-Neural` | American female, professional |
| `AWS.Polly.Ruth-Neural` | British female, polished |
| `AWS.Polly.Stephen-Neural` | American male, warm |

### Azure Neural (Wide variety)
| Voice | Style |
|-------|-------|
| `Azure.en-US-GuyNeural` | American male, versatile |
| `Azure.en-US-JennyNeural` | American female, friendly |
| `Azure.en-US-AriaNeural` | American female, expressive |
| `Azure.en-GB-RyanNeural` | British male, professional |
| `Azure.en-GB-SoniaNeural` | British female, elegant |

### Rime ArcanaV3 (Expressive, modern)
| Voice | Style |
|-------|-------|
| `Rime.ArcanaV3.albion` | Expressive, natural |
| `Rime.ArcanaV3.arcade` | Clear, modern |
| `Rime.ArcanaV3.astra` | Versatile |
| `Rime.ArcanaV3.raiden` | Dynamic |

### Telnyx Native
| Voice | Style |
|-------|-------|
| `Telnyx.NaturalHD.benjamin` | American male, HD quality |
| `Telnyx.NaturalHD.brenda` | American female, HD quality |
| `Telnyx.KokoroTTS.am_fenrir` | Fast, expressive |

### ElevenLabs (Premium — requires API key)
| Voice | Style |
|-------|-------|
| `ElevenLabs.Rachel` | Female, calm narrator |
| `ElevenLabs.Drew` | Male, warm storyteller |
| `ElevenLabs.Clyde` | Male, deep and strong |

> ⚠️ **ElevenLabs requires a separate API key.** Set `ELEVENLABS_API_KEY` env var or configure in
> `~/.openclaw/openclaw.json` → `skills.entries.video-creator.elevenLabsApiKey`.
> If no key is configured, the script will warn and skip ElevenLabs voices.

## Speed Control

The API does not support native speed control. Speed adjustment is applied post-generation via ffmpeg `atempo`:

```bash
# 20% faster
python3 generate_tts.py script.json --voice VOICE --speed 1.2

# 10% slower  
python3 generate_tts.py script.json --voice VOICE --speed 0.9
```

- `1.0` = normal (default)
- `1.1-1.3` = slightly faster, useful for fitting tight slots
- `0.8-0.9` = slower, more deliberate pacing
- Range: 0.25 to 4.0

## Discovering Voices

```bash
# Quick curated list (offline)
python3 generate_tts.py --list-voices

# Full API list (all providers, all languages)
python3 generate_tts.py --list-voices-api
```

## Provider Characteristics

| Provider | Pacing | Best for |
|----------|--------|----------|
| **AWS Polly** | Most consistent | Predictable timing, reliable slots |
| **Azure** | Consistent | Wide voice variety, multilingual |
| **Minimax** | Variable | Best quality, but measure duration always |
| **Rime** | Natural | Modern, expressive narration |
| **Telnyx** | Fast | Quick generation, good quality |
| **ElevenLabs** | Variable | Most natural, but needs API key + hard to predict duration |

**Key insight:** Never estimate VO duration from word count alone. Generate → measure → iterate.

## Voice Selection Tips

- **Tech demos:** Minimax magnetic_voiced_man or Azure.en-US-GuyNeural
- **Corporate presentations:** AWS.Polly.Ruth-Neural or Azure.en-GB-RyanNeural
- **Tutorials:** Minimax sweet_lady or AWS.Polly.Joanna-Neural
- **Cinematic/epic:** ElevenLabs.Clyde or Minimax confident_male
- **Fast iteration:** AWS Polly (most predictable timing, least retries needed)
