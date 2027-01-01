# Connect Windows, Android / Redroid & GitHub to DarkBox Foundry (3-Minute Guide)

*Hướng dẫn nhanh 3 phút cho người mới nối **Windows 10/11**, **Android (USB / LDPlayer / BlueStacks / Redroid)** và **GitHub Sandbox** vào DarkBox Foundry (áp dụng cho cả **Local**, **Docker**, và **SSH / KVM**).*

---

## 1. Connect Any Windows 10/11 PC in 1 Command (Zero Dependencies)

No Python or Node setup required on the Windows machine — only built-in PowerShell.

1. On your Windows 10/11 machine, run:
   ```powershell
   # Same machine (Local or Docker Desktop via host.docker.internal):
   powershell -ExecutionPolicy Bypass -File .\contrib\bridges\win_sandbox_bridge.ps1

   # Or if DarkBox runs on another Linux/KVM server on your LAN:
   powershell -ExecutionPolicy Bypass -File .\contrib\bridges\win_sandbox_bridge.ps1 -BindLan -Port 8925
   ```
2. The script creates an isolated sandbox folder (`%USERPROFILE%\darkbox-win-sandbox`), generates a random **Bearer token**, and prints the exact fields to paste into DarkBox Web HUD.
3. Open DarkBox Web HUD -> **Capabilities & Tools** -> **`+ Attach Tool / Device`** (`+ Gắn công cụ`), paste:
   - **Name:** `windows-sandbox-bridge`
   - **Kind:** `http`
   - **Endpoint:** `http://127.0.0.1:8925/health` (or `http://198.51.100.10:8925/health` using the LAN IP printed by the script when using `-BindLan`)
   - **Usage hint:** paste the printed `Usage hint` line.
4. Click **Save**. DarkBox automatically probes `/health` and writes it into `CAPABILITY_MAP.md` so every Builder & Judge can run Windows `winget`/PowerShell verification inside the sandbox folder safely (your personal desktop and browser profiles stay untouched).

> **SSH / KVM note:** If your KVM guest uses an egress firewall, allow outbound TCP from the guest solely to `<windows-lan-ip>:8925`.

---

## 2. Connect 1 Android Phone, Emulator (LDPlayer / BlueStacks) or Redroid Safely

The bridge locks strictly onto **EXACTLY ONE** chosen ADB serial (`-s <SERIAL>`), requires a random Bearer token, blocks destructive commands (`reboot`, `su`, `rm -rf /`), and never touches any other connected phone or container.

1. Enable **USB Debugging** on your phone (or start LDPlayer / BlueStacks / Redroid) and verify `adb devices` shows `device`.
2. Run 1 command on the host that has `adb`:
   ```powershell
   # Windows:
   powershell -ExecutionPolicy Bypass -File .\contrib\bridges\adb_bridge.ps1
   # Add -BindLan if DarkBox runs on a remote Linux/KVM server
   ```
   ```bash
   # Linux / macOS / Redroid host:
   bash contrib/bridges/adb_bridge.sh
   # Add --host 0.0.0.0 --serial <YOUR_SERIAL> for LAN/KVM access
   ```
3. Pick **1 device number** when prompted.
4. Paste the printed **Name** (`android-adb-bridge`), **Kind** (`device`), **Endpoint**, and **Usage hint** into DarkBox HUD -> **`+ Attach Tool / Device`** (`+ Gắn công cụ`).
   - Builders & Judges can now call `GET /screenshot` (returns live PNG) and `POST /adb` (`install`, `shell`, `logcat -d`) on that single locked Android device.

---

## 3. Connect an Empty GitHub Sandbox Repo (Safe Testing Without Touching Production)

Never put your main production GitHub PAT inside Zone 1 Builders. Use DarkBox's built-in **Git Sync** (`Đồng bộ Git`) modal on the HUD with a dedicated private sandbox repository:

1. **Create an empty private sandbox repo** on GitHub (with an initial `README.md`), e.g.:
   `https://github.com/<your-user>/darkbox-sandbox-playground`
2. **Sign in to GitHub once from DarkBox HUD:**
   - Click **`Git Sync`** (`Đồng bộ Git`) in the top bar -> if not connected yet, click **`Sign in to GitHub`** (`Đăng nhập GitHub`) and confirm the 8-character code in your browser (`gh` Device Login — no manual token copy required).
3. **Import your sandbox repo into DarkBox:**
   - Click **`+ New Project`** (`+ Dự án mới`) -> paste `https://github.com/<your-user>/darkbox-sandbox-playground.git` into **Import from folder or Git URL** -> click **Create Project**.
4. **Test full Pull / Push PR workflow:**
   - Click **`Git Sync`** -> **`Pull from Git`** (`Kéo từ Git`) to verify clean `ff-only` sync.
   - Let AI Builders make a small test change, then click **`Git Sync`** -> **`Push to PR Branch`** (`Đẩy lên nhánh PR`) -> DarkBox runs secret hygiene automatically, pushes to `darkbox/sync-*`, and gives you a 1-click **Open Pull Request** link.
5. *(Optional — only if you want AI Builders to run automated `git push` tests directly)*: Create a **Fine-Grained Personal Access Token** on GitHub restricted to **Only select repositories -> `darkbox-sandbox-playground`** with `Contents: Read & Write` and `Pull Requests: Read & Write`. Never grant access to your production repositories.
