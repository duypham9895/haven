# Mái Ấm Gia Đình Việt · Đề xuất website và sổ quyên góp

**Bản trình Duy duyệt · 27/11/2026**

Khi mở một hoàn cảnh, Duy cần thấy ngay mình đã góp mấy lần, tổng bao nhiêu và lần gần nhất là khi nào. Từ cùng màn hình đó, Duy có thể mở bài chính thức để đối chiếu rồi ghi lại một lần hỗ trợ. **Đề xuất dùng một website Google Apps Script dành riêng cho Duy, với hai tệp Google Sheets riêng tư**. Một tệp chứa danh mục hoàn cảnh do máy cập nhật. Tệp còn lại lưu từng khoản Duy ghi nhận.

## Những gì dữ liệu hiện có cho phép

Đã đối chiếu bản đồng bộ lúc **09:43 ngày 27/11/2026, giờ Việt Nam** với workbook Excel sáu tab. Job hiện tại dựng lại Excel và tải tệp `.xlsx` lên Drive. Dữ liệu dùng để đo là `state.json` của lần chạy này. Trang chính thức cho phép đối chiếu từng hoàn cảnh theo tập và ngày. [Danh mục của chương trình](https://maiamgiadinhviet.vn/cau-chuyen-hoan-canh/)

| Quan sát trong bản đồng bộ | Ý nghĩa với website |
| --- | --- |
| 624 hồ sơ đang hoạt động, 624 mã bài khác nhau, 609 tên khác nhau, thuộc 208 tập | Màn hình tìm kiếm hiện tên kèm tập và đường dẫn nguồn. Sổ liên kết bằng mã hồ sơ. |
| 621 hồ sơ có ngày từ 05/10/2022 đến 20/11/2026, 3 hồ sơ thiếu ngày | Biểu đồ số hồ sơ theo năm lần lượt là 36, 155, 148, 148 và 134, kèm nhóm “Chưa rõ ngày” gồm 3 hồ sơ. Năm 2026 tính đến ngày chốt dữ liệu. |
| 490 hồ sơ có tỉnh/thành, 134 thiếu. Có 58 cách ghi địa danh trước chuẩn hóa | Vẽ biểu đồ thanh và cho bấm vào từng nhóm để xem hồ sơ. Gộp biến thể chính tả đã kiểm tra, giữ tên theo thời điểm bài đăng. Số hồ sơ thiếu địa danh phải hiện cạnh biểu đồ. |
| 3 hồ sơ thiếu nhóm hoàn cảnh. Hai cách ghi “Mo coi” và “Mồ côi” lần lượt có 482 và 18 hồ sơ | Dùng bảng ánh xạ nhãn. Sau chuẩn hóa, ví dụ này cho 500 hồ sơ trong cùng nhóm. Gắn chú thích tỉnh và nhóm do quy trình suy luận từ bài viết. |
| 24 hồ sơ có cờ cần kiểm tra. Workbook và trạng thái đồng bộ chưa có sổ giao dịch cá nhân | Hiển thị cờ và link đối chiếu ở trang hồ sơ. Sổ khởi đầu với “Chưa ghi nhận giao dịch”. Duy có thể nhập lại khoản cũ theo ngày thực góp. |

Dấu vết để đối chiếu trên máy dự án nằm ở `sync.py` dòng 411 (khóa hồ sơ), 727–751 (tuổi dữ liệu và bài bị gỡ), 842–856 (upload XLSX), 894–913 (trạng thái cuối lượt chạy) và `build_excel.py` dòng 196–207 (nguồn suy luận, tên tỉnh theo thời điểm). Các số đếm trên dùng bản chốt ngày 27/11, nên sẽ thay đổi khi có tập mới.

## Ba màn hình để sử dụng hằng ngày

| Màn hình | Câu hỏi của Duy | Thông tin và thao tác |
| --- | --- | --- |
| **Tổng quan** | Có những hoàn cảnh nào, ở đâu, xuất hiện khi nào? | Tổng hồ sơ đang hoạt động, số tập, biểu đồ theo năm đăng, tỉnh và nhóm hoàn cảnh. Chọn một cột để mở đúng danh sách. Hiện thời điểm cập nhật nguồn. |
| **Hoàn cảnh** | Mình từng hỗ trợ hồ sơ này chưa? | Tìm theo tên có hoặc không dấu, lọc theo tập, tỉnh, nhóm và “Đã ghi nhận / Chưa ghi nhận”. Mỗi hồ sơ hiện tổng tiền từ trước đến nay, số lần, ngày gần nhất, danh sách giao dịch, bài gốc và nút **Ghi khoản đã góp**. |
| **Sổ của tôi** | Trong khoảng này mình đã góp cho ai, bao nhiêu? | Lọc theo ngày thực góp và người nhận. Xem tổng VND, số lượt, số hồ sơ khác nhau, biểu đồ theo tháng và bảng từng người với số tiền, số lượt, lần gần nhất. Bấm vào một người để đối chiếu từng dòng. |

Ví dụ minh họa bằng hồ sơ giả: tháng 10, Duy ghi 200.000 ₫ và 300.000 ₫ cho hồ sơ A, 150.000 ₫ cho hồ sơ B. Sổ tháng 10 hiển thị **650.000 ₫ · 3 lượt · 2 hồ sơ**. Trang A hiển thị **500.000 ₫ qua 2 lượt**. Nút ghi khoản lưu ngày và số tiền Duy xác nhận đã góp. Việc chuyển tiền diễn ra qua kênh Duy đang dùng.

## Vì sao chọn Apps Script

| Phương án | Phù hợp khi | Đánh đổi với nhu cầu này |
| --- | --- | --- |
| **Apps Script + Sheets** | Duy muốn cùng một website để tra hồ sơ, ghi tiền và kiểm tra tổng. Mã giao diện và quy tắc cộng tiền được review qua GitHub. | Phải viết và bảo trì giao diện, xử lý gửi lặp, thử quyền truy cập và đo thời gian tải trên điện thoại. Google lưu trữ web app và hỗ trợ giới hạn truy cập ở người triển khai. [Web apps](https://developers.google.com/apps-script/guides/web) · [Quyền triển khai](https://developers.google.com/apps-script/manifest/web-app-api-executable) |
| **AppSheet + Sheets** | Duy ưu tiên có form trên điện thoại sớm hoặc cần nhập khi mất mạng. Google có chế độ miễn phí cho sử dụng cá nhân trong điều kiện công bố. | Phần cấu hình giao diện nằm trong AppSheet editor. Cần kiểm tra xung đột khi hai thiết bị sửa cùng dòng và điều kiện gói nếu chia sẻ thêm người dùng. Đây là lựa chọn thay thế gần nhất. [Sử dụng cá nhân](https://support.google.com/appsheet/answer/10104499) · [Đồng bộ ngoại tuyến](https://support.google.com/appsheet/answer/10107724) · [Ghi đồng thời](https://support.google.com/appsheet/answer/10104702) |
| **Data Studio + Google Sheets** | Ưu tiên đọc dashboard, chấp nhận ghi giao dịch trong Sheets hoặc Google Form. | Dựng biểu đồ nhanh. Mỗi nguồn kết nối một worksheet. Luồng ghi và đối chiếu người trùng tên cần thêm màn hình nhập. [Google Sheets connector](https://docs.cloud.google.com/data-studio/connect-to-google-sheets) |

**Quy mô và chi phí.** Khi chiếu 624 hồ sơ thành 10 giá trị mỗi dòng, mảng dữ liệu JSON UTF-8 đo được **108.488 byte** trước phần bao của request. Google khuyến nghị giữ payload Sheets API khoảng 2 MB trở xuống và không thu phí thêm cho API này. Hạn mức mặc định cho mỗi người dùng trong mỗi project là 60 lượt đọc và 60 lượt ghi/phút. Một lần cập nhật theo lô mỗi ngày phù hợp ở quy mô hiện tại. Apps Script giới hạn 6 phút cho mỗi lần thực thi. Bản đầu đọc theo vùng và lọc danh sách trên dữ liệu đã tải, sau đó đo thời gian mở trên điện thoại thật. [Sheets API](https://developers.google.com/workspace/sheets/api/limits) · [Hạn mức Apps Script](https://developers.google.com/apps-script/guides/services/quotas) · [Đọc ghi theo lô](https://developers.google.com/apps-script/guides/support/best-practices)

## Dữ liệu và quyền sở hữu

~~~mermaid
flowchart LR
    source["Bản đồng bộ đã kiểm tra trên Mac"] --> publish["Chọn các cột được phép xuất"]
    publish --> catalog[("Google Sheet · Hoàn cảnh")]
    catalog --> web["Website riêng của Duy"]
    duy["Duy"] --> web
    web <-->|"Ghi và tra cứu"| gifts[("Google Sheet · Sổ quyên góp")]
~~~

**Danh mục hoàn cảnh.** Các cột gồm mã hồ sơ, tên hiển thị, tập, ngày nguồn, tỉnh, nhóm, URL gốc, trạng thái hồ sơ, thời điểm lần cuối tải bài thành công và cờ cần kiểm tra. Chỉ đưa cờ đúng/sai lên web vì phần giải thích thô có thể chứa thông tin tài khoản. Các trường chi tiết như số tài khoản, địa chỉ cụ thể, mô tả bệnh, ảnh và toàn văn bài ở nguồn hiện tại. Duy mở bài gốc khi cần đối chiếu. Dùng đường dẫn lưu từ nguồn vì dữ liệu có cả hai dạng `/hoan-canh/` và `/hoancanh/`.

**Sổ quyên góp.** Mỗi khoản có mã giao dịch duy nhất, mã hồ sơ, tên tại thời điểm ghi, ngày thực góp theo giờ Việt Nam, số tiền VND nguyên dương, ghi chú tùy chọn và thời điểm tạo. Khi nhập sai, Duy có thể hủy bản ghi rồi ghi khoản đúng. Lịch sử giữ được bản gốc, thời điểm hủy và liên kết giữa bản gốc với bản thay thế. Thao tác thay thế phải hoàn tất trong một lần ghi nguyên tử. Các chỉ số chỉ tính khoản còn hiệu lực. Một khoản thực góp lần thứ hai cho cùng hồ sơ, cùng ngày và cùng số tiền vẫn có thể là giao dịch hợp lệ.

**Phân quyền.** Hai bảng tính là hai **tệp** riêng với quyền Drive ở mức Restricted. Website dùng Apps Script độc lập của Duy, mở hai tệp theo ID cấu hình phía máy chủ, triển khai dưới tài khoản cá nhân của Duy với `access=MYSELF`. Mọi thao tác hằng ngày với sổ đi qua website. Chương trình xuất danh mục trên Mac dùng OAuth client riêng và phạm vi `drive.file`, tạo tệp danh mục của chính nó. Duy tạo sổ riêng bên ngoài OAuth client này. Google cấp quyền theo tệp, nên tách hai tab trong cùng tệp sẽ không đáp ứng yêu cầu cách ly sổ khỏi chương trình xuất. Kiểm tra cả quyền kế thừa ở thư mục Drive. [Quyền Sheets](https://developers.google.com/workspace/sheets/api/scopes) · [Quyền theo tệp](https://developers.google.com/workspace/drive/api/guides/api-specific-auth)

Giả định cần duyệt là **một người dùng, truy cập trực tuyến bằng tài khoản Google cá nhân**. Nếu Duy muốn mở phần tra cứu cho cộng đồng, tạo bản xuất riêng chỉ gồm các trường đã duyệt công khai và triển khai trang đọc từ bản đó. Sổ cá nhân tiếp tục có địa chỉ và quyền truy cập riêng.

## Những quy tắc giữ cho tổng tiền và danh mục đáng tin

1. **Nhận diện người nhận.** Dùng khóa `state.entries` dạng chuỗi. Cả 624 khóa hiện tại đều là mã bài. Crawler còn hỗ trợ khóa dự phòng `slug:<slug>`. Nếu nguồn đổi mã, giữ lịch sử cũ và chỉ nối hai mã sau khi Duy đối chiếu. Với hồ sơ `vanished`, giữ khả năng tra các khoản cũ và nhập bù theo ngày. Danh sách hoạt động lấy trạng thái ở ngoài cùng của hồ sơ.
2. **Ghi một lần cho mỗi lần xác nhận.** Khi Duy mở form, tạo mã yêu cầu và tái dùng mã đó nếu mất phản hồi. Máy chủ khóa bằng `getScriptLock()`, kiểm tra mã rồi ghi. Mã cũ và nội dung khớp trả về giao dịch đã có. Mã cũ mà nội dung khác báo xung đột. Thành công chỉ hiện sau xác nhận máy chủ. Hai lần mở form độc lập trùng ngày, người nhận và số tiền hiện cảnh báo để Duy đối chiếu. Dữ liệu nhập được ghi dạng giá trị, gồm cả ghi chú bắt đầu bằng dấu bằng. [LockService](https://developers.google.com/apps-script/reference/lock/lock-service) · [Cách Sheets xử lý giá trị nhập](https://developers.google.com/workspace/sheets/api/guides/values)
3. **Tách ngày đăng, ngày kiểm tra nguồn và ngày thực góp.** Biểu đồ hoàn cảnh dùng ngày nguồn. Biểu đồ tiền dùng ngày Duy thực góp. Tại lúc xem, tính độ cũ từ `last_fetched_ok` của từng hồ sơ. Hiện lần xuất danh mục thành công trên trang tổng quan. Nếu nguồn dừng cập nhật, hiển thị cảnh báo cùng bản gần nhất và vẫn cho Duy tra lịch sử.
4. **Xuất bản an toàn hằng ngày.** Chỉ tạo bản xuất có mã phiên bản sau khi lượt thu thập trực tuyến hợp lệ đã ghi trạng thái thành công. Tắt xuất bản khi chạy `--offline` hoặc `--no-upload`. Tác vụ xuất danh mục có thể thử lại bản hợp lệ gần nhất độc lập với việc upload Excel. Mã thoát `0` hiện cũng xuất hiện khi bỏ qua một lượt hoặc khi upload Excel lỗi. Do đó cần lưu riêng phiên bản nguồn và phiên bản đã đọc lại từ Google Sheets.
5. **Giữ nhất quán khi mất mạng.** Một tiến trình xuất danh mục tại một thời điểm. Kiểm tra bộ cột, mã duy nhất, số dòng và thứ tự phiên bản. Cập nhật vùng danh mục cùng thông tin phiên bản trong một `spreadsheets.batchUpdate`. Khi timeout, đọc lại phiên bản, số dòng và dấu kiểm nội dung trước khi ghi lại. Gặp `429` thì chờ tăng dần. Khi quyền OAuth hết hạn, báo Duy và giữ nguyên bản đã xác minh. Với OAuth External ở chế độ Testing, refresh token có quyền Drive có thể hết hạn sau 7 ngày. Kiểm tra cấu hình sử dụng dài hạn trước khi bật lịch. [Cập nhật nguyên tử](https://developers.google.com/workspace/sheets/api/guides/batch) · [Vòng đời OAuth](https://developers.google.com/identity/protocols/oauth2#expiration)

## Trình tự sau khi Duy duyệt

| Bước | Bằng chứng cần có trước khi chuyển bước |
| --- | --- |
| 1. Tạo hai tệp thử và dựng một luồng bằng hồ sơ giả | Duy mở được website trên điện thoại. Khi đăng xuất hoặc đăng nhập tài khoản khác, người truy cập bị từ chối. Danh tính xuất danh mục bị từ chối khi thử đọc và ghi vào tệp sổ thử. |
| 2. Xuất danh mục lần đầu và chạy lại | Với bản chốt ở trên, website đếm đúng 624 hồ sơ, 208 tập, 134 hồ sơ thiếu tỉnh và 3 hồ sơ thiếu ngày. Thử mất phản hồi, lỗi quyền, nguồn cũ và hồ sơ bị gỡ. Chạy lại không nhân đôi hồ sơ hoặc làm mất khoản góp. |
| 3. Kiểm tra sổ bằng ví dụ giả ở trên | Hai hồ sơ trùng tên có tổng quyên góp riêng. Gửi lại khoản 300.000 ₫ bằng cùng mã vẫn ra tổng 650.000 ₫. Hủy khoản đó thì còn 350.000 ₫, 2 lượt, 2 hồ sơ. Lọc theo tháng và tra lịch sử của hồ sơ đã gỡ đều ra đúng. |
| 4. Chuyển sang sử dụng cá nhân | Duy đối chiếu lịch sử nhập bù với chứng từ mình có. Thử khôi phục một bản sao riêng của sổ, đối chiếu số lượt và tổng VND, rồi mới kết nối website với sổ chính. |

**Phạm vi chờ duyệt.** Website riêng tư, danh mục lấy từ quy trình hiện có và sổ ghi giao dịch thủ công bằng VND. Quyết định của Duy ở bước này là duyệt phương án Apps Script, hoặc chọn AppSheet nếu nhập ngoại tuyến quan trọng hơn khả năng tùy biến và review mã qua GitHub.
