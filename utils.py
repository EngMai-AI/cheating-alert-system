import os, re, subprocess, sys
from PIL import Image, ImageDraw
import config


def slugify(text: str) -> str:
    return re.sub(r"[^a-zA-Z0-9]+", "_", text).strip("_").lower()


def open_with_system(path):
    try:
        if sys.platform.startswith("win"):
            os.startfile(str(path))  # type: ignore[attr-defined]
        elif sys.platform == "darwin":
            subprocess.Popen(["open", str(path)])
        else:
            subprocess.Popen(["xdg-open", str(path)])
    except Exception as e:
        print("Cannot open file:", e)


def ensure_icon():
    """Generate the app icon (an alert 'eye') the first time the app runs."""
    config.ASSETS_DIR.mkdir(exist_ok=True)
    png, ico = config.ASSETS_DIR / "icon.png", config.ASSETS_DIR / "icon.ico"
    if png.exists() and ico.exists():
        return png, ico
    s = 256
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((8, 8, 248, 248), radius=52, fill=(15, 23, 42, 255))
    d.ellipse((28, 78, 228, 178), fill=(255, 255, 255, 255))
    d.ellipse((88, 88, 168, 168), fill=(220, 38, 38, 255))
    d.ellipse((108, 108, 148, 148), fill=(15, 23, 42, 255))
    d.ellipse((116, 112, 128, 124), fill=(255, 255, 255, 255))
    d.ellipse((172, 18, 238, 84), fill=(239, 68, 68, 255))
    d.rectangle((200, 30, 210, 56), fill="white")
    d.ellipse((199, 62, 211, 74), fill="white")
    img.save(png)
    img.save(ico, sizes=[(16, 16), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    return png, ico
