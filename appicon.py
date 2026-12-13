"""程式圖示：系統匣和手機網頁版（加到主畫面）共用同一張。只用 Pillow 畫，不帶圖檔。"""
import io

STATE_COLORS = {"up": "#3FA36F", "connecting": "#E0A030", "down": "#D9443A"}


def draw(size: int = 64, state: str = None):
    """回傳 RGBA 的 PIL Image。state 給 up/connecting/down 時右下角加狀態點（系統匣用）。"""
    from PIL import Image, ImageDraw
    s = 256
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    pad = 8 if state else 0
    d.rounded_rectangle((pad, pad, s - pad, s - pad), radius=64 if state else 56, fill="#8F4A24")
    # 手機
    d.rounded_rectangle((52, 58, 120, 186), radius=16, outline="#FFFDF9", width=14)
    d.line((76, 162, 96, 162), fill="#FFFDF9", width=12)
    # 箭頭
    d.line((140, 122, 200, 122), fill="#F4E4CA", width=15)
    d.line((178, 98, 202, 122), fill="#F4E4CA", width=15)
    d.line((178, 146, 202, 122), fill="#F4E4CA", width=15)
    if state:
        color = STATE_COLORS.get(state, STATE_COLORS["connecting"])
        d.ellipse((160, 160, 248, 248), fill=color, outline="#FFFDF9", width=12)
    return img.resize((size, size), Image.LANCZOS)


def png_bytes(size: int) -> bytes:
    """不透明背景的 PNG，給手機主畫面圖示用（iOS 會把透明處填黑）。"""
    from PIL import Image
    icon = draw(size)
    bg = Image.new("RGBA", icon.size, "#8F4A24")
    bg.alpha_composite(icon)
    buf = io.BytesIO()
    bg.convert("RGB").save(buf, "PNG", optimize=True)
    return buf.getvalue()
