# Giọng đọc sách nói Karamazov — gói cho máy khác

Chỉ chứa **chữ + công cụ sinh giọng** (không có tranh, không có video). Cấu trúc thư mục giữ nguyên như dự án gốc để công cụ chạy không cần sửa.

Việc cần làm: sinh WAV cho **Quyển II, Chương III** (`CHUONG=q2c3`, 280 câu, giọng VieNeu "Đức Trí", chạy CPU).

```
pip install vieneu faster-whisper soundfile numpy   # cần ffmpeg trong PATH
cd sach_noi_karamazov
CHUONG=q2c3 python tools/kich_ban.py                # kiểm: phải in "280 take", không có dòng '!'
CHUONG=q2c3 bash tools/run_voice_may_khac.sh        # ~40 phút trên máy 6 nhân; tiến độ work/q2c3/voice/progress.json
```
Kết quả: `sach_noi_karamazov/work/q2c3/voice/` (S001.wav… + index.json + whisper_report.txt). Chạy lại an toàn (câu đã có thì bỏ qua).
Văn bản là bản dịch tiếng Việt, ngoài ra tên Nga đọc theo phiên âm trong `tools/lexicon.json`.
