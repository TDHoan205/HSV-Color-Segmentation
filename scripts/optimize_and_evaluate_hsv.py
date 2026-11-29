"""Spatially held-out draft-label experiment; never approves labels or edits presets.
Run: python -X utf8 scripts/optimize_and_evaluate_hsv.py
"""
from pathlib import Path
import csv, hashlib, json, sys, time
import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src.hsv_segment import HSVSegmenter, build_hsv_config
from src.evaluation import SegmentationEvaluator as E
OUT = ROOT / 'results/optimized_evaluation'
KEYS = ('iou', 'f1', 'precision', 'recall', 'pixel_accuracy')

def read(path, flag=cv2.IMREAD_COLOR):
    return cv2.imdecode(np.fromfile(path, np.uint8), flag)

def save(path, arr):
    path.parent.mkdir(parents=True, exist_ok=True)
    cv2.imencode('.png', arr)[1].tofile(path)

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def split_masks(shape):
    # Fixed 128px blocks, deterministic allocation and 8px exclusion at all edges.
    y, x = np.indices(shape)
    bx, by = x // 128, y // 128
    group = (bx * 37 + by * 17 + 11) % 5
    safe = (x % 128 >= 8) & (x % 128 < 120) & (y % 128 >= 8) & (y % 128 < 120)
    return {'train': safe & (group < 3), 'validation': safe & (group == 3), 'test': safe & (group == 4)}

def metrics(pred, ref, region):
    return E.compute_metrics(pred[region].reshape(1, -1), ref[region].reshape(1, -1))

def post(raw, median, close):
    mask = cv2.medianBlur(raw, median) if median > 1 else raw.copy()
    if close:
        mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (close, close)))
    return mask

def merge_hue_ranges(ranges):
    """Canonical union of inclusive, already cycle-split OpenCV Hue intervals."""
    merged = []
    for lo, hi in sorted(ranges):
        if not 0 <= lo <= hi <= 179:
            raise ValueError('Hue intervals must first be split at the cycle boundary')
        if merged and lo <= merged[-1][1] + 1:
            merged[-1][1] = max(merged[-1][1], hi)
        else:
            merged.append([int(lo), int(hi)])
    return merged


def configs(color):
    base = build_hsv_config(color)
    yield base
    for shift in (-8, 0, 8):
        for expand in (0, 8, 16, 24):
            ranges = []
            for lo, hi in base['hue_ranges']:
                a, b = lo + shift - expand, hi + shift + expand
                if a < 0: ranges.append([a % 180, 179])
                if b > 179: ranges.append([0, b % 180])
                ranges.append([max(0, a), min(179, b)])
            for s in (20, 40, 60, 100):
                for v in (16, 40, 60, 100):
                    yield dict(base, hue_ranges=merge_hue_ranges(ranges), saturation=[s, 255], value=[v, 255])

