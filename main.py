# Dubl AI v1.2 — диалог выбора папок открывается один раз, удаление в корзину одним пакетом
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

    def throttled(done, total):
        now = time.time()
        if done == total or (now - last["t"]) >= min_interval:
            last["t"] = now
            progress_callback(done, total)

    return throttled


def clear_thumbs():
    if THUMBS_DIR.exists():
        shutil.rmtree(THUMBS_DIR, ignore_errors=True)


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
        hashes.append(compute_phash(f))
        if progress_callback is not None:
            progress_callback(j + 1, n)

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
            size = f.stat().st_size
        except Exception:
            continue
        size_map.setdefault(size, []).append(f)
        done += 1
        if progress_callback is not None:
            progress_callback(done, total_files)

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
            h = get_file_hash(str(f))
            if h:
                hash_map.setdefault(h, []).append(f)
            hashed += 1
            if cb is not None:
                cb(total_files + hashed, total)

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

    if mode == "similar":
        photos = [f for f in files if get_file_type(f) == "photo"]
        if not photos:
            return {"error": "В выбранных папках нет фотографий"}
        if len(photos) < 2:
            return {"error": "Фотографий меньше двух — сравнивать не с чем"}

        def progress(done, total):
            eel.updateProgress(done, total)()

        clusters = similar_clusters(photos, progress)
        if clusters is None:
            return {"cancelled": True}
        return build_result(list(), clusters, 0)

    def progress(current, total):
        eel.updateProgress(current, total)()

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


@eel.expose
def pick_folder():
    root = tk.Tk()
    root.withdraw()
    root.attributes("-topmost", True)
    path = filedialog.askdirectory(title="Выберите папку для проверки")
    root.destroy()
    return path if path else None


@eel.expose
def pick_folders():
    """Диалог открывается ОДИН раз: выбрал папку — выбор закончен.
    Нужна ещё одна папка — нажмите кнопку выбора снова."""
    root = tk.Tk()
    root.withdraw()
    root.attributes("-topmost", True)
    path = filedialog.askdirectory(title="Выберите папку для проверки")
    root.destroy()
    if not path:
        return []
    return [os.path.normpath(path)]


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
