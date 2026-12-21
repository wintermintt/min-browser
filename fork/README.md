# Min Browser (Minimal Hard Fork of Zen Browser)

Hard fork tối giản của **Zen Browser** (repo: `wintermintt/min-browser`), thiết kế để dùng làm trình duyệt hàng ngày, **giữ nguyên bản vá Firefox + cập nhật Zen** mà gần như **không gặp merge conflict**.

---

## Kiến trúc nhánh & thư mục

- Nhánh `dev`: bản sao sạch 100% từ `zen-browser/desktop:dev` (không sửa tay).
- Nhánh `min`: nhánh chính chứa thư mục `fork/` + các thay đổi được áp tự động bởi `python fork/apply.py`.

### Cấu trúc `fork/`
- `fork/brand.json` — Tên app (`Min Browser`), binary (`min`), repo GitHub, bảng màu.
- `fork/generate-branding.py` — Sinh đủ bộ icon `.ico`, `.png`, `.bmp` vào `configs/branding/release/`.
  - Đổi logo riêng của bạn bất cứ lúc nào: `python fork/generate-branding.py --source path/to/logo.png`
- `fork/prefs/min-overrides.yaml` — Bật/tắt tính năng & tối ưu RAM/GPU:
  - **GIỮ:** Vertical Tabs, Compact Mode, Pinned/Essentials, Workspaces, **Free AI Chatbot Sidebar** (`browser.ml.chat.*`, tắt local ML model nặng `browser.ml.enable: false`).
  - **BỎ / TẮT:** Firefox Account & Sync, Boosts, Mods, Glance, Split View, Live Folders, Little Window, Share, Media Controls, Welcome Screen, Acrylic/Mica blur nặng GPU, Telemetry/Pocket/Shopping/Accessibility auto-init.
- `fork/ui/min-minimal.css` — CSS tối giản giao diện, tắt animation thừa và **dọn sạch Menu chuột phải** (`#contentAreaContextMenu`, `#tabContextMenu`, `#toolbar-context-menu`, `#placesContext`). Có thể bật/tắt sống trong `about:config` bằng các pref `min.minimal.*`.
- `fork/ui/MinMinimal.mjs` — Module ES native (Gecko 162) tự động ẩn mọi đường phân cách (`<menuseparator>`) thừa/trùng khi mở menu chuột phải.
- `fork/apply.py` — Áp toàn bộ overlay ở trên vào source Zen theo cách idempotent (`--check` để kiểm tra, `--branding` để sinh lại icon).

---

## 1. Sync bản cập nhật Zen & bản vá bảo mật Firefox

### Cách 1: Chạy trên máy
```powershell
.\fork\scripts\sync-upstream.ps1        # Sync & commit local
.\fork\scripts\sync-upstream.ps1 -Push  # Sync & push lên GitHub
```

### Cách 2: Tự động qua GitHub Actions
- Workflow **`.github/workflows/min-sync-upstream.yml`** chạy tự động mỗi thứ Hai hàng tuần (hoặc bấm tay trong tab **Actions** trên GitHub) để kéo bản Zen + Firefox mới nhất và tạo PR đã áp sẵn `fork/apply.py`.
- Workflow **`.github/workflows/min-windows-build.yml`** chạy trên runner Windows miễn phí (`windows-latest`), tự build và phát hành bản cài đặt (`min.installer.exe`, portable `.zip`, `windows.mar`) lên **GitHub Releases** của `wintermintt/min-browser`.
