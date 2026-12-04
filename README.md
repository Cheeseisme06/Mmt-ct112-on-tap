# CT112 – Web ôn tập trắc nghiệm Mạng máy tính

Web tĩnh (HTML/CSS/JS thuần), không cần build.

## Chạy thử trên máy
```bash
npx serve .        # hoặc: python3 -m http.server 8000
```
(Mở thẳng file index.html sẽ không tải được dữ liệu do trình duyệt chặn fetch file cục bộ.)

## Deploy Vercel
1. Push thư mục này lên GitHub.
2. Vercel → New Project → chọn repo → Framework: **Other**, không cần Build Command, Output Directory để trống.

## Cấu trúc
- `data/exams.json` – toàn bộ câu hỏi (đáp án, giải thích, `originalAnswer` nếu đã sửa, `duplicates`).
- `data/assets/images/` – ảnh câu hỏi.
- `scripts/` – script Python đã dùng để bóc tách, gộp và kiểm tra (`python3 scripts/validate.py`).
- `BAO_CAO.md` – báo cáo tổng kết.

Phím tắt: ← → chuyển câu, 1–4 / A–D chọn đáp án.