def panel(items, path):
    cw, ch = 500, 440
    image = Image.new('RGB', (cw * len(items), ch), 'white')
    draw = ImageDraw.Draw(image)
    font = ImageFont.truetype('C:/Windows/Fonts/times.ttf', 23)
    for i, (title, arr) in enumerate(items):
        draw.text((i*cw+10, 10), title, fill='black', font=font)
        binary = arr.ndim == 2
        pic = Image.fromarray(arr if binary else cv2.cvtColor(arr, cv2.COLOR_BGR2RGB)).convert('RGB')
        pic.thumbnail((cw-20, ch-65), Image.Resampling.NEAREST if binary else Image.Resampling.LANCZOS)
        image.paste(pic, (i*cw+(cw-pic.width)//2, 55+(ch-65-pic.height)//2))
    image.save(path)

def main():
    OUT.mkdir(parents=True, exist_ok=True)
    manifest = ROOT/'data/dataset_manifest.csv'
    rows = list(csv.DictReader(manifest.open(encoding='utf-8-sig')))
    records, chosen, audit = [], {}, []
    for row in rows:
        start = time.perf_counter()
        sid, color = row['sample_id'], row['target_color_id']
        ip, gp = ROOT/row['image_path'], ROOT/row['gt_path']
        before = sha(gp)
        im, gt = read(ip), read(gp, 0)
        assert im is not None and gt.shape == im.shape[:2] and set(np.unique(gt)) <= {0,255}
        hsv = cv2.cvtColor(im, cv2.COLOR_BGR2HSV)
        splits = split_masks(gt.shape)
        assert not np.any(splits['train'] & splits['test'])
        assert all(np.any((gt > 0) & s) and np.any((gt == 0) & s) for s in splits.values())
        indices = np.flatnonzero(splits['train'])
        rng = np.random.default_rng(20261129)
        indices = rng.choice(indices, min(40000, len(indices)), replace=False)
        sampled = hsv.reshape(-1,3)[indices].reshape(1,-1,3)
        reference = gt.ravel()[indices].reshape(1,-1)
        ranked, seen = [], set()
        for cfg in configs(color):
            key = json.dumps(cfg, sort_keys=True)
            if key in seen: continue
            seen.add(key)
            raw = HSVSegmenter(cfg).create_mask(sampled)
            ranked.append((E.compute_iou(raw, reference), cfg))
        ranked.sort(key=lambda x: x[0], reverse=True)
        # Keep default as an explicit candidate so validation may retain it.
        shortlist = [cfg for _,cfg in ranked[:6]] + [build_hsv_config(color)]
        best, best_mask = None, None
        for cfg in shortlist:
            raw = HSVSegmenter(cfg).create_mask(hsv)
            for median in (1,3,5):
                for close in (0,3,5):
                    pred = post(raw, median, close)
                    score = metrics(pred, gt, splits['validation'])['iou']
                    if best is None or score > best['validation_iou']:
                        best = dict(hsv=cfg, median_kernel=median, closing_kernel=close, validation_iou=score)
                        best_mask = pred.copy()
        chosen[color] = dict(best, selection_sample=sid, verified=False)
        folder = OUT/sid
        folder.mkdir(exist_ok=True)
        # Persist selection before reading test scores; never tune on test metrics.
        (folder/'frozen_config.json').write_text(json.dumps(chosen[color], ensure_ascii=False, indent=2), encoding='utf-8')
        frozen_hash = sha(folder/'frozen_config.json')
        baseline = post(HSVSegmenter(build_hsv_config(color)).create_mask(hsv),5,5)
        for name, pred in [('baseline',baseline),('optimized',best_mask)]:
            save(folder/f'{name}_mask.png',pred)
            save(folder/f'{name}_result.png',cv2.bitwise_and(im,im,mask=pred))
            for split, region in list(splits.items()) + [('full_image_fit', np.ones(gt.shape,bool))]:
                records.append(dict(sample_id=sid,color=color,configuration=name,split=split,**metrics(pred,gt,region)))
        split_image = np.zeros_like(im)
        for name, bgr in [('train',(180,180,180)),('validation',(0,190,255)),('test',(255,120,0))]:
            split_image[splits[name]] = bgr
        save(folder/'split.png',split_image)
        save(folder/'errors_vs_draft.png',E.create_visualization(best_mask,gt))
        panel([('Ảnh gốc',im),('Kết quả mặc định',cv2.bitwise_and(im,im,mask=baseline)),('Kết quả hiệu chỉnh',cv2.bitwise_and(im,im,mask=best_mask)),('Nhãn GrabCut nháp',gt)], folder/'comparison.png')
        assert sha(gp) == before and sha(folder/'frozen_config.json') == frozen_hash
        audit.append(dict(sample_id=sid,image_sha256=sha(ip),reference_sha256=before,reference_status=row['review_status'],candidates=len(ranked),postprocess_candidates=len(shortlist)*9,split_pixels={k:int(v.sum()) for k,v in splits.items()},frozen_config_sha256=frozen_hash,elapsed_seconds=time.perf_counter()-start))
        print(f'{sid}: completed; test evaluated after parameter freeze', flush=True)
    summary = {}
    for split in ('train','validation','test','full_image_fit'):
        summary[split] = {}
        for config in ('baseline','optimized'):
            subset = [r for r in records if r['configuration']==config and r['split']==split]
            cm = {k:sum(r[k] for r in subset) for k in ('TP','TN','FP','FN')}
            summary[split][config] = dict(macro={k:float(np.mean([r[k] for r in subset])) for k in KEYS}, confusion=cm, micro_iou=cm['TP']/(cm['TP']+cm['FP']+cm['FN']))
    report = dict(status='OPTIMIZED_WITH_SPATIAL_DRAFT_HOLDOUT_NOT_HUMAN_VALIDATED',seed=20261129,reference_policy='Existing unreviewed GrabCut masks; no reference generated from HSV predictions.',protocol='128px spatial blocks: 60% train, 20% validation, 20% test; 8px guard on each block edge. Train ranks HSV on at most 40000 uniformly sampled pixels; validation selects 7 HSV candidates x 9 median/closing combinations at native resolution. Freeze before one test evaluation. Guard exceeds combined filter radius (6px). Same-image regions remain correlated.',claim='Best validation IoU among shortlisted candidates, not a global optimum or independent-photo accuracy.',reviewed_reference_labels=0,independent_real_test_photos=0,summary=summary,selected_configs=chosen,audit=audit)
    (OUT/'evaluation.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    with (OUT/'metrics.csv').open('w',encoding='utf-8-sig',newline='') as f:
        writer=csv.DictWriter(f,list(records[0]));writer.writeheader();writer.writerows(records)
    print(json.dumps(summary['test'],indent=2))

if __name__ == '__main__':
    main()
