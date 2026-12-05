# Dubl AI v1.3.3 — мультивыбор папок: диалог всегда поверх окна программы
import os
import sys
import time
import base64
import hashlib
import socket
import threading
import shutil
import eel
from pathlib import Path
from send2trash import send2trash
import tkinter as tk
from tkinter import filedialog
from PIL import Image, ImageOps

try:
    import cv2
except ImportError:
    cv2 = None

PHOTO_EXT = {".jpg", ".jpeg", ".png", ".gif", ".bmp", ".webp"}
VIDEO_EXT = {".mp4", ".avi", ".mov", ".mkv", ".wmv", ".flv", ".3gp"}
PROTECTED_FOLDERS = ["windows", "program files", "program files (x86)", "appdata", "system32"]

if getattr(sys, "frozen", False):
    BASE_DIR = Path(sys.executable).parent
    WEB_DIR = Path(getattr(sys, "_MEIPASS", ".")) / "web"
else:
    BASE_DIR = Path(__file__).parent
    WEB_DIR = BASE_DIR / "web"
if getattr(sys, "frozen", False):
    _APP_DATA = Path(os.environ.get("LOCALAPPDATA", str(BASE_DIR))) / "Дубль"
else:
    _APP_DATA = BASE_DIR
THUMBS_DIR = _APP_DATA / "thumbs"
THUMB_SIZE = (320, 320)
SIMILAR_DIFF_LIMIT = 20  # из 256 точек отпечатка; меньше — строже

stop_event = threading.Event()
CHUNK = 1024 * 1024  # читаем файлы мегабайтными порциями — быстрее


def get_file_type(path):
    ext = path.suffix.lower()
    if ext in PHOTO_EXT:
        return "photo"
    if ext in VIDEO_EXT:
        return "video"
    return "other"


def get_file_mtime(path):
    try:
        return path.stat().st_mtime
    except Exception:
        return 0


def match_kinds(path, kinds):
    return get_file_type(path) in kinds


def get_file_hash(file_path):
    hasher = hashlib.sha256()
    try:
        with open(file_path, "rb") as f:
            while True:
                if stop_event.is_set():
                    return None
                chunk = f.read(CHUNK)
                if not chunk:
                    break
                hasher.update(chunk)
        return hasher.hexdigest()
    except Exception:
        return None


def make_progress_throttler(progress_callback, min_interval=0.1):
    """Не пускает обновления чаще 10 раз в секунду, чтобы не заваливать
    интерфейс сообщениями, но счётчик всегда остаётся живым."""
    last = {"t": 0.0}

    def throttled(done, total, current_file=None):
        now = time.time()
        if done == total or (now - last["t"]) >= min_interval:
            last["t"] = now
            progress_callback(done, total, current_file)

    return throttled


def clear_thumbs():
    if THUMBS_DIR.exists():
        shutil.rmtree(THUMBS_DIR, ignore_errors=True)

SCAN_LOG = _APP_DATA / "scan_log.txt"

def log_current_file(path):
    """Пишет обрабатываемый файл в журнал: если проверка «встала»,
    имя виновника видно в этом файле без Монитора ресурсов."""
    try:
        with open(SCAN_LOG, "w", encoding="utf-8") as f:
            f.write(f"{time.strftime('%H:%M:%S')}  {path}\n")
    except Exception:
        pass


def make_thumbnail(file_path):
    try:
        THUMBS_DIR.mkdir(parents=True, exist_ok=True)
        h = hashlib.md5(str(file_path).encode("utf-8")).hexdigest()
        out = THUMBS_DIR / (h + ".jpg")
        if out.exists():
            return out.name
        with Image.open(file_path) as im:
            im = ImageOps.exif_transpose(im)
            if im.mode != "RGB":
                im = im.convert("RGB")
            im.thumbnail(THUMB_SIZE)
            im.save(out, "JPEG", quality=75)
        return out.name
    except Exception:
        return None


def make_video_thumbnail(file_path):
    """Извлекает кадр из видео для миниатюры. Без OpenCV вернёт None —
    программа продолжит работать с иконкой."""
    if cv2 is None:
        return None
    try:
        THUMBS_DIR.mkdir(parents=True, exist_ok=True)
        h = hashlib.md5(str(file_path).encode("utf-8")).hexdigest()
        out = THUMBS_DIR / (h + ".jpg")
        if out.exists():
            return out.name
        cap = cv2.VideoCapture(str(file_path))
        if not cap.isOpened():
            return None
        total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        if total > 1:
            cap.set(cv2.CAP_PROP_POS_FRAMES, int(total * 0.1))
        ok, frame = cap.read()
        if not ok:
            cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
            ok, frame = cap.read()
        cap.release()
        if not ok:
            return None
        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        im = Image.fromarray(rgb)
        im.thumbnail(THUMB_SIZE)
        im.save(out, "JPEG", quality=75)
        return out.name
    except Exception:
        return None


