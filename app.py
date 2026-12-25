"""Open/close Steam Big Picture with an Xbox controller's Guide button.

  - Exactly 2 presses in quick succession -> open Big Picture
    (confirm pulse, then a light buzz that fades out).
  - Exactly 3 presses -> close Big Picture (same confirm pulse), then close
    the regular Steam window.
  - Any other count is ignored.

The tray menu has "Enabled" and "Quit". Everything in this file is shared by
Windows and Linux; hardware and window handling live in backend_*.py.
"""

import logging
import os
import sys
import threading
import time

if sys.platform == "win32":
    import backend_windows as backend
elif sys.platform.startswith("linux"):
    import backend_linux as backend
else:
    sys.exit("Only Windows and Linux are supported.")

PRESS_WINDOW = 0.45      # seconds allowed between presses in one burst
ACTION_COOLDOWN = 1.0    # seconds to ignore presses after an action fires
ECHO_WINDOW = 0.08       # same press reported by a second (virtual) controller
POLL_INTERVAL = 0.03
STEAM_TITLES = ("Steam", "Steam ")
ICON_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "icon", "icon.ico")

log = logging.getLogger("big-picture-controller")
enabled = threading.Event()
enabled.set()
stopping = threading.Event()


class BurstCounter:
    def __init__(self):
        self.reset()
        self.cooldown_until = 0.0

    def reset(self):
        self.count = 0
        self.last_time = 0.0
        self.controller = None

    def press(self, controller, now):
        if now < self.cooldown_until:
            return
        if (self.count and controller != self.controller
                and now - self.last_time < ECHO_WINDOW):
            return
        self.count = self.count + 1 if now - self.last_time <= PRESS_WINDOW else 1
        self.last_time = now
        self.controller = controller

    def finished(self, now):
        """Return (count, controller) once a burst has ended, else None."""
        if not self.count or now - self.last_time <= PRESS_WINDOW:
            return None
        result = (self.count, self.controller)
        self.count = 0
        if result[0] in (2, 3):
            self.cooldown_until = now + ACTION_COOLDOWN
        return result


# --- Rumble: lists of (strong motor, weak motor, seconds) ------------------
def confirm_pattern():
    up = [(26000 * s // 8, 12000 * s // 8, 0.05 / 8) for s in range(1, 9)]
    down = [(26000 * s // 8, 12000 * s // 8, 0.08 / 8) for s in range(7, -1, -1)]
    return up + [(26000, 12000, 0.04)] + down


def whisper_pattern(duration=4.0, peak=7500, steps=80):
    return [(0, int(peak * (1 - s / steps)), duration / steps) for s in range(steps)]


_rumble_lock = threading.Lock()
_rumble_generation = 0


def rumble(controller, pattern):
    """Play a pattern. A newer call cuts off one that is still playing."""
    global _rumble_generation
    with _rumble_lock:
        _rumble_generation += 1
        mine = _rumble_generation
    for strong, weak, seconds in pattern:
        with _rumble_lock:
            if mine != _rumble_generation:
                return
            backend.set_motors(controller, strong, weak)
        time.sleep(seconds)
    with _rumble_lock:
        if mine == _rumble_generation:
            backend.set_motors(controller, 0, 0)


# --- Steam -----------------------------------------------------------------
def close_steam_window(duration=5.0, interval=0.2):
    """Close the window titled 'Steam' (to the tray, if Steam is set to)."""
    deadline = time.monotonic() + duration
    while time.monotonic() < deadline and not stopping.is_set():
        windows = backend.find_windows(STEAM_TITLES)
        if windows:
            for window in windows:
                backend.close_window(window)
            if not backend.find_windows(STEAM_TITLES):
                return
        time.sleep(interval)
    log.info("No Steam window was confirmed closed")


def run_action(count, controller):
    try:
        if count == 2:
            log.info("Double press -> opening Big Picture")
            backend.open_big_picture()
            rumble(controller, confirm_pattern() + whisper_pattern())
        elif count == 3:
            log.info("Triple press -> closing Big Picture")
            backend.close_big_picture()
            rumble(controller, confirm_pattern())
            close_steam_window()
    except Exception:
        log.exception("Action failed")


def poll_loop():
    counter = BurstCounter()
    while not stopping.is_set():
        try:
            pressed = backend.poll_presses()
            now = time.monotonic()
            if not enabled.is_set():
                counter.reset()
            else:
                for controller in pressed:
                    counter.press(controller, now)
                finished = counter.finished(now)
                if finished and finished[0] in (2, 3):
                    threading.Thread(target=run_action, args=finished, daemon=True).start()
        except Exception:
            log.exception("Error in poll loop")
        stopping.wait(POLL_INTERVAL)


# --- Tray ------------------------------------------------------------------
def run_tray():
    import pystray
    from PIL import Image

    icon_on = Image.open(ICON_PATH).convert("RGBA")
    icon_off = icon_on.convert("LA").convert("RGBA")  # greyscale, keeps alpha

    def title():
        return f"Launch with Xbox Button ({'Enabled' if enabled.is_set() else 'Disabled'})"

    def toggle(icon, item):
        if enabled.is_set():
            enabled.clear()
        else:
            enabled.set()
        log.info(title())
        icon.icon = icon_on if enabled.is_set() else icon_off
        icon.title = title()
        icon.update_menu()

    def quit_app(icon, item):
        stopping.set()
        icon.stop()

    pystray.Icon(
        "big-picture-controller", icon_on, title(),
        pystray.Menu(
            pystray.MenuItem("Enabled", toggle, checked=lambda item: enabled.is_set(),
                             default=True),
            pystray.MenuItem("Quit", quit_app),
        ),
    ).run()


def main():
    if not backend.acquire_single_instance():
        return
    os.makedirs(os.path.dirname(backend.LOG_PATH), exist_ok=True)
    logging.basicConfig(filename=backend.LOG_PATH, filemode="w", level=logging.INFO,
                        format="%(asctime)s  %(message)s")
    log.info("Started")
    worker = threading.Thread(target=poll_loop, daemon=True)
    worker.start()
    try:
        try:
            run_tray()
        except Exception:
            log.exception("Tray icon unavailable; running without it")
            stopping.wait()
    except KeyboardInterrupt:
        pass
    finally:
        stopping.set()
        worker.join(1)
        backend.shutdown()
        log.info("Exited")


if __name__ == "__main__":
    main()
