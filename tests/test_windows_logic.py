"""Logique Windows testée hors Windows : appels système simulés (os.startfile, Popen, PowerShell).
Le comportement réel sous Windows reste à vérifier sur le PC (voir README, « À tester sur ton PC »)."""
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "companion"))
sys.path.insert(0, os.path.dirname(__file__))

from nexus import actions, apps  # noqa: E402


def test_windows_backend_launch_decisions(tmp_path, monkeypatch):
    started, popened = [], []
    monkeypatch.setattr(actions.os, "startfile", lambda p: started.append(p), raising=False)
    monkeypatch.setattr(actions.subprocess, "Popen", lambda cmd, **kw: popened.append((cmd, kw.get("cwd"))))
    exe = tmp_path / "Chrome" / "chrome.exe"
    exe.parent.mkdir()
    exe.write_text("")
    lnk = tmp_path / "Google Chrome.lnk"
    lnk.write_text("")
    b = actions.WindowsBackend()
    chrome = {"id": "c", "name": "Google Chrome", "kind": "lnk", "launch": str(lnk), "target": str(exe)}
    b.launch_app(chrome)
    assert started == [str(lnk)]                      # raccourci ouvert par le shell Windows
    b.open_url("https://www.youtube.com", chrome)
    assert popened[-1] == ([str(exe), "https://www.youtube.com"], str(exe.parent))  # URL passée en argument, jamais via un shell
    b.open_url("https://example.org")
    assert started[-1] == "https://example.org"       # navigateur par défaut
    store = {"id": "s", "name": "Spotify", "kind": "store", "launch": "Spotify!App", "target": ""}
    b.launch_app(store)
    assert popened[-1][0] == ["explorer.exe", "shell:AppsFolder\\Spotify!App"]
    b.open_url("https://x.org", store)                 # navigateur Store : pas d'argument possible -> défaut
    assert started[-1] == "https://x.org"
    reg = {"id": "e", "name": "VLC", "kind": "exe", "launch": str(exe), "target": str(exe)}
    b.launch_app(reg)
    assert popened[-1] == ([str(exe)], str(exe.parent))
    lnk.unlink()
    try:
        b.launch_app(chrome)
        raise AssertionError("aurait dû échouer")
    except actions.ActionError as e:
        assert e.code == "app_unavailable"


