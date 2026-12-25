"""Linux: controllers through evdev, windows through wmctrl."""

import fcntl
import logging
import os
import shutil
import subprocess
import threading
import time

import evdev
from evdev import ecodes, ff

log = logging.getLogger("big-picture-controller")
LOG_PATH = os.path.join(
    os.environ.get("XDG_STATE_HOME") or os.path.expanduser("~/.local/state"),
    "big-picture-controller.log")

# Sony and Nintendo pads are not XInput devices, so Windows ignores them too.
NON_XINPUT_VENDORS = (0x054C, 0x057E)
RESCAN_INTERVAL = 2.0

_devices = {}   # path -> InputDevice
_effects = {}   # path -> uploaded rumble effect id
_next_scan = 0.0
_lock_file = None


def acquire_single_instance():
    global _lock_file
    runtime = os.environ.get("XDG_RUNTIME_DIR") or "/tmp"
    _lock_file = open(os.path.join(runtime, f"big-picture-controller-{os.getuid()}.lock"), "w")
    try:
        fcntl.flock(_lock_file, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        return False
    return True


def _scan():
    for path in evdev.list_devices():
        if path in _devices:
            continue
        try:
            device = evdev.InputDevice(path)
        except OSError:
            continue  # not readable yet; try again on the next scan
        keys = device.capabilities().get(ecodes.EV_KEY, [])
        if (ecodes.BTN_MODE in keys and ecodes.BTN_SOUTH in keys
                and device.info.vendor not in NON_XINPUT_VENDORS):
            _devices[path] = device
            log.info("Watching %s (%s)", device.name, path)
        else:
            device.close()


def poll_presses():
    global _next_scan
    if time.monotonic() >= _next_scan:
        _scan()
        _next_scan = time.monotonic() + RESCAN_INTERVAL

    pressed = []
    for path, device in list(_devices.items()):
        try:
            while True:
                event = device.read_one()
                if event is None:
                    break
                if (event.type == ecodes.EV_KEY and event.code == ecodes.BTN_MODE
                        and event.value == 1):
                    pressed.append(path)
        except OSError:
            log.info("Disconnected: %s", device.name)
            _devices.pop(path, None)
            _effects.pop(path, None)
            device.close()
    return pressed


def set_motors(controller, strong, weak):
    device = _devices.get(controller)
    if device is None:
        return
    try:
        if strong == 0 and weak == 0:
            if controller in _effects:
                device.erase_effect(_effects.pop(controller))
            return
        effect = ff.Effect(
            ecodes.FF_RUMBLE, _effects.get(controller, -1), 0,
            ff.Trigger(0, 0), ff.Replay(1000, 0),
            ff.EffectType(ff_rumble_effect=ff.Rumble(strong, weak)))
        _effects[controller] = device.upload_effect(effect)
        device.write(ecodes.EV_FF, _effects[controller], 1)
    except OSError as e:
        log.info("Rumble unavailable on %s: %s", device.name, e)


def _steam_command():
    if shutil.which("steam"):
        return ["steam"]
    if shutil.which("flatpak") and subprocess.run(
            ["flatpak", "info", "com.valvesoftware.Steam"],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode == 0:
        return ["flatpak", "run", "com.valvesoftware.Steam"]
    if os.path.exists("/snap/bin/steam"):
        return ["/snap/bin/steam"]
    return ["xdg-open"]


def _send(url):
    try:
        process = subprocess.Popen(
            _steam_command() + [url], stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            start_new_session=True)
        # If Steam wasn't running, this process *is* Steam and may live for hours.
        threading.Thread(target=process.wait, daemon=True).start()
    except OSError as e:
        log.error("Could not run Steam: %s", e)


def open_big_picture():
    _send("steam://open/bigpicture")


def close_big_picture():
    _send("steam://close/bigpicture")
    for window in find_windows(("Steam Big Picture Mode",)):
        close_window(window)


def find_windows(titles):
    if not shutil.which("wmctrl"):
        return []
    output = subprocess.run(["wmctrl", "-l"], capture_output=True, text=True,
                            errors="replace").stdout
    rows = (line.split(None, 3) for line in output.split("\n"))
    return [row[0] for row in rows if len(row) == 4 and row[3] in titles]


def close_window(window):
    subprocess.run(["wmctrl", "-i", "-c", window], stderr=subprocess.DEVNULL)


def shutdown():
    for controller in list(_effects):
        set_motors(controller, 0, 0)
