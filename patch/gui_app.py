# -*- coding: utf-8 -*-
"""Duskers RU — friendly GUI patcher (frozen with PyInstaller into a single .exe).

GUI mode (default): pick game folder, font preset, press Patch / Restore.
CLI mode (for tests/scripts):
  DuskersRU-Patcher.exe --cli --game "PATH" [--font-set classic|smooth|pixel] [--restore]
"""
import os
import queue
import re
import sys
import threading

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import apply_patch as ap  # noqa: E402


def run_apply(game, font_set):
    if not os.path.exists(os.path.join(game, "Duskers.exe")):
        raise RuntimeError(f"Ошибка: в папке {game} не найден Duskers.exe — это не папка игры.")
    print("== backup ==")
    ap.backup(game)
    print("== Assembly-CSharp.dll (dnstr) ==")
    ap.patch_dll(game, False)
    print(f"== assets/fonts (UnityPy, font set: {font_set}) ==")
    ap.patch_assets(game, False, font_set)
    print("== scene UI texts (typetree) ==")
    ap.patch_scenes(game, False, ())
    print("== streaming logs ==")
    ap.patch_streaming(game, False)
    print("\nГотово! Запускайте игру. Откат — кнопка «Восстановить оригинал».")


def run_restore(game):
    if not os.path.exists(os.path.join(game, "Duskers.exe")):
        raise RuntimeError(f"Ошибка: в папке {game} не найден Duskers.exe — это не папка игры.")
    ap.restore(game)


def main_cli(argv):
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
    game = None
    font_set = "classic"
    do_restore = False
    i = 0
    while i < len(argv):
        a = argv[i]
        if a == "--game" and i + 1 < len(argv):
            game = argv[i + 1]; i += 2; continue
        if a == "--font-set" and i + 1 < len(argv):
            font_set = argv[i + 1]; i += 2; continue
        if a == "--restore":
            do_restore = True
        i += 1
    if not game:
        print("usage: --cli --game PATH [--font-set classic|smooth|pixel] [--restore]")
        return 2
    try:
        if do_restore:
            run_restore(game)
        else:
            run_apply(game, font_set)
        return 0
    except Exception as e:
        print(f"ERROR: {e}")
        return 1


# ---------------- GUI ----------------