def test_windows_scanner_all_sources(tmp_path, monkeypatch):
    sm, desk = tmp_path / "Start Menu", tmp_path / "Desktop"
    (sm / "Steam").mkdir(parents=True)
    desk.mkdir()
    portable = desk / "MonJeuPortable.exe"
    files = {
        sm / "Google Chrome.lnk": "", sm / "Uninstall Foo.lnk": "", sm / "Foo Readme.lnk": "",
        sm / "Dossier Projets.lnk": "", sm / "Manuel PDF.lnk": "",
        sm / "Steam" / "Counter-Strike 2.url": "[InternetShortcut]\nURL=steam://rungameid/730\nIconFile=C:\\x\\cs2.ico\n",
        sm / "Site officiel.url": "[InternetShortcut]\nURL=https://example.com\n",
        desk / "Discord.lnk": "", desk / "Invite de commandes.lnk": "", portable: "",
    }
    for f, c in files.items():
        f.write_text(c)
    # Steam : 2 bibliothèques
    steam = tmp_path / "Steam"
    lib2 = tmp_path / "D" / "SteamLibrary"
    for root in (steam, lib2):
        (root / "steamapps" / "common").mkdir(parents=True)
    (steam / "steamapps" / "libraryfolders.vdf").write_text('"libraryfolders"\n{\n "0" { "path" "%s" }\n "1" { "path" "%s" }\n}' % (str(steam).replace("\\", "\\\\"), str(lib2).replace("\\", "\\\\")))
    (steam / "steamapps" / "appmanifest_1091500.acf").write_text('"AppState"\n{\n "appid" "1091500"\n "name" "Cyberpunk 2077"\n "installdir" "Cyberpunk 2077"\n}')
    (lib2 / "steamapps" / "appmanifest_570.acf").write_text('"AppState" { "appid" "570" "name" "Dota 2" "installdir" "dota 2 beta" }')
    (lib2 / "steamapps" / "appmanifest_228980.acf").write_text('"AppState" { "appid" "228980" "name" "Steamworks Common Redistributables" "installdir" "x" }')
    cache = steam / "appcache" / "librarycache" / "570"
    cache.mkdir(parents=True)
    from helpers import png_b64
    import base64
    (cache / "library_600x900.jpg").write_bytes(base64.b64decode(png_b64((200, 30, 30, 255))))
    # Epic
    epic = tmp_path / "Epic"
    epic.mkdir()
    (epic / "a.item").write_text(json.dumps({"DisplayName": "Fortnite", "InstallLocation": str(tmp_path / "FN"), "LaunchExecutable": "FortniteLauncher.exe",
                                            "CatalogNamespace": "fn", "CatalogItemId": "4fe75bbc5a674f4f9b356b5c90567da5", "AppName": "Fortnite"}))
    (epic / "bad.item").write_text(json.dumps({"DisplayName": "X", "InstallLocation": "C:/x", "LaunchExecutable": "x.exe",
                                              "CatalogNamespace": "a&calc", "CatalogItemId": "b", "AppName": "c"}))
    manual = tmp_path / "Outil Maison.exe"
    manual.write_text("")

    sc = apps.WindowsScanner()
    monkeypatch.setattr(apps.WindowsScanner, "start_menu_dirs", staticmethod(lambda: [str(sm)]))
    monkeypatch.setattr(apps.WindowsScanner, "desktop_dirs", staticmethod(lambda: [str(desk)]))
    monkeypatch.setattr(apps.WindowsScanner, "taskbar_dir", staticmethod(lambda: []))
    monkeypatch.setattr(sc, "_registry", lambda: ([], []))
    monkeypatch.setattr(sc, "_program_dirs_exes", lambda: [])
    monkeypatch.setattr(apps, "steam_root", lambda: str(steam))
    monkeypatch.setattr(apps, "parse_epic", lambda: apps.__dict__["_orig_parse_epic"](str(epic)))
    targets = {"Google Chrome.lnk": "C:\\PF\\chrome.exe", "Dossier Projets.lnk": str(tmp_path),
               "Manuel PDF.lnk": "C:\\Docs\\manuel.pdf", "Discord.lnk": "C:\\Users\\b\\Discord\\Update.exe",
               "Invite de commandes.lnk": "C:\\Windows\\System32\\cmd.exe"}
    seen = {}

    def fake_ps(payload, timeout=0):
        seen.update(payload)
        return {"lnks": [{"path": p, "target": targets.get(os.path.basename(p), "")} for p in payload.get("shortcuts", [])],
                "exes": [{"path": p, "desc": "Outil maison" if "Outil" in p else None} for p in payload.get("exes", [])],
                "startApps": [{"name": "WhatsApp", "appid": "5319275A.WhatsAppDesktop_cv1g1gvanyjgm!App"},
                              {"name": "Google Chrome", "appid": "Chrome"},
                              {"name": "CapCut", "appid": "C:\\Users\\b\\AppData\\Local\\CapCut\\Apps\\CapCut.exe"},
                              {"name": "Désinstaller CapCut", "appid": "x"}],
                "running": [{"path": "C:\\Games\\Valorant\\VALORANT.exe", "desc": "VALORANT"},
                            {"path": "C:\\Windows\\explorer.exe", "desc": "Explorer"}]}
    monkeypatch.setattr(apps, "run_powershell", fake_ps)
    raw = sc.scan({"manual": [{"path": str(manual), "name": "Outil Maison"}], "seen_running": []})
    names = sorted(r["name"] for r in raw)
    assert "Uninstall Foo" not in names and "Foo Readme" not in names and "Site officiel" not in names
    assert "Dossier Projets" not in names and "Manuel PDF" not in names
    for expected in ["Google Chrome", "Discord", "Counter-Strike 2", "MonJeuPortable", "WhatsApp", "CapCut",
                     "Cyberpunk 2077", "Dota 2", "Fortnite", "VALORANT", "Outil Maison"]:
        assert expected in names, (expected, names)
    assert "Steamworks Common Redistributables" not in names and "X" not in names and "Explorer" not in names
    reasons = {x["name"]: x["reason"] for x in sc.skipped}
    assert "Uninstall Foo" in reasons and "Dossier Projets" in reasons and "Désinstaller CapCut" in reasons

    lib = apps.AppLibrary(tmp_path / "lib.json", scanner=sc)
    lib._merge(raw)
    final = {a["name"]: a for a in lib.apps.values()}
    assert "Invite de commandes" not in final                      # terminal exclu
    assert sum(1 for a in final if a == "Google Chrome") == 1      # pas de doublon
    assert final["WhatsApp"]["kind"] == "startapp" and final["WhatsApp"]["source"] == "Microsoft Store"
    assert final["Dota 2"]["kind"] == "steam" and final["Dota 2"]["category"] == "Jeux"
    assert final["Fortnite"]["kind"] == "epic" and final["Fortnite"]["launch"].startswith("com.epicgames.launcher://apps/fn%3A")
    assert final["Outil Maison"]["manual"] and final["Outil Maison"]["source"] == "Ajoutée par toi"
    assert "C:\\Games\\Valorant\\VALORANT.exe" in lib.seen_running  # mémorisée pour les prochaines analyses


