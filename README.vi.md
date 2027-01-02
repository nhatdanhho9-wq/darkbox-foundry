# DarkBox Foundry

> **AI không có giới hạn — chỉ trí tưởng tượng của bạn mới giới hạn nó.**

[English](README.md) | [Tiếng Việt](README.vi.md)

DarkBox Foundry giúp bạn giao một dự án cho nhiều trợ lý lập trình, theo dõi từng vòng làm việc và kiểm tra sản phẩm trước khi nhận bàn giao. Nhóm xây dựng làm việc chung ở Vùng 1. Hội đồng ở Vùng 2 đọc mã, xem ảnh chụp và đánh giá trải nghiệm của người dùng.

[![Version](https://img.shields.io/badge/version-0.4.7-F59E0B?style=flat-square)](#) [![Python >= 3.11](https://img.shields.io/badge/python-%3E%3D3.11-22C55E?style=flat-square)](#yêu-cầu-hệ-thống) [![Runtime Deps: 0](https://img.shields.io/badge/runtime%20deps-0-14F195?style=flat-square)](#kiểm-chứng--phát-hiện-rò-rỉ) [![CLI Slots: >= 2](https://img.shields.io/badge/CLI%20slots-%3E%3D2%20%280%20cho%20demo%29-A78BFA?style=flat-square)](#vì-sao-cần-nhiều-hãng-và-nhiều-vai-trò) [![License: Apache-2.0](https://img.shields.io/badge/license-Apache--2.0-22C55E?style=flat-square)](LICENSE)

![DarkBox Foundry Live Web HUD — Desktop 1440×900 (VI)](docs/assets/vi-desktop.png)
![DarkBox Foundry Live Web HUD — Mobile 390×844 (VI)](docs/assets/vi-mobile.png)

**Đăng nhập và hạn mức dùng chung.** Foundry gọi trực tiếp CLI chính thức của từng nhà cung cấp. Bạn đăng nhập như bình thường và tuân thủ điều khoản của họ. Foundry không thu thập dữ liệu trái phép, không dùng proxy mô phỏng giao thức riêng hay công cụ chia sẻ mã truy cập trái phép.

Bạn có thể đăng nhập cùng một tài khoản vào nhiều hồ sơ CLI tách biệt, chẳng hạn một Builder và một Judge hoặc hai vị trí chạy song song. Mọi vị trí dùng cùng tài khoản đều dùng chung hạn mức 5 giờ và hằng tuần nếu nhà cung cấp áp dụng các giới hạn này. Muốn có hạn mức độc lập, hãy dùng các tài khoản riêng. Bảng điều khiển hiện email đăng nhập khi CLI cung cấp nên chỉ chia sẻ với người vận hành đáng tin cậy.

**Dùng DarkBox đúng cách (Nhà máy xây phần mềm vs. Phần mềm vận hành ERP/CRM):** DarkBox Foundry là **phòng IT & R&D tự hành**, không phải phần mềm kế toán hay ERP chạy trực tiếp. Nếu bạn muốn xây một hệ thống quản trị công ty thu nhỏ (backend, frontend, CRM, quản lý kho, hóa đơn, dòng tiền, báo cáo lợi nhuận, hay trợ lý hỗ trợ email), hãy dùng DarkBox để **tự dựng, tự kiểm thử, vá lỗi và nâng cấp liên tục** phần mềm kèm cơ sở dữ liệu chuẩn giao dịch đó — rồi cho hệ thống chạy độc lập ở môi trường production, thay vì để các vòng AI tự cộng trừ tồn kho hay giữ sổ tiền bạc trực tiếp.

## Ba cách bắt đầu

### Cách 1 — Cài trên máy mới
Chọn một khối lệnh theo hệ điều hành của máy chạy Foundry. Đọc tệp cài đặt sau khi tải và trước khi chạy. Ví dụ này cài Codex, tạo hai hồ sơ xây dựng trên máy mới và mở [cấu hình thật ở cổng 8787](http://127.0.0.1:8787/). Nếu đã có mã nguồn, chuyển sang cách 2.

**Linux, macOS hoặc VPS** (Bash và curl)
```bash
curl -fsSLo install.sh https://raw.githubusercontent.com/nhatdanhho9-wq/darkbox-foundry/HEAD/install.sh
bash install.sh --check
bash install.sh --repo "https://github.com/nhatdanhho9-wq/darkbox-foundry.git" --install-clis codex --no-launch
cd "$HOME/darkbox-foundry" && ./start.sh --live
```
**Windows 10/11** (PowerShell và winget)
```powershell
Invoke-WebRequest https://raw.githubusercontent.com/nhatdanhho9-wq/darkbox-foundry/HEAD/install.ps1 -OutFile install.ps1
.\install.ps1 -Check
.\install.ps1 -RepoUrl "https://github.com/nhatdanhho9-wq/darkbox-foundry.git" -InstallClis codex -NoLaunch
Set-Location "$HOME\darkbox-foundry"
.\start.bat --live
```
**Riêng VPS.** Giữ Foundry chạy trên máy chủ. Mở cửa sổ dòng lệnh thứ hai trên máy cá nhân, thay `user@host` bằng địa chỉ SSH của bạn. Giữ kết nối và mở liên kết cổng 8787 trên trình duyệt máy cá nhân. HUD không có đăng nhập riêng nên chỉ để máy chủ lắng nghe trên địa chỉ nội bộ [theo hướng dẫn bảo mật](docs/SECURITY_MODEL.md).
```bash
ssh -N -L 8787:127.0.0.1:8787 user@host
```

### Cách 2 — Đã có mã nguồn, Git và Python 3.11+
Chọn một lệnh trong thư mục gốc của dự án. Trên Windows, có thể thay `python3` bằng `py -3`. Không cần cài thêm gói Python.

| Chế độ | Lệnh | Mở trình duyệt |
|---|---|---|
| Mô phỏng, không cần tài khoản, thoát là mất thay đổi | `python3 -m darkbox_foundry.cli demo --host 127.0.0.1 --port 8080` | [Pulse Monitor](http://127.0.0.1:8080/) |
| Cấu hình thật, kể cả khi chưa đăng nhập | `./start.sh --live` hoặc Windows `.\start.bat --live` | [Tài khoản & Vai trò](http://127.0.0.1:8787/) |

Khi thiếu `--live`, `./start.sh` dùng cổng 8787 cho cả hai chế độ và tự mở bản mô phỏng nếu có dưới hai hồ sơ đăng nhập. Ở các ví dụ sau, nếu chưa cài lệnh ngắn `foundry`, thay nó bằng `python3 -m darkbox_foundry.cli` từ thư mục dự án.

**Chạy thật lần đầu cho cả hai cách.** Mở **Tài khoản & Vai trò**, kiểm tra nhãn **Cấu hình thật**. Chọn **Xây dựng · Chính** cho `codex-main` và `codex-slot-2`. Nếu thiếu hồ sơ, bấm **+ Thêm tài khoản**. Bấm **Đăng nhập** lần lượt trên từng dòng rồi xác nhận mã ngay trong hộp thoại (hỗ trợ inline cho `codex`, `grok`, `agy`, `opencode`). Đăng nhập riêng cho `codex-judge` và các vai trò khác — hoặc bấm **Nhân bản** trên hồ sơ đã đăng nhập để tách nhanh thư mục độc lập dùng chung hạn mức mà không cần đăng nhập lại. Kiểm tra số hồ sơ đã đăng nhập rồi bấm **Lưu vai trò vào foundry.toml**.

**Docker và CLI cần gọi API.** Docker mặc định ngoại tuyến (`docker_network = "none"`, `allow_oauth_egress = false`). Chỉ với dự án tin cậy, bật **Cấu hình chạy Docker & Giám khảo** ngay trong **Tài khoản & Vai trò** ([ảnh](screenshots/runtime-panel-vi-1440.png)), hoặc đặt `docker_network = "bridge"` và `allow_oauth_egress = true` trong `[foundry]` rồi khởi động lại HUD, hoặc dùng `run --docker-network bridge --allow-oauth-egress` cho một lượt chạy CLI. Nếu đã đăng nhập trên máy chủ, `python3 -m darkbox_foundry.cli doctor --seed-profiles` chỉ nhập các phiên có sẵn vào hồ sơ chính của từng hãng.

### Cách 3 — Không cần học DarkBox, dán 1 câu lệnh để trợ lý AI tự cài giúp bạn
Sau khi tải mã nguồn, chỉ cần dán khối dưới đây cho **Antigravity, Claude Code, Codex, Cursor hoặc Grok** (xem thêm [`AI_BOOTSTRAP_PLAYBOOK.md`](AI_BOOTSTRAP_PLAYBOOK.md)):

```text
Mở kho mã nguồn darkbox-foundry, chạy `python3 -m darkbox_foundry.cli spec` để đọc bản tóm tắt chuẩn ~750 token, rồi đọc AI_BOOTSTRAP_PLAYBOOK.md.
1. Chạy `python3 -m darkbox_foundry.cli doctor` để kiểm tra Python, Git, Docker, phiên đăng nhập $HOME và xác nhận đã đủ >= 2 CLI slot chưa.
2. Nếu chưa đủ 2 slot, mở ngay `python3 -m darkbox_foundry.cli demo --host 127.0.0.1 --port 8080` để xem thử HUD tại `http://127.0.0.1:8080/` và gợi ý cách đăng nhập (`2x agy`, `agy + codex`, `claude + codex`, `codex + grok`).
3. Tạo `foundry.toml` (`doctor --write-config foundry.toml`), gắn gói phù hợp trong `packs/`, dựng `Dockerfile.sandbox` nếu có Docker, chạy `init` + `sync-skills` và kiểm thử toàn bộ trước khi báo kết quả thật.
```

---

## Mô hình vận hành đề xuất gồm 3 tầng với MCP tích hợp

*Recommended Operating Model: 3-Tier Commander + Built-in MCP*

| Tầng | Con người & AI đảm nhiệm | Vai trò cốt lõi |
|---|---|---|
| **Tầng 0 — AI điều hành (Commander AI)** | Antigravity, Claude Code, Cursor, Codex CLI, Grok CLI hoặc ChatGPT, Claude, Gemini trên web có hỗ trợ MCP | Cùng bạn xác định mục tiêu, lên kế hoạch cài đặt và kết nối thiết bị. Điều phối dự án qua `foundry mcp` hoặc `/mcp`. Muốn cài trình điều khiển phải có quyền riêng trên máy chủ. |
| **Tầng 1 — Nhóm xây dựng (Peer Builders)** | 2–3 trợ lý lập trình từ các hãng khác nhau ở Vùng 1 | Chia việc trên `BOARD.md`, kiểm tra chéo mã của nhau, chạy thử trong môi trường sạch và chụp ảnh nếu có giao diện. |
| **Tầng 2 — Hội đồng độc lập (Independent Judge Council)** | Mô hình suy luận tốt để đọc mã, mô hình có khả năng xem ảnh để kiểm tra giao diện (Visual QA) và một người thử lần đầu (Blind User Trialist) | Xem bằng chứng và nêu rõ lỗi còn cản trở phát hành. Đặt `focus = "blind_user_trial"` cho vai trò thử lần đầu. |

Ví dụ, khi làm màn hình thanh toán trên điện thoại, bạn có thể yêu cầu nhóm xây dựng thử cả giỏ hàng rỗng và đơn hàng hợp lệ. Sau đó, đề nghị hội đồng xem ảnh từng bước từ trang đầu đến khi xác nhận đơn. AI điều hành gọi `darkbox_read_verdict` và `darkbox_screenshot` để xem kết quả và ảnh thật trước khi quyết định có cần thêm một vòng hay không. [Ghi chép thực tế](docs/FIELD_NOTES.md) mô tả những lỗi mà cách kiểm tra độc lập này đã tìm ra.

### Kết nối trợ lý qua MCP

Máy chủ MCP dùng JSON-RPC 2.0.

1. **stdio cục bộ:** `foundry mcp --print-config` hoặc [`.mcp.json.example`](.mcp.json.example) với đường dẫn tuyệt đối. **Cách 2, chạy từ mã nguồn:** trong thư mục dự án chạy `python3 -m darkbox_foundry.cli mcp --config foundry.toml --print-config` và chép cả JSON, gồm `env.PYTHONPATH`. Câu “chạy từ bất kỳ thư mục nào” chỉ đúng khi có biến này. Không có biến thì client mở từ thư mục khác không import được gói. `--demo --print-config` là dự án mẫu riêng.
2. **HTTP từ xa (`POST /mcp`):** **Kết nối AI (MCP) → HTTP từ xa → Sao chép cấu hình MCP**. Chỉ thay `localhost` trên URL `/mcp`, bằng tên HTTPS bạn kiểm soát. Không mở công khai HUD không đăng nhập cùng `/mcp`. Mã MCP không bảo vệ `/` hay `/api/*`. Giữ HUD ở `127.0.0.1` hoặc sau lớp đăng nhập riêng ([mô hình bảo mật](docs/SECURITY_MODEL.md)). Ô Bearer để trống chưa phải mã. JSON còn `Bearer <TOKEN>` là chỗ giữ chỗ. Đọc `ops_room_dir/mcp.token` (POSIX `0600`) hoặc `FOUNDRY_MCP_TOKEN` / `--mcp-token`. Nút Hiện và Sao chép chỉ dùng khi đã có mã. Máy cục bộ có thể gọi `/mcp` khi không đặt mã tường minh. Mọi máy khác phải gửi mã. Đặt mã tường minh thì cả máy cục bộ cũng phải gửi. Thiếu mã thì `HTTP 401`. Gemini (`+ Custom`, để trống Client ID/Secret), ChatGPT và Claude.ai dùng OAuth 2.1 DCR + PKCE `S256`.
3. **Công cụ:** `darkbox_status`, `darkbox_doctor`, `darkbox_read_board`, `darkbox_read_verdict`, `darkbox_workspace_read`, `darkbox_screenshot`, `darkbox_projects`, `darkbox_directive`, `darkbox_run_control`, `darkbox_config`, `darkbox_accounts`, `darkbox_tools`. MCP không cấp shell root. Không ghi mã lên bảng. Chi tiết tại [`docs/MCP_GUIDE.md`](docs/MCP_GUIDE.md).

### Chọn ngôn ngữ giao diện và báo cáo

- Dùng **EN | VI** để đổi đồng thời ngôn ngữ giao diện và báo cáo mà không cần tải lại trang. Nếu muốn nhận báo cáo bằng ngôn ngữ khác, hãy chọn lại ở mục **Báo cáo AI** trong bảng cố vấn.
- Trong `[foundry]`, đặt `ui_language` cho giao diện và `report_language` cho báo cáo của nhóm xây dựng, hội đồng và cố vấn. Cả hai nhận `"en"` hoặc `"vi"`, mặc định là `"en"`.

---

## Vì sao cần nhiều hãng và nhiều vai trò?

[Ghi chép kỹ thuật](docs/FIELD_NOTES.md) trình bày đầy đủ những bài học thực tế từ phiên bản `v0.2.0` đến `v0.4.7`.

### Hội đồng lo phần nào, và phần nào ở lại với bạn

Sau hơn 13 vòng, đội xây dựng và Hội đồng lo kiến trúc, kiểm thử, biên Docker/MCP, bí mật và tương phản desktop/mobile (~85%). Người thật vẫn bắt kẹt đổi vai, nút đăng nhập phải nằm trên từng dòng, lệch giao thức thật (`HEAD /mcp`, OAuth DCR, thân chunked) và phạm vi sản phẩm (~15%). Mỗi lỗi được đưa vào [9 bộ skill](#hệ-thống-file-md--9-bộ-skill-tích-hợp-sẵn) rồi `foundry sync-skills`. Sau khi sửa tay, bấm **Chấm lại** (`POST /api/judge` hoặc `darkbox_run_control(action="judge")`) để chạy lại Tầng 1 và Vùng 2.

- **Vai trò 1 — Đội Builder Ngang Hàng (`[[builders]]`, Zone 1):** Các agent đọc thẳng `BOARD.md`, `CAPABILITY_MAP.md` và Git để chia việc và kiểm tra chéo nhau. Nếu ít nhất 1 builder hoàn thành và `verify_cmd` đạt trong khi một bạn khác gặp lỗi tạm thời, Layer 1 gắn cảnh báo `PARTIAL_BUILDER_PARTICIPATION` để Hội Đồng cân nhắc thay vì xóa sạch công sức về `0/100` (vẫn chặn cứng ở `0/100` nếu `0` builder thành công hoặc phát hiện rò rỉ bí mật hồ sơ).
- **Vai trò 2 — Giám Khảo Kỹ Thuật & Bảo Mật (`[[judges]]`, Zone 2):** Đánh giá độc lập ở chế độ chỉ đọc (`codex -i` chấm ảnh, `grok` red-team, `claude`/`agy` kiến trúc).
- **Vai trò 3 — Người thử lần đầu (`focus = "blind_user_trial"`, Zone 2):** Thư mục làm việc chỉ chứa duy nhất `README.md` và các ảnh chụp màn hình HUD (không thấy mã nguồn, `BOARD.md`, điểm Layer 1 hay `CAPABILITY_MAP.md`) — chuyên bắt lỗi trải nghiệm người mới, nút hỏng và rào cản cài đặt.

| Khía cạnh | Cách tiếp cận cũ / đơn hãng | DarkBox Foundry (`v0.4.7`) |
|---|---|---|
| **Điều phối** | Cấp bậc Leader → Worker dễ nghẽn ngữ cảnh và bỏ sót code stub của đồng đội. | **Ngang hàng + Shared Harness** (`BOARD.md` + `CAPABILITY_MAP.md`), điều hướng bởi **Người vận hành + Cố Vấn Điều Hành (`[advisor]`)** hoặc **Commander AI qua MCP**. |
| **Đa dạng nhà cung cấp** | Đơn hãng (`2x agy`, `2x codex`) đủ ngưỡng tối thiểu `>= 2` slot nhưng dễ có điểm mù giống nhau. | **2–3 hãng khác nhau** (`codex` + `claude`/`agy` + `grok`) đã bắt được lỗi thật về giao diện mobile `390×844`, độ tương phản, đường dẫn kiểm thử và tương thích Windows. |

---

## Sử dụng bảng điều khiển

Bấm **Bắt đầu chạy** trên thanh dự án để khởi chạy vòng làm việc cho dự án hiện tại, hoặc dùng **Gửi và chạy** ở ô bảng tin để ghi chỉ dẫn mới rồi chạy ngay (**Ghi chú** chỉ lưu lên bảng mà không gọi đội AI). Chọn một dự án trong **Kho dự án** để mở hộp thoại **Đổi dự án**. Nếu chọn **Dừng, lưu và đổi tại đây**, hệ thống đợi lượt đang chạy kết thúc trước khi lưu dự án. Nếu chọn **Tiếp tục chạy và mở hộp riêng**, liên kết **Mở hộp riêng** mở bản sao trên cổng khác ([ảnh](screenshots/separate-vi-1440.png), [đã mở](screenshots/separate-open-vi-1440.png)). Mỗi hộp có tệp dự án, thư mục điều hành và tiến trình riêng; hai hộp dùng chung hạn mức tài khoản AI. Khi chưa có tác nhân, **Bắt đầu chạy** và **Gửi và chạy** bị khóa, **Ghi chú** vẫn gửi được ([ảnh](screenshots/project-change-vi-390.png)).

Khi gọi `POST /api/start`, `POST /api/judge` hoặc `POST /api/toggle-pause`, gửi số nguyên `project_epoch` từ lần `GET /api/live` đã dùng để chọn thao tác. Với `/api/toggle-pause`, gửi `"paused": true` để tạm dừng hoặc `"paused": false` để tiếp tục. Bỏ qua trường này sẽ đảo trạng thái. Nếu mã thiếu, sai kiểu hoặc đã cũ, máy chủ trả HTTP 409 `PROJECT_CHANGED`. Hãy kiểm tra dự án hiện tại trước khi ra lệnh mới. HUD và MCP `darkbox_run_control` tự gửi mã này. Xem cảnh báo trên [máy tính](screenshots/start-stale-vi-1440.png) và [điện thoại](screenshots/start-stale-vi-390.png).

Khi gọi `POST /api/switch` hoặc `POST /api/switch-run`, gửi `run_name`, `mode` (`stop_and_switch` hay `spawn_separate`) và số nguyên `project_epoch` từ lần `GET /api/live` đã dùng để chọn dự án. Nếu nhận HTTP 409 `PROJECT_CHANGED`, hãy tải lại và xác nhận lại dự án. MCP `darkbox_projects` tự gửi mã này.

Trong `foundry demo`, nút **Mở ứng dụng** mở trang mẫu Pulse Monitor (ở chế độ thật nút này xuất hiện khi có `preview_url`, `PREVIEW_URL.txt` hoặc cổng HTTP trong `extra_ports`) và nút **Mô phỏng hoạt động** cho xem đồng hồ, thời gian chờ và hạn mức mẫu mà không gọi CLI. **Tổng hợp đề xuất** ghi biên bản hội đồng ([ảnh](screenshots/council-brief-vi-1440.png)), thẻ lỗi hiện nhãn đỏ **LỖI** thay vì **NGHỈ**, và HUD hiện thông báo hoàn tất mỗi khi vòng chạy, **Chấm lại** hay **Cố Vấn** cập nhật xong. Dự án chưa có đánh giá hiện dấu trung tính trên thẻ Hội đồng, không phải cổng lỗi. Dải **Cần Bạn Hỗ Trợ** tự gộp các dòng trùng (`(×N)`) và chỉ hiện khi cần đăng nhập hoặc công cụ đang tắt ([ảnh](screenshots/action-needed-vi-1440.png), [cũng](screenshots/git-button-vi-1440.png)).
6 ảnh mẫu trong `evidence/` ([EN màn rộng](evidence/widescreen-1920x1080-en.png) · [VI 12 ảnh](evidence/widescreen-1920x1080-12shots-vi.png) · [Tài khoản](evidence/accounts-modal-vi.png) · [Tự tạm rút](evidence/quota-autohide-vi.png) · [Hiện thẻ tạm rút](evidence/quota-revealed-vi.png) · [Di động](evidence/mobile-390x844.png)) dùng một phiên Pulse Monitor với 12 ảnh, hạn mức minh họa và một lượt tạm rút do giới hạn yêu cầu. Khi có trên 4 ảnh, nhãn **12 ảnh · cuộn xem thêm** cho biết có thể cuộn. **Tạm dừng** bị khóa khi đang nghỉ. Bảng mẫu đổi theo EN/VI. Tin nhắn thật giữ nguyên ngôn ngữ gốc.

Trên màn hình rộng (`1920×1080` / `2K`), bảng điều khiển dùng hết chiều ngang cửa sổ. Khi một thẻ tạm rời lưới, các thẻ còn lại tự dàn đều trên cùng một hàng.

Khi tài khoản hết hạn mức 5 giờ, 7 ngày hoặc số dư token relay, hoặc đang chờ hồi và không còn tài khoản dự bị khả dụng, HUD tự ẩn thẻ. Dải ngay trên lưới hiển thị tài khoản, lý do và thời gian đếm ngược nếu có. Bấm **Hiện thẻ tạm rút** để xem lại (nút đổi sang **Ẩn thẻ tạm rút**) hoặc bấm **Tài khoản & Vai trò** để quản lý dự bị. Thẻ tự hiện khi hạn mức hồi.

### Cố Vấn Điều Hành (`Command Advisor` — `[advisor]` & `POST /api/advisor`)
- Dùng bảng `[advisor]` và `POST /api/advisor` cho thiết lập mới. Các tích hợp cũ dùng `[copilot]` và `POST /api/copilot` vẫn hoạt động.
- Nếu chưa có tài khoản cho **Cố Vấn Điều Hành**, bạn có hai lựa chọn.
  1. Mở **Tài khoản & Vai trò** (Accounts & Roles) để gán một tài khoản CLI cho khung trò chuyện.
  2. Chọn **Kết nối AI (MCP)** để dùng trợ lý bên ngoài.
- Cố vấn đọc trực tiếp mã nguồn dự án ở chế độ chỉ đọc kèm khóa chống sửa đổi SHA-256 (cùng đủ cả 3 Giám khảo, lịch sử điểm, `PROJECT_BRAIN.md` và `BOARD.md`), trên máy chủ hoặc trong Docker `:ro` theo `judge_backend`. Sau mỗi đợt chạy thật, Cố vấn tự động tổng hợp biên bản (hoặc bấm **Tổng hợp đề xuất** / `POST /api/advisor/brief`), tách riêng lỗi chặn P0/P1 và gợi ý P2 không chặn; bạn xem nhanh rồi bấm **Gửi kế hoạch lên bảng nhóm** hoặc **Gửi kế hoạch & Chạy tiếp**. Tạm dừng sau bước Gộp sẽ lưu mốc `layer1_council` để bấm **Tiếp tục** chạy thẳng sang Tầng 1 và Hội đồng. Khi chưa gán tài khoản, khung chỉ vào **Tài khoản & Vai trò** phía trên, không bắt sửa tay `[advisor]`. Khi bạn đổi dự án, hệ thống bỏ qua phản hồi đang chờ. [Máy tính](screenshots/advisor-vi-1440.png) · [Điện thoại](screenshots/advisor-vi-390.png). Toàn bộ lỗi P0/P1 và gợi ý P2 của Hội đồng được ghi đầy đủ vào `COUNCIL_FEEDBACK.md` cho vòng sau (2 Giám khảo kỹ thuật nhận checklist đối chiếu lỗi cũ, Người thử mù vẫn giữ độc lập; timeout mỗi Giám khảo chỉnh qua `judge_timeout_sec`, mặc định `960`s, tối đa `1200`s).

### Hạn mức còn lại trong 5 giờ và 7 ngày

Foundry đọc dữ liệu ngay trên máy, không gọi mạng để hỏi hạn mức khi vẽ giao diện. Với Codex, mỗi hồ sơ đọc `$CODEX_HOME/sessions/`; với hồ sơ Codex API relay (`model_provider` + `base_url`), chạy `foundry -c foundry.toml quota --probe-relay` (hoặc `POST /api/accounts/connect` với `action: "refresh_quota"`) để cập nhật số dư token vào `quota_live.json` (chặn SSRF, không lộ API key/prefix, tự failover khi hết token). Với Antigravity (`agy`) và xAI Grok (`grok`), chạy `foundry -c foundry.toml quota` để xem trạng thái cục bộ, `foundry -c foundry.toml quota --probe-grok` (POSIX) để làm mới hạn mức tuần SuperGrok qua CLI `grok` chính thức không tốn token, hoặc `foundry quota --write <thư_mục_hồ_sơ> --h5 <pt> --week <pt>` để ghi `quota_live.json` nguyên tử (hỗ trợ biến môi trường `FOUNDRY_AGY_QUOTA_FILE` / `FOUNDRY_GROK_QUOTA_FILE`).

Khi thiếu dữ liệu, chẳng hạn khi phiên chỉ được lưu trong Docker hoặc máy từ xa, đồng hồ có thể hiện `--`. Nếu CLI báo hết hạn mức, tài khoản sẽ chờ theo thời gian CLI thông báo hoặc mặc định 5 giờ. Số lượt và thời gian chờ được đặt lại khi khởi động lại máy chủ hoặc thay danh sách thành viên.

### Cần Bạn Hỗ Trợ (Action Needed)
Mục này chỉ xuất hiện phía trên bảng chung khi có việc cần xử lý, chẳng hạn như tài khoản chưa đăng nhập hoặc công cụ đang ngoại tuyến. Nhóm có thể ghi `ACTION_NEEDED:` kèm việc cụ thể lên bảng để báo cho bạn.

Ảnh chụp từng bước trên máy tính và điện thoại
- **Mô phỏng** · [Máy tính](docs/assets/council-gaps/demo-vi-1440.png) · [Điện thoại](docs/assets/council-gaps/demo-vi-390.png) · [Pulse Monitor](docs/assets/council-gaps/preview-pulse-vi.png) · [Mô phỏng](docs/assets/council-gaps/demo-simulate-vi.png) · [Đang chạy](docs/assets/council-gaps/demo-running-vi.png) · [Tạm dừng](docs/assets/council-gaps/demo-paused-vi.png) · [Cố vấn trả lời](docs/assets/council-gaps/demo-advisor-vi.png) · [Kế hoạch đã gửi](docs/assets/council-gaps/demo-plan-sent-vi.png)
- **Dự án và công cụ** · [Kết nối AI](docs/assets/council-gaps/mcp-modal-vi-1440.png) · [MCP di động](docs/assets/council-gaps/mcp-modal-vi-390.png) · [MCP HTTP từ xa](screenshots/mcp-remote-vi-1440.png) · [Cấp quyền OAuth](screenshots/oauth-consent-vi-1440.png) · [OAuth trên điện thoại](screenshots/oauth-consent-vi-390.png) · [Dự án mới](docs/assets/council-gaps/new-project-vi-1440.png) · [Nhập dự án trên điện thoại](docs/assets/council-gaps/new-project-vi-390.png) · [Hủy và Tạo dự án sau khi cuộn](docs/assets/council-gaps/new-project-foot-vi-390.png) · [Mã Bearer từ xa](screenshots/bearer-field-vi-1440.png) · [Nhập từ máy chủ](screenshots/new-remote-vi-1440.png) · [Đã chọn thư mục](screenshots/folder-ready-vi-1440.png) · [Đổi dự án](docs/assets/council-gaps/switch-modal-vi-1440.png) · [Đổi trên điện thoại](docs/assets/council-gaps/switch-modal-vi-390.png) · [Đổi khi đang chạy](screenshots/switch-running-vi-1440.png) · [Hộp riêng](screenshots/separate-vi-1440.png) · [Công cụ](docs/assets/council-gaps/capabilities-vi-1440.png) · [Gắn công cụ](docs/assets/council-gaps/attach-tool-vi-1440.png) · [Gắn trên điện thoại](docs/assets/council-gaps/attach-tool-vi-390.png) · [Tùy chỉnh môi trường](screenshots/environment-vi-1440.png) · [Cần Bạn Hỗ Trợ](screenshots/git-button-vi-1440.png) · [Đồng bộ Git](screenshots/git-sync-vi-1440.png) · [Đẩy Git, PAT & ZIP](screenshots/git-export-vi-1440.png) · [Liên kết PR](screenshots/git-pr-vi-1440.png) · [Đăng nhập GitHub](screenshots/github-login-vi-1440.png) · [Tổng hợp đề xuất](screenshots/council-brief-vi-1440.png) · [Cần Bạn Hỗ Trợ rõ](screenshots/action-needed-vi-1440.png) · [Đã chọn thư mục tải](screenshots/upload-folder-vi-1440.png) · [Đã chọn ZIP](screenshots/upload-zip-vi-1440.png) · [Mở hộp riêng](screenshots/separate-open-vi-1440.png) · [Xếp hàng vai trò](screenshots/roles-queued-vi-1440.png) · [Không tác nhân](screenshots/project-change-vi-390.png) · `screenshots/` (kho Git cục bộ và hồ sơ thử, chưa đăng nhập bên ngoài hay tạo PR)
- **Tài khoản** · [Cấu hình thật & lưu](docs/assets/council-gaps/accounts-live-vi-1440.png) · [Đăng nhập Codex](screenshots/login-codex-vi-1440.png) · [Đăng nhập Grok](screenshots/login-grok-vi-1440.png) · [Đăng nhập AGY](screenshots/login-agy-vi-1440.png) · [Đăng nhập OpenCode](screenshots/login-opencode-vi-1440.png) · [Cấu hình Docker & Giám khảo](screenshots/runtime-panel-vi-1440.png) · [Lệnh POSIX/PowerShell](screenshots/manual-login-claude-vi-1440.png) · [Nhân bản](screenshots/clone-vi-1440.png) · [Số dư relay](screenshots/relay-balance-vi-1440.png) · [Tài khoản dự bị](docs/assets/council-gaps/accounts-backup-vi-1440.png) · [Dự bị di động](docs/assets/council-gaps/accounts-backup-vi-390.png) · [Claude](docs/assets/council-gaps/accounts-claude-vi-390.png) · [Grok](docs/assets/council-gaps/accounts-grok-vi-390.png) · [OpenCode](docs/assets/council-gaps/accounts-opencode-vi-390.png) · [Vai trò mẫu](docs/assets/council-gaps/accounts-opencode-vi.png) · [Chân hộp thoại di động](docs/assets/council-gaps/accounts-foot-vi-390.png)

### Kết Nối Tài Khoản & Phân Vai (`Accounts & Roles`)
Chạy `foundry up --live` hoặc `./start.sh --live`, mở [HUD](http://127.0.0.1:8787/) và bấm **`Tài khoản & Vai trò`**. Kiểm tra nhãn **Cấu hình thật** trước khi phân vai. Lệnh này tự liên kết `foundry.toml`. Nếu đã có cấu hình và muốn bỏ qua bước chuẩn bị, dùng `foundry -c foundry.toml serve`. Bạn có thể quản lý cả 5 CLI (`codex`, `agy`, `claude`, `grok`, `opencode`) ngay trên trình duyệt mà không cần sửa tay `foundry.toml`:
- Bấm **Đăng nhập** trên từng dòng (`codex`, `grok`, `agy`, `opencode` xác nhận mã trong hộp thoại; `claude` chỉ hiện lệnh POSIX và PowerShell sau cú bấm đó). Có thể nhập phiên `$HOME` vào hồ sơ ghi trên nút, hoặc **Nhân bản** một dòng đã đăng nhập. Mỗi dòng hiện trạng thái và hạn mức 5 giờ / 7 ngày khi CLI có dữ liệu.
- Bấm **`+ Thêm tài khoản`** để thêm hồ sơ mới cho bất kỳ CLI nào, rồi chọn trực tiếp vai trò từng dòng trên menu thả xuống (**`Không dùng`**, **`Xây dựng · Chính`**, **`Xây dựng · Dự bị`**, **`Giám khảo · Chính`**, **`Giám khảo · Dự bị`** — `opencode` tự khóa ở chế độ host vì thiếu cờ chỉ đọc — hoặc **`Cố vấn điều hành`**). Các tài khoản **Chính** chạy song song. Tài khoản **Dự bị** mới dùng chung cho các tài khoản chính cùng CLI và vai trò khi gặp lỗi hoặc hết hạn mức (các nhóm ghép sẵn trong `foundry.toml` vẫn giữ nguyên).
- Bấm **Lưu vai trò vào foundry.toml** để giữ thay đổi qua các lần mở lại. Khi một lượt đang chạy, nút xếp hàng thay đổi và chỉ ghi `foundry.toml` sau khi lượt kết thúc ([ảnh](screenshots/roles-queued-vi-1440.png)). **Áp dụng trong bộ nhớ** chỉ xuất hiện khi HUD chưa gắn tệp cấu hình. **Xem thử** trong bản mô phỏng không ghi tệp. Thanh tiêu đề tách bạch trạng thái vòng chạy (**Đang nghỉ / Sẵn sàng / Đang chạy / Đang chốt lượt / Đã tạm dừng**) với trạng thái đăng nhập (**Đăng nhập / Đã đăng nhập / Chỉ mô phỏng**); bấm **Tạm dừng** khi đang chạy sẽ chuyển sang màu xanh lam **Đang chốt lượt** (**Dừng sau hợp nhất**, thẻ **XONG LƯỢT**, bấm **Tiếp tục** để hủy dừng) rồi giữ trạng thái tím **Đã tạm dừng** tới khi bấm **Tiếp tục** từ mốc đã lưu; các slot `agy` truyền cờ `--no-server` để tách biệt daemon OAuth.

---

## Kết nối công cụ và thiết bị

Dự án mới không yêu cầu chọn loại ứng dụng. Hãy cắm thiết bị hoặc khởi động dịch vụ, rồi nhờ **Cố Vấn Điều Hành** hay trợ lý kết nối qua MCP hướng dẫn kiểm tra.

- Bấm **`+ Gắn công cụ / thiết bị`** (`POST /api/tools/add`, `POST /api/tools/remove`) để khai báo bất kỳ dịch vụ HTTP, cầu nối cục bộ, máy chủ MCP ngoài, CLI hay thiết bị nào (`name`, `kind`, `endpoint`, `check_cmd`, `description`, `usage_hint`, kèm tùy chọn `[environment]` như `gpu`, `extra_ports`, `extra_hosts`, `extra_mounts`, `extra_devices`).
- Chọn **Kiểm tra lại khả năng** (`POST /api/capabilities/refresh`) để cập nhật `CAPABILITY_MAP.md`. Viết ví dụ sử dụng cụ thể vào `usage_hint` để hướng dẫn nhóm xây dựng ngay trong lời nhắc.
- Chỉ dùng tệp cấu hình từ nguồn tin cậy vì lệnh kiểm tra phức tạp trong TOML được chạy trên máy chủ.
- **`extra_devices` (`--device`) & `packs/` đa nền tảng:**
  - Trên Linux Docker Zone 1, `[environment].extra_devices = ["/dev/video0"]` truyền `--device /dev/video0` vào container builder (không bao giờ truyền vào Giám Khảo Zone 2).
  - Trên Windows & Android/Redroid, chạy ngay cầu nối 1 lệnh có xác thực Bearer trong `contrib/bridges/` (`win_sandbox_bridge.ps1` cho máy Windows, `adb_bridge.ps1` / `adb_bridge.sh` khóa cứng đúng 1 serial điện thoại/Redroid) — xem hướng dẫn 3 phút tại **[`docs/CONNECT_DEVICES_GUIDE.md`](docs/CONNECT_DEVICES_GUIDE.md)**. Không mở cổng ADB ra Internet. Với `backend = "ssh"` (KVM/VPS), hồ sơ đăng nhập/nhân bản mới trên HUD tự động đồng bộ an toàn sang máy Builder từ xa. Với GPU, kiểm tra `nvidia-smi` trong môi trường chạy của nhóm.

| Gói Môi Trường (`packs/`) | Hệ sinh thái | Thiết lập & Công cụ kiểm tra (`[[tools]]`) |
|---|---|---|
| [`packs/web-fullstack.toml`](packs/web-fullstack.toml) | Node / TS / Python Web + E2E | Cổng `3000/5173/8080`, `node-runtime`, `playwright-browser`, `local-dev-server`, `postgres-local` |
| [`packs/rust-web3.toml`](packs/rust-web3.toml) | Rust, Anchor, Solana / EVM | Cache Cargo, cổng RPC `8899/8545`, `rust-toolchain`, `cargo-clippy`, `anchor-cli`, `local-rpc-validator` |
| [`packs/gpu-ml.toml`](packs/gpu-ml.toml) | PyTorch CUDA & Inference cục bộ | `gpu = true` (`--gpus all`), cache HuggingFace, `nvidia-gpu`, `pytorch-cuda`, `local-inference-api`, `ffmpeg-media` |
| [`packs/mobile-adb.toml`](packs/mobile-adb.toml) | Android ADB, Flutter, RN | Probe ADB đa nền tảng trên host, tùy chọn cầu nối riêng, `adb-bridge`, `adb-connected-device`, `flutter-sdk`, `metro-bundler` |
| [`packs/mcp-and-bridge.toml`](packs/mcp-and-bridge.toml) | MCP ngoài, Host Bridge, Chrome CDP | `host.docker.internal`, `local-mcp-server`, `host-http-bridge`, `chrome-cdp-browser` |

> **Docker mặc định vs. Bật thêm Trình duyệt/Toolchain vs. Dịch vụ test ngoài (Postgres/Redis) & KVM:**
> - Ảnh Docker mặc định nhẹ (Python 3.12 + Node 22 + C/C++ + Codex/Claude). Để AI Team tự mở trình duyệt chụp ảnh test web trong Docker, thêm `--build-arg INSTALL_BROWSER=1` (cài sẵn Chromium + Playwright cho user non-root `foundry`); cần thêm ngôn ngữ/công cụ nào thì truyền `--build-arg INSTALL_TOOLCHAINS="rust go ffmpeg adb db"`.
> - DarkBox **cố ý không bao giờ mount `/var/run/docker.sock`** vào vùng xây dựng Zone 1 (vì lộ `docker.sock` đồng nghĩa leo thang quyền root máy chủ). Với ~90% dự án, 1 container `Dockerfile.sandbox` là đủ toàn bộ. Nếu dự án cần thêm dịch vụ test riêng như PostgreSQL/Redis/MinIO, chỉ cần chạy container dịch vụ đó trên máy chủ rồi nối vào DarkBox qua `host.docker.internal` + **+ Gắn công cụ / thiết bị** (`[[tools]]`) — khi thiếu dịch vụ, đội AI sẽ ghi `ACTION_NEEDED:` lên bảng báo bạn bật giúp. Chỉ khi dự án bắt buộc AI tự chạy Docker-in-Docker hay `systemd` bên trong sandbox mới cần dùng `backend = "ssh"` trỏ tới máy ảo KVM riêng (`contrib/kvm-cloudinit/`).

## Hệ thống file `.md` & 9 bộ Skill tích hợp sẵn

Người dùng mới **không cần tự viết tay file `.md` hay skill nào** để bắt đầu. Khi chạy `./start.sh`, `foundry up`, hoặc `foundry init` + `foundry sync-skills`, hệ thống tự tạo toàn bộ khung bộ nhớ `.md` và đồng bộ **9 bộ skill Apache-2.0 tinh gọn** (chắt lọc toàn bộ vòng đời làm phần mềm) xuống đủ cả 5 hãng CLI (`codex`, `claude`, `agy`, `grok`, `opencode`):

### 1. Các file `.md` đang có sẵn & tác dụng thực tế

| File `.md` | Ai tạo / đồng bộ | Chứa gì & giúp ích gì cho AI Team? |
|---|---|---|
| [`rules/AGENTS.example.md`](rules/AGENTS.example.md) | `sync-skills` tự chép thành `AGENTS.md` / `CLAUDE.md` / `GEMINI.md` / `GROK.md` | **Bộ 12 luật (Tường Cứng, Não Tự Do + Kiểm thử 100% Offline):** khóa chặt bảo mật & kiểm chứng, mở quyền tự chủ truy vết liên đới (Ripple Trace), tự phá `>=3` ca biên, cấm stub và cập nhật `PROJECT_BRAIN.md`. |
| `workspace/PROJECT_BRAIN.md` | Tự tạo bởi `foundry init` | **Bộ nhớ dài hạn của từng dự án:** lưu gọn tính năng đã xác thực, giới hạn còn mở, quyết định kiến trúc và bước kế tiếp — giúp vòng chạy mới hoặc Commander AI mới nối vào hiểu toàn bộ dự án trong vài giây. |
| `workspace/BOARD.md` | Tự tạo bởi `foundry init` | **Bảng tin giao tiếp chung:** tự gộp báo cáo của từng agent (`inbox/`), chỉ thị của bạn, cảnh báo `ACTION_NEEDED:` và nhận xét của Hội đồng Giám khảo (`[HOST GATE VERDICT]`). |
| `workspace/CAPABILITY_MAP.md` | Tự quét bởi `foundry capabilities` | **Bản đồ máy & thiết bị thực tế:** cho AI Team biết chính xác trên máy đang có ngôn ngữ, tool, điện thoại ADB, cầu nối hay MCP ngoài nào đang trực tuyến và cách gọi (`usage_hint`). |
| `evo-arsenal/CATALOG.md` | Tự tạo trong `arsenal_dir` (`$EVO_ARSENAL`) | **Sổ tay kho tích lũy xuyên dự án:** sống sót qua mọi lần tạo dự án mới (`init --new-run`), liệt kê các công cụ `bin/`, thư viện `lib/` và `skills/` tái sử dụng mà AI Team đã xây ở các dự án trước. |
| `workspace/MISSION.md` | Tùy chọn (`--mission-file` / MCP) | **Đề bài nhiệm vụ hiện tại:** ghi rõ yêu cầu mục tiêu và tiêu chí ĐẠT/KHÔNG ĐẠT cho dự án đang chạy. |

### 2. Lệnh `foundry spec` & 9 bộ Skill Apache-2.0 tích hợp sẵn (`skills/*/SKILL.md`)

Chạy `python3 -m darkbox_foundry.cli spec [topic]` (`toml|mcp|import|skills|judge|ssh|docker|bob`) để xuất bản tóm tắt ~750 token cho AI Agent đọc hiểu DarkBox trong 1 lần gọi:

| Tên Skill | Giai đoạn | Hỗ trợ cụ thể cho AI Team |
|---|---|---|
| [`darkbox-plan-and-scope`](skills/darkbox-plan-and-scope/SKILL.md) | Lập kế hoạch & Dọn rác | Rà soát code cũ trước khi sửa, chốt **Canonical Patterns** vào `PROJECT_BRAIN.md` để không nhân bản workaround/dead code, chia việc rõ ràng và sửa gọn đúng chỗ. |
| [`darkbox-peer-coordination`](skills/darkbox-peer-coordination/SKILL.md) | Phối hợp ngang quyền | Tự nhận phần việc không giẫm chân nhau, **cấm `pkill -f`** giết nhầm tiến trình đồng đội (dùng cổng tạm `port=0`), `git add` đúng file mình sửa, gọi `Re-run Judge` sau vá nhỏ. |
| [`darkbox-systematic-debugging`](skills/darkbox-systematic-debugging/SKILL.md) | Gỡ lỗi tận gốc | Tái hiện lỗi trước khi sửa, truy đúng nguyên nhân gốc (kể cả khác biệt Windows/Linux), cấm vá mò, bắt buộc thêm bài test chống tái phát. |
| [`darkbox-ui-craft`](skills/darkbox-ui-craft/SKILL.md) | Giao diện (**Hard CLI**) | Chống giao diện rập khuôn + đính kèm CLI [`ui_viewport_gate.py`](skills/darkbox-ui-craft/scripts/ui_viewport_gate.py) (Playwright bắt tràn ngang, cắt chữ, tương phản nút gradient WCAG AA & PNG `IEND`). |
| [`darkbox-self-trial`](skills/darkbox-self-trial/SKILL.md) | Tự thử 100% Offline | Tự dựng ứng dụng/web cục bộ trên cổng tạm (`127.0.0.1`/sandbox) để bấm thử UX, HTTP/OAuth, thiết bị/ADB **hoàn toàn offline** trước khi phát hành. |
| [`darkbox-security-hygiene`](skills/darkbox-security-hygiene/SKILL.md) | Bảo mật (**Hard CLI**) | Cô lập hồ sơ từng vai + đính kèm CLI [`secret_git_gate.py`](skills/darkbox-security-hygiene/scripts/secret_git_gate.py) (quét cây mã, `.zip`/`.gz`, IP nội bộ & toàn bộ lịch sử Git, tự kéo ngược skill từ SSH/KVM). |
| [`verification-first`](skills/verification-first/SKILL.md) | Kiểm chứng trước chốt | Bắt chạy toàn bộ bộ test (`rc=0`), soi ảnh chụp màn hình thật và chạy bộ quét rò rỉ trước khi báo `STATUS: MISSION_COMPLETE`. |
| [`darkbox-self-evolving-memory`](skills/darkbox-self-evolving-memory/SKILL.md) | Rào chắn cứng & Tích lũy | **Hard-Gate-First (`Lỗi → Gate`)**: lỗi lặp lại lần thứ 2 bắt buộc biến thành test/lint chạy trong `verify_cmd` trước, rồi mới ghi công cụ/skill tái sử dụng vào `$EVO_ARSENAL`. |
| [`darkbox-3d-bob`](skills/darkbox-3d-bob/SKILL.md) | Dựng 3D / GLB tùy chọn | Điều khiển engine 3D 1 file tĩnh MIT `bndrwe/bob` (`bob spec`, kiểm tra hình học tự động, `--preview`) để xuất GLB/STL/OBJ/STEP/FBX, ảnh render và tài nguyên 3D cho Three.js/Remotion. |

### 3. Lời khuyên thực tế khi sử dụng & mở rộng `.md` / Skill

1. **Ít nhưng sắc & Ưu tiên Rào chắn cứng (Hard-Gate-First):** Repo đóng gói **9 skill tập trung** để giữ ngữ cảnh sạch. Đừng chỉ nhắc lỗi lặp lại bằng lời trong `.md` — hễ AI lặp lỗi lần thứ 2, hãy viết ngay 1 bài test hoặc lint chạy trong `verify_cmd` để Layer 1 tự chặn vĩnh viễn.
2. **Đóng gói bài học riêng vào `SKILL.md`:** Những quy tắc phán đoán (phong cách thiết kế, kịch bản kiểm thử riêng) viết thành `SKILL.md` ngắn trong `./skills/` (dự án hiện tại) hoặc `./evo-arsenal/skills/` (dùng chung mãi mãi) rồi chạy `foundry sync-skills`.
3. **Tách biệt luật nội bộ & skill riêng khỏi Git công khai:** Thả thẳng các thư mục `<ten-skill>/SKILL.md` hoặc tệp luật `.md` riêng vào thư mục mẫu đã có sẵn [`custom-skills/`](custom-skills/README.md) (được `.gitignore` chặn đẩy nhầm lên Git), trỏ `[foundry].rules_file` và `[environment].extra_skill_dirs = ["./custom-skills"]` trong `foundry.toml` rồi chạy `foundry sync-skills` — DarkBox tự đồng bộ sang đủ 5 hãng CLI (`codex`, `claude`, `grok`, `agy`, `opencode`). Bạn cũng có thể cài skill cộng đồng (`npx skills add ...`) vào `custom-skills/`. Để nối thiết bị/MCP ngoài, xem [`docs/MCP_GUIDE.md`](docs/MCP_GUIDE.md) và [`docs/CONNECT_DEVICES_GUIDE.md`](docs/CONNECT_DEVICES_GUIDE.md).

---

## Yêu Cầu Hệ Thống

| Mức độ | CLI Slots | Hệ điều hành | Môi trường | CPU / RAM / Ổ cứng | Mức cô lập |
|---|---|---|---|---|---|
| **Demo (`demo`)** | **0** | Linux, macOS, Win11/WSL2 | Python `>=3.11`, Git | 2c / 2 GiB / 200 MB | Thư mục tạm dùng xong xóa |
| **Local (`local`)** | **`>= 2`** | Linux, macOS, Win11/WSL2 | Python `>=3.11`, Git, CLIs | 4c / 8 GiB / 10 GiB | Cô lập `HOME`; dùng chung FS & mạng host |
| **Docker (Khuyên dùng)** | **`>= 2`** (2–4) | Linux, macOS, WSL2 | Python `>=3.11`, Git, Docker `>=24` | 4–8c / 16 GiB / 30 GiB | Non-root `--cap-drop=ALL`, mặc định `--network none` |
| **SSH / Cụm KVM** | **4–6** | Linux KVM / Proxmox / VPS | Python `>=3.11`, OpenSSH, Docker | 16–32c / 24–32 GiB / 100+ GiB | Nhân VM riêng + tùy chọn tường lửa L3 phía host |

---

## Kiến Trúc Hai Vùng (Dual-Zone) & Cấu Hình Mẫu `v0.4.7`

```mermaid
flowchart LR
  CMD["Tầng 0: Commander AI (MCP stdio / HTTP) + Cố Vấn Điều Hành ([advisor])"] -->|Chỉ thị / Send Plan| BOARD
  subgraph Z1["Zone 1: Vùng Build Cô Lập (Docker / SSH / Local)"]
    B1["Đội Builder Ngang Hàng 1..N (profile_dirs failover)"] <--> BOARD["BOARD.md + Git + darkbox-runs/"]
    ENV["[environment] + [[tools]] -> CAPABILITY_MAP.md"] --> B1
    B1 <--> ARS["Kho Công Cụ Chung (arsenal_dir -> $EVO_ARSENAL)"]
  end
  subgraph Z2["Zone 2: Kiểm Chứng & Hội Đồng Chỉ Đọc"]
    L1["Layer 1: Quét dữ liệu nhạy cảm + verify_cmd (Docker, SSH hoặc máy chủ)"] --> L2["Layer 2: Hội Đồng Độc Lập + Người thử lần đầu"] --> HUD["Live Web HUD (EN | VI + MCP + Open Live App)"]
  end
  BOARD -. "Mã nguồn, CAPABILITY_MAP.md, ảnh chụp" .-> L1
  L2 -. "[HOST GATE VERDICT] + live_status.json" .-> BOARD
```

- **Kiểm chứng 100% Offline trên bản cục bộ (không kẹt chờ deploy):** Dù kéo dự án từ GitHub hay thư mục sẵn có, toàn bộ quy trình xây dựng, dựng web/API tạm trên `127.0.0.1`/sandbox, chạy Playwright/unit test và chấm duyệt Hội đồng Vùng 2 đều diễn ra **100% offline trên bản ứng viên cục bộ** (Hội đồng không bao giờ đánh trượt chỉ vì web thật/GitHub ngoài chưa deploy). Chỉ đẩy Git/deploy **1 lần duy nhất sau khi Hội đồng chấm ĐẠT**.
- **Tự đồng bộ Skill Mềm & Cứng hai chiều:** Skill AI Team tự viết trong `$EVO_ARSENAL/skills/` (kể cả `scripts/*.py` từ máy SSH/KVM) được tự động quét bí mật và kéo ngược về host, nạp đều cho mọi Builder, Giám khảo và Cố vấn sau mỗi vòng.

Xem mẫu đầy đủ có chú thích tại [`foundry.example.toml`](foundry.example.toml) và phân tích ranh giới bảo mật tại [`docs/SECURITY_MODEL.md`](docs/SECURITY_MODEL.md):

```toml
[foundry]
name = "my-darkbox-foundry"
backend = "docker"           # "docker" (khuyên dùng), "local", hoặc "ssh"
judge_backend = "docker"     # container /workspace:ro riêng cho từng Giám Khảo (hoặc host chỉ đọc; judge_timeout_sec = 960, giới hạn [60, 1200])
docker_network = "none"      # mặc định chặn mạng; bật "bridge" + allow_oauth_egress = true cho CLI cloud
allow_oauth_egress = false   # mặc định không mount /profile; bật true khi cần OAuth trong container
ui_language = "en"           # "en" hoặc "vi" (giao diện Web HUD)
report_language = "en"       # "en" hoặc "vi" (ngôn ngữ báo cáo của Builder / Giám Khảo / Cố Vấn)
verify_cmd = ["python3", "-m", "unittest", "discover", "-v"]  # verify_timeout_sec = 300 (giới hạn [60, 1800])
# preview_cmd = ["python3", "app.py"]  # chỉ chạy ở backend = "local" tin cậy

[advisor]
adapter = "codex"            # "agy", "claude", "codex", hoặc "grok" (chỉ đọc; [copilot] vẫn tương thích ngược)
profile_dirs = ["~/.darkbox-profiles/codex-advisor"]
model = "gpt-6.3-astra"
reasoning_effort = "medium"
```

### Quy Trình Chạy Sản Xuất & Lưu Trữ Trước (Archive-First — Không Bao Giờ `rm -rf`)

```bash
# 1. Kiểm tra máy & sinh foundry.toml
python3 -m darkbox_foundry.cli doctor --write-config foundry.toml

# 2. Dựng image sandbox Zone 1 (chọn CLI cần cài: codex, claude, opencode, all, none)
docker build -f Dockerfile.sandbox --build-arg INSTALL_CLIS="codex claude" -t darkbox-foundry-sandbox:latest .

# 3. Khởi tạo không gian làm việc (hoặc nhập dự án có sẵn từ thư mục / link GitHub) & đồng bộ luật/kỹ năng
python3 -m darkbox_foundry.cli -c foundry.toml init --title "Du An Dau Tien"
python3 -m darkbox_foundry.cli -c foundry.toml init --new-run --title "Du An Co San" --from /duong/dan/du-an
python3 -m darkbox_foundry.cli -c foundry.toml init --new-run --title "Repo GitHub" --from https://github.com/org/repo.git
python3 -m darkbox_foundry.cli -c foundry.toml sync-skills

# 4. Chạy vòng lặp Dual-Zone kèm Live Web HUD trên cùng 1 terminal (hoặc `foundry mcp` cho Commander AI)
python3 -m darkbox_foundry.cli -c foundry.toml run --serve 8787 --verify-cmd "python3 -m unittest discover -v"

# Chuyển đổi dự án an toàn không mất dữ liệu cũ
python3 -m darkbox_foundry.cli -c foundry.toml list-runs
python3 -m darkbox_foundry.cli -c foundry.toml switch-run <archived_run_name>
```

### Đưa Dự Án Đã Làm Sẵn Vào DarkBox (Thủ Công, Link GitHub, hoặc Nhờ AI Đẩy Vào)

Ngoài chế độ `demo`, bạn có **3 cách** nhập dự án. DarkBox lưu dự án hiện tại vào `darkbox-runs/` trước khi nhập và giữ tệp `PROJECT_BRAIN.md` nếu có. Thư mục trên máy chủ giữ lịch sử Git. Liên kết HTTPS chỉ lấy bản mới nhất. Khi tải lên từ trình duyệt, hệ thống bỏ qua `.git`.

1. **Qua Web HUD (`+ Dự án mới` & `Đồng bộ Git`):** Bấm **`Chọn thư mục từ máy`** (`Upload Folder`) hoặc **`Chọn tệp .zip`** (`Upload .zip`) ngay từ trình duyệt (dùng được cả khi DarkBox đặt trên máy chủ từ xa; tải thư mục tự bỏ qua `.git`, thư mục bí mật hồ sơ, các tệp `.env`/khóa phổ biến và cache nặng ngay trước khi gửi), hoặc dán liên kết GitHub/GitLab `https://` hay đường dẫn thư mục trên máy chủ *(đường dẫn trên máy chủ khi truy cập từ xa cần dán Mã Bearer ngay trong hộp thoại `+ Dự án mới` hoặc trong mục Khả năng & Công cụ)*. Bỏ trống lệnh kiểm thử để tự nhận diện rồi bấm **`Bắt đầu chạy`** khi sẵn sàng. Nút **`Đồng bộ Git`** giúp kéo commit mới từ GitHub (tự ghi `[GIT SYNC]` vào `BOARD.md`), đẩy code đội AI lên nhánh PR an toàn (tự quét bí mật, không force-push, PAT chỉ giữ trong RAM hoặc dùng SSH/`gh` máy chủ), hoặc **Tải `.zip` mã nguồn**.
2. **Qua CLI hoặc copy thủ công vào Kho dự án:** Chạy `foundry -c foundry.toml init --new-run --title "<Tên>" --from <thu-muc-hoac-link-https>`, **hoặc** copy thư mục dự án sạch vào `darkbox-runs/<ten-du-an>/` rồi chọn ở mục **Kho dự án → Đổi dự án** trên HUD.
3. **Nhờ AI ngoài đẩy vào qua MCP:** Bảo AI điều hành (Antigravity, Claude Code, Codex CLI, Cursor, Grok CLI, hoặc Web MCP) gọi công cụ `darkbox_projects(action="import", title="<Tên>", source="<thu-muc-hoac-link-https>", mission="...")`.

**Đăng nhập GitHub.** Trong **Đồng bộ Git**, nút **Đăng nhập GitHub** hiện khi máy chủ chưa có phiên `gh` ([nút](screenshots/git-sync-vi-1440.png), [mã thiết bị](screenshots/github-login-vi-1440.png)). Bấm nút, mở trang thiết bị của GitHub và nhập mã một lần. Foundry dùng phiên đó để kéo và đẩy, không chạy `gh auth setup-git`, và không ghi mã lên bảng. Để trống PAT để dùng `gh` hoặc SSH trên máy chủ. Ô địa chỉ là **URL HTTPS từ xa** cho GitHub hoặc GitLab (chỉ `https://`, không phải SSH). GitLab không dùng nút GitHub: dán URL `https://` và PAT một lần, hoặc dùng SSH. [Đã chọn thư mục](screenshots/folder-ready-vi-1440.png) hiện số tệp trước khi tạo ([thư mục](screenshots/upload-folder-vi-1440.png), [ZIP](screenshots/upload-zip-vi-1440.png)).

**Bảng kiểm bắt buộc — Đẩy NHỮNG GÌ vào và KHÔNG ĐẨY gì (cho cả người làm thủ công lẫn khi nhờ AI đẩy folder dự án):**

| Mức độ | Cần đưa vào / Tuyệt đối bỏ ra | Vì sao rất quan trọng trong DarkBox |
|---|---|---|
| **BẮT BUỘC CÓ** | Toàn bộ mã nguồn, bộ test và file khai báo thư viện (`package.json`, `pyproject.toml`, `Cargo.toml`, `go.mod`, lockfile) | Để đội AI Zone 1 cài lại môi trường sạch và chạy lệnh test thật. |
| **RẤT NÊN CÓ** | **`PROJECT_BRAIN.md`** (hoặc `README.md` tóm tắt kiến trúc): liệt kê tính năng đã xong, lỗi còn tồn đọng và bước cần làm tiếp (luôn kiểm chứng offline cục bộ, không cột PASS vào URL production chưa deploy) | Tránh đội AI sửa hỏng tính năng đang chạy tốt hoặc tốn 1–2 vòng chỉ để đoán cấu trúc dự án. |
| **RẤT NÊN CÓ** | **`MISSION.md`** (hoặc mục tiêu ban đầu) + lệnh kiểm tra thật `verify_cmd` (VD: `pytest -q`, `npm test`, `cargo test`) + `.env.example` (chỉ có tên biến mẫu, không có giá trị thật) + dữ liệu test mẫu nhỏ | Cho cả Builder Zone 1 và Hội đồng Giám khảo Zone 2 tiêu chí ĐẠT/KHÔNG ĐẠT rõ ràng ngay từ vòng 1. |
| **TÙY CHỌN** | Thư mục `.git/` và file `AGENTS.md` / `skills/` riêng của dự án | Giữ lịch sử commit và quy ước riêng (`.git/hooks` tự bị loại trừ khi import nội bộ). |
| **TUYỆT ĐỐI KHÔNG ĐẨY** | File bí mật thật (`.env`, `.env.local`, `*.pem`, `*.key`, `id_ed25519`, token OAuth/API, bản dump DB khách hàng thật) | Kiểm tra tệp trước khi nhập. Foundry bỏ qua thư mục hồ sơ như `.aws`, `.ssh` ở mọi cấp và từ chối nhập nếu Git còn lưu chúng trong vùng chờ commit hoặc lịch sử. Khi [bị chặn tải ZIP](screenshots/zip-blocked-vi-390.png), hãy xóa khóa riêng hoặc mã truy cập trong tệp rồi thử lại. |
| **KHÔNG CẦN ĐẨY** | Thư mục cache nặng & symlink (`node_modules/`, `.venv/`, `venv/`, `.venvs/`, `.evo-venv/`, `target/`, `.next/`, `.nuxt/`, `__pycache__/`, `.pytest_cache/`, `.mypy_cache/`, `.ruff_cache/`) | Làm phình kho lưu trữ và dễ gãy symlink khi đồng bộ Docker/KVM SSH; lệnh `import` và đồng bộ SSH tự bỏ qua các thư mục cache này (riêng `dist/`, `build/`, `external_tools/` được `import` bỏ qua nhưng vẫn đồng bộ khứ hồi trong vòng SSH). |
| **GẮN THAY VÌ COPY** | Dữ liệu thô, video, bộ trọng số AI nặng (>100 MB) | Giữ `/workspace` nhẹ — gắn chỉ đọc qua `[environment].extra_mounts` thay vì copy vào thư mục dự án. |

> **Câu lệnh mẫu nếu bạn nhờ AI (Antigravity / Codex / Claude / Cursor / Gemini Web) đẩy dự án có sẵn vào DarkBox:**
> *"Hãy rà soát thư mục `<duong-dan-du-an>` trước: đảm bảo không copy file bí mật `.env`/key và bỏ qua cache nặng (`node_modules`, `.venv`, `target`); tạo hoặc cập nhật `PROJECT_BRAIN.md` ghi rõ tính năng đã xong, giới hạn hiện tại và lệnh test thật; sau đó đẩy dự án vào DarkBox bằng `darkbox_projects(action='import', title='...', source='...')` và gọi `darkbox_run_control(action='judge', mode='council')` để chấm hiện trạng gốc trước khi sửa code."*

> **Theo dõi hạn mức 5 giờ / 7 ngày & token relay:** HUD tự đọc hạn mức còn lại từ log phiên Codex (`sessions/**/*.jsonl`), số dư token Codex API relay (`foundry -c foundry.toml quota --probe-relay`, chặn SSRF và không ghi bí mật) và tệp `quota_live.json` trong từng hồ sơ AGY (`agy`) hoặc Grok (`grok`). Dùng `foundry -c foundry.toml quota --probe-grok` (hoặc `POST /api/accounts/connect` với `action: "refresh_quota"` trên Linux/macOS) để lấy phần trăm tuần + giờ đặt lại SuperGrok từ CLI `grok` chính hãng (tốn 0 token LLM), hoặc `foundry quota --write <thu-muc-ho-so> --h5 <pct> --week <pct>` để ghi nguyên tử `quota_live.json`.

---

## Kiểm Chứng & Phát Hiện Rò Rỉ

```bash
# 1. Kiểm tra cú pháp & bộ kiểm thử chuẩn Python stdlib (0 gói ngoài)
python3 -m py_compile darkbox_foundry/*.py tests/*.py scripts/*.py
python3 -m unittest discover -s tests -v

# 2. Kiểm tra trình cài đặt & kiểm thử trình duyệt thật Playwright (Desktop 1440×900 & Mobile 390×844)
bash -n install.sh start.sh && ./install.sh --check
python3 scripts/check_demo.py "http://127.0.0.1:8080/" "$HOME/foundry-browser-proof" --live-host 127.0.0.1
python3 -m scripts.check_hud_layout --output evidence
```

- **Bằng chứng kiểm chứng (`v0.4.7`):** Xem nhật ký đầy đủ các bài test unit, telemetry token relay & tự failover, cấu hình `judge_timeout_sec` + giám khảo kỹ thuật đọc workspace chỉ đọc, MCP `stdio` + HTTP `401`/`200` fail-closed, song ngữ `EN | VI`, gắn/gỡ công cụ, gói `packs/` đa nền tảng, tương thích Windows, Dual-Docker và ảnh chụp Playwright tại [`docs/VERIFICATION_EVIDENCE.md`](docs/VERIFICATION_EVIDENCE.md).
- **Vệ sinh Layer 1 (`darkbox_foundry/judge.py`):** Tự động chặn phát hành nếu phát hiện khóa riêng tư PEM, token API/GitHub/AWS/Slack/Google, bí mật hồ sơ bị sao chép hoặc mã hóa, hoặc địa chỉ IP nội bộ RFC 1918 / RFC 6598.

## Giấy Phép

[Apache License 2.0](LICENSE) — xây dựng cho kỹ sư hệ thống, đội ngũ phát triển và lập trình viên độc lập cần một nhà máy AI đa hãng tự chủ, minh bạch và kiểm chứng được. Xem [`NOTICE`](NOTICE) để biết thông tin ghi nhận tác giả.
