"""Clipboard and paste output utilities."""

import subprocess
import sys


def copy_to_clipboard(text: str) -> None:
    """Copy text to the macOS clipboard via pbcopy."""
    subprocess.run(["pbcopy"], input=text.encode(), check=True)


def auto_paste() -> None:
    """Simulate Cmd+V via AppleScript to paste from clipboard."""
    try:
        subprocess.run(
            ["osascript", "-e",
             'tell application "System Events" to keystroke "v" using command down'],
            check=True, capture_output=True,
        )
    except subprocess.CalledProcessError:
        print("(auto-paste failed — grant Accessibility permission to Terminal in "
              "System Settings > Privacy & Security > Accessibility)", file=sys.stderr)


def output_result(text: str, paste: bool = True) -> None:
    """Print text to stdout, copy to clipboard, and optionally auto-paste."""
    print(text, file=sys.stdout)
    copy_to_clipboard(text)
    if paste:
        auto_paste()
