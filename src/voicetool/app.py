"""AIgent menu bar app — lives next to battery/wifi."""

import os
import subprocess
import threading
import time as _time
from collections import deque
from datetime import datetime

import rumps
import Quartz
from AppKit import (
    NSImage, NSImageSymbolConfiguration, NSColor,
    NSCompositingOperationSourceOver, NSFontWeightRegular,
)

from voicetool.config import load_config, save_config, ensure_config_dir, MODES_DIR
from voicetool.modes import load_mode, list_modes
from voicetool.recorder import start_recording, stop_recording, save_temp_wav
from voicetool.transcriber import load_model, transcribe
from voicetool.processor import process_text
from voicetool.output import copy_to_clipboard, auto_paste

MOUSE_BACK = 3
MOUSE_FORWARD = 4
HOLD_THRESHOLD = 0.3
MAX_HISTORY = 20


NSImageSymbolScaleMedium = 2


def _sf_symbol(name: str, pt_size: float = 16.0, template: bool = True,
               color: "NSColor | None" = None) -> "NSImage | None":
    """Create a resolution-independent NSImage from an SF Symbol."""
    sym = NSImage.imageWithSystemSymbolName_accessibilityDescription_(name, None)
    if sym is None:
        return None

    size_cfg = NSImageSymbolConfiguration.configurationWithPointSize_weight_scale_(
        pt_size, NSFontWeightRegular, NSImageSymbolScaleMedium,
    )
    if color is not None:
        color_cfg = NSImageSymbolConfiguration.configurationWithHierarchicalColor_(color)
        cfg = size_cfg.configurationByApplyingConfiguration_(color_cfg)
    else:
        cfg = size_cfg
    sym = sym.imageWithSymbolConfiguration_(cfg)
    sym_size = sym.size()

    def draw(dst_rect):
        sym.drawInRect_fromRect_operation_fraction_(
            dst_rect, ((0, 0), (0, 0)),
            NSCompositingOperationSourceOver, 1.0,
        )
        return True

    img = NSImage.imageWithSize_flipped_drawingHandler_(
        (sym_size.width, sym_size.height), False, draw,
    )
    img.setTemplate_(template)
    return img


