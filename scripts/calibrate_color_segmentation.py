"""Reproducible exploratory calibration. Never promotes automatic labels to approved.
Real-image scores mean draft agreement only. Synthetic holdout labels are geometric,
independent of predictions; they do not establish real-image generalization.
"""
import csv
import hashlib
import json
import sys
from pathlib import Path
import cv2
import numpy as np
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src.hsv_segment import HSVSegmenter, build_hsv_config
from src.evaluation import SegmentationEvaluator as E
from src.median_filter import apply_median_filter

CENTERS = {'red': 0, 'green': 60, 'blue': 112, 'purple': 148,
           'yellow': 30, 'orange': 19, 'red_purple': 163}
OUT = ROOT / 'results/color_calibration'

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def pipeline(hsv, cfg):
    raw = HSVSegmenter(cfg).create_mask(hsv)
    median = apply_median_filter(raw, 5)
    final = cv2.morphologyEx(median, cv2.MORPH_CLOSE,
                            cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5)))
    return raw, median, final

def candidates(color):
    base = build_hsv_config(color)
    yield 'baseline', base
    # Fixed search space declared before holdout generation/evaluation.
    for delta in (-4, 0, 4, 8):
        for s in (30, 60, 100):
            for v in (30, 60, 100):
                cfg = dict(base, hue_ranges=[[max(0, a-delta), min(179, b+delta)]
                           for a,b in base['hue_ranges']], saturation=[s,255], value=[v,255])
                cfg['hue_ranges'] = [[min(a,b),max(a,b)] for a,b in cfg['hue_ranges']]
                yield f'h{delta}_s{s}_v{v}', cfg

def synthetic(color, seed):
    rng = np.random.default_rng(seed)
    h, w = 192, 256
    yy, xx = np.mgrid[:h,:w]
    cx, cy = int(rng.integers(95,160)), int(rng.integers(70,120))
    gt = (((xx-cx)/65)**2 + ((yy-cy)/48)**2 < 1)
    hsv = np.zeros((h,w,3), np.uint8)
    hsv[:] = [0,0,235]
    # Background colored distractor is at least 35 Hue units from the target.
    distract = (xx < 50) & (yy > 125)
    hsv[distract] = [(CENTERS[color]+55)%180,180,180]
    n = int(gt.sum())
    hsv[gt,0] = (CENTERS[color] + rng.integers(-3,4,n)) % 180
    hsv[gt,1] = rng.integers(70,240,n)
    hsv[gt,2] = rng.integers(55,240,n)
    # Geometric GT remains unchanged by sparse sensor-like color noise.
    noisy = rng.random((h,w)) < .003
    hsv[noisy] = np.column_stack((rng.integers(0,180,noisy.sum()),
                                 rng.integers(0,256,noisy.sum()),rng.integers(0,256,noisy.sum())))
    bgr = cv2.cvtColor(hsv,cv2.COLOR_HSV2BGR)
    return bgr, cv2.cvtColor(bgr,cv2.COLOR_BGR2HSV), gt.astype(np.uint8)*255

def save(path, image):
    path.parent.mkdir(parents=True, exist_ok=True)
    cv2.imencode('.png',image)[1].tofile(path)

