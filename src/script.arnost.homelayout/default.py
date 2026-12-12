# -*- coding: utf-8 -*-
from __future__ import annotations

from datetime import datetime
import json

import xbmc
import xbmcaddon
import xbmcgui
import xbmcvfs

ADDON = xbmcaddon.Addon()
ADDON_ID = ADDON.getAddonInfo("id")
SKINVARS_ID = "script.skinvariables"
NODES_ROOT = "special://profile/addon_data/script.skinvariables/nodes/"
SHORTCUTS = "special://home/addons/{0}/resources/shortcuts/".format(ADDON_ID)
BACKUPS = "special://profile/addon_data/{0}/backups/".format(ADDON_ID)

AF2_ID = "skin.arctic.fuse.2"
AF3_ID = "skin.arctic.fuse.3"

AF3_HUBS = ("Home", "1101", "1102", "1103", "1104", "1106", "1107", "1108", "1109")
AF3_SPOTLIGHT_KEYS = ("Path", "Target", "Label", "Limit", "SortMethod", "SortOrder")
# AF2: Hub.<hub>.Spotlight.* skin strings (fallback spotlight of the hub).
AF2_HUBS = ("Home", "1101", "1102", "1103", "1104", "1106", "1107", "1108", "1109")
AF2_SPOTLIGHT_KEYS = ("Path", "Target", "Label", "SortBy", "Fallback")
AF2_LAYOUT_BOOLS = ("DisableSubmenu", "DisableSpotlight", "EnableDetailedInformation")
AF2_LAYOUT_STRINGS = ("ReplaceWindow",)

# Not .json: copy_menufolder would otherwise treat this as a shortcuts node.
SETTINGS_BACKUP = "skin-settings-backup.txt"
LEGACY_AF3_SPOTLIGHT_BACKUP = "homeswitcher-spotlight.txt"

# Same CZtor list as the "Populární" widget row.
# trending.movie.quarter is not a filterable section, so CZtor does not
# prepend the "Pokročilý filtr" tile and no get_filter_dir wrapper is needed.
SPOTLIGHT_LABEL = "Populární"
SPOTLIGHT_TARGET = "videos"
SPOTLIGHT_PATH = (
    "plugin://plugin.video.cztor/?action=browse&section=trending.movie.quarter"
)


def loc(string_id, fallback=""):
    value = ADDON.getLocalizedString(string_id)
    return value or fallback or str(string_id)


def dialog():
    return xbmcgui.Dialog()


def addon_exists(addon_id):
    try:
        xbmcaddon.Addon(addon_id)
        return True
    except RuntimeError:
        return False


def slash(path):
    path = path.replace("\\", "/")
    if not path.endswith("/"):
        path += "/"
    return path


def exists(path):
    return bool(xbmcvfs.exists(path) or xbmcvfs.exists(slash(path)))


def list_dir(path):
    path = slash(path)
    try:
        dirs, files = xbmcvfs.listdir(path)
    except Exception:
        return [], []
    return list(dirs), list(files)


def copy_tree(src, dst):
    src, dst = slash(src), slash(dst)
    xbmcvfs.mkdirs(dst)
    dirs, files = list_dir(src)
    for name in files:
        if not xbmcvfs.copy(src + name, dst + name):
            raise IOError("Cannot copy {0}".format(src + name))
    for name in dirs:
        copy_tree(src + name, dst + name)


def folder_has_files(path):
    dirs, files = list_dir(path)
    if files:
        return True
    return any(folder_has_files(slash(path) + name) for name in dirs)


def backup_has_shortcut_json(path):
    dirs, files = list_dir(path)
    if any(name.lower().endswith(".json") for name in files):
        return True
    return any(backup_has_shortcut_json(slash(path) + name) for name in dirs)


def stamp():
    return datetime.now().strftime("%Y-%m-%d_%H-%M-%S")


def skin_string(key):
    return xbmc.getInfoLabel("Skin.String({0})".format(key)) or ""


def skin_bool(key):
    return bool(xbmc.getCondVisibility("Skin.HasSetting({0})".format(key)))


