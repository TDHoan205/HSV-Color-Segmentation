"""Exercise seven originals; optional GrabCut drafts are NOT reference ground truth.
No image is added to data/images and no draft is approved in the manifest.
"""
import io
import json
import sys
import zipfile
from pathlib import Path
import cv2
import numpy as np
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import main as app
from scripts.prepare_current_dataset import prepare
from scripts.run_current_dataset import configurations
from src.evaluation import SegmentationEvaluator


def save(path, image):
    path.parent.mkdir(parents=True, exist_ok=True)
    cv2.imencode('.png', image)[1].tofile(path)


def run():
    rows = prepare()
    out = ROOT / 'results/seven_image_checks'
    out.mkdir(parents=True, exist_ok=True)
    report = {'annotation_status': 'AUTOMATIC GRABCUT DRAFTS, NOT INDEPENDENT REFERENCE LABELS. Metrics only measure agreement with an unreviewed algorithm output.',
              'images': []}
    client = app.app.test_client()
    for row in rows:
        path = ROOT / row['image_path']
        image = cv2.imdecode(np.fromfile(path, np.uint8), cv2.IMREAD_COLOR)
        h, w = image.shape[:2]
        # RGB appearance and border background only, never HSV masks or thresholds.
        # White border assumption can fail; preserve draft and overlay for review.
        scale = min(1, 640/max(h,w))
        small = cv2.resize(image, (round(w*scale), round(h*scale)))
        sh, sw = small.shape[:2]
        labels = np.full((sh,sw), cv2.GC_PR_FGD, np.uint8)
        border = max(2, round(min(sh,sw)*.02))
        labels[:border] = labels[-border:] = cv2.GC_BGD
        labels[:,:border] = labels[:,-border:] = cv2.GC_BGD
        near_white = np.min(small, axis=2) > 245
        labels[near_white] = cv2.GC_PR_BGD
        cv2.setRNGSeed(42)
        cv2.grabCut(small, labels, None, np.zeros((1,65)), np.zeros((1,65)), 5, cv2.GC_INIT_WITH_MASK)
        draft = cv2.resize(np.where((labels==cv2.GC_FGD)|(labels==cv2.GC_PR_FGD),255,0).astype('uint8'), (w,h), interpolation=cv2.INTER_NEAREST)
        folder = out / row['sample_id']
        save(folder/'unreviewed_grabcut_draft.png',draft)
        overlay = image.copy()
        overlay[draft>0] = (overlay[draft>0]*.55 + np.array([0,255,0])*.45).astype('uint8')
        save(folder/'draft_overlay.png',overlay)
        response=client.post('/api/upload',data={'image':(io.BytesIO(path.read_bytes()),path.name)})
        assert response.status_code==200,response.get_json()
        sid=response.get_json()['session_id']
        item={'image':path.name,'draft_foreground_pixels':int(np.count_nonzero(draft)), 'runs':[]}
        try:
            # Representative coverage, not every legal integer kernel combination.
            cases=[('baseline',5,5,'ellipse',[])]
            for op in ('open','close','erode','dilate'):
                for shape in ('ellipse','rect','cross'):
                    cases.append((op+'_'+shape,3,3,shape,[{'operation':op,'iterations':1}]))
            cases.extend([('open_close_5',5,5,'ellipse',[{'operation':'open','iterations':1},{'operation':'close','iterations':1}]),
                          ('close_open_7',7,7,'rect',[{'operation':'close','iterations':2},{'operation':'open','iterations':1}])])
            for name,median,kernel,shape,ops in cases:
                morph={'kernel_size':kernel,'kernel_shape':shape,'operations':ops}
                response=client.post('/api/process',json={'session_id':sid,'color_id':row['target_color_id'],'median_kernel':median,'morphology':morph})
                assert response.status_code==200,response.get_json()
                # Exercise evaluation route with clearly named provisional annotation.
                evaluated=client.post('/api/evaluate', data={'session_id':sid,'ground_truth':(io.BytesIO(cv2.imencode('.png',draft)[1].tobytes()),'UNREVIEWED_GRABCUT.png')})
                assert evaluated.status_code==200,evaluated.get_json()
                entry=app.get_active_session(sid)
                runfolder=folder/name
                for stage in ('raw','median','morph'):
                    mask=entry['mask_'+stage]
                    assert mask.shape==(h,w) and set(np.unique(mask))<={0,255}
                    save(runfolder/('mask_'+stage+'.png'),mask)
                save(runfolder/'segmented.png',cv2.bitwise_and(image,image,mask=entry['mask_morph']))
                item['runs'].append({'name':name,'median_kernel':median,'morphology':morph,
                                    'draft_agreement_only':evaluated.get_json()['stage_metrics']})
            cfgs=[{'config_id':name,'name':name,'hsv':cfg} for name,cfg in configurations(row['target_color_id'])]
            comp=client.post('/api/compare-hsv',json={'session_id':sid,'target_color_id':row['target_color_id'],'configurations':cfgs,'evaluation_stage':'morph'})
            assert comp.status_code==200,comp.get_json()
            for stage in ('raw','median','morph'):
                assert client.post('/api/download-mask',json={'session_id':sid,'mask_type':stage}).status_code==200
            exported=client.post('/api/export-results',json={'session_id':sid})
            assert exported.status_code==200
            with zipfile.ZipFile(io.BytesIO(exported.data)) as z:
                assert 'segmented.png' in z.namelist()
            (folder/'last_run_UNREVIEWED_GT.zip').write_bytes(exported.data)
            item['api_status']='passed'
        finally:
            app.drop_session(sid)
        report['images'].append(item)
        print(f"OK {path.name}: {len(cases)} pipelines + evaluate + compare + export",flush=True)
    (out/'checks.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    print('All seven originals completed; drafts remain unapproved.')

if __name__=='__main__':
    run()
