"""Local annotation review for the current manifest; never reads HSV predictions."""
import csv
import io
import json
import threading
from datetime import datetime, timezone
from pathlib import Path

import cv2
import numpy as np
from flask import Blueprint, jsonify, render_template, request, send_file

from src.data_loader import MANIFEST_COLUMNS, file_sha256

ROOT = Path(__file__).resolve().parents[1]
review = Blueprint('annotation_review', __name__)
lock = threading.RLock()


def rows():
    with (ROOT / 'data/dataset_manifest.csv').open(encoding='utf-8-sig', newline='') as f:
        return list(csv.DictReader(f))


def sample(sample_id):
    row = next((r for r in rows() if r['sample_id'] == sample_id), None)
    if row is None:
        raise ValueError('Unknown image ID')
    return row


@review.get('/review')
def page():
    return render_template('review.html')


@review.get('/api/annotations')
def inventory():
    return jsonify([{'id': r['sample_id'], 'color': r['target_color_id'],
                     'status': r['review_status'], 'method': r['annotation_method'],
                     'width': int(r['width']), 'height': int(r['height']),
                     'sha256': r['gt_sha256']} for r in rows()])


@review.get('/api/annotations/<sample_id>/<kind>')
def asset(sample_id, kind):
    try:
        row = sample(sample_id)
        if kind not in {'original', 'mask'}:
            raise ValueError('Unknown asset')
        path = ROOT / row['image_path' if kind == 'original' else 'gt_path']
        if not path.is_file():
            raise ValueError('Asset missing')
        if kind == 'original':
            image = cv2.imdecode(np.fromfile(path, np.uint8), cv2.IMREAD_COLOR)
            return send_file(io.BytesIO(cv2.imencode('.png', image)[1].tobytes()), mimetype='image/png')
        return send_file(path, mimetype='image/png', max_age=0)
    except ValueError as exc:
        return jsonify(error=str(exc)), 404


@review.post('/api/annotations/<sample_id>')
def save(sample_id):
    try:
        with lock:
            records = rows()
            row = next((r for r in records if r['sample_id'] == sample_id), None)
            if row is None:
                raise ValueError('Unknown image ID')
            reviewer = request.form.get('reviewer', '').strip()
            note = request.form.get('note', '').strip()
            approved = request.form.get('approve') == 'true'
            if not reviewer or not note:
                raise ValueError('Enter reviewer name and an actual review note')
            if approved and request.form.get('confirmed') != 'true':
                raise ValueError('Confirm that you inspected the original and corrected mask')
            if request.form.get('base_sha256') != row['gt_sha256']:
                return jsonify(error='Annotation changed; reload before saving'), 409
            uploaded = request.files.get('mask')
            if uploaded is None:
                raise ValueError('Mask missing')
            raw = uploaded.read(20 * 1024 * 1024 + 1)
            if len(raw) > 20 * 1024 * 1024 or not raw.startswith(b'\x89PNG\r\n\x1a\n'):
                raise ValueError('Expected PNG under 20 MiB')
            mask = cv2.imdecode(np.frombuffer(raw, np.uint8), cv2.IMREAD_UNCHANGED)
            if mask is None or mask.dtype != np.uint8:
                raise ValueError('Expected uint8 PNG')
            if mask.ndim == 3:
                if mask.shape[2] not in {3, 4} or not (np.array_equal(mask[:,:,0], mask[:,:,1]) and np.array_equal(mask[:,:,1], mask[:,:,2])):
                    raise ValueError('Expected identical grayscale channels')
                if mask.shape[2] == 4 and not np.all(mask[:,:,3] == 255):
                    raise ValueError('Transparent mask is invalid')
                mask = mask[:,:,0]
            if mask.shape != (int(row['height']), int(row['width'])) or not set(np.unique(mask)) <= {0,255} or not np.any(mask) or np.all(mask):
                raise ValueError('Expected nonempty binary mask at original dimensions')
            path = ROOT / row['gt_path']
            previous_hash = file_sha256(path)
            if previous_hash != row['gt_sha256']:
                return jsonify(error='Mask changed on disk; reload manifest first'), 409
            backup = ROOT / 'results/annotation_review/backups' / f'{sample_id}_{previous_hash}.png'
            backup.parent.mkdir(parents=True, exist_ok=True)
            backup.write_bytes(path.read_bytes())
            encoded = cv2.imencode('.png', mask)[1].tobytes()
            path.write_bytes(encoded)
            now = datetime.now(timezone.utc).isoformat()
            row.update(gt_sha256=file_sha256(path), annotation_method='assisted_raster',
                       annotation_version=now, annotator=reviewer,
                       review_status='approved' if approved else 'pending_review',
                       status='approved' if approved else 'pending_review',
                       split='tuning' if approved else 'none', review_note=note,
                       exclusion_reason='' if approved else 'Edited annotation awaits review.',
                       next_action='' if approved else 'Inspect and approve corrected mask.')
            with (ROOT / 'data/dataset_manifest.csv').open('w', encoding='utf-8-sig', newline='') as f:
                writer = csv.DictWriter(f, MANIFEST_COLUMNS)
                writer.writeheader()
                writer.writerows(records)
            audit = dict(sample_id=sample_id, timestamp=now, reviewer=reviewer, note=note,
                         approved=approved, previous_sha256=previous_hash, sha256=row['gt_sha256'],
                         method='GrabCut-assisted raster; reviewer declaration from local UI')
            with (ROOT / 'results/annotation_review/review_log.jsonl').open('a', encoding='utf-8') as f:
                f.write(json.dumps(audit, ensure_ascii=False) + '\n')
            from scripts.prepare_current_dataset import prepare
            prepare()
            return jsonify(status=row['review_status'], sha256=row['gt_sha256'])
    except ValueError as exc:
        return jsonify(error=str(exc)), 400