def set_skin_string(key, value):
    if value is None or value == "":
        xbmc.executebuiltin("Skin.Reset({0})".format(key), True)
        return
    xbmc.executebuiltin("Skin.SetString({0},{1})".format(key, value), True)


def set_skin_bool(key, value):
    if value:
        xbmc.executebuiltin("Skin.SetBool({0})".format(key), True)
    else:
        xbmc.executebuiltin("Skin.Reset({0})".format(key), True)


def write_text(path, text):
    handle = xbmcvfs.File(path, "w")
    try:
        written = handle.write(text)
    finally:
        handle.close()
    if written is False:
        raise IOError("Cannot write {0}".format(path))


def read_text(path):
    handle = xbmcvfs.File(path, "r")
    try:
        raw = handle.read()
    finally:
        handle.close()
    if isinstance(raw, bytes):
        raw = raw.decode("utf-8")
    return raw or ""


class SkinProfile(object):
    """Everything that differs between Arctic Fuse 2 and Arctic Fuse 3."""

    def __init__(self, skin_id):
        self.skin_id = skin_id
        # Skin users (AF2/AF3 feature) get their own nodes folder "skin.x-user".
        user = skin_string("SkinVariables.SkinUser")
        self.folder = "{0}-{1}".format(skin_id, user) if user else skin_id
        self.nodes_dir = slash(NODES_ROOT) + self.folder + "/"
        self.shortcuts = slash(SHORTCUTS) + skin_id + "/"
        self.backups = slash(BACKUPS) + self.folder + "/"

    @property
    def name(self):
        return "Arctic Fuse 2" if self.skin_id == AF2_ID else "Arctic Fuse 3"

    @property
    def is_af2(self):
        return self.skin_id == AF2_ID


def detect_profile():
    skin = xbmc.getSkinDir()
    if skin in (AF2_ID, AF3_ID):
        return SkinProfile(skin)
    return None


# ---------------------------------------------------------------- settings

def af3_collect_settings():
    data = {"spotlight": {}}
    for window in AF3_HUBS:
        entry = {}
        for key in AF3_SPOTLIGHT_KEYS:
            entry[key] = skin_string("HomeSwitcher.{0}.Spotlight.{1}".format(window, key))
        data["spotlight"][window] = entry
    return data


def af3_apply_settings(data):
    for window, entry in (data.get("spotlight") or {}).items():
        if window not in AF3_HUBS:
            continue
        for key in AF3_SPOTLIGHT_KEYS:
            if key in entry:
                set_skin_string(
                    "HomeSwitcher.{0}.Spotlight.{1}".format(window, key), entry.get(key) or ""
                )


def af3_target_hubs():
    windows = ["Home"]
    for window in AF3_HUBS:
        name = skin_string("HomeSwitcher.{0}.Name".format(window))
        compact = name.lower().replace(" ", "")
        if "cztor" in compact and window not in windows:
            windows.append(window)
    return windows


def af3_apply_layout_settings():
    for window in af3_target_hubs():
        prefix = "HomeSwitcher.{0}.Spotlight".format(window)
        set_skin_string(prefix + ".Path", SPOTLIGHT_PATH)
        set_skin_string(prefix + ".Target", SPOTLIGHT_TARGET)
        set_skin_string(prefix + ".Label", SPOTLIGHT_LABEL)


def af2_home_hub():
    """Hub shown as the home screen (Hub.Home.ReplaceWindow), else 'Home'."""
    replace = skin_string("Hub.Home.ReplaceWindow").strip()
    if replace in AF2_HUBS and replace != "Home":
        return replace
    return "Home"


