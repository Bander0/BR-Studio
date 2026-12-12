"""Discover installed Windows games from local storefront manifests."""
import json
import os
from pathlib import Path
import re

VDF_PAIR = re.compile(r'"([^"]+)"\s+"((?:\\.|[^"\\])*)"')


def _vdf_pairs(manifest):
    text = manifest.read_text(encoding="utf-8-sig")
    return [(key.lower(), re.sub(r'\\([\\"])', r'\1', value))
            for key, value in VDF_PAIR.findall(text)]


def _registry_values(key, names):
    if os.name != "nt":
        return
    import winreg

    for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        for view in (winreg.KEY_WOW64_32KEY, winreg.KEY_WOW64_64KEY):
            try:
                with winreg.OpenKey(hive, key, 0, winreg.KEY_READ | view) as handle:
                    yield [winreg.QueryValueEx(handle, name)[0] for name in names]
            except OSError:
                continue


def _steam_roots():
    for values in _registry_values(r"SOFTWARE\Valve\Steam", ("SteamPath",)):
        yield Path(values[0])
    for values in _registry_values(r"SOFTWARE\Valve\Steam", ("InstallPath",)):
        yield Path(values[0])
    for variable in ("ProgramFiles(x86)", "ProgramFiles"):
        if os.environ.get(variable):
            yield Path(os.environ[variable]) / "Steam"


def _steam_games(roots, cancel):
    libraries = set(roots)
    for root in tuple(libraries):
        if cancel():
            return
        try:
            pairs = _vdf_pairs(root / "steamapps" / "libraryfolders.vdf")
            libraries.update(Path(value) for key, value in pairs
                             if (key == "path" or key.isdecimal()) and Path(value).is_absolute())
        except (OSError, UnicodeError):
            continue
    for library in sorted(libraries):
        if cancel():
            return
        app_dir = library / "steamapps"
        for manifest in app_dir.glob("appmanifest_*.acf"):
            if cancel():
                return
            try:
                values = dict(_vdf_pairs(manifest))
                name, folder = values["name"], values["installdir"]
                if values.get("appid") in ("228980", "250820") or not folder:
                    continue
                if folder not in {".", ".."} and Path(folder).name == folder and not Path(folder).drive:
                    yield name, app_dir / "common" / folder, "Steam"
            except (OSError, UnicodeError, KeyError):
                continue


def _epic_games(folder, cancel):
    for manifest in folder.glob("*.item"):
        if cancel():
            return
        try:
            data = json.loads(manifest.read_text(encoding="utf-8-sig"))
            if data.get("bIsIncompleteInstall") or data.get("bIsApplication"):
                continue
            name, location = data.get("DisplayName"), data.get("InstallLocation")
            if isinstance(name, str) and isinstance(location, str) and location:
                yield name, Path(location), "Epic Games"
        except (OSError, ValueError, AttributeError):
            continue


def _gog_games(cancel):
    if os.name != "nt":
        return
    import winreg

    for view in (winreg.KEY_WOW64_32KEY, winreg.KEY_WOW64_64KEY):
        try:
            key = r"SOFTWARE\GOG.com\Games"
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, key, 0, winreg.KEY_READ | view) as games:
                for index in range(winreg.QueryInfoKey(games)[0]):
                    if cancel():
                        return
                    try:
                        with winreg.OpenKey(games, winreg.EnumKey(games, index)) as game:
                            name = winreg.QueryValueEx(game, "gameName")[0]
                            location = winreg.QueryValueEx(game, "path")[0]
                            if isinstance(name, str) and isinstance(location, str) and location:
                                yield name, Path(location), "GOG"
                    except OSError:
                        continue
        except OSError:
            continue


def discover_games(cancel=lambda: False):
    """Return sorted (store-qualified label, install directory) pairs."""
    found = {}
    sources = [_steam_games(_steam_roots(), cancel)]
    if os.environ.get("ProgramData"):
        folder = Path(os.environ["ProgramData"]) / "Epic" / "EpicGamesLauncher" / "Data" / "Manifests"
        sources.append(_epic_games(folder, cancel))
    sources.append(_gog_games(cancel))
    for source in sources:
        for name, path, platform in source:
            if cancel():
                break
            if not path.is_absolute() or not name.strip():
                continue
            try:
                path = path.resolve(strict=True)
                if path.is_dir():
                    found.setdefault(os.path.normcase(str(path)), (f"{name.strip()} · {platform}", path))
            except (OSError, RuntimeError):
                continue
    return sorted(found.values(), key=lambda item: (item[0].casefold(), str(item[1]).casefold()))
