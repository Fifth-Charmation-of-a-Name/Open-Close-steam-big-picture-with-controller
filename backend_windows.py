"""Windows: controllers through XInput, windows through pygetwindow."""

import ctypes
import logging
import os
import subprocess

import pygetwindow

log = logging.getLogger("big-picture-controller")
LOG_PATH = os.path.join(os.environ.get("LOCALAPPDATA", "."),
                        "big-picture-controller", "app.log")
GUIDE_BUTTON_BIT = 0x0400


class Gamepad(ctypes.Structure):
    _fields_ = [("wButtons", ctypes.c_ushort), ("triggers", ctypes.c_ubyte * 2),
                ("sticks", ctypes.c_short * 4)]


class State(ctypes.Structure):
    _fields_ = [("dwPacketNumber", ctypes.c_ulong), ("Gamepad", Gamepad)]


class Vibration(ctypes.Structure):
    _fields_ = [("left", ctypes.c_ushort), ("right", ctypes.c_ushort)]


def _load_xinput():
    for name in ("xinput1_4.dll", "xinput1_3.dll"):
        try:
            return ctypes.WinDLL(name)
        except OSError:
            continue
    raise OSError("Could not load XInput")


_xinput = _load_xinput()
_get_state = _xinput[100]  # XInputGetStateEx: the variant that reports Guide
_get_state.argtypes = [ctypes.c_uint, ctypes.POINTER(State)]
_set_state = _xinput.XInputSetState
_set_state.argtypes = [ctypes.c_uint, ctypes.POINTER(Vibration)]

_was_pressed = [False] * 4
_mutex = None


def acquire_single_instance():
    global _mutex
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    _mutex = kernel32.CreateMutexW(None, False, "XboxGuideBigPictureMutex")
    return ctypes.get_last_error() != 183  # ERROR_ALREADY_EXISTS


def poll_presses():
    pressed = []
    for i in range(4):
        state = State()
        down = (_get_state(i, ctypes.byref(state)) == 0
                and bool(state.Gamepad.wButtons & GUIDE_BUTTON_BIT))
        if down and not _was_pressed[i]:
            pressed.append(i)
        _was_pressed[i] = down
    return pressed


def set_motors(controller, strong, weak):
    _set_state(controller, ctypes.byref(Vibration(strong, weak)))


def open_big_picture():
    try:
        os.startfile("steam://open/bigpicture")
    except OSError:
        for path in (r"C:\Program Files (x86)\Steam\steam.exe",
                     r"C:\Program Files\Steam\steam.exe"):
            if os.path.exists(path):
                subprocess.Popen([path, "-bigpicture"])
                return
        log.error("Steam not found")


def close_big_picture():
    try:
        os.startfile("steam://close/bigpicture")
    except OSError:
        pass
    for window in find_windows(("Steam Big Picture Mode",)):
        close_window(window)


def find_windows(titles):
    return [w for w in pygetwindow.getAllWindows() if w.title in titles]


def close_window(window):
    try:
        window.close()
    except Exception as e:
        log.info("Could not close window: %s", e)


def shutdown():
    for i in range(4):
        set_motors(i, 0, 0)
