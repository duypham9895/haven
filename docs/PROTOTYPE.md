# Sổ đồng hành · Prototype để duyệt trải nghiệm

Mở **Tổng quan** để nhìn toàn bộ danh mục. Bấm vào năm, tỉnh hoặc nhóm để đi đến các hồ sơ tương ứng. Tại mỗi hồ sơ, Duy thấy ngay tổng đã góp, số lần và lần gần nhất. Nút **Ghi khoản đã góp** mở sổ thử trong trình duyệt.

## Mở bản thử

Từ thư mục gốc của repo, chạy `python3 prototype/serve.py` với Python 3.10 trở lên rồi mở [website cục bộ](http://127.0.0.1:8786/). Bản clone mới dùng được ngay với dữ liệu mẫu. Khi chạy trong thư mục có bản đồng bộ của Duy, chọn **Dữ liệu mẫu → Danh mục trên máy Duy** để đọc dữ liệu thật. Máy chủ chỉ lắng nghe trên loopback.

| Chế độ | Hồ sơ | Khoản góp |
| --- | --- | --- |
| Dữ liệu mẫu | 624 hồ sơ hư cấu, có tên trùng, ngày và tỉnh còn thiếu. Một số tổng phân bố lấy từ bản chốt ngày 27/11/2026. Các kết hợp giữa tên, tỉnh, tập là giả lập. | 8 khoản minh họa. Có thể thêm và hủy để thử cách tính. |
| Danh mục trên máy | Máy chủ đọc các cột được phép từ `state.json`. Tên, tập, mã hồ sơ, ngày, tỉnh, nhóm, trạng thái, cờ đối chiếu, lần kiểm tra và đường dẫn bài gốc đủ để tra cứu. | Sổ thử riêng, khởi đầu rỗng. Dữ liệu được lưu trong trình duyệt trên thiết bị đang dùng. |

Bản này mô phỏng trải nghiệm đã duyệt. Tài khoản Google, Apps Script, hai tệp Google Sheets và chuyển tiền thật thuộc giai đoạn triển khai sau prototype. Xóa dữ liệu trang trong trình duyệt sẽ xóa luôn các khoản thử đã nhập. Sử dụng cùng địa chỉ và cùng cổng để mở lại sổ thử.

## Các chỉ số và quyết định mà chúng hỗ trợ

| Thông tin xuất hiện | Quyết định của Duy | Cách tính hoặc cách đọc |
| --- | --- | --- |
| Số hồ sơ và số tập | Danh mục đang bao phủ đến đâu? | Đếm mã hồ sơ đang hoạt động và số tập khác nhau có dữ liệu. Hồ sơ đã gỡ vẫn tra được khi chọn bộ lọc lưu trữ. |
| Hồ sơ theo năm, tỉnh và nhóm | Nên mở danh sách nào để xem tiếp? | Theo ngày đăng bài. Biểu đồ năm hiển thị tất cả các năm có ngày, biểu đồ phân bố hiện bốn nhóm lớn nhất. Mỗi cột/thanh hoặc dòng “Chưa rõ” dẫn về bộ lọc tương ứng. Tỉnh và nhóm của dữ liệu thật do quy trình suy luận. |
| Thời điểm bản dữ liệu và lần kiểm tra từng bài | Thông tin này mới đến đâu? | Trang tổng quan hiển thị thời điểm của bộ dữ liệu. Trang hồ sơ hiển thị ngày nguồn được kiểm tra. Khi cần đối chiếu, mở bài chính thức. |
| Tên, mã hồ sơ và tập | Hai kết quả tìm thấy có phải cùng người nhận? | Sổ nối bằng mã hồ sơ. Ví dụ trong bản mẫu, “Nhà An Bình” có hai hồ sơ ở hai tập, với hai lịch sử độc lập. |
| Tổng đã ghi, số lượt, số hồ sơ, lần gần nhất | Mình đã hỗ trợ ai, bao nhiêu, khi nào? | Cộng VND nguyên của các khoản còn hiệu lực. Số lượt đếm giao dịch, số hồ sơ đếm mã người nhận khác nhau. Trang cá nhân xem toàn thời gian. Sổ áp dụng khoảng ngày thực góp và người nhận đã chọn. |
| Lịch sử từng khoản và trạng thái hủy | Vì sao tổng tiền có giá trị này? | Mỗi dòng giữ ngày thực góp, số tiền, ghi chú và trạng thái. Hủy giữ dòng gốc để đối chiếu. Hai khoản giống nhau có thể hợp lệ, người nhập xác nhận trước khi ghi khoản thứ hai. |
| Chế độ dữ liệu và trạng thái sổ trống | Các số đang xem là ví dụ hay ghi chép của mình? | Nhãn trên thanh điều hướng và nội dung form thông báo nguồn dữ liệu. Sổ chưa có giao dịch hiện “Chưa ghi nhận”. Phần thu tiền và thông tin tài khoản ngân hàng nằm ngoài bản thử. |

## Mockup đã chụp từ prototype chạy thực tế

| Màn hình | Desktop · 1440 × 900 | Mobile · 390 × 844 |
| --- | --- | --- |
| Tổng quan | [Xem desktop](mockups/desktop-overview.png) | [Xem mobile](mockups/mobile-overview.png) |
| Tra cứu | [Xem desktop](mockups/desktop-cases.png) | [Xem mobile](mockups/mobile-cases.png) |
| Chi tiết một hồ sơ | [Xem desktop](mockups/desktop-detail.png) | [Xem mobile](mockups/mobile-detail.png) |
| Sổ của tôi | [Xem desktop](mockups/desktop-ledger.png) | [Xem mobile](mockups/mobile-ledger.png) |
| Ghi khoản đã góp | [Xem desktop](mockups/desktop-form.png) | [Xem mobile](mockups/mobile-form.png) |

## Thử một vòng đối chiếu

1. Mở **Sổ của tôi** ở chế độ mẫu, lọc từ 01/10/2026 đến 31/10/2026. Kết quả ban đầu là **650.000 ₫, 3 lượt, 2 hồ sơ**.
2. Trong lịch sử, hủy khoản 300.000 ₫. Tổng tháng trở thành **350.000 ₫, 2 lượt, 2 hồ sơ**. Dòng gốc vẫn hiển thị “Đã hủy”.
3. Tìm **nha an binh** ở màn hình Hoàn cảnh. Mở lần lượt hai kết quả và so mã hồ sơ, tập, lịch sử. Quay về danh sách để tiếp tục với cùng bộ lọc.
4. Từ Tổng quan, chọn **Chưa rõ tỉnh**. Bản mẫu trả đúng 134 hồ sơ. Vào chế độ danh mục trên máy để kiểm tra số lượng trên bản đồng bộ hiện hành.

Kiểm thử ngoài trình duyệt bằng `python3 -m unittest discover -s prototype`. Kiểm thử thao tác bằng `python3 prototype/check_browser.py` khi máy chủ đang chạy và môi trường Python đã có Playwright cùng Google Chrome. Trình kiểm thử tạo phiên trình duyệt riêng cho dữ liệu minh họa.

## Thiết kế

Chữ serif, nền giấy và minh họa khắc gỗ vùng cao giúp người dùng nhận diện cuốn sổ trên cả hai kích thước màn hình. Minh họa được tạo bằng ImageGen tích hợp, từ mô tả ruộng bậc thang, nhà gỗ mái ngói và núi xa trong bảng màu xanh rừng, đất nung và giấy kem. [Minh họa của bản mẫu](../prototype/assets/landscape.webp)

Antigravity CLI được dùng để lấy phản biện thiết kế từ Opus, đánh giá thứ tự ưu tiên dữ liệu với Gemini và dựng stylesheet của sổ cùng form nhập. Từ các góp ý, bản mẫu tách hai sổ dữ liệu, phân biệt người trùng tên bằng mã và tập, và giữ bộ lọc khi quay lại danh sách.
