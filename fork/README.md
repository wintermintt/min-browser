# Min Browser (Minimal Hard Fork of Zen Browser)

Hard fork tối giản của **Zen Browser** (repo: `wintermintt/min-browser`), thiết kế để dùng làm trình duyệt hàng ngày, **giữ nguyên bản vá Firefox + cập nhật Zen** mà gần như **không gặp merge conflict**.

---

## Kiến trúc nhánh & thư mục

- Nhánh `dev`: bản sao sạch 100% từ `zen-browser/desktop:dev` (không sửa tay).
- Nhánh `min`: nhánh chính chứa thư mục `fork/` + các thay đổi được áp tự động bởi `python fork/apply.py`.
- Thư mục `.build-env/` (nằm trong `.gitignore`): **chứa trọn bộ tool build local** (MozillaBuild + sccache + mozbuild state + temp) ngay trên ổ `D:` — xóa 1 thư mục là sạch hoàn toàn.

### Cấu trúc `fork/`
- `fork/brand.json` — Tên app (`Min Browser`), binary (`min`), repo GitHub, bảng màu.
- `fork/generate-branding.py` — Sinh đủ bộ icon `.ico`, `.png`, `.bmp` vào `configs/branding/release/`.
  - Đổi logo riêng của bạn bất cứ lúc nào: `python fork/generate-branding.py --source path/to/logo.png`
- `fork/prefs/min-overrides.yaml` — Bật/tắt tính năng & tối ưu RAM/GPU:
  - **GIỮ:** Vertical Tabs, Compact Mode, Pinned/Essentials, Workspaces, Firefox Sync, **Free AI Chatbot Sidebar** (`browser.ml.chat.*`, tắt local ML model nặng `browser.ml.enable: false`).
  - **BỎ / TẮT:** Boosts, Mods, Glance, Split View, Live Folders, Little Window, Share, Media Controls, Welcome Screen, Acrylic/Mica blur nặng GPU, Telemetry/Pocket/Shopping/Accessibility auto-init.
- `fork/ui/min-minimal.css` — CSS tối giản giao diện, tắt animation thừa và **dọn sạch Menu chuột phải** (`#contentAreaContextMenu`, `#tabContextMenu`, `#toolbar-context-menu`, `#placesContext`). Có thể bật/tắt sống trong `about:config` bằng các pref `min.minimal.*`.
- `fork/ui/MinMinimal.mjs` — Module ES native (Gecko 162) tự động ẩn mọi đường phân cách (`<menuseparator>`) thừa/trùng khi mở menu chuột phải.
- `fork/apply.py` — Áp toàn bộ overlay ở trên vào source Zen theo cách idempotent (`--check` để kiểm tra, `--branding` để sinh lại icon).

---

## 1. Build Local trên ổ `D:` (dễ xóa sạch sau này)

Toàn bộ công cụ build được cài gọn vào `D:\Application\Min\.build-env\` — **không ghi vào ổ `C:`**, **không sửa Windows PATH hệ thống**.

```powershell
# Bước 1: Chuẩn bị MozillaBuild + sccache trong .build-env\ (chỉ chạy 1 lần)
.\fork\scripts\setup-local-env.ps1

# Bước 2: Mở shell build cô lập (biến môi trường chỉ tồn tại trong cửa sổ này)
.\fork\scripts\enter-build-shell.ps1

# Bước 3: Lần đầu tiên (tải Firefox engine + import + build)
npm ci
npm run download
npm run import
npm run bootstrap
npm run build
npm start

# Bước 4: Khi sửa UI/CSS/JS hằng ngày (chỉ mất vài giây!)
# Sửa trong fork/ui/min-minimal.css hoặc fork/ui/MinMinimal.mjs rồi chạy:
python fork/apply.py
npm run build:ui
npm start

# Đóng gói installer / portable ZIP / MAR:
npm run package
```

### Xóa sạch toàn bộ công cụ build local khi không cần nữa:
```powershell
# Xóa sạch .build-env\ (MozillaBuild + sccache + mozbuild cache)
.\fork\scripts\clean-build-env.ps1

# Hoặc xóa luôn cả engine/ + dist/ + node_modules/ để trả ~30-50GB ổ cứng:
.\fork\scripts\clean-build-env.ps1 -IncludeEngine
```

---

## 2. Sync bản cập nhật Zen & bản vá bảo mật Firefox

### Cách 1: Chạy trên máy
```powershell
.\fork\scripts\sync-upstream.ps1        # Sync & commit local
.\fork\scripts\sync-upstream.ps1 -Push  # Sync & push lên GitHub
```

### Cách 2: Tự động qua GitHub Actions
- Workflow **`.github/workflows/min-sync-upstream.yml`** chạy tự động mỗi thứ Hai hàng tuần (hoặc bấm tay trong tab **Actions** trên GitHub) để kéo bản Zen + Firefox mới nhất và tạo PR đã áp sẵn `fork/apply.py`.
- Workflow **`.github/workflows/min-windows-build.yml`** chạy trên runner Windows miễn phí (`windows-latest`), tự build và phát hành bản cài đặt (`min.installer.exe`, portable `.zip`, `windows.mar`) lên **GitHub Releases** của `wintermintt/min-browser`.
