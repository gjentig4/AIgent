# AIgent

Local voice transcription for macOS with LLM-powered modes. Hold a mouse button, speak, release — text appears in your active app.

## Install

```bash
brew install portaudio
uv sync
```

First run downloads the STT model (~1.2 GB).

## Usage

```bash
uv run vt                        # menu bar app
uv run vt --once -m clean        # one-shot CLI
uv run vt --list-modes           # show modes
uv run vt --install              # start at login
uv run vt --uninstall            # remove login item
uv run vt --stop                 # stop running instance
```

### Triggers

| Trigger | Default Mode | Behavior |
|---------|-------------|----------|
| Mouse Forward | raw | Hold or click-toggle |
| Mouse Back | clean | Hold or click-toggle |
| Cmd+Shift+Space | keyboard mode | Hold to record |

Button assignments and hold/toggle mode are configurable from the menu bar. All settings persist across restarts.

### Menu Bar

Shows "AI" with a mic icon. Icon changes with state: idle, red mic recording, processing. Menu includes:

- RAM usage, LLM model switcher
- Keyboard mode, mouse button config
- Hold-to-record / click-toggle switch
- Auto-paste toggle, clipboard history
- Edit mode prompts (opens YAML in editor)

## Modes

| Mode | What it does |
|------|-------------|
| `raw` | Transcribe only, no LLM |
| `clean` | Remove filler words, fix grammar |
| `slack` | Format as a Slack message |
| `notes` | Bullet-point notes |
| `prompt` | Refine into an LLM prompt |

### Custom Modes

Drop a YAML in `~/.config/voicetool/modes/`:

```yaml
name: code-review
description: "Voice to code review comments"
system_prompt: |
  Convert this transcription into concise code review comments.
  Output ONLY the comments. No preamble, no explanation.
```

## Config

`~/.config/voicetool/config.yaml` — settings changed in the menu are saved here automatically.

```yaml
api_key: "sk-or-v1-..."           # or OPENROUTER_API_KEY env var
default_model: "anthropic/claude-sonnet-4.5"
stt_model: "mlx-community/whisper-large-v3-turbo"
default_mode: "raw"
auto_paste: true
mouse_forward_mode: "raw"
mouse_back_mode: "clean"
hold_mode: true
```

## Permissions

Grant **Microphone** and **Accessibility** in **System Settings > Privacy & Security** to your terminal and/or the Python binary (`readlink -f .venv/bin/python`).
