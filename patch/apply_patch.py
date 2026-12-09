#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Duskers RU localization patch applier (route R2: direct asset/DLL patch).

Usage (from this patch folder):
  uv run --with UnityPy --with TypeTreeGeneratorAPI python apply_patch.py --game "G:\\SteamLibrary\\steamapps\\common\\Duskers"          # apply
  uv run --with UnityPy --with TypeTreeGeneratorAPI python apply_patch.py --game "G:\\SteamLibrary\\steamapps\\common\\Duskers" --restore  # undo

What it does:
 1. Backs up original game files into <game>\\duskers-ru-backup\\ (once).
 2. Replaces ldstr strings in Assembly-CSharp.dll via tools\\dnstr.exe (dictionary dict\\code_*.tsv).
 3. Patches resources.assets via UnityPy: CommandDefinitions / DroneUpgradeLibrary XML substrings,
    story-log TextAssets (dict\\logs\\<name>.ru.txt), and font FontData swaps (fonts\\*.ttf).
 4. Swaps decorative fonts in sharedassets0/1/2.assets.
 5. Overwrites StreamingAssets objective logs (dict\\streaming\\*.ru.txt).
Requires: Python 3.10+, uv (for UnityPy), .NET 6+ runtime (for dnstr.exe). Game version: Steam 1.206 (Unity 5.3.4f1).
"""
import argparse, json, os, re, shutil, struct, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))

FONT_SETS = {
    "classic": {
        "resources.assets": {
            "Fixedsys500c_Console": "PT_Mono.ttf",
            "Fixedsys500c_MenuTitle": "Handjet.ttf",
            "Fixedsys500c_Menu": "JetBrains_Mono.ttf",
        },
        "sharedassets0.assets": {
            "Fixedsys500c_StoryLogs": "PT_Mono.ttf",
            "SUPERKAR": "Handjet.ttf",
            "WHITRABT": "JetBrains_Mono.ttf",
            "MiniKongo": "Handjet.ttf",
        },
        "sharedassets1.assets": {
            "OCRAEXT": "PT_Mono.ttf",
            "04B_08__": "Tiny5.ttf",
            "acknowtt": "Handjet.ttf",
        },
        "sharedassets2.assets": {
            "SG_0": "Exo_2.ttf",
        },
    },
    "smooth": {
        "resources.assets": {
            "Fixedsys500c_Console": "Ubuntu_Mono.ttf",
            "Fixedsys500c_MenuTitle": "Ubuntu_Mono.ttf",
            "Fixedsys500c_Menu": "Ubuntu_Mono.ttf",
        },
        "sharedassets0.assets": {
            "Fixedsys500c_StoryLogs": "Ubuntu_Mono.ttf",
            "SUPERKAR": "Play.ttf",
            "WHITRABT": "Ubuntu_Mono.ttf",
            "MiniKongo": "Ubuntu_Mono.ttf",
        },
        "sharedassets1.assets": {
            "OCRAEXT": "Ubuntu_Mono.ttf",
            "04B_08__": "Tiny5.ttf",
            "acknowtt": "Ubuntu_Mono.ttf",
        },
        "sharedassets2.assets": {
            "SG_0": "Play.ttf",
        },
    },
    "pixel": {
        "resources.assets": {
            "Fixedsys500c_Console": "PT_Mono.ttf",
            "Fixedsys500c_MenuTitle": "Press_Start_2P.ttf",
            "Fixedsys500c_Menu": "PT_Mono.ttf",
        },
        "sharedassets0.assets": {
            "Fixedsys500c_StoryLogs": "PT_Mono.ttf",
            "SUPERKAR": "Press_Start_2P.ttf",
            "WHITRABT": "Press_Start_2P.ttf",
            "MiniKongo": "Tiny5.ttf",
        },
        "sharedassets1.assets": {
            "OCRAEXT": "PT_Mono.ttf",
            "04B_08__": "Tiny5.ttf",
            "acknowtt": "Tiny5.ttf",
        },
        "sharedassets2.assets": {
            "SG_0": "Russo_One.ttf",
        },
    },
}
FONT_NAMES = {"PT_Mono.ttf": "PT Mono", "JetBrains_Mono.ttf": "JetBrains Mono",
              "Handjet.ttf": "Handjet", "Exo_2.ttf": "Exo 2", "Tiny5.ttf": "Tiny5",
              "Ubuntu_Mono.ttf": "Ubuntu Mono", "Play.ttf": "Play",
              "Press_Start_2P.ttf": "Press Start 2P", "Russo_One.ttf": "Russo One"}
BACKUP_FILES = ["resources.assets", "sharedassets0.assets", "sharedassets1.assets", "sharedassets2.assets",
                "level0", "level1", "level2", "level3", "Managed/Assembly-CSharp-firstpass.dll"]
STREAMING_FILES = ["~log_scavenger_1.txt", "~log_scavenger_2.txt", "~log_scavenger_3.txt"]


def unesc(s):
    out = []
    i = 0
    while i < len(s):
        c = s[i]
        if c == "\\" and i + 1 < len(s):
            n = s[i + 1]
            if n == "n": out.append("\n"); i += 2; continue
            if n == "r": out.append("\r"); i += 2; continue
            if n == "t": out.append("\t"); i += 2; continue
            if n == "\\": out.append("\\"); i += 2; continue
        out.append(c); i += 1
    return "".join(out)


def read_dict_tsv(path, with_contexts=False):
    entries = []
    if not os.path.exists(path):
        return entries
    for line in open(path, encoding="utf-8"):
        line = line.rstrip("\n")
        if not line or line.startswith("#"):
            continue
        parts = line.split("\t")
        en = unesc(parts[0]); ru = unesc(parts[1]) if len(parts) > 1 else ""
        ctx = parts[2] if (with_contexts and len(parts) > 2) else None
        entries.append((en, ru, ctx))
    return entries


def xml_escape_attr(s):
    a = chr(38)
    s = s.replace(a, a + 'amp;').replace('<', a + 'lt;').replace('>', a + 'gt;')
    s = s.replace(chr(34), a + 'quot;')
    s = s.replace(chr(9), a + '#x9;').replace(chr(10), a + '#xA;').replace(chr(13), a + '#xD;')
    return s


def backup(game):
    data = os.path.join(game, "Duskers_Data")
    bk = os.path.join(game, "duskers-ru-backup")
    os.makedirs(bk, exist_ok=True)
    targets = [os.path.join(data, f) for f in BACKUP_FILES]
    targets.append(os.path.join(data, "Managed", "Assembly-CSharp.dll"))
    for f in STREAMING_FILES:
        targets.append(os.path.join(data, "StreamingAssets", "DataStore", "Objectives", f))
    for src in targets:
        dst = os.path.join(bk, os.path.relpath(src, data))
        if os.path.exists(src) and not os.path.exists(dst):
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.copy2(src, dst)
            print(f"backup: {os.path.relpath(src, data)}")
    return bk


def restore(game):
    data = os.path.join(game, "Duskers_Data")
    bk = os.path.join(game, "duskers-ru-backup")
    if not os.path.isdir(bk):
        print(f"No backup found at {bk} - nothing to restore."); return
    for root, _, files in os.walk(bk):
        for fn in files:
            src = os.path.join(root, fn)
            if os.path.basename(src) == "fontswitcher-installed":
                continue
            dst = os.path.join(data, os.path.relpath(src, bk))
            shutil.copy2(src, dst)
            print(f"restored: {os.path.relpath(dst, data)}")
    # remove font-switcher artifacts if we installed them
    marker = os.path.join(bk, "fontswitcher-installed")
    if os.path.exists(marker):
        plug_dll = os.path.join(game, "Mods", "DuskersRUFontSwitcher.dll")
        if os.path.exists(plug_dll):
            os.remove(plug_dll)
            print("removed: Mods/DuskersRUFontSwitcher.dll")
        plug_dir = os.path.join(game, "Mods", "DuskersRUFontSwitcher")
        if os.path.isdir(plug_dir):
            shutil.rmtree(plug_dir)
            print("removed: Mods/DuskersRUFontSwitcher/")
        os.remove(marker)
    print("Restore done. You can delete the duskers-ru-backup folder.")


def patch_dll(game, dry):
    managed = os.path.join(game, "Duskers_Data", "Managed")
    dll = os.path.join(managed, "Assembly-CSharp.dll")
    entries = []
    for fn in ["code_phrases.tsv", "code_extra.tsv", "code_singles.tsv"]:
        entries += read_dict_tsv(os.path.join(HERE, "dict", fn), with_contexts=(fn != "code_phrases.tsv"))
    dict_entries = []
    seen_pairs = set()
    seen_uncond = {}
    for en, ru, ctx in entries:
        ctxkey = ctx or "*"
        if (en, ctxkey) in seen_pairs:
            continue
        if ctxkey == "*" and en in seen_uncond and seen_uncond[en] != ru:
            print(f"WARN conflicting translations for {en!r} - keeping first")
            continue
        seen_pairs.add((en, ctxkey))
        if ctxkey == "*":
            seen_uncond[en] = ru
        e = {"en": en, "ru": ru}
        if ctx and ctx != "*":
            e["contexts"] = ctx.split(",")
        dict_entries.append(e)
    tmp = tempfile.mkdtemp(prefix="duskers-ru-")
    dict_json = os.path.join(tmp, "dict.json")
    json.dump(dict_entries, open(dict_json, "w", encoding="utf-8"), ensure_ascii=False)
    out_dll = os.path.join(tmp, "Assembly-CSharp.dll")
    dnstr = os.path.join(HERE, "tools", "dnstr.exe")
    r = subprocess.run([dnstr, "apply", dll, out_dll, dict_json], capture_output=True, text=True, encoding="utf-8", errors="replace")
    print(r.stdout)
    if r.returncode != 0:
        print(r.stderr); raise SystemExit("dnstr failed")
    renames = os.path.join(HERE, "dict", "renames.json")
    if os.path.exists(renames):
        out2 = os.path.join(tmp, "Assembly-CSharp-renamed.dll")
        r2 = subprocess.run([dnstr, "rename", out_dll, out2, renames], capture_output=True, text=True, encoding="utf-8", errors="replace")
        print(r2.stdout)
        if r2.returncode != 0:
            print(r2.stderr); raise SystemExit("dnstr rename failed")
        shutil.copy2(out2, out_dll)
    if dry:
        print("dry-run: DLL not copied")
    else:
        shutil.copy2(out_dll, dll)
        print("Assembly-CSharp.dll patched")


def patch_fontswitcher(game, dry):
    """Install the in-game font preset switcher: plugin DLL + fonts + bootstrap IL hook
    in SteamManager.Awake (Assembly-CSharp.dll). All steps are backup-safe and removed again on --restore."""
    data = os.path.join(game, "Duskers_Data")
    managed = os.path.join(data, "Managed")
    bk = os.path.join(game, "duskers-ru-backup")
    marker = os.path.join(bk, "fontswitcher-installed")
    src_dir = os.path.join(HERE, "font-switcher")
    mods = os.path.join(game, "Mods")
    plug_dir = os.path.join(mods, "DuskersRUFontSwitcher")
    fonts_dst = os.path.join(plug_dir, "fonts")
    main_dll = os.path.join(managed, "Assembly-CSharp.dll")
    plugin_path_arg = "/../../Mods/DuskersRUFontSwitcher.dll"
    print("font-switcher: install plan: plugin -> Mods, bootstrap hook into SteamManager.Awake")
    if not os.path.isdir(src_dir):
        print("font-switcher: plugin files not present in this kit (alpha ships presets at install time only) - skipping")
        return
    if dry:
        print("dry-run: font-switcher not installed")
        return
    os.makedirs(bk, exist_ok=True)
    os.makedirs(fonts_dst, exist_ok=True)
    shutil.copy2(os.path.join(src_dir, "DuskersRUFontSwitcher.dll"),
                 os.path.join(mods, "DuskersRUFontSwitcher.dll"))
    for fn in os.listdir(os.path.join(src_dir, "fonts")):
        if fn.endswith(".ttf"):
            shutil.copy2(os.path.join(src_dir, "fonts", fn), os.path.join(fonts_dst, fn))
    fontset_dst = os.path.join(plug_dir, "fontset.txt")
    if not os.path.exists(fontset_dst):
        shutil.copy2(os.path.join(src_dir, "fontset.txt"), fontset_dst)
    cur = open(main_dll, "rb").read()
    if "DuskersRUFontSwitcher.FontSwitcher".encode("utf-16le") in cur:
        print("font-switcher: bootstrap already present in Assembly-CSharp.dll")
    else:
        tmp = tempfile.mkdtemp(prefix="duskers-ru-fs-")
        out_dll = os.path.join(tmp, "Assembly-CSharp.dll")
        dnstr = os.path.join(HERE, "tools", "dnstr.exe")
        r = subprocess.run([dnstr, "patchinit", main_dll, out_dll, plugin_path_arg,
                            "SteamManager", "Awake", "DuskersRUFontSwitcher.FontSwitcher", "Init"],
                           capture_output=True, text=True, encoding="utf-8", errors="replace")
        print(r.stdout)
        if r.returncode != 0:
            print(r.stderr)
            raise SystemExit("dnstr patchinit failed")
        shutil.copy2(out_dll, main_dll)
        print("font-switcher: bootstrap hook installed into Assembly-CSharp.dll (SteamManager.Awake)")
    open(marker, "w").write("1")
    print("font-switcher installed (in-game: Options -> Graphics -> Font [Y])")


def patch_assets(game, dry, font_set="classic"):
    FONT_MAP = FONT_SETS[font_set]
    import UnityPy
    data = os.path.join(game, "Duskers_Data")
    # XML+log substring maps for resources.assets
    xml_maps = {}
    for fn in ["xml_commanddefinitions.tsv", "xml_upgrades.tsv"]:
        pairs = read_dict_tsv(os.path.join(HERE, "dict", fn))
        lst = []
        for en, ru, _ in pairs:
            lst.append((xml_escape_attr(en), xml_escape_attr(ru)))
            if en != xml_escape_attr(en):
                lst.append((en, ru))
        xml_maps[fn] = lst
    logs_dir = os.path.join(HERE, "dict", "logs")
    log_texts = {}
    if os.path.isdir(logs_dir):
        for fn in os.listdir(logs_dir):
            if fn.endswith(".ru.txt"):
                log_texts[fn[:-7]] = open(os.path.join(logs_dir, fn), encoding="utf-8").read()

    for asset_file, fontmap in FONT_MAP.items():
        path = os.path.join(data, asset_file)
        env = UnityPy.load(path)
        changed = False
        stats = {"xml": 0, "logs": 0, "fonts": 0}
        for obj in env.objects:
            if obj.type.name == "TextAsset" and asset_file == "resources.assets":
                d = obj.read()
                t = d.m_Script if isinstance(d.m_Script, str) else bytes(d.m_Script).decode("utf-8")
                orig = t
                if d.m_Name == "CommandDefinitions":
                    for en, ru in xml_maps.get("xml_commanddefinitions.tsv", []):
                        if en in t: t = t.replace(en, ru); stats["xml"] += 1
                elif d.m_Name == "DroneUpgradeLibrary":
                    for en, ru in xml_maps.get("xml_upgrades.tsv", []):
                        if en in t: t = t.replace(en, ru); stats["xml"] += 1
                if d.m_Name in log_texts:
                    t = log_texts[d.m_Name]; stats["logs"] += 1
                if t != orig:
                    d.m_Script = t; d.save(); changed = True
            elif obj.type.name == "Font" and d_name(obj) in fontmap:
                d = obj.read()
                fn = fontmap[d.m_Name]
                fdata = open(os.path.join(HERE, "fonts", font_set, fn), "rb").read()
                d.m_FontData = fdata
                try: d.m_FontNames = [FONT_NAMES.get(fn, fn)]
                except Exception: pass
                d.save(); changed = True; stats["fonts"] += 1
        print(f"{asset_file}: {stats}")
        if changed and not dry:
            tmpdir = tempfile.mkdtemp(prefix="duskers-ru-assets-")
            env.save(out_path=tmpdir)
            shutil.copy2(os.path.join(tmpdir, asset_file), path)
            print(f"  -> patched {asset_file}")
        elif changed:
            print("  -> dry-run, not written")


def d_name(obj):
    try:
        return obj.read().m_Name
    except Exception:
        return ""


def patch_scenes(game, dry, skip_files=()):
    """Replace scene/prefab UI Text (m_Text) strings in level+sharedassets files using a typetree
    generator built from the game's own Managed assemblies."""
    import UnityPy
    from UnityPy.helpers.TypeTreeGenerator import TypeTreeGenerator
    smap = {}
    for en, ru, _ in read_dict_tsv(os.path.join(HERE, "dict", "scene_mtext.tsv")):
        smap[en] = ru
    if not smap:
        return
    data = os.path.join(game, "Duskers_Data")
    gen = TypeTreeGenerator("5.3.4f1")
    gen.load_local_dll_folder(os.path.join(data, "Managed"))

    def repl(node):
        n = 0
        if isinstance(node, dict):
            for k in list(node.keys()):
                v = node[k]
                if k == "m_Text" and isinstance(v, str) and v in smap:
                    node[k] = smap[v]; n += 1
                else:
                    n += repl(v)
        elif isinstance(node, (list, tuple)):
            for v in node:
                n += repl(v)
        return n

    for fn in ["level0", "level1", "level2", "level3", "sharedassets0.assets",
               "sharedassets1.assets", "sharedassets2.assets", "resources.assets"]:
        if fn in skip_files:
            print(f"scenes {fn}: SKIPPED (--scene-skip)")
            continue
        path = os.path.join(data, fn)
        if not os.path.exists(path):
            continue
        env = UnityPy.load(path)
        env.typetree_generator = gen
        changed = 0
        changes = {}
        for obj in env.objects:
            try:
                tree = obj.read_typetree()
            except Exception:
                continue
            if not isinstance(tree, dict):
                continue
            n = repl(tree)
            if n:
                new_bytes = obj.save_typetree(tree)
                changes[obj.path_id] = new_bytes
                changed += n
        print(f"scenes {fn}: m_Text replaced {changed}")
        if changed and not dry:
            try:
                new_file = _splice_scene_file(path, changes)
                with open(path, "wb") as fh:
                    fh.write(new_file)
                print(f"  -> patched {fn} (spliced)")
            except Exception as ex:
                print(f"  !! splice failed for {fn} ({ex}); falling back to UnityPy save")
                tmpdir = tempfile.mkdtemp(prefix="duskers-ru-scenes-")
                env.save(out_path=tmpdir)
                shutil.copy2(os.path.join(tmpdir, fn), path)
                print(f"  -> patched {fn} (env.save fallback)")


