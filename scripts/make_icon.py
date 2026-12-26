from pathlib import Path

from PIL import Image, ImageDraw

image = Image.new("RGBA", (256, 256))
draw = ImageDraw.Draw(image)
draw.rounded_rectangle((14, 14, 242, 242), radius=52, fill="#33265c")
draw.rounded_rectangle((51, 51, 205, 205), radius=26, outline="#a38cf4", width=9)
draw.polygon(
    [(128, 62), (145, 110), (194, 128), (145, 146), (128, 194), (110, 146), (62, 128), (110, 110)],
    fill="#eee7ff",
)
target = Path(__file__).resolve().parents[1] / "resources" / "studio.ico"
target.parent.mkdir(exist_ok=True)
image.save(target, sizes=[(16, 16), (32, 32), (48, 48), (128, 128), (256, 256)])
