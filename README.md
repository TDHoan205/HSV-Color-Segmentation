# Phân đoạn vùng màu mục tiêu trong không gian HSV

Ứng dụng web Flask xử lý ảnh theo chuỗi **BGR → HSV → mặt nạ thô → lọc trung vị → hình thái học**. Người dùng chọn màu mục tiêu và điều chỉnh ngưỡng; chương trình chọn các vùng màu phù hợp. Nhiều vật hoặc nền có màu tương tự có thể cùng được chọn. Chương trình không nhận dạng danh tính vật thể hay tự suy ra tên màu của một vật chưa biết.

## Chạy ứng dụng

Yêu cầu Python và các thư viện trong `requirements.txt`.

```powershell
python -m pip install -r requirements.txt
python -X utf8 main.py
```

Mở http://127.0.0.1:5000. Tùy chọn `-X utf8` tránh lỗi in tiếng Việt trên Windows. Server dùng cho demo cục bộ.

## Bộ ảnh hiện tại

`data/images/` chứa 7 ảnh: táo xanh (`apple_green.jpg`), táo đỏ (`apple_red.jpg`), bóng xanh (`ball_blue.jpg`), cà tím (`eggplant_purple.jpg`), chanh (`lemon_yellow.jpg`), cam (`orange.jpg`), và `pngtree-pink-rectangular.jpg`.

`data/dataset_manifest.csv` là danh mục chính; `data/metadata.csv` là bản thông tin tóm tắt được sinh lại từ danh mục. Kích thước và SHA-256 lấy trực tiếp từ tệp. Màu mục tiêu ban đầu được gợi ý theo tên ảnh, cần kiểm tra bằng mắt. Loại ảnh (chụp hay đồ họa), nguồn và quyền sử dụng chưa xác minh được ghi `unknown`.

`data/ground_truth/` hiện có 7 PNG nhị phân cùng kích thước ảnh gốc, được lấy từ bản nháp GrabCut BGR (không dùng dự đoán HSV). Các nhãn mang `annotation_method=automatic_grabcut`, `review_status=pending_review`; chưa được kiểm tra hoặc sửa thủ công nên chưa phải nhãn chuẩn đã duyệt. Ảnh chồng biên và hồ sơ phương pháp nằm trong `results/annotation_review/`.

Chưa có Accuracy/IoU được xác thực bằng nhãn chuẩn cho bộ mới. `results/provisional_dataset/` chứa chỉ số so với nhãn tự động, được đánh dấu `provisional_grabcut_agreement_only`. Báo cáo và kết quả trước đây trong `report/`, `results/`, `docs/REPORT/` thuộc bộ dữ liệu trước, không dùng để kết luận chất lượng bộ mới. Các script cũ về dữ liệu tổng hợp và freeze phục vụ quy trình cũ; luồng hiện tại dùng các lệnh bên dưới.

## Sử dụng đầy đủ chức năng

1. Tải một ảnh từ `data/images/` ở tab Tải Ảnh.
2. Chọn màu và chỉnh H/S/V. OpenCV dùng H 0–179, S/V 0–255; đỏ có thể cần hai khoảng Hue.
3. Xử lý ảnh: xem ba mặt nạ và ảnh màu đã áp mặt nạ cuối.
4. Chọn cửa sổ Median, phép Opening/Closing/co/giãn, hình dạng và kích thước kernel; áp dụng lại để xem thay đổi.
5. Tab So Sánh Ngưỡng chạy 2–6 cấu hình trên cùng ảnh với hậu xử lý cố định. Ba bộ hẹp/vừa/rộng của script thay đổi đồng thời H/S/V, không cô lập ảnh hưởng riêng của Hue.
6. Tải đúng nhãn tham chiếu để xem Accuracy và IoU ở cả ba bước. Các chỉ số lớn bên dưới vẫn mô tả mặt nạ cuối. Không có nhãn thì không công bố cấu hình tốt nhất theo chất lượng.
7. Tải từng mặt nạ hoặc xuất ZIP gồm ảnh đã tách, mặt nạ, cấu hình và thông tin lần chạy. Chỉ số không có nhãn được ghi N/A.

