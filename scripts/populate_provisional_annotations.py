"""Install existing automatic drafts with truthful pending-review provenance.
Never approves annotations or overwrites a different existing mask.
"""
import csv
import json
import sys
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.prepare_current_dataset import prepare
from src.data_loader import MANIFEST_COLUMNS, file_sha256, validate_raw_gt


def run():
    rows = prepare()
    planned = []
    for row in rows:
        if row['status'] == 'approved':
            continue
        source = ROOT / 'results/seven_image_checks' / row['sample_id'] / 'unreviewed_grabcut_draft.png'
        target = ROOT / 'data/ground_truth' / (row['sample_id'] + '.png')
        check = validate_raw_gt(str(source), (int(row['height']), int(row['width'])))
        if not check['ok']:
            raise ValueError(f'{source}: {check}')
        mask = cv2.imdecode(np.fromfile(source, np.uint8), cv2.IMREAD_UNCHANGED)
        if not np.any(mask) or np.all(mask):
            raise ValueError(f'Empty/full draft: {source}')
        if target.exists() and file_sha256(target) != file_sha256(source):
            raise FileExistsError(f'Refusing to replace an existing annotation: {target}')
        planned.append((row, source, target, mask))
    out = ROOT / 'results/annotation_review'
    out.mkdir(parents=True, exist_ok=True)
    for row, source, target, mask in planned:
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(source.read_bytes())
        row.update(gt_path=target.relative_to(ROOT).as_posix(), gt_sha256=file_sha256(target),
                   annotation_method='automatic_grabcut', annotation_version='grabcut_draft_v1',
                   annotator='OpenCV GrabCut; scripts/exercise_seven_images.py',
                   review_status='pending_review', status='pending_review', split='none',
                   review_note='Automatic BGR GrabCut draft; no visual or human approval. May include leaves/stems or omit target regions.',
                   exclusion_reason='Automatic annotation has not been corrected and independently reviewed.',
                   next_action='Review against original; correct target-color regions and boundary; record actual reviewer.')
        image = cv2.imdecode(np.fromfile(ROOT / row['image_path'], np.uint8), cv2.IMREAD_COLOR)
        overlay = image.copy()
        overlay[mask > 0] = (image[mask > 0] * .6 + np.array([0, 255, 0]) * .4).astype(np.uint8)
        contours, _ = cv2.findContours(mask, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)
        cv2.drawContours(overlay, contours, -1, (0, 0, 255), 2)
        cv2.imencode('.png', overlay)[1].tofile(out / (row['sample_id'] + '_overlay.png'))
    with (ROOT / 'data/dataset_manifest.csv').open('w', encoding='utf-8-sig', newline='') as f:
        writer = csv.DictWriter(f, MANIFEST_COLUMNS)
        writer.writeheader()
        writer.writerows(rows)
    prepare()
    report = {'status': 'automatic_pending_review', 'human_reviewed': False,
              'method': 'Existing BGR GrabCut drafts, computed at maximum dimension 640 then nearest-neighbor resized. No HSV prediction used.',
              'limitations': 'Whole-object extraction may disagree with target-color policy; no independent accuracy claim.',
              'annotations': [{'sample_id': row['sample_id'], 'gt_path': row['gt_path'],
                               'sha256': row['gt_sha256'], 'foreground_pixels': int(np.count_nonzero(mask))}
                              for row, _, _, mask in planned]}
    (out / 'provenance.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
    print(f'Installed {len(planned)} provisional masks; zero approvals granted.')


if __name__ == '__main__':
    run()