class AIgentApp(rumps.App):
    def __init__(self, config: dict):
        super().__init__("AIgent", title="AI", icon=None, template=None)

        # Resolution-independent SF Symbol NSImages
        self._nsimg_idle = _sf_symbol("mic", template=True)
        self._nsimg_rec = _sf_symbol("mic.fill", template=False,
                                     color=NSColor.systemRedColor())
        self._nsimg_proc = _sf_symbol("ellipsis.circle", template=True)
        self.config = config
        self.llm_model = config.get("default_model", "anthropic/claude-sonnet-4.5")
        self.current_mode_name = config["default_mode"]
        self.recording = False
        self.active_mode = None
        self._press_time = 0.0
        self._press_btn = None

        self.mouse_modes = {
            MOUSE_BACK: config.get("mouse_back_mode", "clean"),
            MOUSE_FORWARD: config.get("mouse_forward_mode", "raw"),
        }
        self.hold_mode = config.get("hold_mode", True)
        self.auto_paste = config.get("auto_paste", True)
        self.history = deque(maxlen=MAX_HISTORY)
        self._last_voicetool_copy = None   # track our own clipboard writes
        self._clipboard_stop = threading.Event()

        self._build_menu()
        self._setup_mouse_listener()
        self._setup_keyboard_listener()
        self._start_clipboard_monitor()

        self._ram_timer = rumps.Timer(self._update_ram, 5)
        self._ram_timer.start()
        self._update_ram(None)

        # Set initial icon once the run loop is active
        def _init_icon(_):
            self._set_icon("idle")
            t.stop()
        t = rumps.Timer(_init_icon, 0.1)
        t.start()

    def _set_icon(self, state: str):
        icons = {"idle": self._nsimg_idle, "rec": self._nsimg_rec, "proc": self._nsimg_proc}
        nsimage = icons.get(state)
        if nsimage:
            try:
                self._nsapp.nsstatusitem.setImage_(nsimage)
            except AttributeError:
                pass
        else:
            self.title = "AI"

    # ── Menu ──────────────────────────────────────────────────────────

    def _build_menu(self):
        modes = list_modes()

        self._ram_item = rumps.MenuItem("RAM: ...")
        self._ram_item.set_callback(None)

        # Keyboard mode
        self._mode_items = {}
        mode_menu = rumps.MenuItem("Keyboard Mode")
        for name in modes:
            desc = load_mode(name).get("description", "")
            item = rumps.MenuItem(f"{name}  --  {desc}", callback=self._switch_mode)
            item._mode_name = name
            if name == self.current_mode_name:
                item.state = 1
            self._mode_items[name] = item
            mode_menu.add(item)

        # Mouse button config
        self._back_menu = self._build_mouse_submenu("Mouse Back", MOUSE_BACK, modes)
        self._fwd_menu = self._build_mouse_submenu("Mouse Forward", MOUSE_FORWARD, modes)

        # LLM model
        self._model_item = rumps.MenuItem(
            f"LLM: {self.llm_model}", callback=self._change_model)

        # Recording mode toggle
        self._hold_item = rumps.MenuItem("Hold to Record", callback=self._toggle_hold_mode)

        # Auto-paste toggle
        self._paste_item = rumps.MenuItem("Auto-paste", callback=self._toggle_paste)

        # Edit prompts
        edit_menu = rumps.MenuItem("Edit Prompts")
        for name in modes:
            item = rumps.MenuItem(name, callback=self._edit_mode)
            item._mode_name = name
            edit_menu.add(item)

        # Clipboard history
        self._history_menu = rumps.MenuItem("History")
        self._history_empty = rumps.MenuItem("(empty)")
        self._history_empty.set_callback(None)
        self._history_menu.add(self._history_empty)

        self.menu = [
            self._ram_item,
            self._model_item,
            None,
            mode_menu,
            self._back_menu,
            self._fwd_menu,
            None,
            self._hold_item,
            self._paste_item,
            None,
            self._history_menu,
            edit_menu,
            None,
        ]

        # Set checkmark states after menu is built (rumps ignores state set before assignment)
        self._hold_item.state = 1 if self.hold_mode else 0
        self._paste_item.state = 1 if self.auto_paste else 0

    def _build_mouse_submenu(self, label: str, btn_id: int, modes: list[str]):
        menu = rumps.MenuItem(label)
        menu._btn_id = btn_id
        menu._items_by_mode = {}
        for name in modes:
            item = rumps.MenuItem(name, callback=self._assign_mouse_mode)
            item._btn_id = btn_id
            item._mode_name = name
            item.state = 1 if self.mouse_modes.get(btn_id) == name else 0
            menu._items_by_mode[name] = item
            menu.add(item)
        return menu

    def _save_settings(self):
        self.config["mouse_back_mode"] = self.mouse_modes.get(MOUSE_BACK, "clean")
        self.config["mouse_forward_mode"] = self.mouse_modes.get(MOUSE_FORWARD, "raw")
        self.config["hold_mode"] = self.hold_mode
        self.config["auto_paste"] = self.auto_paste
        self.config["default_model"] = self.llm_model
        save_config(self.config)

    def _assign_mouse_mode(self, sender):
        btn_id = sender._btn_id
        name = sender._mode_name
        self.mouse_modes[btn_id] = name
        parent = self._back_menu if btn_id == MOUSE_BACK else self._fwd_menu
        for mode_name, item in parent._items_by_mode.items():
            item.state = 1 if mode_name == name else 0
        self._save_settings()

    def _switch_mode(self, sender):
        name = sender._mode_name
        for mode_name, item in self._mode_items.items():
            item.state = 1 if mode_name == name else 0
        self.current_mode_name = name

    def _change_model(self, _):
        response = rumps.Window(
            title="LLM Model",
            message="Enter OpenRouter model ID:",
            default_text=self.llm_model,
            ok="Save",
            cancel="Cancel",
            dimensions=(320, 24),
        ).run()
        if response.clicked and response.text.strip():
            self.llm_model = response.text.strip()
            self._model_item.title = f"LLM: {self.llm_model}"
            self._save_settings()

    def _toggle_hold_mode(self, sender):
        self.hold_mode = not self.hold_mode
        sender.state = 1 if self.hold_mode else 0
        self._save_settings()

    def _toggle_paste(self, sender):
        self.auto_paste = not self.auto_paste
        sender.state = 1 if self.auto_paste else 0
        self._save_settings()

    def _edit_mode(self, sender):
        path = MODES_DIR / f"{sender._mode_name}.yaml"
        subprocess.run(["open", "-t", str(path)])

    def _copy_history(self, sender):
        self._last_voicetool_copy = sender._history_text
        self._last_seen_clipboard = sender._history_text
        copy_to_clipboard(sender._history_text)

    def _add_to_history(self, text: str, mode_name: str):
        ts = datetime.now().strftime("%H:%M")
        preview = text[:60].replace("\n", " ")
        if len(text) > 60:
            preview += "..."

        self.history.appendleft((text, mode_name, ts, preview))
        self._rebuild_history_menu()

    def _rebuild_history_menu(self):
        # Clear existing items
        for key in list(self._history_menu.keys()):
            del self._history_menu[key]

        if not self.history:
            empty = rumps.MenuItem("(empty)")
            empty.set_callback(None)
            self._history_menu.add(empty)
            return

        # Add clear option
        clear = rumps.MenuItem("Clear History", callback=self._clear_history)
        self._history_menu.add(clear)
        self._history_menu.add(None)  # separator

        for text, mode_name, ts, preview in self.history:
            if mode_name == "clipboard":
                label = f"[{ts}] [\U0001f4cb]  {preview}"
            else:
                label = f"[{ts}] [{mode_name}]  {preview}"
            item = rumps.MenuItem(label, callback=self._copy_history)
            item._history_text = text
            self._history_menu.add(item)

    def _clear_history(self, _):
        self.history.clear()
        self._rebuild_history_menu()

    def _update_ram(self, _):
        try:
            pid = os.getpid()
            result = subprocess.run(
                ["ps", "-o", "rss=", "-p", str(pid)],
                capture_output=True, text=True,
            )
            kb = int(result.stdout.strip())
            if kb >= 1024 * 1024:
                self._ram_item.title = f"RAM: {kb / 1024 / 1024:.1f} GB"
            else:
                self._ram_item.title = f"RAM: {kb / 1024:.0f} MB"
        except Exception:
            self._ram_item.title = "RAM: --"

    # ── Clipboard monitor ─────────────────────────────────────────────

    def _start_clipboard_monitor(self):
        """Poll the system clipboard every ~1 s and record external changes."""
        # Seed with whatever is on the clipboard right now so we don't
        # immediately record stale content as "new".
        self._last_seen_clipboard = self._read_clipboard()

        t = threading.Thread(target=self._clipboard_poll_loop, daemon=True)
        t.start()
        self._clipboard_thread = t

    def _stop_clipboard_monitor(self):
        self._clipboard_stop.set()

    @staticmethod
    def _read_clipboard() -> str | None:
        """Return the current plaintext clipboard content, or None on error."""
        try:
            result = subprocess.run(
                ["pbpaste"], capture_output=True, timeout=2,
            )
            return result.stdout.decode("utf-8", errors="replace")
        except Exception:
            return None

    def _clipboard_poll_loop(self):
        while not self._clipboard_stop.is_set():
            self._clipboard_stop.wait(1.0)
            if self._clipboard_stop.is_set():
                break

            content = self._read_clipboard()
            if content is None or not content.strip():
                continue

            # Skip if nothing changed since last poll
            if content == self._last_seen_clipboard:
                continue
            self._last_seen_clipboard = content

            # Skip if this is text that voicetool just copied
            if content == self._last_voicetool_copy:
                continue

            # External clipboard change -- add to history
            self._add_to_history(content, "clipboard")

    # ── Pipeline ──────────────────────────────────────────────────────

    def _start_rec(self, mode_name: str):
        self.active_mode = load_mode(mode_name)
        self.recording = True
        start_recording()
        self._set_icon("rec")

    def _stop_and_process(self):
        self.recording = False
        mode = self.active_mode
        self.active_mode = None
        self._press_btn = None
        threading.Thread(
            target=self._run_pipeline, args=(mode,), daemon=True,
        ).start()

    def _run_pipeline(self, mode: dict):
        try:
            audio = stop_recording()
            wav_path = save_temp_wav(audio, 16000)

            self._set_icon("proc")
            text = transcribe(wav_path)
            if not text.strip():
                self._set_icon("idle")
                return

            if mode["name"] == "raw":
                result = text
            else:
                result = process_text(
                    text, mode,
                    api_key=self.config["api_key"],
                    default_model=self.llm_model,
                )

            self._last_voicetool_copy = result
            self._last_seen_clipboard = result
            copy_to_clipboard(result)
            self._add_to_history(result, mode["name"])
            if self.auto_paste:
                auto_paste()
            self._set_icon("idle")
        except Exception as e:
            self._set_icon("idle")
            rumps.notification("AIgent", "Error", str(e)[:100], sound=True)

    # ── Mouse listener (Quartz) ───────────────────────────────────────

    def _setup_mouse_listener(self):
        def callback(proxy, event_type, event, refcon):
            btn = Quartz.CGEventGetIntegerValueField(event, Quartz.kCGMouseEventButtonNumber)

            if btn not in self.mouse_modes:
                return event  # pass through buttons we don't care about

            if event_type == Quartz.kCGEventOtherMouseDown:
                if self.hold_mode:
                    if not self.recording:
                        self._press_time = _time.monotonic()
                        self._press_btn = btn
                        self._start_rec(self.mouse_modes[btn])
                else:
                    if self.recording and self._press_btn == btn:
                        self._stop_and_process()
                    elif not self.recording:
                        self._press_btn = btn
                        self._start_rec(self.mouse_modes[btn])

            elif event_type == Quartz.kCGEventOtherMouseUp:
                if self.hold_mode and self.recording and self._press_btn == btn:
                    self._stop_and_process()

            return None  # swallow back/forward so they don't reach browser

        mask = (
            Quartz.CGEventMaskBit(Quartz.kCGEventOtherMouseDown)
            | Quartz.CGEventMaskBit(Quartz.kCGEventOtherMouseUp)
        )
        tap = Quartz.CGEventTapCreate(
            Quartz.kCGSessionEventTap,
            Quartz.kCGHeadInsertEventTap,
            Quartz.kCGEventTapOptionDefault,
            mask,
            callback,
            None,
        )
        if tap is None:
            rumps.notification("AIgent", "Mouse buttons unavailable",
                               "Grant Accessibility permission", sound=True)
            return

        source = Quartz.CFMachPortCreateRunLoopSource(None, tap, 0)
        loop = Quartz.CFRunLoopGetMain()
        Quartz.CFRunLoopAddSource(loop, source, Quartz.kCFRunLoopCommonModes)
        Quartz.CGEventTapEnable(tap, True)
        self._quartz_tap = tap
        self._quartz_source = source

    # ── Keyboard listener (pynput) ────────────────────────────────────

    def _setup_keyboard_listener(self):
        from pynput.keyboard import Key, Listener

        combo = {Key.cmd, Key.shift, Key.space}
        pressed = set()

        def on_press(key):
            pressed.add(key)
            if not self.recording and combo.issubset(pressed):
                self._press_btn = None
                self._start_rec(self.current_mode_name)

        def on_release(key):
            pressed.discard(key)
            if self.recording and self._press_btn is None and key == Key.space:
                self._stop_and_process()

        listener = Listener(on_press=on_press, on_release=on_release)
        listener.daemon = True
        listener.start()
        self._kb_listener = listener


def main():
    ensure_config_dir()
    config = load_config()

    print(f"Loading STT model ({config['stt_model']})...")
    load_model(config["stt_model"])
    print("Ready.")

    app = AIgentApp(config)
    app.run()
