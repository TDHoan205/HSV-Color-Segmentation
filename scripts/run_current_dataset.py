"""Run three HSV settings and all stages on the current image inventory.
No annotation is generated. Metrics require reviewed independent GT in the manifest.
"""
import argparse
import csv
import io
import json
import sys
import zipfile
from pathlib import Path
import cv2
import numpy as np
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts.prepare_current_dataset import prepare
import main as app
from src.hsv_segment import get_color_preset
from src.evaluation import SegmentationEvaluator


def configurations(color):
    p = get_color_preset(color)
    for name, delta in [('narrow', -4), ('medium', 0), ('wide', 4)]:
        # Hue intervals expand/shrink; S/V lower limits change simultaneously.
        ranges = []
        for lo, hi in p['hue_ranges']:
            a, b = max(0, lo-delta), min(179, hi+delta)
            if a > b:
                a = b = (lo+hi)//2
            ranges.append([a, b])
        yield name, {'mode': p['mode'], 'hue_ranges': ranges,
                     'saturation': [max(0, min(p['saturation'][1], p['saturation'][0]-delta*5)), p['saturation'][1]],
                     'value': [max(0, min(p['value'][1], p['value'][0]-delta*5)), p['value'][1]]}


def run(include_provisional=False):
    rows = prepare()
    output = ROOT / ('results/provisional_dataset' if include_provisional else 'results/current_dataset')
    output.mkdir(parents=True, exist_ok=True)
    results, checks = [], []
    pipeline = app.validate_fixed_pipeline(None)
    client = app.app.test_client()
    for row in rows:
        if not row['target_color_id']:
            raise ValueError(f"Set target_color_id for {row['sample_id']}")
        image_path = ROOT / row['image_path']
        image = cv2.imdecode(np.fromfile(image_path, np.uint8), cv2.IMREAD_COLOR)
        hsv = cv2.cvtColor(image, cv2.COLOR_BGR2HSV)
        gt = None
        reviewed = row['status'] == 'approved' and row['review_status'] == 'approved'
        provisional = (include_provisional and row['status'] == 'pending_review'
                       and row['annotation_method'] == 'automatic_grabcut')
        if reviewed or provisional:
            gt = app.read_strict_gt((ROOT / row['gt_path']).read_bytes(), image.shape[:2])
        configs = list(configurations(row['target_color_id']))
        for name, cfg in configs:
            folder = output / row['sample_id'] / name
            folder.mkdir(parents=True, exist_ok=True)
            masks = app.run_pipeline_for_config(hsv, cfg, pipeline)
            (folder / 'config.json').write_text(json.dumps({'hsv': cfg, 'pipeline': pipeline}, indent=2), encoding='utf-8')
            for stage, mask in zip(('raw', 'median', 'morph'), masks):
                cv2.imencode('.png', mask)[1].tofile(folder / f'mask_{stage}.png')
                result = dict(sample_id=row['sample_id'], target_color_id=row['target_color_id'],
                              configuration=name, stage=stage, selected_pixels=int(np.count_nonzero(mask)),
                              pixel_accuracy=None, iou=None, FP=None, FN=None,
                              evaluation_status='no_reviewed_ground_truth')
                if gt is not None:
                    result.update(SegmentationEvaluator.compute_metrics(mask, gt))
                    result['evaluation_status'] = ('evaluated' if reviewed else 'provisional_grabcut_agreement_only')
                results.append(result)
            segmented = cv2.bitwise_and(image, image, mask=masks[-1])
            cv2.imencode('.png', segmented)[1].tofile(folder / 'segmented.png')
        # Exercise real application routes on each original input.
        response = client.post('/api/upload', data={'image': (io.BytesIO(image_path.read_bytes()), image_path.name)}, content_type='multipart/form-data')
        assert response.status_code == 200, response.get_json()
        sid = response.get_json()['session_id']
        response = client.post('/api/process', json={'session_id': sid, 'color_id': row['target_color_id']})
        assert response.status_code == 200 and response.get_json()['segmented']
        response = client.post('/api/export-results', json={'session_id': sid})
        assert response.status_code == 200
        with zipfile.ZipFile(io.BytesIO(response.data)) as z:
            assert 'segmented.png' in z.namelist()
        for stage in ('raw', 'median', 'morph'):
            assert client.post('/api/download-mask', json={'session_id': sid, 'mask_type': stage}).status_code == 200
        assert client.post('/api/compare-hsv', json={'session_id': sid, 'target_color_id': row['target_color_id'],
            'configurations': [{'config_id': name, 'name': name, 'hsv': cfg} for name, cfg in configs],
            'evaluation_stage': 'morph'}).status_code == 200
        app.drop_session(sid)
        checks.append({'image': image_path.name, 'upload_process_compare_download_export': 'passed'})
        print(f"OK {image_path.name}", flush=True)
    (output / 'results.json').write_text(json.dumps({'annotation_warning': 'Provisional scores are agreement with unreviewed automatic masks, not validated accuracy.' if include_provisional else None,
        'scope': 'Exploratory comparison; H/S/V change simultaneously; no held-out generalization claim.',
        'pipeline': pipeline, 'results': results, 'api_checks': checks}, indent=2), encoding='utf-8')
    fields = sorted(set().union(*(r.keys() for r in results)))
    with (output / 'metrics.csv').open('w', encoding='utf-8-sig', newline='') as f:
        w = csv.DictWriter(f, fields); w.writeheader(); w.writerows(results)
    print(f'{len(rows)} images, {len(results)} stage results; output: {output}')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--include-provisional', action='store_true',
                        help='Write unreviewed automatic-mask agreement to results/provisional_dataset.')
    run(parser.parse_args().include_provisional)
