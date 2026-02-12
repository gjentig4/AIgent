"""AIgent CLI — record, transcribe, process, output."""

import argparse
import os
import shutil
import sys
from pathlib import Path

from voicetool.config import load_config, ensure_config_dir
from voicetool.modes import load_mode, list_modes
from voicetool.recorder import start_recording, stop_recording, save_temp_wav
from voicetool.transcriber import load_model, transcribe
from voicetool.processor import process_text
from voicetool.output import output_result

PLIST_LABEL = "com.aigent.app"
PLIST_PATH = Path.home() / "Library" / "LaunchAgents" / f"{PLIST_LABEL}.plist"
# Clean up old plist if present
OLD_PLIST = Path.home() / "Library" / "LaunchAgents" / "com.voicetool.app.plist"


def _run_pipeline(mode: dict, config: dict, paste: bool, llm_model: str | None):
    """Stop recording, transcribe, process, and output."""
    audio = stop_recording()
    wav_path = save_temp_wav(audio, 16000)

    print("Transcribing...")
    text = transcribe(wav_path)
    if not text.strip():
        print("(no speech detected)")
        return

    if mode["name"] == "raw":
        result = text
    else:
        print("Processing...")
        result = process_text(
            text, mode,
            api_key=config["api_key"],
            default_model=llm_model or config["default_model"],
        )

    output_result(result, paste=paste)
    print("Done!")


def _once_mode(mode: dict, config: dict, paste: bool, llm_model: str | None):
    """Record once (Enter to start, Enter to stop), then exit."""
    input("Press Enter to start recording...")
    start_recording()
    print("Recording... press Enter to stop.")
    input()
    _run_pipeline(mode, config, paste, llm_model)


def _install_launchd():
    """Install a launchd plist to start AIgent at login."""
    # Remove old voicetool plist if present
    if OLD_PLIST.exists():
        os.system(f"launchctl unload {OLD_PLIST} 2>/dev/null")
        OLD_PLIST.unlink()

    aigent_bin = shutil.which("vt") or shutil.which("voicetool") or str(Path(sys.executable).parent / "vt")

    env_vars = ""
    api_key = os.environ.get("OPENROUTER_API_KEY", "")
    if api_key:
        env_vars = f"""
    <key>EnvironmentVariables</key>
    <dict>
        <key>OPENROUTER_API_KEY</key>
        <string>{api_key}</string>
    </dict>"""

    plist = f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>Label</key>
    <string>{PLIST_LABEL}</string>
    <key>ProgramArguments</key>
    <array>
        <string>{aigent_bin}</string>
    </array>
    <key>RunAtLoad</key>
    <true/>
    <key>KeepAlive</key>
    <false/>{env_vars}
    <key>StandardOutPath</key>
    <string>/tmp/aigent.log</string>
    <key>StandardErrorPath</key>
    <string>/tmp/aigent.log</string>
</dict>
</plist>
"""
    PLIST_PATH.parent.mkdir(parents=True, exist_ok=True)
    PLIST_PATH.write_text(plist)
    os.system(f"launchctl load {PLIST_PATH}")
    print(f"Installed: {PLIST_PATH}")
    print(f"Binary: {aigent_bin}")
    print("AIgent will now start automatically at login.")
    print(f"Logs: /tmp/aigent.log")
    if not api_key:
        print("\nNote: OPENROUTER_API_KEY not found in env.")
        print("Set it in ~/.config/voicetool/config.yaml:")
        print('  api_key: "sk-or-v1-..."')


def _uninstall_launchd():
    """Remove the launchd plist."""
    # Also clean up old voicetool plist
    if OLD_PLIST.exists():
        os.system(f"launchctl unload {OLD_PLIST} 2>/dev/null")
        OLD_PLIST.unlink()

    if PLIST_PATH.exists():
        os.system(f"launchctl unload {PLIST_PATH}")
        PLIST_PATH.unlink()
        print(f"Removed: {PLIST_PATH}")
        print("AIgent will no longer start at login.")
    else:
        print("Not installed.")


def _start():
    """Start AIgent via launchd (or directly if not installed)."""
    if PLIST_PATH.exists():
        os.system("pkill -f 'voicetool\\.cli' 2>/dev/null")
        os.system(f"launchctl unload {PLIST_PATH} 2>/dev/null")
        os.system(f"launchctl load {PLIST_PATH}")
        print("AIgent started.")
    else:
        print("Not installed as login item. Run: vt --install")
        print("Or just run: vt")


def _stop():
    """Stop AIgent."""
    os.system("pkill -f 'voicetool' 2>/dev/null")
    if PLIST_PATH.exists():
        os.system(f"launchctl unload {PLIST_PATH} 2>/dev/null")
        os.system(f"launchctl load {PLIST_PATH} 2>/dev/null")
        os.system(f"launchctl unload {PLIST_PATH} 2>/dev/null")
    print("AIgent stopped.")


def main():
    parser = argparse.ArgumentParser(prog="aigent", description="Voice-to-text with LLM processing")
    parser.add_argument("-m", "--mode", help="Default mode (e.g. raw, clean, slack, notes)")
    parser.add_argument("--list-modes", action="store_true", help="List available modes and exit")
    parser.add_argument("--no-paste", action="store_true", help="Copy to clipboard only, don't auto-paste")
    parser.add_argument("--stt-model", help="Override speech-to-text model")
    parser.add_argument("--llm-model", help="Override LLM model")
    parser.add_argument("--once", action="store_true", help="Record once and exit (no hotkey loop)")
    parser.add_argument("--install", action="store_true", help="Install as login item (start at boot)")
    parser.add_argument("--uninstall", action="store_true", help="Remove login item")
    parser.add_argument("--start", action="store_true", help="Start AIgent")
    parser.add_argument("--stop", action="store_true", help="Stop AIgent")
    args = parser.parse_args()

    if args.install:
        _install_launchd()
        return
    if args.uninstall:
        _uninstall_launchd()
        return
    if args.start:
        _start()
        return
    if args.stop:
        _stop()
        return

    if args.list_modes:
        for name in list_modes():
            m = load_mode(name)
            print(f"  {name:12s} {m.get('description', '')}")
        return

    ensure_config_dir()
    config = load_config()

    if args.once:
        mode_name = args.mode or config["default_mode"]
        mode = load_mode(mode_name)
        paste = config["auto_paste"] and not args.no_paste
        stt_model = args.stt_model or config["stt_model"]

        print(f"Loading STT model ({stt_model})...")
        load_model(stt_model)

        try:
            _once_mode(mode, config, paste, args.llm_model)
        except KeyboardInterrupt:
            print("\nBye!")
            sys.exit(0)
    else:
        from voicetool.app import main as app_main
        app_main()


if __name__ == "__main__":
    main()
