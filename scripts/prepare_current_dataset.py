"""Inventory current images without inventing annotation or provenance.
Run after adding/removing images. Existing annotation declarations are preserved.
"""
import csv
import json
import sys
from pathlib import Path
import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src.data_loader import MANIFEST_COLUMNS, file_sha256, validate_raw_gt

COLORS = {'apple_green': 'green', 'apple_red': 'red', 'ball_blue': 'blue',
          'eggplant_purple': 'purple', 'lemon_yellow': 'yellow', 'orange': 'orange',
          'pngtree-pink-rectangular': 'red_purple'}


def prepare():
    manifest = ROOT / 'data/dataset_manifest.csv'
    previous = {}
    if manifest.exists():
        with manifest.open(encoding='utf-8-sig', newline='') as f:
            previous = {r['image_path']: r for r in csv.DictReader(f)}
    rows = []
    for image_path in sorted((ROOT / 'data/images').iterdir()):
        if image_path.suffix.lower() not in {'.jpg', '.jpeg', '.png', '.bmp', '.tiff'}:
            continue
        image = cv2.imdecode(np.fromfile(image_path, np.uint8), cv2.IMREAD_COLOR)
        if image is None:
            raise ValueError(f'Cannot decode {image_path.name}')
        rel = image_path.relative_to(ROOT).as_posix()
        row = dict.fromkeys(MANIFEST_COLUMNS, '')
        row.update(previous.get(rel, {}))
        row.update(schema_version='dataset_manifest_v1', sample_id=image_path.stem,
                   image_id=image_path.stem, image_path=rel,
                   width=image.shape[1], height=image.shape[0], image_sha256=file_sha256(image_path))
        row['target_color_id'] = row['target_color_id'] or COLORS.get(image_path.stem, '')
        row['data_type'] = row['data_type'] or 'unknown'
        row['source_id'] = row['source_id'] or 'user_selected_unverified'
        row['license_status'] = row['license_status'] or 'unknown'
        row['group_id'] = row['group_id'] or image_path.stem
        gt = ROOT / 'data/ground_truth' / (image_path.stem + '.png')
        row['gt_path'] = gt.relative_to(ROOT).as_posix() if gt.exists() else ''
        row['gt_sha256'] = file_sha256(gt) if gt.exists() else ''
        independent = (row['annotation_method'] in {'manual_polygon', 'manual_raster', 'assisted_raster'}
                       and row['annotator'] and row['review_status'] == 'approved')
        valid = gt.exists() and validate_raw_gt(str(gt), image.shape[:2])['ok']
        provisional = (valid and row['annotation_method'] in {'automatic_grabcut', 'assisted_raster'}
                       and row['review_status'] == 'pending_review')
        if provisional:
            row.update(status='pending_review', split='none',
                       exclusion_reason='Automatic annotation has not been corrected and independently reviewed.',
                       next_action='Review original and overlay; correct target-color regions and boundary; record actual reviewer.')
        elif not (independent and valid and row['status'] == 'approved'):
            row.update(status='pending_annotation', split='none',
                       review_status=row['review_status'] or 'not_started',
                       exclusion_reason='Independent reviewed annotation is missing or invalid.',
                       next_action='Confirm target color; draw and review GT from original image; document source.',
                       review_note=row['review_note'] or 'Target color suggested by filename; verify visually.')
        rows.append(row)
    with manifest.open('w', encoding='utf-8-sig', newline='') as f:
        writer = csv.DictWriter(f, MANIFEST_COLUMNS)
        writer.writeheader()
        writer.writerows(rows)
    fields = ['image_id', 'image_file', 'gt_file', 'width', 'height', 'target_color',
              'data_type', 'annotation_status', 'scenario', 'lighting', 'background', 'note']
    with (ROOT / 'data/metadata.csv').open('w', encoding='utf-8-sig', newline='') as f:
        writer = csv.DictWriter(f, fields)
        writer.writeheader()
        for r in rows:
            writer.writerow(dict(image_id=r['image_id'], image_file=r['image_path'], gt_file=r['gt_path'],
                                 width=r['width'], height=r['height'], target_color=r['target_color_id'],
                                 data_type=r['data_type'], annotation_status=r['status'], scenario=r['scenario'],
                                 lighting=r['lighting'], background=r['background'], note=r['review_note']))
    source_path = ROOT / 'data/dataset_sources.json'
    if not source_path.exists():
        source_path.write_text(json.dumps({'schema_version': 'dataset_sources_v1', 'sources': [{
            'source_id': 'user_selected_unverified', 'data_type': 'unknown',
            'origin': 'Files selected by user; original URLs and authors not supplied.',
            'license_status': 'unknown', 'usable_for_real_final_test': False
        }]}, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps({'images': len(rows), 'approved': sum(r['status'] == 'approved' for r in rows)}))
    return rows


if __name__ == '__main__':
    prepare()
