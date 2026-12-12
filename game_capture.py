"""Launch the selected Windows game and capture its verified window."""
import ctypes
from ctypes import wintypes
import os
from pathlib import Path
import subprocess
import unicodedata
from time import monotonic, sleep

from PIL import ImageGrab

from game_library import _vdf_pairs


def steam_app_id(root):
    common = root.parent
    if common.name.casefold() != 'common' or common.parent.name.casefold() != 'steamapps':
        return None
    for manifest in sorted(common.parent.glob('appmanifest_*.acf')):
        try:
            values = dict(_vdf_pairs(manifest))
            app_id = values.get('appid', '')
            if (app_id.isascii() and app_id.isdecimal() and
                    manifest.stem == f'appmanifest_{app_id}' and
                    values.get('installdir', '').casefold() == root.name.casefold()):
                return app_id
        except (OSError, UnicodeError):
            continue
    return None


def executable(root):
    candidates = sorted(path for path in root.glob('*.exe') if path.resolve().is_relative_to(root)
                        and not any(name in path.stem.casefold() for name in
                                    ('unins', 'crash', 'setup', 'redist', 'update', 'install')))
    matching = [path for path in candidates if (root / f'{path.stem}_Data').is_dir()]
    if len(matching) == 1:
        return matching[0]
    if len(candidates) == 1:
        return candidates[0]
    raise ValueError('تعذّر تحديد مشغّل اللعبة تلقائيًا. شغّل اللعبة ثم استخدم «التقاط نافذة اللعبة».')


def _window(root):
    user = ctypes.WinDLL('user32', use_last_error=True)
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    user.GetWindowThreadProcessId.argtypes = (wintypes.HWND, ctypes.POINTER(wintypes.DWORD))
    user.IsWindowVisible.argtypes = user.IsIconic.argtypes = (wintypes.HWND,)
    user.GetClientRect.argtypes = (wintypes.HWND, ctypes.POINTER(wintypes.RECT))
    kernel.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
    kernel.OpenProcess.restype = wintypes.HANDLE
    kernel.QueryFullProcessImageNameW.argtypes = (wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD))
    kernel.CloseHandle.argtypes = (wintypes.HANDLE,)
    windows = []
    callback_type = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    @callback_type
    def visit(hwnd, _):
        bounds = wintypes.RECT()
        if (not user.IsWindowVisible(hwnd) or user.IsIconic(hwnd)
                or not user.GetClientRect(hwnd, ctypes.byref(bounds))
                or bounds.right < 400 or bounds.bottom < 240):
            return True
        pid = wintypes.DWORD()
        user.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        handle = kernel.OpenProcess(0x1000, False, pid.value)
        if handle:
            try:
                path = ctypes.create_unicode_buffer(32768)
                size = wintypes.DWORD(len(path))
                if kernel.QueryFullProcessImageNameW(handle, 0, path, ctypes.byref(size)):
                    candidate = Path(path.value)
                    try:
                        if candidate.resolve().is_relative_to(root):
                            windows.append((bounds.right * bounds.bottom, hwnd))
                    except (OSError, RuntimeError):
                        pass
            finally:
                kernel.CloseHandle(handle)
        return True

    user.EnumWindows.argtypes = (callback_type, wintypes.LPARAM)
    user.EnumWindows(visit, 0)
    return max(windows)[1] if windows else None


def _normalized(value):
    normalized = unicodedata.normalize('NFKC', value)
    return ''.join(ch for ch in normalized if ch.isalnum() and ch != 'ـ')


def capture(root, cancel, *, launch=False, wait=65, targets=()):
    if os.name != 'nt':
        raise ValueError('التقاط نافذة اللعبة متاح على ويندوز.')
    root = root.resolve(strict=True)
    if launch and not _window(root):
        app_id = steam_app_id(root)
        if app_id:
            os.startfile(f'steam://rungameid/{app_id}')
        else:
            program = executable(root)
            subprocess.Popen([str(program)], cwd=root)
    start = monotonic()
    first_seen = last_hwnd = None
    expected = [value for item in targets if len(value := _normalized(item)) >= 4]
    most_recent = None
    checked = 0
    while monotonic() - start < wait:
        if cancel():
            return None
        hwnd = _window(root)
        if hwnd != last_hwnd:
            first_seen = monotonic()
            last_hwnd = hwnd
        if hwnd and monotonic() - first_seen >= (7 if launch else .25):
            try:
                image = ImageGrab.grab(window=hwnd)
                if _window(root) == hwnd and any(low != high for low, high in image.convert('RGB').getextrema()):
                    most_recent = image
                    if not expected:
                        return image, False
                    try:
                        from screen_ocr import read_text
                        recognized = _normalized(read_text(image))
                    except (OSError, RuntimeError, subprocess.TimeoutExpired):
                        return image, False
                    if any(text in recognized for text in expected):
                        return image, True
                    checked += 1
                    if checked >= 4:
                        return image, False
                    sleep(1.25)
            except OSError:
                pass
        sleep(.25)
    if most_recent is not None:
        return most_recent, False
    raise ValueError('لم تظهر نافذة قابلة للالتقاط للعبة المحددة. شغّل اللعبة أو أعد المحاولة من نافذة اللعبة.')