apps._orig_parse_epic = apps.parse_epic


def test_manual_add_validation(tmp_path):
    lib = apps.AppLibrary(tmp_path / "lib.json", scanner=apps.NullScanner())
    exe = tmp_path / "Jeu.exe"
    exe.write_text("")
    assert lib.add_manual(str(exe)) == "Jeu"
    for bad in [str(tmp_path / "absent.exe"), str(tmp_path)]:
        try:
            lib.add_manual(bad)
            raise AssertionError(bad)
        except ValueError:
            pass
    cmd = tmp_path / "cmd.exe"
    cmd.write_text("")
    try:
        lib.add_manual(str(cmd))
        raise AssertionError("terminal accepté")
    except ValueError as e:
        assert "sécurité" in str(e)


def test_windows_backend_new_actions(tmp_path, monkeypatch):
    started, popened, ran = [], [], []
    monkeypatch.setattr(actions.os, "startfile", lambda p: started.append(p), raising=False)
    monkeypatch.setattr(actions.subprocess, "Popen", lambda cmd, **kw: popened.append(cmd))
    monkeypatch.setattr(actions.subprocess, "run", lambda cmd, **kw: ran.append(cmd) or type("R", (), {"returncode": 0})())
    b = actions.WindowsBackend()
    b.launch_app({"id": "s", "name": "Dota 2", "kind": "steam", "launch": "570", "target": ""})
    assert started[-1] == "steam://rungameid/570"
    uri = "com.epicgames.launcher://apps/fn%3A4fe7%3AFortnite?action=launch&silent=true"
    b.launch_app({"id": "e", "name": "Fortnite", "kind": "epic", "launch": uri, "target": ""})
    assert started[-1] == uri
    for bad in [{"kind": "steam", "launch": "570 & calc"}, {"kind": "epic", "launch": "com.epicgames.launcher://apps/x%3Ay%3Az?action=launch&silent=true&x=1"}]:
        try:
            b.launch_app({"id": "x", "name": "x", "target": "", **bad})
            raise AssertionError(bad)
        except actions.ActionError:
            pass
    b.launch_app({"id": "w", "name": "WhatsApp", "kind": "startapp", "launch": "5319275A.WhatsAppDesktop_cv1g1gvanyjgm!App", "target": ""})
    assert popened[-1] == ["explorer.exe", "shell:AppsFolder\\5319275A.WhatsAppDesktop_cv1g1gvanyjgm!App"]
    b.open_shell("shell:Downloads")
    assert popened[-1] == ["explorer.exe", "shell:Downloads"]
    b.system("shutdown")
    assert popened[-1] == ["shutdown.exe", "/s", "/t", "0"]
    b.system("settings", "sound")
    assert started[-1] == "ms-settings:sound"
    f = tmp_path / "facture.pdf"
    f.write_text("")
    b.open_path(str(f))
    assert started[-1] == str(f)
    s = tmp_path / "virus.bat"
    s.write_text("")
    try:
        b.open_path(str(s))
        raise AssertionError("script ouvert")
    except actions.ActionError:
        pass
    b.close_app({"id": "c", "name": "Discord", "kind": "lnk", "launch": "x.lnk", "target": "C:\\x\\Discord.exe"})
    assert ran[-1] == ["taskkill", "/IM", "Discord.exe"]
