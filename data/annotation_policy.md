# Quy tắc gán nhãn bộ ảnh hiện tại

- Gán nhãn theo màu mục tiêu: foreground 255 là vùng nhìn thấy được chọn; background 0 là phần còn lại. Ghi rõ màu mục tiêu cho từng ảnh.
- Vẽ nhãn từ ảnh gốc, không xem hay sao chép mask HSV, Median hoặc hình thái học. Nhãn tự động chưa được kiểm tra phải được gọi là nhãn nháp.
- Chỉ gán vùng nhìn thấy, không suy diễn phần bị che khuất. Thống nhất cách xử lý bóng, phản sáng và vùng chuyển màu trước khi đánh giá.
- Xuất PNG một kênh uint8, giá trị 0/255, cùng kích thước với ảnh sau khi áp hướng EXIF. Không resize nhãn để ép khớp ảnh.
- Kiểm tra đường biên bằng ảnh chồng nhãn; ghi người/công cụ gán nhãn, phiên bản và trạng thái duyệt thực tế.
- Nhiều vật hoặc nền cùng màu có thể cùng thuộc foreground. Nếu chỉ chọn một vật cụ thể, phải ghi rõ quy tắc và điều chỉnh phạm vi xử lý tương ứng.
- Nguồn và quyền sử dụng ảnh cần được ghi theo bằng chứng có thật; không tự gán trạng thái đã xác minh.
- Bộ dữ liệu trước đã ngừng sử dụng. Bảy nhãn hiện tại được sinh tự động bằng GrabCut, mang trạng thái pending_review; chưa có duyệt bằng mắt hoặc sửa thủ công. Chúng chỉ hỗ trợ chuẩn bị nhãn và kiểm tra luồng đánh giá, chưa đủ để công bố Accuracy/IoU theo nhãn chuẩn.
