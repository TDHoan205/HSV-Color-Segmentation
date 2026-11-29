"""Build original/label overlays for visual inspection, without HSV predictions."""
import csv
from pathlib import Path
import cv2
import numpy as np
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]

def main():
    out = ROOT / 'results/color_label_review'
    out.mkdir(parents=True, exist_ok=True)
    with (ROOT / 'data/dataset_manifest.csv').open(encoding='utf-8-sig') as f:
        rows = list(csv.DictReader(f))
    sheet = Image.new('RGB', (1200, 300 * len(rows)), 'white')
    draw = ImageDraw.Draw(sheet)
    for i, row in enumerate(rows):
        img = cv2.imdecode(np.fromfile(ROOT / row['image_path'], np.uint8), cv2.IMREAD_COLOR)
        gt = cv2.imdecode(np.fromfile(ROOT / row['gt_path'], np.uint8), cv2.IMREAD_GRAYSCALE)
        overlay = img.copy()
        overlay[gt > 0] = (overlay[gt > 0] * .55 + np.array([0, 255, 0]) * .45).astype(np.uint8)
        for j, array in enumerate((img, cv2.cvtColor(gt, cv2.COLOR_GRAY2BGR), overlay)):
            tile = Image.fromarray(cv2.cvtColor(array, cv2.COLOR_BGR2RGB))
            tile.thumbnail((390, 265))
            sheet.paste(tile, (j * 400 + (400-tile.width)//2, i*300 + 30))
        draw.text((10, i*300+5), row['sample_id'] + ' | original / draft mask / overlay', fill='black')
    sheet.save(out / 'original_labels.png')

if __name__ == '__main__':
    main()
