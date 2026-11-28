# Dữ liệu hiện tại

Bộ đang dùng: 7 tệp trong `images/`: `apple_green.jpg`, `apple_red.jpg`, `ball_blue.jpg`, `eggplant_purple.jpg`, `lemon_yellow.jpg`, `orange.jpg`, `pngtree-pink-rectangular.jpg`.

## Các hồ sơ

- `dataset_manifest.csv`: danh mục chính theo schema tương thích `src/data_loader.py`. Một dòng cho mỗi ảnh hiện tại, kèm màu mục tiêu gợi ý, kích thước sau EXIF, hash, nguồn và tình trạng nhãn. Loại ảnh chưa xác minh dùng `unknown`.
- `metadata.csv`: bản tóm tắt sinh từ manifest, không sửa riêng vì sẽ được sinh lại.
- `dataset_sources.json`: thông tin nguồn thực tế. Chưa được cung cấp URL/tác giả/quyền sử dụng nên ghi unknown.
- `ground_truth/<ten_anh>.png`: hiện có đủ 7 nhãn tự động GrabCut, PNG một kênh uint8 0/255, cùng kích thước ảnh. Tất cả đang `pending_review`, chưa có nhãn được duyệt. Thư mục này chứa cả nhãn nháp; trạng thái trong manifest quyết định nhãn có được dùng làm chuẩn hay không.
- Không có freeze mới: bộ hiện tại chưa chốt nhãn và tập đánh giá.

Chạy `python -X utf8 scripts/prepare_current_dataset.py` từ thư mục gốc sau khi thêm/xóa ảnh. Script không sinh nhãn hay tự duyệt nhãn. Chạy `python -X utf8 scripts/run_current_dataset.py` để xử lý ba bộ ngưỡng và lưu kết quả từng bước vào `results/current_dataset/`. Không có GT được duyệt thì Accuracy/IoU để trống.

Gán nhãn mới tại `/annotate`; sửa nhãn GrabCut hiện có tại `/review`. Trang `/review` cho phép tô/xóa ở kích thước gốc, lưu nháp và ghi xác nhận duyệt thực tế; bản cũ được sao lưu. Phương pháp sau khi sửa được ghi `assisted_raster`, không gọi là vẽ độc lập từ đầu. Chỉ sau kiểm tra thực tế mới duyệt. Xem README gốc và `annotation_policy.md`. Gợi ý màu từ tên tệp cần được xác nhận bằng mắt; đặc biệt ảnh có tên pink không bảo đảm thuộc khoảng preset đỏ tím.

Phạm vi là vùng màu mục tiêu: nhiều vật hoặc nền có màu tương tự có thể cùng được chọn. Kết quả của bộ dữ liệu trước trong report/results/docs là tài liệu lịch sử, không đại diện cho bộ 7 ảnh mới. Không gọi bộ hiện tại là bộ ảnh chụp thật đã xác minh khi chưa có bằng chứng nguồn.
