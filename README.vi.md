# DarkBox Foundry

[English](README.md) | [Tiếng Việt](README.vi.md)

DarkBox Foundry giúp bạn giao một dự án cho nhiều trợ lý lập trình, theo dõi từng vòng làm việc và kiểm tra sản phẩm trước khi nhận bàn giao. Nhóm xây dựng làm việc chung ở Vùng 1. Hội đồng ở Vùng 2 đọc mã, xem ảnh chụp và đánh giá trải nghiệm của người dùng.

[![Version](https://img.shields.io/badge/version-0.4.3-F59E0B?style=flat-square)](#) [![Python >= 3.11](https://img.shields.io/badge/python-%3E%3D3.11-22C55E?style=flat-square)](#yêu-cầu-hệ-thống) [![Runtime Deps: 0](https://img.shields.io/badge/runtime%20deps-0-14F195?style=flat-square)](#kiểm-chứng--phát-hiện-rò-rỉ) [![CLI Slots: >= 2](https://img.shields.io/badge/CLI%20slots-%3E%3D2%20%280%20cho%20demo%29-A78BFA?style=flat-square)](#vì-sao-cần-nhiều-hãng-và-nhiều-vai-trò) [![License: Apache-2.0](https://img.shields.io/badge/license-Apache--2.0-22C55E?style=flat-square)](LICENSE)

![DarkBox Foundry Live Web HUD — Desktop 1440×900](docs/assets/foundry-hud-desktop.png)
![DarkBox Foundry Live Web HUD — Mobile 390×844](docs/assets/foundry-hud-mobile.png)

**Đăng nhập và hạn mức dùng chung.** Foundry gọi trực tiếp CLI chính thức của từng nhà cung cấp. Bạn đăng nhập như bình thường và tuân thủ điều khoản của họ. Foundry không thu thập dữ liệu trái phép, không dùng proxy mô phỏng giao thức riêng hay công cụ chia sẻ mã truy cập trái phép.

Bạn có thể đăng nhập cùng một tài khoản vào nhiều hồ sơ CLI tách biệt, chẳng hạn một Builder và một Judge hoặc hai vị trí chạy song song. Mọi vị trí dùng cùng tài khoản đều dùng chung hạn mức 5 giờ và hằng tuần nếu nhà cung cấp áp dụng các giới hạn này. Muốn có hạn mức độc lập, hãy dùng các tài khoản riêng. Bảng điều khiển hiện email đăng nhập khi CLI cung cấp nên chỉ chia sẻ với người vận hành đáng tin cậy.

**Dùng DarkBox đúng cách (Nhà máy xây phần mềm vs. Phần mềm vận hành ERP/CRM):** DarkBox Foundry là **phòng IT & R&D tự hành**, không phải phần mềm kế toán hay ERP chạy trực tiếp. Nếu bạn muốn xây một hệ thống quản trị công ty thu nhỏ (backend, frontend, CRM, quản lý kho, hóa đơn, dòng tiền, báo cáo lợi nhuận, hay trợ lý hỗ trợ email), hãy dùng DarkBox để **tự dựng, tự kiểm thử, vá lỗi và nâng cấp liên tục** phần mềm kèm cơ sở dữ liệu chuẩn giao dịch đó — rồi cho hệ thống chạy độc lập ở môi trường production, thay vì để các vòng AI tự cộng trừ tồn kho hay giữ sổ tiền bạc trực tiếp.

---

## Ba cách bắt đầu

### Cách 1 — Cài trên máy mới bằng `install.sh` hoặc `install.ps1`
Chỉ cần tải đúng file `install.sh` hoặc `install.ps1` từ kho lưu trữ tin cậy của bạn (không cần clone Git trước; cả hai đều nhận biến môi trường `FOUNDRY_REPO_URL`). Trên Linux mới (Ubuntu/Debian/Fedora/Arch), macOS, VPS không màn hình, hoặc Windows 10/11 sạch (cài Git, Python, Node.js LTS qua `winget`), trình cài đặt sẽ chuẩn bị môi trường, tùy chọn cài Docker và các CLI AI (`codex`, `claude`, `opencode`), tải mã nguồn và khởi chạy `foundry up`.

```bash
# Linux / macOS / VPS không màn hình (hỗ trợ --check và --dry-run)
bash install.sh --check
printf "Đường dẫn HTTPS Git của kho mã nguồn: "
read -r repo
bash install.sh --repo "$repo" --install-clis "codex claude"

# Máy chủ Linux không có màn hình ($DISPLAY trống): giữ HUD trên 127.0.0.1 và mở hầm SSH từ máy cá nhân
ssh -L 8787:127.0.0.1:8787 <user>@<your-server-host>
# Đăng nhập OAuth cho Codex trên máy chủ không trình duyệt:
codex login --device-auth
```

```powershell
# Windows 10/11 sạch qua winget (hỗ trợ -Check và -DryRun)
.\install.ps1 -Check
.\install.ps1 -RepoUrl (Read-Host "Repository HTTPS clone URL") -InstallClis "codex claude"
```

### Cách 2 — Dùng thử miễn phí hoặc chạy dự án thật từ mã nguồn
Mở thư mục dự án. Bạn cần Git và Python 3.11 trở lên. Trên Windows, nếu máy dùng trình khởi chạy Python, hãy thay `python3` bằng `py -3`.

```bash
# Trải nghiệm HUD tương tác ngay lập tức không cần tài khoản AI (Pipeline 4 giai đoạn + Cố Vấn Demo + Pulse Monitor)
python3 -m darkbox_foundry.cli demo --host 127.0.0.1 --port 8080

# Khởi động 1 lệnh: tự chạy doctor, dựng image sandbox nếu Docker đang mở (bỏ qua bằng --no-docker-build),
# sinh foundry.toml nếu chưa có, chạy init + sync-skills + capabilities và mở Web HUD
# (tự chuyển sang demo + hướng dẫn đăng nhập nếu chưa đủ >= 2 CLI slot đã đăng nhập)
./start.sh                    # hoặc: start.bat trên Windows

# Tùy chọn cài lệnh ngắn `foundry` trong môi trường ảo (tránh lỗi PEP 668 trên Ubuntu 24.04 / Debian 12+)
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -e . && foundry up --host 127.0.0.1 --port 8787
```

Mở [http://127.0.0.1:8080/](http://127.0.0.1:8080/) (hoặc `:8787` khi dùng `foundry up`). Web HUD mặc định chỉ lắng nghe trên loopback (`127.0.0.1`) và không có màn hình đăng nhập người dùng tích hợp; chỉ dùng `--host 0.0.0.0` trong mạng LAN tin cậy hoặc sau reverse proxy có xác thực (xem [`docs/SECURITY_MODEL.md`](docs/SECURITY_MODEL.md)).

### Cách 3 — Nhờ trợ lý AI hỗ trợ cài đặt
Sau khi tải mã nguồn, hãy gửi hướng dẫn dưới đây cho trợ lý trên máy. Kiểm tra các lệnh và quyền truy cập trước khi cho phép trợ lý cài phần mềm hay kết nối thiết bị. Xem thêm [hướng dẫn thiết lập](AI_BOOTSTRAP_PLAYBOOK.md).

```text
Mở kho mã nguồn darkbox-foundry và đọc toàn bộ AI_BOOTSTRAP_PLAYBOOK.md.
1. Chạy `python3 -m darkbox_foundry.cli doctor` để kiểm tra phiên bản Python, Git, Docker daemon/image, các phiên đăng nhập OAuth hiện có trong $HOME, và xác nhận máy đã đủ >= 2 CLI slot hay chưa.
2. Nếu chưa đủ 2 slot đã đăng nhập, giải thích rõ các lựa chọn (`2x agy`, `agy + codex`, `claude + codex`, hoặc `codex + grok`) và khởi chạy `python3 -m darkbox_foundry.cli demo --host 127.0.0.1 --port 8080` để tôi xem Live Web HUD tại `http://127.0.0.1:8080/`.
3. Tạo `foundry.toml` bằng `python3 -m darkbox_foundry.cli doctor --write-config foundry.toml`, hỗ trợ tôi gắn gói môi trường phù hợp trong `packs/` (`web-fullstack.toml`, `rust-web3.toml`, `gpu-ml.toml`, `mobile-adb.toml`, hoặc `mcp-and-bridge.toml`) cùng các công cụ tùy chỉnh, dựng `Dockerfile.sandbox` nếu máy có Docker, chạy `init` + `sync-skills`, và kiểm tra bộ test trước khi báo cáo kết quả thật.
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

Máy chủ MCP tích hợp dùng JSON-RPC 2.0. Chọn cách kết nối phù hợp với ứng dụng của bạn.

1. **Local `stdio` (Antigravity / Claude Code / Cursor / Codex CLI / Grok CLI):**
   - Chạy `foundry mcp --print-config` (hoặc tham khảo [`.mcp.json.example`](.mcp.json.example)) để lấy đoạn cấu hình chuẩn với đường dẫn tuyệt đối tới `foundry.toml`.
   - Chạy trực tiếp từ mã nguồn: `python3 -m darkbox_foundry.cli mcp --config foundry.toml`.
2. **Streamable HTTP (`POST /mcp`) & OAuth 2.1 DCR tích hợp sẵn (cho Gemini Web / ChatGPT Web / Claude Web hoặc máy chủ từ xa):**
   - Chọn **Kết nối AI (MCP) → Sao chép cấu hình MCP**, hoặc mở đường dẫn `https://<ten-mien>/mcp` qua HTTPS (Cloudflare Tunnel / Tailscale Funnel / reverse proxy) để nối trực tiếp **Gemini Web (`Connectors -> + Custom`, để trống Client ID/Secret)**, **ChatGPT Web** và **Claude.ai Web**.
   - DarkBox tích hợp sẵn **OAuth 2.1 + Dynamic Client Registration (RFC 7591) + PKCE `S256`** (`/.well-known/*`, `/oauth/register`, `/oauth/authorize`, `/oauth/token`) — trang xác nhận quyền yêu cầu chính người vận hành nhập **DarkBox MCP Token** mới cấp quyền.
   - Mọi kết nối từ ngoài không có Bearer Token hoặc OAuth Access Token hợp lệ đều bị chặn `HTTP 401` kèm header `WWW-Authenticate`. Mã tự sinh lưu tại `ops_room_dir/mcp.token` (POSIX `0600`); nếu đặt `FOUNDRY_MCP_TOKEN` hoặc `--mcp-token` thì cả máy cục bộ cũng phải gửi mã.
3. **12 công cụ điều hành và kiểm tra**
   - Quan sát & chẩn đoán: `darkbox_status`, `darkbox_doctor`, `darkbox_read_board`, `darkbox_read_verdict`, `darkbox_workspace_read` (chỉ đọc, chặn path-traversal và file bí mật), `darkbox_screenshot` (liệt kê ảnh hoặc trả về trực tiếp khối `image/png` dạng base64 để Commander AI nhìn thấy giao diện thật).
   - Điều phối nhà máy: `darkbox_projects` (`list` / `new` / `switch`), `darkbox_directive` (ghi chỉ thị lên `BOARD.md`, tùy chọn cập nhật `MISSION.md` và khởi chạy vòng), `darkbox_run_control` (`start` / `pause` / `resume`), `darkbox_config` (đọc hoặc cập nhật các tham số an toàn trong allowlist), `darkbox_accounts` (`list` / `check` / `assign`, tuyệt đối không trả về OAuth token thô), `darkbox_tools` (`list` / `attach` / `remove` / `refresh` `CAPABILITY_MAP.md`).
4. **Giới hạn quyền truy cập** — MCP cho phép điều hành toàn bộ quy trình và xem ảnh sản phẩm mà không cấp trình lệnh tùy ý với quyền root trên máy chủ. Một vòng làm việc vẫn có thể chạy mã dự án. Chỉ cấp quyền cho các ứng dụng đáng tin cậy. Giữ bảng điều khiển ở `127.0.0.1` hoặc đặt sau lớp xác thực riêng có HTTPS. Mã MCP không bảo vệ mọi đường dẫn của bảng điều khiển. Không ghi mã vào kho mã, ảnh chụp hay bảng chung. Xem hướng dẫn cấu hình chi tiết từng ứng dụng AI (Antigravity, Claude Code, Cursor, Codex CLI, Grok CLI, Web MCP) và cách gắn MCP ngoài / ADB / USB / Direct SSH / Tailscale SSH tại **[`docs/MCP_GUIDE.md`](docs/MCP_GUIDE.md)**.

### Chọn ngôn ngữ giao diện và báo cáo

- Dùng **EN | VI** để đổi đồng thời ngôn ngữ giao diện và báo cáo mà không cần tải lại trang. Nếu muốn nhận báo cáo bằng ngôn ngữ khác, hãy chọn lại ở mục **Báo cáo AI** trong bảng cố vấn.
- Trong `[foundry]`, đặt `ui_language` cho giao diện và `report_language` cho báo cáo của nhóm xây dựng, hội đồng và cố vấn. Cả hai nhận `"en"` hoặc `"vi"`, mặc định là `"en"`.

---

## Vì sao cần nhiều hãng và nhiều vai trò?

[Ghi chép kỹ thuật](docs/FIELD_NOTES.md) trình bày đầy đủ những bài học thực tế từ phiên bản `v0.2.0` đến `v0.4.3`.

### Chia sẻ kinh nghiệm thực chiến: AI Team + Giám Khảo làm được gì, và vì sao vẫn cần Con Người?

Sau hơn 13 vòng tự dùng DarkBox Foundry để xây dựng chính nó (dogfooding), kết quả thực tế chia rất rõ theo tỷ lệ **~85% / 15%**:
- **AI Team ngang hàng + Hội đồng Giám khảo 3 hãng giải quyết tốt (~85%):** Kiến trúc, chia việc sửa nhiều file song song, bộ test tự động, biên bảo mật Docker/MCP, kiểm tra rò rỉ bí mật, và chấm giao diện desktop/mobile bằng ảnh thật.
- **Những điểm AI Team + Giám khảo vẫn dễ bỏ sót nếu thiếu con người (~15%):**
  1. **Trải nghiệm bấm thật kiểu người dùng khó tính (Adversarial UX):** AI viết test thường chỉ kiểm tra kịch bản chuẩn (*"1 hồ sơ chỉ giữ 1 vai trò"* → PASS), nhưng người thật ngồi bấm đổi 1 hồ sơ đang là `Builder` sang `Judge` lại gặp bẫy kẹt 2 đầu, hoặc tạo 6 slot Codex mới thấy nút `Device Login` phải gắn trên **từng hàng hồ sơ** thay vì 1 nút chung dưới đáy.
  2. **Độ lệch giao thức ở ứng dụng ngoài đời thật:** Khi cắm thử thật vào **Gemini Web**, hệ thống mới lộ ra các yêu cầu thực tế mà mock không thấy (`HEAD /mcp`, OAuth 2.1 RFC 7591 DCR + PKCE `S256`, và `Transfer-Encoding: chunked` không gửi `Content-Length`).
  3. **Quyết định sản phẩm & điểm dừng:** Con người (kết hợp **Commander AI** qua MCP hoặc Cố Vấn Điều Hành) vẫn là người cầm lái, tránh AI tự vẽ thêm tính năng thừa hoặc bỏ sót nhu cầu cốt lõi.
- **Cách khép kín vòng học cho AI Team:** Mỗi lỗi trải nghiệm hay giao thức mà con người bắt được đều được đóng gói lại thành bộ `skills/` ([`darkbox-peer-coordination`](skills/darkbox-peer-coordination/SKILL.md), [`darkbox-self-trial`](skills/darkbox-self-trial/SKILL.md), [`darkbox-ui-craft`](skills/darkbox-ui-craft/SKILL.md), [`darkbox-security-hygiene`](skills/darkbox-security-hygiene/SKILL.md), [`verification-first`](skills/verification-first/SKILL.md)) và đồng bộ xuống mọi hãng CLI qua `foundry sync-skills` để các vòng chạy sau tự rà soát chặt hơn. Sau khi con người hoặc Commander AI tự chỉnh sửa nhỏ, bấm nút **Chấm lại (`Re-run Judge`)** (`POST /api/judge` hoặc gọi MCP `darkbox_run_control(action="judge")`) để chạy riêng Layer 1 + Hội đồng Giám khảo Zone 2 mà không cần chạy lại toàn bộ đội Builder Zone 1.

- **Vai trò 1 — Đội Builder Ngang Hàng (`[[builders]]`, Zone 1):** Các agent đọc thẳng `BOARD.md`, `CAPABILITY_MAP.md` và Git để chia việc và kiểm tra chéo nhau. Nếu ít nhất 1 builder hoàn thành và `verify_cmd` đạt trong khi một bạn khác gặp lỗi tạm thời, Layer 1 gắn cảnh báo `PARTIAL_BUILDER_PARTICIPATION` để Hội Đồng cân nhắc thay vì xóa sạch công sức về `0/100` (vẫn chặn cứng ở `0/100` nếu `0` builder thành công hoặc phát hiện rò rỉ bí mật hồ sơ).
- **Vai trò 2 — Giám Khảo Kỹ Thuật & Bảo Mật (`[[judges]]`, Zone 2):** Đánh giá độc lập ở chế độ chỉ đọc (`codex -i` chấm ảnh, `grok` red-team, `claude`/`agy` kiến trúc).
- **Vai trò 3 — Người thử lần đầu (`focus = "blind_user_trial"`, Zone 2):** Thư mục làm việc chỉ chứa duy nhất `README.md` và các ảnh chụp màn hình HUD (không thấy mã nguồn, `BOARD.md`, điểm Layer 1 hay `CAPABILITY_MAP.md`) — chuyên bắt lỗi trải nghiệm người mới, nút hỏng và rào cản cài đặt.

| Khía cạnh | Cách tiếp cận cũ / đơn hãng | DarkBox Foundry (`v0.4.3`) |
|---|---|---|
| **Điều phối** | Cấp bậc Leader → Worker dễ nghẽn ngữ cảnh và bỏ sót code stub của đồng đội. | **Ngang hàng + Shared Harness** (`BOARD.md` + `CAPABILITY_MAP.md`), điều hướng bởi **Người vận hành + Cố Vấn Điều Hành (`[advisor]`)** hoặc **Commander AI qua MCP**. |
| **Đa dạng nhà cung cấp** | Đơn hãng (`2x agy`, `2x codex`) đủ ngưỡng tối thiểu `>= 2` slot nhưng dễ có điểm mù giống nhau. | **2–3 hãng khác nhau** (`codex` + `claude`/`agy` + `grok`) đã bắt được lỗi thật về giao diện mobile `390×844`, độ tương phản, đường dẫn kiểm thử và tương thích Windows. |

---

## Sử dụng bảng điều khiển

Chọn dự án trong **Kho dự án** rồi bấm **Đổi dự án**. Nếu chọn **Dừng, lưu và đổi tại đây**, hệ thống đợi lượt đang chạy kết thúc trước khi lưu dự án. Nếu chọn **Tiếp tục chạy và mở hộp riêng**, bạn có thể bấm **Mở hộp riêng** để xem bản sao trên cổng khác. Mỗi hộp có tệp dự án, thư mục điều hành và tiến trình riêng. Hai hộp dùng chung hạn mức tài khoản AI.

Trong bản trình diễn, chọn **Xem thử chạy sống** để xem đồng hồ, thời gian chờ và hạn mức mẫu mà không gọi CLI.

### Cố Vấn Điều Hành (`Command Advisor` — `[advisor]` & `POST /api/advisor`)
- Dùng bảng `[advisor]` và `POST /api/advisor` cho thiết lập mới. Các tích hợp cũ dùng `[copilot]` và `POST /api/copilot` vẫn hoạt động.
- Nếu chưa có tài khoản cho **Cố Vấn Điều Hành**, bạn có hai lựa chọn.
  1. Mở **Tài khoản & Vai trò** (Accounts & Roles) để gán một tài khoản CLI cho khung trò chuyện.
  2. Chọn **Kết nối AI (MCP)** để dùng trợ lý bên ngoài.
- Cố vấn chạy ở chế độ chỉ đọc, trên máy chủ hoặc trong Docker theo thiết lập `judge_backend`. Bạn xem lại đề xuất rồi bấm **Gửi kế hoạch lên bảng nhóm** nếu muốn đăng lên `BOARD.md`.

### Hạn mức còn lại trong 5 giờ và 7 ngày

Foundry đọc dữ liệu ngay trên máy, không gọi mạng để hỏi hạn mức. Với Codex, mỗi hồ sơ có thư mục `$CODEX_HOME/sessions/` riêng. Nếu bản ghi mới nhất chỉ có giờ đặt lại, đồng hồ vẫn đếm ngược và phần trăm hiện `--`. Với Antigravity, dùng tệp `quota_live.json` trong từng hồ sơ. Hai trường `h5_pct`, `week_pct` là phần trăm còn lại. Hai trường `h5_reset`, `week_reset` là thời điểm đặt lại tính theo giây Unix. Nếu đặt `FOUNDRY_AGY_QUOTA_FILE`, mọi tài khoản AGY trên cùng tiến trình sẽ đọc chung tệp đó.

Khi thiếu dữ liệu, chẳng hạn khi phiên chỉ được lưu trong Docker hoặc máy từ xa, đồng hồ có thể hiện `--`. Nếu CLI báo hết hạn mức, tài khoản sẽ chờ theo thời gian CLI thông báo hoặc mặc định 5 giờ. Số lượt và thời gian chờ được đặt lại khi khởi động lại máy chủ hoặc thay danh sách thành viên.

### Cần Bạn Hỗ Trợ (Action Needed)
Mục này chỉ xuất hiện phía trên bảng chung khi có việc cần xử lý, chẳng hạn như tài khoản chưa đăng nhập hoặc công cụ đang ngoại tuyến. Nhóm có thể ghi `ACTION_NEEDED:` kèm việc cụ thể lên bảng để báo cho bạn.

### Kết Nối Tài Khoản & Phân Vai (`Accounts & Roles`)
Bấm **`Tài khoản & Vai trò`** trên thanh tiêu đề để quản lý cả 5 CLI (`codex`, `agy`, `claude`, `grok`, `opencode`) ngay trên trình duyệt mà không cần sửa tay `foundry.toml`:
- Nhập phiên OAuth từ `$HOME` an toàn (không bao giờ đụng `~/.ssh`, `~/.aws`, `~/.gnupg`), bấm **`Device Login` / `Re-login` trực tiếp trên từng hàng hồ sơ Codex** (hoặc **`Copy login`** kèm sẵn `HOME` riêng cho từng slot của `agy`, `claude`, `grok`, `opencode`), tích chọn vai **Builder**, **Giám Khảo Zone 2** (`opencode` tự khóa ở chế độ host vì thiếu cờ chỉ đọc), **Cố Vấn Điều Hành**, đổi vai trò của từng hồ sơ 1 chạm (tự động chuyển hoặc hoán đổi vai, không còn bị khóa kẹt), tăng/giảm số agent chạy **song song cùng hãng** bằng nút **`− 2× +`** (mỗi agent tự cấp một thư mục hồ sơ tách biệt — ví dụ chạy `2× OpenAI Codex` hoặc `4× AGY` cùng lúc), thêm slot dự phòng xoay vòng khi hết quota 429 (`+ Add Failover Slot`), và bấm lưu để nạp nóng vào `foundry.toml`.
- Thanh tiêu đề tách bạch trạng thái vòng chạy (**Đang nghỉ / Đang chạy / Tạm dừng**) với trạng thái đăng nhập (**Đăng nhập / Đã đăng nhập / Chỉ mô phỏng**). Mỗi thư mục hồ sơ chỉ phục vụ một vai trò; các slot `agy` truyền cờ `--no-server` để không dùng chung daemon OAuth khi chuyển slot dự phòng.

---

## Kết nối công cụ và thiết bị

Dự án mới không yêu cầu chọn loại ứng dụng. Hãy cắm thiết bị hoặc khởi động dịch vụ, rồi nhờ **Cố Vấn Điều Hành** hay trợ lý kết nối qua MCP hướng dẫn kiểm tra.

- Bấm **`+ Gắn công cụ / thiết bị`** (`POST /api/tools/add`, `POST /api/tools/remove`) để khai báo bất kỳ dịch vụ HTTP, cầu nối cục bộ, máy chủ MCP ngoài, CLI hay thiết bị nào (`name`, `kind`, `endpoint`, `check_cmd`, `description`, `usage_hint`, kèm tùy chọn `[environment]` như `gpu`, `extra_ports`, `extra_hosts`, `extra_mounts`, `extra_devices`).
- Chọn **Kiểm tra lại khả năng** (`POST /api/capabilities/refresh`) để cập nhật `CAPABILITY_MAP.md`. Viết ví dụ sử dụng cụ thể vào `usage_hint` để hướng dẫn nhóm xây dựng ngay trong lời nhắc.
- Chỉ dùng tệp cấu hình từ nguồn tin cậy vì lệnh kiểm tra phức tạp trong TOML được chạy trên máy chủ.
- **`extra_devices` (`--device`) & `packs/` đa nền tảng:**
  - Trên Linux Docker Zone 1, `[environment].extra_devices = ["/dev/video0"]` truyền `--device /dev/video0` vào container builder (không bao giờ truyền vào Giám Khảo Zone 2).
  - Trên Windows, cài trình điều khiển phù hợp. Với Android, bật gỡ lỗi USB, xác nhận quyền trên điện thoại và chạy `adb devices`. Nếu dùng Docker, kiểm tra riêng kết nối tới dịch vụ trên máy chủ. Tránh mở cổng ADB ra Internet. Với GPU, kiểm tra lại `nvidia-smi` trong môi trường chạy của nhóm.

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

> **Kỹ năng tích hợp sẵn & Mở rộng cổng kết nối (`skills/` + `docs/MCP_GUIDE.md`):** Repo đi kèm sẵn 5 skill Apache-2.0 gọn nhẹ trong `skills/` (`verification-first`, `darkbox-peer-coordination`, `darkbox-self-trial`, `darkbox-ui-craft`, `darkbox-security-hygiene`) tự động đồng bộ sang cả 5 hãng CLI qua `sync-skills`. Bạn có thể thêm skill cộng đồng (ví dụ `npx skills add vercel-labs/agent-browser` hoặc `npx skills add heygen-com/hyperframes`) vào `./skills/`. Để kết nối bất kỳ thiết bị hay dịch vụ nào — điện thoại Android USB / giả lập PC (LDPlayer, BlueStacks, Android Emulator) qua ADB, thiết bị USB/webcam (`extra_devices`), cầu nối HTTP/MCP ngoài, hoặc máy chủ từ xa qua **Direct SSH / Tailscale SSH** — chỉ cần khai báo qua **+ Gắn công cụ / thiết bị** (hoặc `[ssh]` / `packs/`), xem hướng dẫn từng bước tại [`docs/MCP_GUIDE.md`](docs/MCP_GUIDE.md).

---

## Yêu Cầu Hệ Thống

| Mức độ | CLI Slots | Hệ điều hành | Môi trường | CPU / RAM / Ổ cứng | Mức cô lập |
|---|---|---|---|---|---|
| **Demo (`demo`)** | **0** | Linux, macOS, Win11/WSL2 | Python `>=3.11`, Git | 2c / 2 GiB / 200 MB | Thư mục tạm dùng xong xóa |
| **Local (`local`)** | **`>= 2`** | Linux, macOS, Win11/WSL2 | Python `>=3.11`, Git, CLIs | 4c / 8 GiB / 10 GiB | Cô lập `HOME`; dùng chung FS & mạng host |
| **Docker (Khuyên dùng)** | **`>= 2`** (2–4) | Linux, macOS, WSL2 | Python `>=3.11`, Git, Docker `>=24` | 4–8c / 16 GiB / 30 GiB | Non-root `--cap-drop=ALL`, mặc định `--network none` |
| **SSH / Cụm KVM** | **4–6** | Linux KVM / Proxmox / VPS | Python `>=3.11`, OpenSSH, Docker | 16–32c / 24–32 GiB / 100+ GiB | Nhân VM riêng + tùy chọn tường lửa L3 phía host |

---

## Kiến Trúc Hai Vùng (Dual-Zone) & Cấu Hình Mẫu `v0.4.3`

```mermaid
flowchart LR
  CMD["Tầng 0: Commander AI (MCP stdio / HTTP) + Cố Vấn Điều Hành ([advisor])"] -->|Chỉ thị / Send Plan| BOARD
  subgraph Z1["Zone 1: Vùng Build Cô Lập (Docker / SSH / Local)"]
    B1["Đội Builder Ngang Hàng 1..N (profile_dirs failover)"] <--> BOARD["BOARD.md + Git + darkbox-runs/"]
    ENV["[environment] + [[tools]] -> CAPABILITY_MAP.md"] --> B1
    B1 <--> ARS["Kho Công Cụ Chung (arsenal_dir -> $EVO_ARSENAL)"]
  end
  subgraph Z2["Zone 2: Kiểm Chứng & Hội Đồng Chỉ Đọc"]
    L1["Layer 1: Vệ sinh bí mật + verify_cmd cô lập"] --> L2["Layer 2: Hội Đồng Độc Lập + Người thử lần đầu"] --> HUD["Live Web HUD (EN | VI + MCP + Open Live App)"]
  end
  BOARD -. "Mã nguồn, CAPABILITY_MAP.md, ảnh chụp" .-> L1
  L2 -. "[HOST GATE VERDICT] + live_status.json" .-> BOARD
```

Xem mẫu đầy đủ có chú thích tại [`foundry.example.toml`](foundry.example.toml) và phân tích ranh giới bảo mật tại [`docs/SECURITY_MODEL.md`](docs/SECURITY_MODEL.md):

```toml
[foundry]
name = "my-darkbox-foundry"
backend = "docker"           # "docker" (khuyên dùng), "local", hoặc "ssh"
judge_backend = "docker"     # container /workspace:ro riêng cho từng Giám Khảo
docker_network = "none"      # mặc định chặn mạng; bật "bridge" + allow_oauth_egress = true cho CLI cloud
allow_oauth_egress = false   # mặc định không mount /profile; bật true khi cần OAuth trong container
ui_language = "en"           # "en" hoặc "vi" (giao diện Web HUD)
report_language = "en"       # "en" hoặc "vi" (ngôn ngữ báo cáo của Builder / Giám Khảo / Cố Vấn)
verify_cmd = ["python3", "-m", "unittest", "discover", "-v"]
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

# 3. Khởi tạo không gian làm việc (tự lưu trữ dự án cũ vào darkbox-runs/) & đồng bộ luật/kỹ năng
python3 -m darkbox_foundry.cli -c foundry.toml init --title "Du An Dau Tien"
python3 -m darkbox_foundry.cli -c foundry.toml sync-skills

# 4. Chạy vòng lặp Dual-Zone kèm Live Web HUD trên cùng 1 terminal (hoặc `foundry mcp` cho Commander AI)
python3 -m darkbox_foundry.cli -c foundry.toml run --serve 8787 --verify-cmd "python3 -m unittest discover -v"

# Chuyển đổi dự án an toàn không mất dữ liệu cũ
python3 -m darkbox_foundry.cli -c foundry.toml list-runs
python3 -m darkbox_foundry.cli -c foundry.toml switch-run <archived_run_name>
```

---

## Kiểm Chứng & Phát Hiện Rò Rỉ

```bash
# 1. Kiểm tra cú pháp & bộ kiểm thử chuẩn Python stdlib (0 gói ngoài)
python3 -m py_compile darkbox_foundry/*.py tests/*.py scripts/*.py
python3 -m unittest discover -s tests -v

# 2. Kiểm tra trình cài đặt & kiểm thử trình duyệt thật Playwright (Desktop 1440×900 & Mobile 390×844)
bash -n install.sh start.sh && ./install.sh --check
python3 scripts/check_demo.py "http://127.0.0.1:8080/" "$HOME/foundry-browser-proof" --live-host 127.0.0.1
```

- **Bằng chứng kiểm chứng (`v0.4.3`):** Xem nhật ký đầy đủ các bài test unit, MCP `stdio` + HTTP `401`/`200` fail-closed, song ngữ `EN | VI`, gắn/gỡ công cụ, gói `packs/` đa nền tảng, tương thích Windows, Dual-Docker và ảnh chụp Playwright tại [`docs/VERIFICATION_EVIDENCE.md`](docs/VERIFICATION_EVIDENCE.md).
- **Vệ sinh Layer 1 (`darkbox_foundry/judge.py`):** Tự động chặn phát hành nếu phát hiện khóa riêng tư PEM, token API/GitHub/AWS/Slack/Google, bí mật hồ sơ bị sao chép hoặc mã hóa, hoặc địa chỉ IP nội bộ RFC 1918 / RFC 6598.

## Giấy Phép

[Apache License 2.0](LICENSE) — xây dựng cho kỹ sư hệ thống, đội ngũ phát triển và lập trình viên độc lập cần một nhà máy AI đa hãng tự chủ, minh bạch và kiểm chứng được. Xem [`NOTICE`](NOTICE) để biết thông tin ghi nhận tác giả.