def af2_collect_settings():
    data = {"spotlight": {}, "layout_bools": {}, "layout_strings": {}}
    for hub in AF2_HUBS:
        entry = {}
        for key in AF2_SPOTLIGHT_KEYS:
            entry[key] = skin_string("Hub.{0}.Spotlight.{1}".format(hub, key))
        data["spotlight"][hub] = entry
        for key in AF2_LAYOUT_BOOLS:
            data["layout_bools"]["Hub.{0}.{1}".format(hub, key)] = skin_bool(
                "Hub.{0}.{1}".format(hub, key)
            )
    for key in AF2_LAYOUT_STRINGS:
        data["layout_strings"]["Hub.Home.{0}".format(key)] = skin_string("Hub.Home.{0}".format(key))
    return data


def af2_apply_settings(data):
    for hub, entry in (data.get("spotlight") or {}).items():
        if hub not in AF2_HUBS:
            continue
        for key in AF2_SPOTLIGHT_KEYS:
            if key in entry:
                set_skin_string("Hub.{0}.Spotlight.{1}".format(hub, key), entry.get(key) or "")
    for key, value in (data.get("layout_bools") or {}).items():
        if key.startswith("Hub."):
            set_skin_bool(key, bool(value))
    for key, value in (data.get("layout_strings") or {}).items():
        if key.startswith("Hub."):
            set_skin_string(key, value or "")


def af2_apply_layout_settings():
    hub = af2_home_hub()
    prefix = "Hub.{0}.Spotlight".format(hub)
    set_skin_string(prefix + ".Path", SPOTLIGHT_PATH)
    set_skin_string(prefix + ".Target", SPOTLIGHT_TARGET)
    set_skin_string(prefix + ".Label", SPOTLIGHT_LABEL)
    # The spotlight only exists in the "Advanced" home layout (categories +
    # spotlight). Classic/Detailed ("DisableSubmenu") is widget-only.
    set_skin_bool("Hub.{0}.DisableSubmenu".format(hub), False)
    set_skin_bool("Hub.{0}.DisableSpotlight".format(hub), False)


def collect_settings(profile):
    return af2_collect_settings() if profile.is_af2 else af3_collect_settings()


def apply_saved_settings(profile, data):
    if profile.is_af2:
        af2_apply_settings(data)
    else:
        af3_apply_settings(data)


def apply_layout_settings(profile):
    if profile.is_af2:
        af2_apply_layout_settings()
    else:
        af3_apply_layout_settings()


def save_settings_backup(profile, dest):
    payload = {
        "format": 2,
        "skin": profile.skin_id,
        "settings": collect_settings(profile),
    }
    write_text(slash(dest) + SETTINGS_BACKUP, json.dumps(payload, ensure_ascii=False, indent=2))


def load_settings_backup(profile, src):
    """Return (settings, ok). ok=False when the backup belongs to another skin."""
    path = slash(src) + SETTINGS_BACKUP
    if exists(path):
        raw = read_text(path)
        if raw.strip():
            payload = json.loads(raw)
            if payload.get("skin") and payload.get("skin") != profile.skin_id:
                return None, False
            return payload.get("settings") or {}, True
    legacy = slash(src) + LEGACY_AF3_SPOTLIGHT_BACKUP
    if exists(legacy) and not profile.is_af2:
        raw = read_text(legacy)
        if raw.strip():
            return {"spotlight": json.loads(raw)}, True
    return None, True


# ---------------------------------------------------------------- kodi actions

def rebuild_and_reload():
    when = datetime.now().strftime("%Y-%m-%d_%H:%M:%S")
    xbmc.executebuiltin("Skin.SetString(Shortcuts.RebuildDateTime,{0})".format(when))
    # Give skinvariables a moment to finish writing, then reload.
    xbmc.executebuiltin("AlarmClock(arnostlayout,ReloadSkin(),00:02,silent)")


def run_copy_menufolder(profile, folder):
    folder = slash(folder)
    cmd = "RunScript({0},copy_menufolder={1},skin={2},force=True)".format(
        SKINVARS_ID, folder, profile.folder
    )
    xbmc.executebuiltin(cmd, True)


STAGING = "special://profile/addon_data/{0}/staging/".format(ADDON_ID)
AF2_SIDEMENU_FILE = "skinvariables-shortcut-sidemenu.json"


