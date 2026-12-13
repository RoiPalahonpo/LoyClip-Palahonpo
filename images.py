"""圖片：手機送來的圖片放進 Windows 剪貼簿，電腦剪貼簿裡的圖片送回手機。

用 Pillow，HEIC（iPhone 相機預設格式）靠 pillow-heif 讀。
放進剪貼簿時給 CF_DIB（幾乎所有程式都看得懂），原本是 PNG 或有透明背景時另外給 "PNG"，
原本是 JPEG 時另外給 "JFIF"（Office 會直接用原檔，不再壓一次）。
"""
import io

MAX_PIXELS = 100_000_000          # 超過 1 億像素當作可疑，不處理
PHONE_JPEG_OVER = 6_000_000       # 送回手機時，超過 600 萬像素又沒有透明的改用 JPEG，檔案小很多
IMAGE_EXTS = (".png", ".jpg", ".jpeg", ".gif", ".bmp", ".webp", ".heic", ".heif", ".tif", ".tiff")
_HEIF_BRANDS = (b"heic", b"heix", b"hevc", b"hevx", b"heim", b"heis", b"mif1", b"msf1", b"avif")


class ImageError(ValueError):
    pass


def _pil():
    from PIL import Image, ImageOps
    Image.MAX_IMAGE_PIXELS = MAX_PIXELS
    try:
        import pillow_heif
        pillow_heif.register_heif_opener()
    except Exception:  # 沒裝也能處理其他格式
        pass
    return Image, ImageOps


def sniff(b: bytes):
    """看檔頭判斷是哪種圖片；影片回 "video"；看不出來回 None。"""
    if b.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if b.startswith(b"\xff\xd8\xff"):
        return "jpeg"
    if b.startswith((b"GIF87a", b"GIF89a")):
        return "gif"
    if b[:4] == b"RIFF" and b[8:12] == b"WEBP":
        return "webp"
    if b.startswith((b"II*\x00", b"MM\x00*")):
        return "tiff"
    if b[4:8] == b"ftyp":
        return "heif" if b[8:12] in _HEIF_BRANDS else "video"
    return None


def _flat_rgb(im):
    """轉正、透明處補白底，變成一般 RGB（跟放進剪貼簿的 CF_DIB 看到的一樣）。"""
    Image, ImageOps = _pil()
    try:
        if im.getexif().get(0x0112, 1) not in (None, 1):
            im = ImageOps.exif_transpose(im)
    except Exception:
        pass
    if im.mode in ("RGBA", "LA", "PA") or (im.mode == "P" and "transparency" in im.info):
        rgba = im.convert("RGBA")
        bg = Image.new("RGBA", im.size, (255, 255, 255, 255))
        bg.alpha_composite(rgba)
        return bg.convert("RGB")
    return im.convert("RGB")


def fingerprint(im) -> dict:
    """圖片指紋：digest 比完全相同；thumb（32×32 RGB）用來認出被重新壓縮過的同一張圖。不含圖片本身。"""
    import hashlib
    Image, _ = _pil()
    rgb = _flat_rgb(im)
    thumb = rgb.resize((32, 32), Image.BOX).tobytes()
    return {"kind": "image", "w": rgb.size[0], "h": rgb.size[1],
            "digest": hashlib.sha256(rgb.tobytes()).hexdigest(), "thumb": thumb}


def fingerprint_bytes(data: bytes):
    Image, _ = _pil()
    try:
        im = Image.open(io.BytesIO(data))
        im.load()
    except Exception:
        return None
    return fingerprint(im)


def decode_for_clipboard(body: bytes) -> dict:
    """手機送來的圖片 → {"dib", "png", "jfif", "w", "h", "src"}。"""
    Image, ImageOps = _pil()
    try:
        im = Image.open(io.BytesIO(body))
        im.load()
    except Image.DecompressionBombError:
        raise ImageError("圖片太大了（超過 1 億像素）")
    except Exception:
        raise ImageError("這張圖片的格式看不懂")
    src = (im.format or "").upper()
    if getattr(im, "n_frames", 1) > 1:
        im.seek(0)                      # 動圖只取第一張
    orientation = 1
    try:
        orientation = im.getexif().get(0x0112, 1)
    except Exception:
        pass
    if orientation not in (None, 1):
        im = ImageOps.exif_transpose(im)  # 手機直拍的照片要轉正
    w, h = im.size
    has_alpha = im.mode in ("RGBA", "LA", "PA") or (im.mode == "P" and "transparency" in im.info)
    rgba = None
    if has_alpha:
        rgba = im.convert("RGBA")
        bg = Image.new("RGBA", im.size, (255, 255, 255, 255))
        bg.alpha_composite(rgba)
        rgb = bg.convert("RGB")
    else:
        rgb = im.convert("RGB")
    bio = io.BytesIO()
    rgb.save(bio, "BMP")
    dib = bio.getvalue()[14:]           # 去掉 BMP 檔頭就是 CF_DIB
    png = None
    if src == "PNG" and orientation in (None, 1):
        png = body
    elif rgba is not None:
        b2 = io.BytesIO()
        rgba.save(b2, "PNG")
        png = b2.getvalue()
    jfif = body if src == "JPEG" and orientation in (None, 1) else None
    return {"dib": dib, "png": png, "jfif": jfif, "w": w, "h": h, "src": src or "?", "fp": fingerprint(rgb)}


def clipboard_image():
    """讀電腦剪貼簿的圖片。回傳 PIL Image、"files"（剪貼簿是非圖片的檔案）或 None。"""
    Image, _ = _pil()
    from PIL import ImageGrab
    try:
        data = ImageGrab.grabclipboard()
    except Exception:
        return None
    if isinstance(data, list):          # 在檔案總管複製的檔案
        for p in data:
            if str(p).lower().endswith(IMAGE_EXTS):
                try:
                    im = Image.open(p)
                    im.load()
                    return im
                except Exception:
                    continue
        return "files" if data else None
    return data


def encode_for_phone(im):
    """PIL Image → (bytes, MIME)。截圖這類有字的用 PNG 才清楚，大張照片用 JPEG。"""
    Image, ImageOps = _pil()
    try:
        if im.getexif().get(0x0112, 1) not in (None, 1):
            im = ImageOps.exif_transpose(im)
    except Exception:
        pass
    has_alpha = im.mode in ("RGBA", "LA", "PA") or (im.mode == "P" and "transparency" in im.info)
    bio = io.BytesIO()
    if not has_alpha and im.size[0] * im.size[1] > PHONE_JPEG_OVER:
        im.convert("RGB").save(bio, "JPEG", quality=90)
        return bio.getvalue(), "image/jpeg"
    im.save(bio, "PNG") if im.mode in ("RGB", "RGBA", "L", "LA", "P") else im.convert("RGBA").save(bio, "PNG")
    return bio.getvalue(), "image/png"
