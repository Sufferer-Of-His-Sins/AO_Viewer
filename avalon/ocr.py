from avalon.libs import *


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


def _prepare(img):
    img = img.convert("L")
    if img.height < 100:
        factor = min(4, max(2, 100 // max(img.height, 1)))
        img = img.resize((img.width * factor, img.height * factor), Image.Resampling.LANCZOS)
    img = ImageOps.autocontrast(img)
    img = ImageEnhance.Contrast(img).enhance(2.0)
    img = ImageEnhance.Sharpness(img).enhance(2.0)
    # рамка по цвету фона, чтобы текст не касался края
    img = ImageOps.expand(img, border=20, fill=img.getpixel((0, 0)))
    return img


def _clean_piece(text):
    text = text.translate(_OCR_FIX)
    return "".join(ch for ch in text if ch.isalpha() or ch == "-").strip("-")


def _read_variants(img):
    base = _prepare(img)
    binary = base.point(lambda p: 255 if p > 128 else 0)
    pictures = [base, ImageOps.invert(base), binary, ImageOps.invert(binary)]

    jobs = []
    for pic in pictures:
        jobs.append((pic, 7, True))
        jobs.append((pic, 6, True))
    jobs.append((base, 7, False))

    found = []
    for pic, psm, use_wl in jobs:
        config = f"--oem 3 --psm {psm}"
        if use_wl:
            config += f" -c tessedit_char_whitelist={_WHITELIST}"
        try:
            raw = pytesseract.image_to_string(pic, config=config)
        except pytesseract.TesseractNotFoundError:
            raise
        except Exception:
            continue

        parts = []
        for line in raw.replace("\r", "\n").split("\n"):
            piece = _clean_piece(line)
            if len(piece) >= 4:
                parts.append(piece)
        if not parts:
            continue
        joined = _clean_piece("".join(parts))
        for item in parts + [joined]:
            if len(item) >= 6 and item not in found:
                found.append(item)
    return found


def recognize(img):
    variants = _read_variants(img)
    return variants[0] if variants else ""


def recognize_candidates(img):
    return _read_variants(img)


def read_name_near_cursor():
    return recognize(capture_around_mouse())