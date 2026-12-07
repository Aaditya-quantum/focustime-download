"""Build the FocusTime red-black Windows icon from a few lightweight shapes."""
from PIL import Image, ImageDraw


SIZE = 256
canvas = Image.new("RGBA", (SIZE, SIZE), (11, 10, 13, 255))

# A soft dark base gives the mark depth while keeping the site's near-black backdrop.
draw = ImageDraw.Draw(canvas)
draw.ellipse((34, 183, 222, 232), fill=(0, 0, 0, 110))

# Gotham signal rings frame the FocusTime F, shared with the desktop and website logo.
draw.ellipse((38, 38, 218, 218), fill=(23, 20, 26), outline=(86, 48, 58), width=9)
draw.ellipse((55, 55, 201, 201), fill=(37, 18, 24), outline=(255, 64, 83), width=8)
draw.polygon(((91, 82), (172, 82), (172, 104), (117, 104), (117, 124),
              (161, 124), (161, 146), (117, 146), (117, 179), (91, 179)),
             fill=(255, 190, 194))

canvas.save("FocusTime.png")
canvas.save("FocusTime.ico", format="ICO", sizes=((16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)))
