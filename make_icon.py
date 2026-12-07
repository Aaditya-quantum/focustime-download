"""Build the FocusTime red-black Windows icon from a few lightweight shapes."""
from PIL import Image, ImageDraw


SIZE = 256
canvas = Image.new("RGBA", (SIZE, SIZE), (11, 10, 13, 255))

# A soft dark base gives the mark depth while keeping the site's near-black backdrop.
draw = ImageDraw.Draw(canvas)
draw.ellipse((34, 183, 222, 232), fill=(0, 0, 0, 110))

# A rounded crimson tile echoes the angled FocusTime mark used on the website.
tile = Image.new("RGBA", (150, 150), (0, 0, 0, 0))
mask = Image.new("L", tile.size, 0)
ImageDraw.Draw(mask).rounded_rectangle((8, 8, 142, 142), radius=35, fill=255)
pixels = tile.load()
for y in range(tile.height):
    for x in range(tile.width):
        blend = y / (tile.height - 1)
        pixels[x, y] = (255, int(64 + 42 * blend), int(83 + 12 * blend), 255)
tile.putalpha(mask)
tile = tile.rotate(-12, resample=Image.Resampling.BICUBIC, expand=False)
canvas.alpha_composite(tile, (53, 43))

# A darker lower facet adds a small 3D highlight without adding image dependencies.
mark = ImageDraw.Draw(canvas)
mark.polygon(((82, 144), (193, 119), (183, 171), (98, 196)), fill=(177, 24, 47, 230))
mark.polygon(((104, 87), (159, 75), (168, 91), (113, 105)), fill=(255, 190, 194, 235))

canvas.save("FocusTime.png")
canvas.save("FocusTime.ico", format="ICO", sizes=((16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)))
