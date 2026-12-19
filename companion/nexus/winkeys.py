"""Envoi de touches clavier sous Windows via l'API user32 (ctypes, aucune dépendance)."""
import ctypes
import time

KEYEVENTF_EXTENDEDKEY = 0x0001
KEYEVENTF_KEYUP = 0x0002

VK_VOLUME_MUTE = 0xAD
VK_VOLUME_DOWN = 0xAE
VK_VOLUME_UP = 0xAF
VK_MEDIA_NEXT_TRACK = 0xB0
VK_MEDIA_PREV_TRACK = 0xB1
VK_MEDIA_STOP = 0xB2
VK_MEDIA_PLAY_PAUSE = 0xB3

VK = {
    "ctrl": 0x11, "alt": 0x12, "shift": 0x10, "win": 0x5B,
    "enter": 0x0D, "esc": 0x1B, "tab": 0x09, "space": 0x20, "backspace": 0x08,
    "delete": 0x2E, "insert": 0x2D, "home": 0x24, "end": 0x23, "pageup": 0x21,
    "pagedown": 0x22, "up": 0x26, "down": 0x28, "left": 0x25, "right": 0x27,
    "printscreen": 0x2C, "capslock": 0x14, "numlock": 0x90, "scrolllock": 0x91,
    "pause": 0x13, "menu": 0x5D,
    "plus": 0xBB, "minus": 0xBD, "comma": 0xBC, "period": 0xBE, "slash": 0xBF,
    "semicolon": 0xBA, "quote": 0xDE, "bracketleft": 0xDB, "bracketright": 0xDD,
    "backslash": 0xDC, "backquote": 0xC0,
}
for _c in range(ord("a"), ord("z") + 1):
    VK[chr(_c)] = ord(chr(_c).upper())
for _d in range(10):
    VK[str(_d)] = 0x30 + _d
for _i in range(1, 25):
    VK[f"f{_i}"] = 0x6F + _i

EXTENDED = {"delete", "insert", "home", "end", "pageup", "pagedown", "up", "down",
            "left", "right", "printscreen", "win", "menu", "numlock"}


def _user32():
    return ctypes.windll.user32  # type: ignore[attr-defined]


def _event(vk, up=False, extended=False):
    flags = (KEYEVENTF_EXTENDEDKEY if extended else 0) | (KEYEVENTF_KEYUP if up else 0)
    _user32().keybd_event(vk, 0, flags, 0)


def tap(vk, extended=False):
    _event(vk, False, extended)
    time.sleep(0.02)
    _event(vk, True, extended)


def send_combo(keys):
    """keys : liste déjà validée par actions.normalize_action (modificateurs d'abord)."""
    pressed = []
    try:
        for k in keys:
            _event(VK[k], False, k in EXTENDED)
            pressed.append(k)
            time.sleep(0.015)
    finally:
        for k in reversed(pressed):
            _event(VK[k], True, k in EXTENDED)
            time.sleep(0.01)


# --------------------------------------------------------------------------- #
# Écriture de texte (tous caractères, accents et emojis) via SendInput Unicode
# --------------------------------------------------------------------------- #
INPUT_KEYBOARD = 1
KEYEVENTF_UNICODE = 0x0004


class _KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", ctypes.c_ushort), ("wScan", ctypes.c_ushort), ("dwFlags", ctypes.c_ulong),
                ("time", ctypes.c_ulong), ("dwExtraInfo", ctypes.c_size_t)]


class _MOUSEINPUT(ctypes.Structure):  # présent pour donner la bonne taille à l'union INPUT
    _fields_ = [("dx", ctypes.c_long), ("dy", ctypes.c_long), ("mouseData", ctypes.c_ulong),
                ("dwFlags", ctypes.c_ulong), ("time", ctypes.c_ulong), ("dwExtraInfo", ctypes.c_size_t)]


class _INPUTUNION(ctypes.Union):
    _fields_ = [("ki", _KEYBDINPUT), ("mi", _MOUSEINPUT)]


class _INPUT(ctypes.Structure):
    _fields_ = [("type", ctypes.c_ulong), ("u", _INPUTUNION)]


def _unicode_unit(code, up):
    inp = _INPUT()
    inp.type = INPUT_KEYBOARD
    inp.u.ki = _KEYBDINPUT(0, code, KEYEVENTF_UNICODE | (KEYEVENTF_KEYUP if up else 0), 0, 0)
    return inp


def type_text(text):
    send = _user32().SendInput
    for line_i, line in enumerate(text.split("\n")):
        if line_i:
            tap(VK["enter"])  # retour à la ligne
        data = line.encode("utf-16-le")
        units = [int.from_bytes(data[i:i + 2], "little") for i in range(0, len(data), 2)]
        for u in units:
            arr = (_INPUT * 2)(_unicode_unit(u, False), _unicode_unit(u, True))
            send(2, arr, ctypes.sizeof(_INPUT))
            time.sleep(0.004)
