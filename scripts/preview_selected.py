"""Create a contact sheet for visual review of the seven selected inputs."""
from pathlib import Path
from PIL import Image, ImageOps, ImageDraw
ROOT = Path(__file__).resolve().parents[1]
NAMES = ['apple_green','apple_red','ball_blue','eggplant_purple','lemon_yellow','orange','pngtree-pink-rectangular']
out = Image.new('RGB', (1200, 640), '#dddddd')
draw = ImageDraw.Draw(out)
for i, name in enumerate(NAMES):
    image = ImageOps.contain(Image.open(ROOT / 'data/images' / (name + '.jpg')).convert('RGB'), (290, 280))
    x, y = (i % 4) * 300, (i // 4) * 320
    out.paste(image, (x + (300-image.width)//2, y+25))
    draw.text((x+5, y+5), name, fill='black')
path = ROOT / 'results/selected_objects/contact_sheet.png'
path.parent.mkdir(parents=True, exist_ok=True)
out.save(path)