Median giúp loại nhiễu xung nhưng có thể xóa nét mảnh và thay đổi biên. Opening loại các vùng trắng nhỏ; Closing lấp lỗ/khe nhỏ tùy kernel. Các bước này không bảo đảm tăng IoU trên mọi ảnh. Một ảnh sạch có thể không thay đổi sau lọc.

## Cập nhật danh mục và chạy cả bộ ảnh

```powershell
python -X utf8 scripts/prepare_current_dataset.py
python -X utf8 scripts/run_current_dataset.py
```

Lệnh đầu quét ảnh hiện có, cập nhật kích thước/hash và giữ các khai báo nhãn đang có. Không tạo nhãn, không tự duyệt. Lệnh sau chạy ba cấu hình × ba bước cho từng ảnh, lưu vào `results/current_dataset/`: mặt nạ, `segmented.png`, cấu hình, `metrics.csv`, `results.json`. Đồng thời kiểm tra các API tải ảnh, xử lý, so sánh, tải mặt nạ và xuất ZIP. Chỉ số bỏ trống nếu chưa có nhãn độc lập được duyệt. Đây là so sánh khảo sát, không phải kiểm tra trên tập độc lập để chứng minh khả năng tổng quát.

## Kiểm tra và sửa nhãn hiện có

Mở http://127.0.0.1:5000/review (hoặc `/review` trên cổng ứng dụng đang chạy). Trang này liệt kê đúng bộ ảnh trong manifest, hiển thị ảnh gốc và lớp phủ nhãn. Chọn Tô thêm/Xóa, điều chỉnh cỡ bút, phóng to 100–200% để sửa đường biên; có hoàn tác nét và tải PNG. Lưu nháp hoặc ghi tên người thực sự kiểm tra, ghi chú và xác nhận để duyệt. Bản nhãn trước được sao lưu vào `results/annotation_review/backups/`; lịch sử thực tế nằm trong `review_log.jsonl`. Nhãn được sửa qua công cụ mang phương pháp `assisted_raster` vì bắt đầu từ GrabCut, không phải vẽ độc lập từ đầu. Duyệt chỉ là xác nhận của người dùng cục bộ, không có người đánh giá thứ hai tự động.

Các nhãn đã duyệt được đặt `split=tuning` vì bộ 7 ảnh cũng dùng để thử ngưỡng. Sau khi duyệt, chạy lại:

```powershell
python -X utf8 scripts/run_current_dataset.py
python -X utf8 scripts/summarize_current_results.py
```

Phân tích bằng số nằm ở `results/current_dataset/analysis_vi.md`. Chạy `scripts/summarize_current_results.py --include-provisional` để xem riêng phân tích mức trùng với nhãn nháp ở `results/provisional_dataset/analysis_vi.md`. Các nhận định vị trí lỗi cụ thể phải được kiểm tra từ ảnh; script không tự tuyên bố đã nhìn hoặc sửa nhãn.

## Tạo nhãn tham chiếu

Mở http://127.0.0.1:5000/annotate để vẽ polygon từ ảnh gốc, thêm/trừ vùng và tải nhãn nháp. Công cụ không tải dự đoán HSV. Nhãn polygon cần kiểm tra kỹ biên, đặc biệt chi tiết nhỏ. Công cụ xuất PNG RGB nhị phân; chuyển sang PNG một kênh bằng:

```powershell
python -X utf8 scripts/import_annotation.py --image apple_red --mask "C:\path\apple_red_draft.png" --annotator "Ten nguoi gan nhan" --replace-provisional
```