def layout_source(profile):
    """Folder with the JSON node(s) to install for this skin.

    AF2: the home screen shows the sidemenu node, unless Home is replaced by
    another hub (Hub.Home.ReplaceWindow = 110x); then it shows 110xmenu.
    """
    if not profile.is_af2:
        return profile.shortcuts
    hub = af2_home_hub()
    if hub == "Home":
        return profile.shortcuts
    stage = slash(STAGING) + profile.skin_id + "/"
    dirs, files = list_dir(stage)
    for name in files:
        xbmcvfs.delete(stage + name)
    xbmcvfs.mkdirs(stage)
    src = slash(profile.shortcuts) + AF2_SIDEMENU_FILE
    dst = stage + "skinvariables-shortcut-{0}menu.json".format(hub)
    if not xbmcvfs.copy(src, dst):
        raise IOError("Cannot stage {0}".format(dst))
    return stage


def check_environment(profile):
    if profile is None:
        dialog().ok(
            loc(32000, "Rozvržení"),
            loc(32010, "Nejdřív zapněte vzhled Arctic Fuse 2 nebo Arctic Fuse 3."),
        )
        return False
    if not addon_exists(SKINVARS_ID):
        dialog().ok(
            loc(32000, "Rozvržení"),
            loc(32011, "Chybí doplněk Skin Variables, bez něj vzhled neumí uložit řady."),
        )
        return False
    if not addon_exists("plugin.video.cztor"):
        if not dialog().yesno(
            loc(32000, "Rozvržení"),
            loc(
                32012,
                "Video doplněk, ze kterého řady čerpají, není nainstalovaný. Řady mohou zůstat prázdné. Přesto pokračovat?",
            ),
        ):
            return False
    return True


# ---------------------------------------------------------------- backups

def make_backup(profile):
    name = stamp()
    dest = slash(profile.backups) + name + "/"
    xbmcvfs.mkdirs(dest)
    if exists(profile.nodes_dir) and folder_has_files(profile.nodes_dir):
        copy_tree(profile.nodes_dir, slash(dest) + "nodes/")
    save_settings_backup(profile, dest)
    return name


def backup_nodes_dir(src):
    nested = slash(src) + "nodes/"
    if exists(nested):
        return nested
    # 1.0.x backups stored the nodes directly in the backup folder.
    return slash(src)


def list_backups(profile):
    names = []
    xbmcvfs.mkdirs(profile.backups)
    dirs, _files = list_dir(profile.backups)
    names.extend(name for name in dirs if name)
    if not profile.is_af2:
        # Backups made by 1.0.x live directly in backups/<timestamp>/.
        legacy_dirs, _ = list_dir(BACKUPS)
        for name in legacy_dirs:
            if name.startswith("skin.arctic.fuse") or name in names:
                continue
            names.append(name)
    return sorted(names, reverse=True)


def backup_path(profile, name):
    candidate = slash(profile.backups) + name + "/"
    if exists(candidate):
        return candidate
    return slash(BACKUPS) + name + "/"


# ---------------------------------------------------------------- actions

def apply_layout(profile):
    if not check_environment(profile):
        return
    message = loc(
        32020,
        "Nahradí aktuální řady na domovské obrazovce a nastaví velký úvodní banner na Populární. Nejdřív se vytvoří záloha. Pokračovat?",
    )
    if profile.is_af2:
        message += "\n" + loc(
            32024,
            "Arctic Fuse 2: domovská obrazovka se přepne na rozvržení Advanced (s kategoriemi a spotlightem), jinak by se banner nezobrazil.",
        )
    message = "[{0}]\n{1}".format(profile.name, message)
    if not dialog().yesno(loc(32000, "Rozvržení"), message):
        return
    try:
        backup = make_backup(profile)
        run_copy_menufolder(profile, layout_source(profile))
        apply_layout_settings(profile)
    except Exception as exc:
        dialog().ok(
            loc(32000, "Rozvržení"),
            loc(32021, "Záloha nebo zápis se nepovedly: {0}").format(exc),
        )
        return
    rebuild_and_reload()
    if backup:
        dialog().ok(
            loc(32000, "Rozvržení"),
            loc(
                32022,
                "Rozvržení je nastavené. Záloha: {0}. Obrazovka se za chvíli znovu načte.",
            ).format(backup),
        )
    else:
        dialog().ok(
            loc(32000, "Rozvržení"),
            loc(32023, "Rozvržení je nastavené. Obrazovka se za chvíli znovu načte."),
        )