def compute_phash(file_path):
    """Отпечаток dHash: 16x16, сравнение яркости соседних пикселей по строкам.
    Итог — 256-битное число; похожие снимки дают почти одинаковые отпечатки."""
    try:
        with Image.open(file_path) as im:
            im = ImageOps.exif_transpose(im)
            small = im.convert("L").resize((17, 16), Image.LANCZOS)
            pixels = list(small.getdata())
            value = 0
            for row in range(16):
                base = row * 17
                for col in range(16):
                    left = pixels[base + col]
                    right = pixels[base + col + 1]
                    value = (value << 1) | (1 if left > right else 0)
            return value
    except Exception:
        return None


def diff_bits(a, b):
    return bin(a ^ b).count("1")


def similar_clusters(photo_files, progress_callback=None):
    """Группы вокруг эталона: в группу попадают только файлы,
    похожие на эталон. Так разные фото не слипаются в одну кучу."""
    n = len(photo_files)
    hashes = list()
    if progress_callback is not None:
        progress_callback = make_progress_throttler(progress_callback)
    for j, f in enumerate(photo_files):
        if stop_event.is_set():
            return None
        log_current_file(f)
        hashes.append(compute_phash(f))
        if progress_callback is not None:
            progress_callback(j + 1, n, str(f))

    remaining = list(range(n))
    clusters = list()

    while remaining:
        if stop_event.is_set():
            return None
        seed = remaining[0]
        group = list()
        rest = list()
        for j in remaining:
            if j == seed:
                group.append(j)
                continue
            if hashes[seed] is None or hashes[j] is None:
                rest.append(j)
                continue
            if diff_bits(hashes[seed], hashes[j]) <= SIMILAR_DIFF_LIMIT:
                group.append(j)
            else:
                rest.append(j)
        remaining = rest
        if len(group) >= 2:
            clusters.append(list(photo_files[i] for i in group))
    return clusters


def group_files_by_hash(files, progress_callback=None):
    """Точные копии в два этапа, с прогрессом на ОБЕИХ половинах пути:
    1) собираем размеры всех файлов;
    2) отпечатки считаем только у файлов, чей размер совпадает хотя бы с
    одним другим — файл с уникальным размером копией быть не может."""
    total_files = len(files)

    # Этап 1. Размеры
    size_map = dict()
    done = 0
    for f in files:
        if stop_event.is_set():
            return None, 0
        try:
            log_current_file(f)
            size = f.stat().st_size
        except Exception:
            continue
        size_map.setdefault(size, []).append(f)
        done += 1
        if progress_callback is not None:
            progress_callback(done, total_files, str(f))

    # Этап 2. Отпечатки — только для «подозреваемых»
    candidates = [lst for lst in size_map.values() if len(lst) > 1]
    to_hash = sum(len(lst) for lst in candidates)
    total = total_files + to_hash

    hash_map = dict()
    hashed = 0
    if progress_callback is not None:
        cb = make_progress_throttler(progress_callback)
    else:
        cb = None
    for lst in candidates:
        for f in lst:
            if stop_event.is_set():
                return None, 0
            log_current_file(f)
            h = get_file_hash(str(f))
            if h:
                hash_map.setdefault(h, []).append(f)
            hashed += 1
            if cb is not None:
                cb(total_files + hashed, total, str(f))

    groups = list()
    saved = 0
    for group_files in hash_map.values():
        if len(group_files) > 1:
            groups.append(group_files)
            first_size = group_files[0].stat().st_size
            saved += sum(f.stat().st_size for f in group_files) - first_size
    return groups, saved


def build_one_group(group_files, index, similar=False):
    def is_copy_name(f):
        n = f.name.lower()
        return ("копи" in n) or ("copy" in n)

    keep_candidates = [f for f in group_files if not is_copy_name(f)]
    keep = min(keep_candidates or group_files, key=get_file_mtime)

    files_data = list()
    for f in group_files:
        try:
            size = human_size(f.stat().st_size)
        except Exception:
            size = "—"

        kind = get_file_type(f)
        thumb = None
        if kind == "photo":
            thumb = make_thumbnail(f)
        elif kind == "video":
            thumb = make_video_thumbnail(f)
        if thumb:
            try:
                tdata = (THUMBS_DIR / thumb).read_bytes()
                thumb = "data:image/jpeg;base64," + base64.b64encode(tdata).decode("ascii")
            except Exception:
                thumb = None

        try:
            from datetime import datetime
            date_str = datetime.fromtimestamp(f.stat().st_mtime).strftime("%Y-%m-%d %H:%M")
        except Exception:
            date_str = "—"

        files_data.append({
            "path": str(f),
            "name": f.name,
            "size": size,
            "is_original": (f == keep),
            "kind": kind,
            "thumb": thumb,
            "date": date_str,
        })

    if similar:
        save_size = ""
    else:
        first_size = next(iter(group_files)).stat().st_size
        save_size = human_size(sum(f.stat().st_size for f in group_files) - first_size)

    return {
        "id": index,
        "files": files_data,
        "save_size": save_size,
        "similar": similar,
    }