def detect_game():
    candidates = []
    try:
        import winreg
        for hive, sub, val in [
            (winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam", "SteamPath"),
            (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Valve\Steam", "InstallPath"),
            (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Valve\Steam", "InstallPath"),
        ]:
            try:
                with winreg.OpenKey(hive, sub) as k:
                    v, _ = winreg.QueryValueEx(k, val)
                    if v:
                        candidates.append(v)
            except Exception:
                pass
    except Exception:
        pass
    libs = []
    for steam_root in list(candidates):
        libs.append(steam_root)
        vdf = os.path.join(steam_root, "steamapps", "libraryfolders.vdf")
        try:
            txt = open(vdf, encoding="utf-8", errors="ignore").read()
            for m in re.finditer(r'"path"\s+"([^"]+)"', txt):
                libs.append(m.group(1).replace("\\\\", "\\").replace("\\", "\\"))
        except Exception:
            pass
    for lib in libs:
        p = os.path.join(lib, "steamapps", "common", "Duskers")
        if os.path.exists(os.path.join(p, "Duskers.exe")):
            return p
    for drive in "CDEFGHIJ":
        p = rf"{drive}:\SteamLibrary\steamapps\common\Duskers"
        if os.path.exists(os.path.join(p, "Duskers.exe")):
            return p
    return ""


class QueueWriter:
    def __init__(self, q):
        self.q = q

    def write(self, s):
        if s:
            self.q.put(s)
        return len(s)

    def flush(self):
        pass


def main_gui():
    import tkinter as tk
    from tkinter import filedialog, messagebox, ttk

    log_q = queue.Queue()
    root = tk.Tk()
    root.title("Duskers RU — патч локализации")
    root.geometry("720x520")
    root.minsize(620, 440)

    pad = {"padx": 10, "pady": 6}
    frm = ttk.Frame(root)
    frm.pack(fill="both", expand=True, **pad)

    ttk.Label(frm, text="Папка игры Duskers:", font=("Segoe UI", 10, "bold")).pack(anchor="w")
    row = ttk.Frame(frm)
    row.pack(fill="x")
    game_var = tk.StringVar(value=detect_game())
    ent = ttk.Entry(row, textvariable=game_var, font=("Consolas", 10))
    ent.pack(side="left", fill="x", expand=True)

    def browse():
        d = filedialog.askdirectory(title="Папка игры Duskers")
        if d:
            game_var.set(d)

    ttk.Button(row, text="Обзор…", command=browse, width=11).pack(side="left", padx=(6, 0))

    row2 = ttk.Frame(frm)
    row2.pack(fill="x", pady=(6, 0))
    ttk.Label(row2, text="Пресет шрифтов:").pack(side="left")
    preset_var = tk.StringVar(value="Классика (classic, ближе всего к оригиналу)")
    combo = ttk.Combobox(row2, textvariable=preset_var, state="readonly", width=44,
                         values=["Классика (classic, ближе всего к оригиналу)",
                                 "Мягкий (smooth, округлый)",
                                 "Пиксель (pixel, грубый ретро)"])
    combo.pack(side="left", padx=(8, 0))
    preset_map = {
        "Классика (classic, ближе всего к оригиналу)": "classic",
        "Мягкий (smooth, округлый)": "smooth",
        "Пиксель (pixel, грубый ретро)": "pixel",
    }

    btn_row = ttk.Frame(frm)
    btn_row.pack(fill="x", pady=(10, 2))
    btn_patch = ttk.Button(btn_row, text="Применить патч", width=22)
    btn_patch.pack(side="left")
    btn_restore = ttk.Button(btn_row, text="Восстановить оригинал", width=26)
    btn_restore.pack(side="left", padx=(8, 0))
    status_var = tk.StringVar(value="Готово. Закройте игру перед применением патча.")
    ttk.Label(btn_row, textvariable=status_var).pack(side="left", padx=(14, 0))

    log_text = tk.Text(frm, height=16, font=("Consolas", 9), wrap="word", state="disabled")
    log_text.pack(fill="both", expand=True, pady=(8, 0))

    def logline(s):
        log_text.configure(state="normal")
        log_text.insert("end", s)
        log_text.see("end")
        log_text.configure(state="disabled")

    def poll_queue():
        try:
            while True:
                s = log_q.get_nowait()
                logline(s)
        except queue.Empty:
            pass
        root.after(80, poll_queue)

    def worker(restore_mode):
        old_out, old_err = sys.stdout, sys.stderr
        sys.stdout = sys.stderr = QueueWriter(log_q)
        try:
            game = game_var.get().strip()
            if restore_mode:
                run_restore(game)
                log_q.put("\nОткат выполнен.\n")
            else:
                run_apply(game, preset_map.get(preset_var.get(), "classic"))
                log_q.put("\nПатч применён успешно!\n")
            root.after(0, lambda: messagebox.showinfo("Duskers RU", "Откат выполнен." if restore_mode else "Патч применён! Запускайте игру."))
        except Exception as e:
            log_q.put(f"\nОШИБКА: {e}\n")
            root.after(0, lambda: messagebox.showerror("Duskers RU", f"Ошибка:\n{e}\n\nПодробности — в логе ниже."))
        finally:
            sys.stdout, sys.stderr = old_out, old_err
            root.after(0, lambda: (btn_patch.configure(state="normal"), btn_restore.configure(state="normal"), status_var.set("Готово.")))

    def start(restore_mode):
        game = game_var.get().strip()
        if not os.path.exists(os.path.join(game, "Duskers.exe")):
            messagebox.showerror("Duskers RU", f"В папке {game} не найден Duskers.exe.\nУкажите папку установки Duskers (где лежит Duskers.exe).")
            return
        btn_patch.configure(state="disabled")
        btn_restore.configure(state="disabled")
        status_var.set("Восстановление…" if restore_mode else "Применение патча…")
        threading.Thread(target=worker, args=(restore_mode,), daemon=True).start()

    btn_patch.configure(command=lambda: start(False))
    btn_restore.configure(command=lambda: start(True))

    logline("Duskers RU — фанатская русская локализация (альфа).\n\n")
    logline("ИНСТРУКЦИЯ:\n")
    logline("1. Закройте игру, если она запущена.\n")
    logline("2. Папка игры — каталог, где лежит Duskers.exe (обычно ...\\steamapps\\common\\Duskers).\n")
    logline("   Если поле уже заполнено — программа нашла игру сама. Иначе нажмите «Обзор…».\n")
    logline("3. Выберите пресет шрифтов: Классика — ближе всего к оригиналу; Мягкий — округлый; Пиксель — ретро.\n")
    logline("4. Нажмите «Применить патч» и дождитесь конца (ход работы виден в логе ниже).\n")
    logline("   Оригиналы файлов сохранятся в <папка игры>\\duskers-ru-backup — ничего не потеряется.\n")
    logline("5. Запускайте игру — она будет на русском!\n\n")
    logline("Откат: кнопка «Восстановить оригинал» вернёт все файлы из бэкапа.\n")
    logline("Нужно: лицензионная Duskers 1.206 в Steam. Python и интернет не нужны — всё внутри.\n")
    if not game_var.get():
        logline("\nПапка игры не найдена автоматически — укажите её кнопкой «Обзор…».\n")
    poll_queue()
    root.mainloop()


if __name__ == "__main__":
    if "--cli" in sys.argv:
        try:
            import ctypes
            ctypes.windll.kernel32.AttachConsole(-1)
        except Exception:
            pass
        sys.exit(main_cli(sys.argv[1:]))
    main_gui()