def restore_backup(profile):
    if not check_environment(profile):
        return
    names = list_backups(profile)
    if not names:
        dialog().ok(
            loc(32000, "Rozvržení"),
            loc(32035, "Pro vzhled {0} zatím žádná záloha není.").format(profile.name),
        )
        return
    choice = dialog().select(
        "{0} – {1}".format(loc(32031, "Vyberte zálohu"), profile.name), names
    )
    if choice < 0:
        return
    name = names[choice]
    if not dialog().yesno(
        loc(32000, "Rozvržení"),
        loc(32032, "Obnovit zálohu {0}? Aktuální řady se přepíšou.").format(name),
    ):
        return
    # Keep a safety copy of the state we are about to replace.
    try:
        src = backup_path(profile, name)
        settings, ok = load_settings_backup(profile, src)
        if not ok:
            dialog().ok(
                loc(32000, "Rozvržení"),
                loc(32036, "Tato záloha patří jinému vzhledu, proto ji nelze obnovit."),
            )
            return
        make_backup(profile)
        nodes = backup_nodes_dir(src)
        if backup_has_shortcut_json(nodes):
            run_copy_menufolder(profile, nodes)
        if settings is not None:
            apply_saved_settings(profile, settings)
    except Exception as exc:
        dialog().ok(
            loc(32000, "Rozvržení"), loc(32033, "Obnova se nepovedla: {0}").format(exc)
        )
        return
    rebuild_and_reload()
    dialog().ok(
        loc(32000, "Rozvržení"),
        loc(32034, "Záloha je obnovená. Obrazovka se za chvíli znovu načte."),
    )



# ---------------------------------------------------------------- CZtor subtitles

CZTOR_ID = "plugin.video.cztor"
CZTOR_SUB_1 = "playback.preferred_subtitles_1"
CZTOR_SUB_2 = "playback.preferred_subtitles_2"
KODI_SUBTITLE_LANGUAGE = "locale.subtitlelanguage"
# Kodi 21 stores "Forced only" as "forced_only" (LangInfo.cpp, option 13207).
FORCED_ONLY = "forced_only"
SUB_NONE = "NONE"
# CZtor uploads local setting changes about every 15 s (settings_sync.py).
SYNC_WAIT_SECONDS = 20


def jsonrpc(method, params):
    request = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
    try:
        answer = json.loads(xbmc.executeJSONRPC(json.dumps(request)) or "{}")
    except Exception:
        return None
    if not isinstance(answer, dict) or "error" in answer:
        return None
    return answer.get("result")


def kodi_subtitle_language():
    result = jsonrpc("Settings.GetSettingValue", {"setting": KODI_SUBTITLE_LANGUAGE})
    if isinstance(result, dict) and "value" in result:
        return str(result.get("value") or "")
    return None


def set_kodi_subtitle_language(value):
    result = jsonrpc(
        "Settings.SetSettingValue", {"setting": KODI_SUBTITLE_LANGUAGE, "value": value}
    )
    return result is True and kodi_subtitle_language() == value


def kodi_subtitle_label(value):
    if value is None:
        return loc(32049, "nelze zjistit")
    labels = {
        "forced_only": loc(32045, "Pouze vynucené"),
        "none": loc(32046, "Žádné"),
        "original": loc(32047, "Původní jazyk"),
        "default": loc(32048, "Jazyk uživatelského rozhraní"),
    }
    return labels.get(value.lower(), value)


def cztor_sub_label(value):
    value = (value or "").strip()
    if not value:
        return loc(32044, "není nastaveno")
    if value.upper() == SUB_NONE:
        return loc(32046, "Žádné")
    return value.upper()