def build_result(exact_groups, similar_groups, saved):
    result = dict()
    result["total_saved"] = human_size(saved)
    result["groups"] = list()

    index = 0
    for group_files in exact_groups:
        result["groups"].append(build_one_group(group_files, index, similar=False))
        index += 1
    for group_files in similar_groups:
        result["groups"].append(build_one_group(group_files, index, similar=True))
        index += 1
    return result


def scan_folder_on_disk(root_path, kinds):
    found = list()
    for path in Path(root_path).rglob("*"):
        if not path.is_file():
            continue
        s = str(path).lower()
        if any(name in s for name in PROTECTED_FOLDERS):
            continue
        if not match_kinds(path, kinds):
            continue
        found.append(path)
    return found


def scan_many_folders(folders, kinds):
    """Обходит несколько папок и собирает файлы без повторов:
    если файл попал сразу в две выбранные папки (вложенность),
    он будет проверен один раз."""
    seen = set()
    found = list()
    for folder in folders:
        for path in Path(folder).rglob("*"):
            if not path.is_file():
                continue
            s = str(path).lower()
            if any(name in s for name in PROTECTED_FOLDERS):
                continue
            if not match_kinds(path, kinds):
                continue
            try:
                key = str(path.resolve()).lower()
            except Exception:
                key = str(path).lower()
            if key in seen:
                continue
            seen.add(key)
            found.append(path)
    return found


def run_scan(files, kinds, mode):
    """Общая часть сканирования: похожие фото или точные копии."""
    stop_event.clear()
    try:
        eel.resetFileLine()()
    except Exception:
        pass
    try:
        SCAN_LOG.write_text("", encoding="utf-8")
    except Exception:
        pass

    if mode == "similar":
        photos = [f for f in files if get_file_type(f) == "photo"]
        if not photos:
            return {"error": "В выбранных папках нет фотографий"}
        if len(photos) < 2:
            return {"error": "Фотографий меньше двух — сравнивать не с чем"}

        def progress(done, total, current_file=None):
            eel.updateProgress(done, total, current_file)()

        clusters = similar_clusters(photos, progress)
        if clusters is None:
            return {"cancelled": True}
        return build_result(list(), clusters, 0)

    def progress(current, total, current_file=None):
        eel.updateProgress(current, total, current_file)()

    groups, saved = group_files_by_hash(files, progress)
    if groups is None:
        return {"cancelled": True}
    return build_result(groups, list(), saved)


def human_size(n):
    for unit in ("Б", "КБ", "МБ", "ГБ"):
        if n < 1024:
            return f"{n:.1f} {unit}"
        n /= 1024
    return f"{n:.1f} ТБ"


import ctypes
from ctypes import byref, c_void_p, c_wchar_p

_PROTO_RELEASE = ctypes.WINFUNCTYPE(ctypes.c_ulong, c_void_p)
_PROTO_SHOW = ctypes.WINFUNCTYPE(ctypes.HRESULT, c_void_p, c_void_p)
_PROTO_SET_OPTS = ctypes.WINFUNCTYPE(ctypes.HRESULT, c_void_p, ctypes.c_uint)
_PROTO_GET_OPTS = ctypes.WINFUNCTYPE(ctypes.HRESULT, c_void_p, ctypes.POINTER(ctypes.c_uint))
_PROTO_SET_TITLE = ctypes.WINFUNCTYPE(ctypes.HRESULT, c_void_p, c_wchar_p)
_PROTO_GET_RESULTS = ctypes.WINFUNCTYPE(ctypes.HRESULT, c_void_p, ctypes.POINTER(c_void_p))
_PROTO_GET_COUNT = ctypes.WINFUNCTYPE(ctypes.HRESULT, c_void_p, ctypes.POINTER(ctypes.c_ulong))
_PROTO_GET_ITEM = ctypes.WINFUNCTYPE(ctypes.HRESULT, c_void_p, ctypes.c_ulong, ctypes.POINTER(c_void_p))
_PROTO_GET_NAME = ctypes.WINFUNCTYPE(ctypes.HRESULT, c_void_p, ctypes.c_uint, ctypes.POINTER(c_wchar_p))