def main():
    OUT.mkdir(parents=True,exist_ok=True)
    with (ROOT/'data/dataset_manifest.csv').open(encoding='utf-8-sig') as f:
        rows = list(csv.DictReader(f))
    audit, real_scores, selected, synthetic_selected = [], [], {}, {}
    for row in rows:
        sid, color = row['sample_id'], row['target_color_id']
        image = cv2.imdecode(np.fromfile(ROOT/row['image_path'],np.uint8),cv2.IMREAD_COLOR)
        gt = cv2.imdecode(np.fromfile(ROOT/row['gt_path'],np.uint8),cv2.IMREAD_UNCHANGED)
        valid = gt is not None and gt.ndim == 2 and gt.shape == image.shape[:2] and gt.dtype == np.uint8 and set(np.unique(gt)) <= {0,255}
        audit.append({'sample_id':sid,'valid_binary_dimensions':bool(valid),
                      'annotation_status':row['review_status'],'image_sha256':digest(ROOT/row['image_path']),
                      'gt_sha256':digest(ROOT/row['gt_path']),
                      'visual_review':'not_confirmed','split':row['split']})
        if not valid:
            raise ValueError(f'Invalid mask: {sid}')
        # Select at native resolution: no resizing of reference labels.
        hsv = cv2.cvtColor(image,cv2.COLOR_BGR2HSV)
        best_score = -1
        for name,cfg in candidates(color):
            masks = pipeline(hsv,cfg)
            score = E.compute_metrics(masks[-1],gt)
            real_scores.append(dict(sample_id=sid,configuration=name,stage='morph',
                                    evaluation='unreviewed_grabcut_agreement_only',**score))
            if score['iou'] > best_score:
                best_score = score['iou']
                selected[color] = {'configuration':name,'hsv':cfg,'draft_agreement_iou':best_score,
                                   'verified':False,'selection_sample':sid}
        for label,cfg in [('baseline',build_hsv_config(color)),('exploratory',selected[color]['hsv'])]:
            for stage,mask in zip(('raw','median','morph'),pipeline(hsv,cfg)):
                save(OUT/'real'/sid/label/f'{stage}.png',mask)
                real_scores.append(dict(sample_id=sid,configuration=label,stage=stage,
                                         evaluation='unreviewed_grabcut_agreement_only',**E.compute_metrics(mask,gt)))
        # Synthetic selection uses its own training set, never the holdout.
        training = [synthetic(color,100+i)[1:] for i in range(3)]
        best = None
        for name,cfg in candidates(color):
            score = float(np.mean([E.compute_iou(pipeline(h,cfg)[-1],g) for h,g in training]))
            if best is None or score > best['training_iou']:
                best = {'configuration':name,'hsv':cfg,'training_iou':score}
        synthetic_selected[color] = best
        print(f'Calibrated {sid}: draft agreement only; synthetic training complete',flush=True)
    frozen = {'status':'EXPLORATORY_NOT_FINAL','pipeline':{'median_kernel':5,'morph_kernel':5,'kernel_shape':'ellipse','operation':'close','iterations':1},
              'real_draft_selected':selected,'synthetic_train_selected':synthetic_selected,
              'warning':'Real settings fit unreviewed GrabCut drafts. Synthetic settings fit artificial scenes. Neither is validated for real deployment.'}
    config_path = OUT/'selected_configs.json'
    config_path.write_text(json.dumps(frozen,indent=2),encoding='utf-8')
    frozen_hash = digest(config_path)
    holdout = []
    # Holdout generated only after parameter selection has been persisted.
    for color in CENTERS:
        for i in range(8):
            bgr,hsv,gt = synthetic(color,10000+i)
            sid = f'{color}_{i:02}'
            save(OUT/'synthetic_holdout'/sid/'image.png',bgr)
            save(OUT/'synthetic_holdout'/sid/'gt.png',gt)
            configs = [('baseline',build_hsv_config(color)),('synthetic_tuned',synthetic_selected[color]['hsv']),
                       ('real_draft_tuned',selected[color]['hsv'])]
            for name,cfg in configs:
                for stage,mask in zip(('raw','median','morph'),pipeline(hsv,cfg)):
                    holdout.append(dict(sample_id=sid,color=color,configuration=name,stage=stage,**E.compute_metrics(mask,gt)))
                    if stage == 'morph':
                        save(OUT/'synthetic_holdout'/sid/f'{name}.png',mask)
    assert digest(config_path) == frozen_hash, 'Parameters changed after holdout evaluation'
    summary = {}
    for name in ('baseline','synthetic_tuned','real_draft_tuned'):
        subset = [r for r in holdout if r['configuration']==name and r['stage']=='morph']
        summary[name] = {k:float(np.mean([r[k] for r in subset])) for k in ('iou','f1','precision','recall','pixel_accuracy')}
    report = {'status':'PARTIAL_REAL_VALIDATION_PENDING','label_audit':audit,
              'real_images':len(rows),'reviewed_reference_labels':0,
              'real_independent_test_images':0,'synthetic_holdout_images':56,
              'synthetic_holdout_summary':summary,'selected_configs_sha256':frozen_hash,
              'limitations':['No confirmed visual correction or human review of existing labels.',
                             'One real image per color; no real independent holdout available.',
                             'Synthetic scenes only test narrow color/noise/shape cases, not natural images.',
                             'Derived images, crops and augmentations of training photos are not independent photos.'],
              'next_required':['Correct target-color masks from original images following data/target_regions.json.',
                               'Review labels independently and record actual reviewer.',
                               'Collect new photos per color with different illumination and backgrounds; split by capture/source group.',
                               'Retune on reviewed tuning labels, freeze parameters, evaluate new real test photos once.']}
    (OUT/'evaluation.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    for filename,records in [('draft_agreement.csv',real_scores),('synthetic_holdout_metrics.csv',holdout)]:
        with (OUT/filename).open('w',encoding='utf-8-sig',newline='') as f:
            writer=csv.DictWriter(f,list(records[0]));writer.writeheader();writer.writerows(records)
    print(json.dumps(report['synthetic_holdout_summary'],indent=2))

if __name__=='__main__':
    main()