def _splice_scene_file(path, changes):
    """Rebuild a v15 SerializedFile keeping original bytes intact except changed objects.

    UnityPy's env.save() rewrites the whole file and subtly breaks some references on
    Unity 5.3 level files (observed: craftingItems fake-null crash). Splicing preserves
    header/types/externals/gaps byte-for-byte and only patches object table offsets/sizes.
    """
    orig = open(path, "rb").read()
    _ms, _fs, version, data_offset = struct.unpack_from(">IIII", orig, 0)
    if version != 15:
        raise ValueError(f"unsupported serialized version {version}")
    pos = 20

    def rd(fmt):
        nonlocal pos
        v = struct.unpack_from(fmt, orig, pos)[0]
        pos += struct.calcsize(fmt)
        return v

    def cstr():
        nonlocal pos
        end = orig.index(b"\x00", pos)
        s = orig[pos:end]
        pos = end + 1
        return s

    def align4():
        nonlocal pos
        pos += (4 - pos % 4) % 4

    _ver_str = cstr()
    _platform = rd("<i")
    enable_tt = orig[pos]; pos += 1
    if enable_tt:
        raise ValueError("typetree present in file (unsupported for splice)")
    type_count = rd("<i")
    for _ in range(type_count):
        class_id = rd("<i")
        if class_id < 0:
            pos += 16  # script_id
        pos += 16  # old_type_hash
    obj_count = rd("<i")
    entries = {}
    for _ in range(obj_count):
        align4()
        pid = rd("<q")
        off_pos = pos; off = rd("<I")
        size_pos = pos; size = rd("<I")
        rd("<i"); rd("<H"); rd("<h")
        pos += 1  # is_stripped
        entries[pid] = (off_pos, size_pos, off, size)
    # rebuild data section preserving original gaps
    out_data = bytearray()
    new_offsets = {}
    cursor_rel = 0
    for pid, (_op, _sp, off, size) in sorted(entries.items(), key=lambda kv: kv[1][2]):
        out_data += orig[data_offset + cursor_rel:data_offset + off]
        new_off = len(out_data)
        blob = changes.get(pid, orig[data_offset + off:data_offset + off + size])
        out_data += blob
        new_offsets[pid] = (new_off, len(blob))
        cursor_rel = off + size
    out_data += orig[data_offset + cursor_rel:]
    meta = bytearray(orig[20:data_offset])
    for pid, (off_pos, size_pos, _off, _size) in entries.items():
        noff, nsize = new_offsets[pid]
        struct.pack_into("<I", meta, off_pos - 20, noff)
        struct.pack_into("<I", meta, size_pos - 20, nsize)
    header = bytearray(orig[:20])
    struct.pack_into(">I", header, 4, data_offset + len(out_data))
    return bytes(header) + bytes(meta) + bytes(out_data)


