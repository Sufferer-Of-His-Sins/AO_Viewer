from avalon.libs import *
from PIL import ImageStat

os.environ["OMP_THREAD_LIMIT"] = "1"


def _find_tesseract():
    if sys.platform != "win32":
        return
    import shutil

    if shutil.which("tesseract"):
        return
    candidates = [
        BASE_DIR / "tesseract" / "tesseract.exe",
        Path(r"C:\Program Files\Tesseract-OCR\tesseract.exe"),
        Path(r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe"),
    ]
    for p in candidates:
        if p.exists():
            pytesseract.pytesseract.tesseract_cmd = str(p)
            return


_find_tesseract()


def check_tesseract():
    try:
        ver = pytesseract.get_tesseract_version()
        print(f"Tesseract {ver} found")
        return True
    except Exception:
        print("WARNING: Tesseract OCR not found.")
        print("Windows: https://github.com/UB-Mannheim/tesseract/wiki")
        print("Linux:   sudo apt install tesseract-ocr")
        return False


def get_mouse_pos():
    if sys.platform == "win32":
        import ctypes

        class POINT(ctypes.Structure):
            _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]

        pt = POINT()
        ctypes.windll.user32.GetCursorPos(ctypes.byref(pt))
        return pt.x, pt.y

    try:
        out = subprocess.check_output(
            ["xdotool", "getmouselocation", "--shell"],
            text=True,
            stderr=subprocess.DEVNULL,
        )
        x = y = 0
        for line in out.splitlines():
            if line.startswith("X="):
                x = int(line.split("=")[1])
            elif line.startswith("Y="):
                y = int(line.split("=")[1])
        return x, y
    except Exception:
        pass

    try:
        screen = ImageGrab.grab()
        return screen.width // 2, 80
    except Exception:
        return 960, 80


def capture_around_mouse(width=450, height=90):
    x, y = get_mouse_pos()
    left = max(0, int(x - width // 2))
    top = max(0, int(y - height // 2))
    return ImageGrab.grab(bbox=(left, top, left + width, top + height))


_OCR_FIX = str.maketrans({"0": "O", "1": "I", "|": "I", "5": "S", "8": "B"})
_WHITELIST = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz-"
_TARGET_H = 60


def _prepare(img):
    img = img.convert("L")
    k = _TARGET_H / max(img.height, 1)
    if k > 1.1 or k < 0.9:
        size = (max(1, int(img.width * k)), _TARGET_H)
        img = img.resize(size, Image.Resampling.LANCZOS)
    img = ImageOps.autocontrast(img)
    if ImageStat.Stat(img).mean[0] < 128:
        img = ImageOps.invert(img)
    return ImageOps.expand(img, border=12, fill=255)


def _clean_piece(text):
    text = text.translate(_OCR_FIX)
    return "".join(ch for ch in text if ch.isalpha() or ch == "-").strip("-")


def _read_one(job):
    pic, psm, use_wl = job
    config = f"--oem 1 --psm {psm}"
    if use_wl:
        config += f" -c tessedit_char_whitelist={_WHITELIST}"
    try:
        raw = pytesseract.image_to_string(pic, config=config)
    except pytesseract.TesseractNotFoundError:
        raise
    except Exception:
        return []

    parts = []
    for line in raw.replace("\r", "\n").split("\n"):
        piece = _clean_piece(line)
        if len(piece) >= 4:
            parts.append(piece)
    if not parts:
        return []
    joined = _clean_piece("".join(parts))
    return [item for item in parts + [joined] if len(item) >= 6]


def _read_variants(img, accept=None):
    base = _prepare(img)
    flipped = ImageOps.invert(base)
    binary = base.point(lambda p: 255 if p > 140 else 0)

    jobs = [
        (base, 7, True),
        (flipped, 7, True),
        (binary, 7, True),
        (base, 6, False),
    ]

    found = []
    for job in jobs:
        for item in _read_one(job):
            if item not in found:
                found.append(item)
        if accept and found and accept(found):
            break
    return found


def recognize(img):
    variants = _read_variants(img)
    return variants[0] if variants else ""


def recognize_candidates(img, accept=None):
    return _read_variants(img, accept)


def read_name_near_cursor():
    return recognize(capture_around_mouse())