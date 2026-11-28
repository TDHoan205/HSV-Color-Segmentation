"""Write an explicitly labelled numerical analysis for the current seven images."""
import argparse
import csv
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def run(provisional=False):
    folder = ROOT / ('results/provisional_dataset' if provisional else 'results/current_dataset')
    data = json.loads((folder / 'results.json').read_text(encoding='utf-8'))
    with (ROOT / 'data/dataset_manifest.csv').open(encoding='utf-8-sig', newline='') as f:
        manifest = {r['sample_id']: r for r in csv.DictReader(f)}
    lines = ['# Phân tích kết quả trên 7 ảnh mẫu', '',
             '**Chỉ số tạm: mức trùng với nhãn tự động chưa duyệt, không phải độ chính xác theo nhãn chuẩn.**' if provisional else 'Chỉ các ảnh có nhãn đã duyệt mới được chấm điểm.', '',
             'Ba bộ hẹp/vừa/rộng thay đổi đồng thời khoảng H và cận dưới S/V. Vì vậy không quy toàn bộ khác biệt cho Hue. Hậu xử lý cố định: Median 5, Closing một lần với kernel ellipse 5.', '',
             'Accuracy tính cả nền; IoU tập trung vùng chọn nên cần đọc cùng FP (pixel chọn nhầm) và FN (pixel bỏ sót). Các tên FP/FN bên dưới chỉ có ý nghĩa tương đối với nhãn đang dùng.', '',
             'Phạm vi là vùng màu mục tiêu; nhiều vật hoặc nền cùng màu có thể cùng được chọn. Bảy ảnh dùng để khảo sát tham số, không phải tập kiểm tra độc lập để kết luận khả năng tổng quát.', '']
    for sid in sorted(manifest):
        row = manifest[sid]
        scores = [r for r in data['results'] if r['sample_id'] == sid]
        lines += [f'## {sid}', '', f"Màu mục tiêu: `{row['target_color_id']}`. Nhãn: `{row['annotation_method']}`, trạng thái `{row['review_status']}`.", '']
        for cfg in ('narrow','medium','wide'):
            stages = {r['stage']: r for r in scores if r['configuration'] == cfg}
            if any(stages[s]['iou'] is None for s in ('raw','median','morph')):
                lines += [f'- {cfg}: chưa có nhãn đã duyệt để chấm điểm.']
                continue
            metrics = '; '.join(f"{s}: Accuracy {stages[s]['pixel_accuracy']:.6f}, IoU {stages[s]['iou']:.6f}, FP {stages[s]['FP']}, FN {stages[s]['FN']}" for s in ('raw','median','morph'))
            lines += [f'- {cfg} — {metrics}.']
            for before, after, name in [('raw','median','Median'),('median','morph','Closing')]:
                delta = stages[after]['iou'] - stages[before]['iou']
                lines += [f'  {name}: IoU thay đổi {delta:+.6f}; FP thay đổi {stages[after]["FP"]-stages[before]["FP"]:+d}, FN thay đổi {stages[after]["FN"]-stages[before]["FN"]:+d}.']
        finals = [r for r in scores if r['stage']=='morph' and r['iou'] is not None]
        if finals:
            best = max(finals, key=lambda r:r['iou'])
            lines += ['', f"Bộ có mức trùng cao nhất với nhãn đang dùng: **{best['configuration']}**, IoU {best['iou']:.6f}. " + ('Đây chưa phải khuyến nghị tham số vì nhãn tự động chưa duyệt.' if provisional else 'Kết quả này chỉ áp dụng cho ảnh mẫu đã khảo sát.'), '']
        lines += ['Chưa xác nhận vị trí lỗi bằng kiểm tra trực quan trong báo cáo này. FN tăng có thể do ngưỡng loại vùng tối/ít bão hòa hoặc lọc mất chi tiết; FP tăng có thể do nới ngưỡng hay hình thái mở rộng vùng. Đây là cơ chế có thể xảy ra, không thay thế việc xem ảnh gốc và nhãn.', '']
    lines += ['## Giới hạn và cách đọc', '', 'Median có thể loại nhiễu nhưng cũng làm biến dạng đường biên. Closing có thể lấp lỗ nhưng cũng chọn thêm pixel nền. Giữ nguyên các thay đổi âm của IoU; không mặc định hậu xử lý luôn tốt hơn.', '', 'Nguồn và quyền sử dụng ảnh chưa xác minh vẫn được ghi unknown. Nhãn GrabCut có thể chọn cả lá/cuống khác màu, nên cần sửa trước khi báo cáo chất lượng theo màu mục tiêu.']
    (folder / 'analysis_vi.md').write_text('\n'.join(lines)+'\n', encoding='utf-8')
    print(folder / 'analysis_vi.md')


if __name__ == '__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--include-provisional', action='store_true')
    run(p.parse_args().include_provisional)