def patch_streaming(game, dry):
    sdir = os.path.join(HERE, "dict", "streaming")
    if not os.path.isdir(sdir):
        return
    dst_dir = os.path.join(game, "Duskers_Data", "StreamingAssets", "DataStore", "Objectives")
    for fn in os.listdir(sdir):
        if fn.endswith(".ru.txt"):
            name = fn[:-7]
            src = os.path.join(sdir, fn)
            dst = os.path.join(dst_dir, name)
            if os.path.exists(dst):
                print(f"streaming: {name}")
                if not dry:
                    shutil.copy2(src, dst)


def main():
    ap = argparse.ArgumentParser(description="Apply/remove Duskers RU localization patch")
    ap.add_argument("--game", required=True, help=r'Game folder, e.g. G:\SteamLibrary\steamapps\common\Duskers')
    ap.add_argument("--restore", action="store_true", help="restore original files from backup")
    ap.add_argument("--dry-run", action="store_true", help="report only, do not modify game files")
    ap.add_argument("--skip-dll", action="store_true", help="do not patch Assembly-CSharp.dll")
    ap.add_argument("--skip-assets", action="store_true", help="do not patch .assets files (fonts/XML/logs)")
    ap.add_argument("--font-set", choices=sorted(FONT_SETS.keys()), default="classic", help="font preset: classic (default, closest to original), smooth (rounded, softer), pixel (chunky retro)")
    ap.add_argument("--skip-scenes", action="store_true", help="do not patch scene level files")
    ap.add_argument("--scene-skip", default="", help="comma-separated scene files to skip (e.g. level1,sharedassets1.assets)")
    ap.add_argument("--font-switcher", action=argparse.BooleanOptionalAction, default=False, help="install in-game font preset switcher (experimental, not in alpha kit; default: off)")
    a = ap.parse_args()
    game = a.game
    if not os.path.exists(os.path.join(game, "Duskers.exe")):
        print(f"ERROR: {game} does not look like Duskers install (no Duskers.exe)"); return 1
    if a.restore:
        restore(game); return 0
    print("== backup ==")
    backup(game)
    if not a.skip_dll:
        print("== Assembly-CSharp.dll (dnstr) ==")
        patch_dll(game, a.dry_run)
    if a.font_switcher:
        print("== font switcher plugin ==")
        patch_fontswitcher(game, a.dry_run)
    if not a.skip_assets:
        print(f"== assets/fonts (UnityPy, font set: {a.font_set}) ==")
        patch_assets(game, a.dry_run, a.font_set)
    if not a.skip_scenes:
        print("== scene UI texts (typetree) ==")
        patch_scenes(game, a.dry_run, tuple(s.strip() for s in a.scene_skip.split(",") if s.strip()))
    print("== streaming logs ==")
    patch_streaming(game, a.dry_run)
    print("\nDone. Launch the game and check. Undo: apply_patch.py --game ... --restore")
    return 0


if __name__ == "__main__":
    sys.exit(main())