def _win_guid(text):
    """Строку вида «{...}» превращает в служебный код GUID."""
    g = (ctypes.c_ubyte * 16)()
    ctypes.OleDLL("ole32").CLSIDFromString(ctypes.create_unicode_buffer(text), g)
    return g


def _vtbl(obj):
    """Адрес таблицы методов COM-объекта."""
    return ctypes.cast(
        ctypes.cast(obj, ctypes.POINTER(ctypes.c_void_p)).contents,
        ctypes.POINTER(ctypes.c_void_p),
    )


def _bring_to_front(user32, kernel32, hwnd):
    """Поднимает окно на передний план. Windows не разрешает программе
    без фокуса просто выхватывать его, поэтому «нажимаем» Alt и на
    мгновение скрепляем потоки — известный приём для таких диалогов."""
    user32.keybd_event(0x12, 0, 0, 0)
    user32.keybd_event(0x12, 0, 2, 0)
    time.sleep(0.05)
    cur_tid = kernel32.GetCurrentThreadId()
    for _ in range(10):
        fg = user32.GetForegroundWindow()
        fg_tid = user32.GetWindowThreadProcessId(fg, None) if fg else 0
        attached = False
        if fg_tid and fg_tid != cur_tid:
            attached = bool(user32.AttachThreadInput(cur_tid, fg_tid, True))
        user32.BringWindowToTop(hwnd)
        user32.SetForegroundWindow(hwnd)
        user32.SetWindowPos(hwnd, -1, 0, 0, 0, 0, 0x0001 | 0x0002)
        if attached:
            user32.AttachThreadInput(cur_tid, fg_tid, False)
        if user32.GetForegroundWindow() == hwnd:
            return
        time.sleep(0.2)


def _pick_folders_com(title):
    """Родной диалог Windows с мультивыбором папок. Возвращает список
    путей или None, если выбор отменили."""
    ole32 = ctypes.OleDLL("ole32")
    user32 = ctypes.windll.user32
    kernel32 = ctypes.windll.kernel32

    # Владелец диалога: окно, активное в момент нажатия кнопки (окно
    # самой программы). С владельцем Windows сама держит диалог поверх
    # него и не даёт нажимать кнопки программы, пока диалог открыт.
    user32.GetForegroundWindow.restype = c_void_p
    owner = user32.GetForegroundWindow()

    coinit_done = False
    try:
        ole32.CoInitializeEx(None, 2)
        coinit_done = True
    except OSError:
        pass  # COM уже запущен в другом режиме — работаем как есть

    dlg = c_void_p()
    try:
        clsid = _win_guid("{DC1C5A9C-E88A-4dde-A5A1-60F82A20AEF7}")
        iid = _win_guid("{D57C7288-D4AD-4768-BE02-9D969532D960}")
        ole32.CoCreateInstance(byref(clsid), None, 1, byref(iid), byref(dlg))
        v = _vtbl(dlg)

        opts = ctypes.c_uint()
        _PROTO_GET_OPTS(v[10])(dlg, byref(opts))
        _PROTO_SET_OPTS(v[9])(dlg, opts.value | 0x20 | 0x40 | 0x200)
        _PROTO_SET_TITLE(v[17])(dlg, title)

        if _PROTO_SHOW(v[3])(dlg, owner) != 0:
            return None

        results = c_void_p()
        if _PROTO_GET_RESULTS(v[27])(dlg, byref(results)) != 0 or not results.value:
            return None
        rv = _vtbl(results)

        count = ctypes.c_ulong()
        _PROTO_GET_COUNT(rv[7])(results, byref(count))

        picked = []
        for i in range(count.value):
            item = c_void_p()
            if _PROTO_GET_ITEM(rv[8])(results, i, byref(item)) != 0 or not item.value:
                continue
            iv = _vtbl(item)
            name = c_wchar_p()
            # 0x80058000 = SIGDN_FILESYSPATH: просим у элемента обычный
            # путь на диске. Прежнее значение было неверным — из-за него
            # выбранные папки не доходили до программы.
            ok = _PROTO_GET_NAME(iv[5])(item, 0x80058000, byref(name)) == 0
            if ok and name.value:
                picked.append(os.path.normpath(name.value))
                ole32.CoTaskMemFree(ctypes.cast(name, c_void_p))
            _PROTO_RELEASE(iv[2])(item)

        _PROTO_RELEASE(rv[2])(results)
        return picked if picked else None
    finally:
        if dlg.value:
            _PROTO_RELEASE(_vtbl(dlg)[2])(dlg)
        if coinit_done:
            ole32.CoUninitialize()


