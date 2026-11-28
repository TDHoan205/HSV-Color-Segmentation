"""Integration checks for all-stage evaluation and the current inventory."""
import io
from pathlib import Path
import cv2
import numpy as np
import main
from src.data_loader import validate_manifest

ROOT = Path(__file__).resolve().parents[1]


def test_current_manifest():
    report = validate_manifest(str(ROOT / 'data/dataset_manifest.csv'), str(ROOT))
    assert report['ok'], report['errors']
    assert report['counts']['rows'] == len(list((ROOT / 'data/images').glob('*.jpg')))


def test_all_stage_evaluation():
    client = main.app.test_client()
    image = np.zeros((80, 80, 3), np.uint8)
    image[20:60, 20:60] = (0, 0, 255)
    gt = np.zeros((80, 80), np.uint8)
    gt[20:60, 20:60] = 255
    encoded = cv2.imencode('.png', image)[1].tobytes()
    response = client.post('/api/upload', data={'image': (io.BytesIO(encoded), 'fixture.png')})
    assert response.status_code == 200
    sid = response.get_json()['session_id']
    try:
        processed = client.post('/api/process', json={'session_id': sid, 'color_id': 'red'})
        assert processed.status_code == 200
        assert processed.get_json()['segmented'].startswith('data:image/')
        response = client.post('/api/evaluate', data={'session_id': sid,
            'ground_truth': (io.BytesIO(cv2.imencode('.png', gt)[1].tobytes()), 'gt.png')})
        assert response.status_code == 200
        data = response.get_json()
        assert set(data['stage_metrics']) == {'raw', 'median', 'morph'}
        assert data['stage_metrics']['raw']['iou'] == 1.0
        assert data['metrics'] == data['stage_metrics']['morph']
        assert client.get('/annotate').status_code == 200
    finally:
        main.drop_session(sid)
