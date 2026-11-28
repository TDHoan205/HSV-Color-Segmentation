"""Convert a manually drawn RGB binary mask to strict one-channel PNG.
Usage: python scripts/import_annotation.py --image apple_red --mask path/to/draft.png --annotator NAME
Outputs a draft, never automatically approves it.
"""
import argparse
import sys
from pathlib import Path
import cv2
import numpy as np
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src.data_loader import load_manifest
from scripts.prepare_current_dataset import prepare
import csv

if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--image', required=True, help='Image ID (filename without extension)')
    p.add_argument('--mask', required=True)
    p.add_argument('--annotator', required=True)
    p.add_argument('--replace-provisional', action='store_true',
                   help='Back up and replace an automatic pending-review mask with a manually drawn mask')
    args = p.parse_args()
    header, rows = load_manifest(str(ROOT / 'data/dataset_manifest.csv'))
    row = next(r for r in rows if r['image_id'] == args.image)
    mask = cv2.imdecode(np.fromfile(args.mask, np.uint8), cv2.IMREAD_UNCHANGED)
    if mask is None:
        raise ValueError('Cannot decode mask')
    if mask.ndim == 3:
        if mask.shape[2] == 4 and not np.all(mask[:, :, 3] == 255):
            raise ValueError('Transparent pixels are not supported')
        if not (np.array_equal(mask[:, :, 0], mask[:, :, 1]) and np.array_equal(mask[:, :, 1], mask[:, :, 2])):
            raise ValueError('Mask must have identical grayscale channels')
        mask = mask[:, :, 0]
    if mask.dtype != np.uint8 or mask.shape != (int(row['height']), int(row['width'])) or not set(np.unique(mask)) <= {0, 255} or not np.any(mask):
        raise ValueError('Mask must be nonempty binary uint8, original dimensions; no resizing or thresholding')
    path = ROOT / 'data/ground_truth' / (args.image + '.png')
    if path.exists():
        if not (args.replace_provisional and row['annotation_method'] == 'automatic_grabcut'
                and row['review_status'] == 'pending_review'):
            raise FileExistsError(f'Review existing annotation first: {path}; use --replace-provisional only for automatic pending-review drafts')
        from src.data_loader import file_sha256
        backup = ROOT / 'results/annotation_review/backups' / (args.image + '_' + file_sha256(path) + '.png')
        backup.parent.mkdir(parents=True, exist_ok=True)
        backup.write_bytes(path.read_bytes())
    path.parent.mkdir(parents=True, exist_ok=True)
    cv2.imencode('.png', mask)[1].tofile(path)
    row.update(annotation_method='manual_polygon', annotation_version='v1', annotator=args.annotator,
               review_status='pending_review', status='pending_annotation',
               review_note='Manually drawn mask imported; visual review still pending.',
               exclusion_reason='Manual annotation awaits review.',
               next_action='Review boundary and target-color policy before approval.')
    with (ROOT / 'data/dataset_manifest.csv').open('w', encoding='utf-8-sig', newline='') as f:
        w=csv.DictWriter(f,header);w.writeheader();w.writerows(rows)
    prepare()
