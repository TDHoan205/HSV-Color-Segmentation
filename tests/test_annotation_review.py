"""Review writes must validate masks, preserve prior annotations and record actual approval."""
import csv
import io
import json

import cv2
import numpy as np
import pytest

import main
import src.annotation_review as review
from src.data_loader import MANIFEST_COLUMNS, file_sha256


@pytest.fixture
def annotation(tmp_path, monkeypatch):
    folder = tmp_path / 'data'
    (folder / 'images').mkdir(parents=True)
    (folder / 'ground_truth').mkdir()
    image = np.full((24, 32, 3), 240, np.uint8)
    mask = np.zeros((24, 32), np.uint8)
    mask[4:20, 6:26] = 255
    cv2.imwrite(str(folder / 'images/test.png'), image)
    path = folder / 'ground_truth/test.png'
    cv2.imwrite(str(path), mask)
    row = dict.fromkeys(MANIFEST_COLUMNS, '')
    row.update(sample_id='test', image_id='test', image_path='data/images/test.png',
               gt_path='data/ground_truth/test.png', width=32, height=24,
               gt_sha256=file_sha256(path), annotation_method='automatic_grabcut',
               review_status='pending_review', target_color_id='red')
    with (folder / 'dataset_manifest.csv').open('w', encoding='utf-8-sig', newline='') as f:
        w=csv.DictWriter(f, MANIFEST_COLUMNS);w.writeheader();w.writerow(row)
    monkeypatch.setattr(review, 'ROOT', tmp_path)
    import scripts.prepare_current_dataset as preparation
    monkeypatch.setattr(preparation, 'prepare', lambda: None)
    return main.app.test_client(), tmp_path, row, mask


def payload(row, mask, **kwargs):
    result=dict(mask=(io.BytesIO(cv2.imencode('.png', mask)[1].tobytes()), 'mask.png'),
                reviewer='Test reviewer', note='Boundary inspected in test fixture',
                base_sha256=row['gt_sha256'], approve='true', confirmed='true')
    result.update(kwargs)
    return result


def test_review_requires_explicit_confirmation(annotation):
    client, root, row, mask = annotation
    before=(root/row['gt_path']).read_bytes()
    response=client.post('/api/annotations/test', data=payload(row, mask, confirmed='false'))
    assert response.status_code == 400
    assert (root/row['gt_path']).read_bytes() == before


def test_review_rejects_stale_version_and_wrong_shape(annotation):
    client, root, row, mask = annotation
    assert client.post('/api/annotations/test', data=payload(row,mask,base_sha256='stale')).status_code==409
    assert client.post('/api/annotations/test', data=payload(row,mask[:10])).status_code==400
    assert client.get('/api/annotations/missing/original').status_code==404


def test_review_saves_backup_and_approval_record(annotation):
    client, root, row, mask = annotation
    mask[4,6] = 0
    response=client.post('/api/annotations/test', data=payload(row,mask))
    assert response.status_code==200, response.get_json()
    saved=review.rows()[0]
    assert saved['status']=='approved' and saved['annotation_method']=='assisted_raster'
    assert saved['split']=='tuning' and saved['gt_sha256']==file_sha256(root/row['gt_path'])
    backups=list((root/'results/annotation_review/backups').glob('*.png'))
    assert len(backups)==1 and file_sha256(backups[0])==row['gt_sha256']
    audit=json.loads((root/'results/annotation_review/review_log.jsonl').read_text())
    assert audit['approved'] is True and audit['reviewer']=='Test reviewer'
    assert client.get('/review').status_code==200
    assert client.get('/api/annotations/test/mask').status_code==200