def read_cztor_subs(cztor):
    return (
        (cztor.getSetting(CZTOR_SUB_1) or "").strip(),
        (cztor.getSetting(CZTOR_SUB_2) or "").strip(),
    )


def is_none(value):
    return (value or "").strip().upper() == SUB_NONE


def write_cztor_subs(cztor, first, second):
    cztor.setSetting(CZTOR_SUB_1, first)
    cztor.setSetting(CZTOR_SUB_2, second)
    return read_cztor_subs(cztor)


def wait_for_sync(seconds):
    """Wait with a progress dialog. Returns False if the user cancelled."""
    progress = xbmcgui.DialogProgress()
    progress.create(
        loc(32040, "Automatické titulky CZtoru"),
        loc(32060, "Čekám {0} s, jestli CZtor změnu uloží a nevrátí ji zpět…").format(seconds),
    )
    try:
        for elapsed in range(seconds * 2):
            if progress.iscanceled():
                return False
            progress.update(int(elapsed * 100 / (seconds * 2)))
            xbmc.sleep(500)
    finally:
        progress.close()
    return True


def cztor_subtitles():
    title = loc(32040, "Automatické titulky CZtoru")
    try:
        cztor = xbmcaddon.Addon(CZTOR_ID)
    except Exception:
        cztor = None
    if cztor is None:
        dialog().ok(title, loc(32041, "Doplněk CZtor není nainstalovaný, není co nastavovat."))
        return

    first, second = read_cztor_subs(cztor)
    kodi_value = kodi_subtitle_language()
    state = loc(
        32042,
        "CZtor – Preferované titulky #1: {0}\nCZtor – Preferované titulky #2: {1}\nKodi – Upřednostňovaný jazyk titulků: {2}",
    ).format(cztor_sub_label(first), cztor_sub_label(second), kodi_subtitle_label(kodi_value))

    both_none = is_none(first) and is_none(second)
    options = []
    if not both_none:
        options.append(("off", loc(32043, "Vypnout automatické titulky (nastavit „Žádné“)")))
    else:
        state += "\n\n" + loc(32050, "CZtor už automatické titulky nezapíná.")
    if kodi_value is not None and kodi_value.lower() != FORCED_ONLY:
        options.append(("forced", loc(32051, "Nastavit v Kodi „Pouze vynucené“")))
    if not (first.upper() == "CZ" and second.upper() == "SK"):
        options.append(("restore", loc(32052, "Vrátit původní nastavení CZtoru (CZ / SK)")))
    options.append(("cancel", loc(32003, "Zrušit")))

    # Show the values that were read (confirms what CZtor really has saved).
    dialog().ok(title, state)
    choice = dialog().select(title, [label for _key, label in options])
    if choice < 0 or options[choice][0] == "cancel":
        return
    action = options[choice][0]

    if action == "forced":
        if set_kodi_subtitle_language(FORCED_ONLY):
            dialog().ok(title, loc(32053, "Kodi má teď „Upřednostňovaný jazyk titulků“ nastavený na „Pouze vynucené“."))
        else:
            dialog().ok(title, loc(32054, "Kodi se nepodařilo přepnout na „Pouze vynucené“. Nastavte to ručně: Nastavení → Přehrávač → Jazyk."))
        return

    if action == "restore":
        if not dialog().yesno(
            title,
            state + "\n\n" + loc(32055, "Vrátit „Preferované titulky #1“ na CZ a „Preferované titulky #2“ na SK? CZtor pak bude znovu sám zapínat české titulky."),
        ):
            return
        got = write_cztor_subs(cztor, "CZ", "SK")
        if got == ("CZ", "SK"):
            dialog().ok(title, loc(32056, "Vráceno: Preferované titulky #1 = CZ, #2 = SK."))
        else:
            dialog().ok(title, loc(32057, "Vrácení se nepovedlo, teď je nastaveno: #1 = {0}, #2 = {1}.").format(*[cztor_sub_label(v) for v in got]))
        return

    # action == "off"
    if not dialog().yesno(
        title,
        state + "\n\n" + loc(32058, "Nastavit obojí „Preferované titulky“ v CZtoru na „Žádné“? Pak se samy zapnou jen vynucené titulky, pokud je film má a Kodi je má na „Pouze vynucené“."),
    ):
        return
    got = write_cztor_subs(cztor, SUB_NONE, SUB_NONE)
    if not (is_none(got[0]) and is_none(got[1])):
        dialog().ok(
            title,
            loc(32059, "Zápis se nepovedl, teď je nastaveno: #1 = {0}, #2 = {1}.").format(
                cztor_sub_label(got[0]), cztor_sub_label(got[1])
            ),
        )
        return

    kodi_note = ""
    kodi_value = kodi_subtitle_language()
    if kodi_value is not None and kodi_value.lower() != FORCED_ONLY:
        if dialog().yesno(
            title,
            loc(32061, "Kodi má „Upřednostňovaný jazyk titulků“ nastavený na „{0}“. Přepnout na „Pouze vynucené“? Jinak se mohou samy zapínat plné titulky.").format(
                kodi_subtitle_label(kodi_value)
            ),
        ):
            if set_kodi_subtitle_language(FORCED_ONLY):
                kodi_note = loc(32062, "Kodi: přepnuto na „Pouze vynucené“.")
            else:
                kodi_note = loc(32054, "Kodi se nepodařilo přepnout na „Pouze vynucené“. Nastavte to ručně: Nastavení → Přehrávač → Jazyk.")
        else:
            kodi_note = loc(32063, "Kodi zůstalo na „{0}“ – pro vynucené titulky nastavte „Pouze vynucené“.").format(
                kodi_subtitle_label(kodi_value)
            )
    elif kodi_value is None:
        kodi_note = loc(32064, "Nastavení titulků v Kodi se nepodařilo zjistit. Zkontrolujte: Nastavení → Přehrávač → Jazyk → Upřednostňovaný jazyk titulků → Pouze vynucené.")
    else:
        kodi_note = loc(32065, "Kodi: „Pouze vynucené“ je nastavené.")

    summary = loc(32066, "Hotovo: CZtor má Preferované titulky #1 i #2 na „Žádné“ (ověřeno).")
    if wait_for_sync(SYNC_WAIT_SECONDS):
        again = read_cztor_subs(cztor)
        if is_none(again[0]) and is_none(again[1]):
            summary += "\n" + loc(32067, "Po {0} s je nastavení stále „Žádné“, CZtor ho nevrátil.").format(SYNC_WAIT_SECONDS)
        else:
            # Sync pulled the account value back. Write NONE once more so the
            # next upload carries NONE to the account.
            again = write_cztor_subs(cztor, SUB_NONE, SUB_NONE)
            if is_none(again[0]) and is_none(again[1]):
                summary += "\n" + loc(32068, "CZtor nastavení mezitím vrátil, znovu jsem nastavil „Žádné“. Spusťte tuto položku za chvíli znovu a zkontrolujte, že tam „Žádné“ zůstalo.")
            else:
                summary += "\n" + loc(32069, "CZtor nastavení vrátil a znovu nastavit se nepovedlo: #1 = {0}, #2 = {1}.").format(
                    cztor_sub_label(again[0]), cztor_sub_label(again[1])
                )
    if kodi_note:
        summary += "\n" + kodi_note
    dialog().ok(title, summary)


def main():
    profile = detect_profile()
    title = loc(32000, "Rozvržení")
    if profile is not None:
        title = "{0} – {1}".format(title, profile.name)
    choice = dialog().select(
        title,
        [
            loc(32001, "Použít rozvržení"),
            loc(32002, "Obnovit zálohu"),
            loc(32004, "Vypnout automatické titulky CZtoru"),
            loc(32003, "Zrušit"),
        ],
    )
    if choice == 0:
        apply_layout(profile)
    elif choice == 1:
        restore_backup(profile)
    elif choice == 2:
        cztor_subtitles()


if __name__ == "__main__":
    main()