DIALOG_LOCK = threading.Lock()


def pick_folders_win(title="Выберите папки для проверки"):
    """Мультивыбор папок. Замок не даёт открыться второму диалогу, пока
    открыт первый, причём повторные нажатия кнопки просто игнорируются —
    иначе после отмены всплывал следующий из очереди. Если родной диалог
    недоступен — запасной путь через tkinter с выбором одной папки."""
    if not DIALOG_LOCK.acquire(blocking=False):
        return None
    try:
        try:
            return _pick_folders_com(title)
        except Exception:
            root = tk.Tk()
            root.withdraw()
            root.attributes("-topmost", True)
            path = filedialog.askdirectory(title=title)
            root.destroy()
            return [os.path.normpath(path)] if path else None
    finally:
        DIALOG_LOCK.release()


@eel.expose
def pick_folder():
    paths = pick_folders_win("Выберите папку для проверки")
    return paths[0] if paths else None


@eel.expose
def pick_folders():
    """Родной диалог Windows: выделяйте сразу несколько папок —
    Ctrl или рамкой мышью. Нужны ещё — нажмите кнопку выбора снова."""
    return pick_folders_win("Выберите папки для проверки")


@eel.expose
def pick_files():
    root = tk.Tk()
    root.withdraw()
    root.attributes("-topmost", True)
    paths = filedialog.askopenfilenames(title="Выберите файлы для проверки")
    root.destroy()
    return list(paths) if paths else None


@eel.expose
def cancel_scan():
    stop_event.set()
    try:
        eel.hideCurrentFile()()
    except Exception:
        pass


@eel.expose
def scan_folder(path, kinds, mode):
    """Принимает и одну папку (строку), и список папок."""
    if not kinds:
        kinds = ["photo", "video", "other"]

    if isinstance(path, str):
        folders = [path] if path else []
    elif isinstance(path, (list, tuple)):
        folders = [p for p in path if p]
    else:
        folders = []

    if not folders:
        return {"error": "Папка не выбрана"}

    folders = [os.path.normpath(p) for p in folders]
    missing = [p for p in folders if not os.path.isdir(p)]
    if missing:
        return {"error": "Папка не найдена: " + missing[0]}

    files = scan_many_folders(folders, kinds)
    if not files:
        return {"error": "Под выбранные типы не попало ни одного файла"}

    return run_scan(files, kinds, mode)


@eel.expose
def scan_files(paths, kinds, mode):
    """Выбор файлов = сканирование папок, в которых они лежат."""
    if not kinds:
        kinds = ["photo", "video", "other"]
    if not paths:
        return {"error": "Файлы не выбраны"}

    folders = list()
    for p in paths:
        if os.path.isfile(p):
            d = os.path.dirname(os.path.abspath(p))
            if d not in folders:
                folders.append(d)

    if not folders:
        return {"error": "Файлы не найдены"}

    files = scan_many_folders(folders, kinds)
    if len(files) < 2:
        return {"error": "Под выбранные типы попало меньше двух файлов"}

    return run_scan(files, kinds, mode)


@eel.expose
def delete_files(paths_to_delete):
    """Удаление в корзину ОДНИМ пакетом: одна операция Windows на весь
    список вместо отдельного вызова на каждый файл — в разы быстрее."""
    paths_to_delete = list(paths_to_delete)
    total = len(paths_to_delete)
    if not total:
        return {"deleted": 0, "freed": "0.0 Б", "failed": 0}

    sizes = dict()
    for p in paths_to_delete:
        try:
            sizes[p] = os.path.getsize(p)
        except Exception:
            sizes[p] = 0

    deleted = 0
    freed_bytes = 0
    try:
        send2trash(paths_to_delete)
        deleted = total
        freed_bytes = sum(sizes.values())
    except Exception:
        # если пакет не прошёл целиком — удаляем по одному,
        # чтобы не потерять остальные файлы
        for p in paths_to_delete:
            try:
                send2trash(p)
                deleted += 1
                freed_bytes += sizes.get(p, 0)
            except Exception as e:
                print(f"Не удалось удалить {p}: {e}")

    return {
        "deleted": deleted,
        "freed": human_size(freed_bytes),
        "failed": total - deleted,
    }


def find_free_port():
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


if __name__ == "__main__":
    eel.init(str(WEB_DIR))
    eel.start("index.html", size=(1500, 970), port=find_free_port())