Nhãn vẫn ở `pending_review`. Xem ảnh chồng nhãn, xác nhận đúng màu và đường biên; ghi trong manifest `annotation_method`, `annotator`, `annotation_version`, `review_status=approved`, `status=approved`, `split=tuning` hoặc `final_test`. Chỉ duyệt sau khi đã kiểm tra thực tế. Cập nhật lại danh mục rồi chạy lại bộ ảnh. Nguồn dữ liệu vẫn được ghi riêng, việc duyệt nhãn không chứng minh nguồn ảnh.

Nếu chỉ có 7 ảnh để thử tham số và chấm điểm, mô tả kết quả là khảo sát trên ảnh mẫu. Muốn đánh giá độc lập, chốt tham số bằng tập tuning và giữ tập final_test riêng. Không dùng mặt nạ HSV làm đáp án. Xem `data/annotation_policy.md`.

## Kiểm tra mở rộng trên đúng 7 ảnh

Không bổ sung ảnh khác. Chạy:

```powershell
python -X utf8 scripts/exercise_seven_images.py
python -X utf8 scripts/check_seven_browser.py
```

Lệnh đầu kiểm tra 15 pipeline/ảnh: mặt nạ sau Median không hình thái học; bốn phép Opening/Closing/co/giãn với ba hình kernel; hai chuỗi kết hợp có kernel và số lần lặp khác nhau. Tổng cộng 105 pipeline trên 7 ảnh, không phải mọi tổ hợp tham số hợp lệ. Kết quả trong `results/seven_image_checks/`.

Script còn tạo mặt nạ GrabCut từ màu BGR và giả định nền biên sáng, không dùng HSV. Đây là **nhãn tự động chưa duyệt**, không phải nhãn tham chiếu độc lập. Nó có thể lấy cả lá/cuống, vùng khác màu, bỏ sót vật chạm biên và lỗi chi tiết do giảm kích thước. Nhãn này chỉ dùng để thử API đánh giá. Các số liệu có tên `draft_agreement_only` chỉ đo mức trùng với thuật toán GrabCut, không chứng minh phân đoạn đúng. ZIP có chữ `UNREVIEWED_GT` cũng chỉ chứa chỉ số tham khảo này. Nhãn trong `data/ground_truth/` hiện được sao chép từ các bản nháp này với trạng thái `pending_review`, không đánh dấu approved. Xem ảnh chồng ở `results/annotation_review/` trước khi sửa và duyệt nhãn. Có thể tái lập việc đưa nhãn nháp vào danh mục và chấm điểm tạm bằng:

```powershell
python -X utf8 scripts/populate_provisional_annotations.py
python -X utf8 scripts/run_current_dataset.py --include-provisional
```

Kết quả tạm nằm riêng trong `results/provisional_dataset/`; lệnh chạy mặc định vẫn chỉ chấm nhãn đã duyệt.

Lệnh thứ hai dùng Chromium để tải từng ảnh, chọn màu, xử lý, đổi Median, bật Opening và xuất ZIP qua giao diện. Ảnh chụp màn hình và kết quả kiểm tra được lưu cùng thư mục. Cần cài Playwright và Chromium nếu máy chưa có.

## Cấu trúc chính

- `main.py`: API Flask và xử lý từng ảnh/so sánh/xuất kết quả.
- `src/`: HSV, Median, hình thái học, đánh giá và đọc dữ liệu.
- `templates/`, `static/`: giao diện web và công cụ vẽ nhãn.
- `data/`: ảnh, nhãn và danh mục hiện tại.
- `scripts/prepare_current_dataset.py`, `scripts/run_current_dataset.py`, `scripts/import_annotation.py`: quy trình dữ liệu hiện tại.
- `tests/`: kiểm thử; một số kiểm thử lịch sử còn giả định bộ 10 ảnh tổng hợp hoặc freeze cũ.

Các chỉ số: Pixel Accuracy = (TP + TN)/N; IoU = TP/(TP + FP + FN). Nền lớn có thể làm Accuracy cao dù bỏ sót đối tượng, nên đọc cùng IoU và ảnh sai khác. Mẫu số bằng 0 hiện được quy ước trả 0.
