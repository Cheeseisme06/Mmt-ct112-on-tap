#!/usr/bin/env python3
"""
Build study data JSON files for MMT CT112:
  - data/study-theory.json (from Lý Thuyết - bổ sung từ slide.pdf, 8 chapters ch1-ch8)
  - data/study-calc.json   (from Tính Toán.pdf, formula topics c1-c14)
  - data/question-tags.json (classifying all 899 questions in data/exams.json)
"""

import html
import json
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(ROOT, "data")


# ---------------------------------------------------------------------------
# 1. Text cleanup helpers
# ---------------------------------------------------------------------------

def clean_pdf_symbols(text: str) -> str:
    """Fix known PDF extraction ligatures and replacement chars (U+FFFD)."""
    # Ligatures
    text = text.replace("\ufb00", "ff").replace("\ufb01", "fi").replace("\ufb02", "fl")
    text = text.replace("\ufb03", "ffi").replace("\ufb04", "ffl")

    # Specific U+FFFD fixes in Lý Thuyết.pdf
    replacements = [
        ("\ufffd1m", "≤ 1m"),
        ("\ufffd 10 km", "≤ 10 km"),
        ("Phase - \ufffd", "Phase - φ"),
        ("+V\ufffd", "+V₀"),
        ("-V\ufffd", "-V₀"),
        ("f\ufffd (dành cho bit ”0”)", "f₁ (dành cho bit \"0\")"),
        ("f\ufffd (dành cho bit ”1”)", "f₂ (dành cho bit \"1\")"),
        ("(1/m) \ufffd S\ufffdT\ufffd = 0", "(1/m) ∑ SᵢTᵢ = 0"),
        ("Z\ufffd = D\ufffd × C\ufffd", "Zᵢ = Dᵢ × Cᵢ"),
        ("Z = \ufffd Z\ufffd", "Z = ∑ Zᵢ"),
        ("D\ufffd = Z · C\ufffd", "Dᵢ = Z · Cᵢ"),
        ("t\ufffd có nguy cơ", "t₀ có nguy cơ"),
        ("[t\ufffd - 1, t\ufffd + 1]", "[t₀ - 1, t₀ + 1]"),
        ("D\ufffd = min { l\ufffd\ufffd + D\ufffd }", "Dᵢ = min { lᵢⱼ + Dⱼ }"),
        ("N=6 \ufffd N+1=7 = 111\ufffd", "N=6 ⇒ N+1=7 = 111₂"),
        # Specific U+FFFD fixes in Tính Toán.pdf
        ("\ufffd = c\ufffdT = c/f", "λ = c · T = c/f"),
        ("\ufffd = c\ufffdT =3×108×2×10−9", "λ = c · T = 3×10⁸ × 2×10⁻⁹"),
        ("D = n\ufffdR", "D = n · R"),
        ("ESC \ufffd A ESC ESC FLAG B", "ESC ⇒ A ESC ESC FLAG B"),
        ("\ufffd A ESC ESC ESC FLAG B", "⇒ A ESC ESC ESC FLAG B"),
        ("T = M\ufffd2r + F", "T = M · 2ʳ + F"),
        ("M\ufffd25 =", "M · 2⁵ ="),
        ("log2 (101) \ufffd 3100 × 6,66 \ufffd 20600", "log₂(101) ≈ 3100 × 6,66 ≈ 20600"),
        ("E = T\ufffdNc /3600", "E = T · N_c / 3600"),
        ("Wavelength - \ufffd", "Wavelength - λ"),
        ("\ufffd=v×T=v/f", "λ = v × T = v/f"),
        ("v=c\ufffd3×10^8", "v = c ≈ 3×10⁸"),
    ]
    for old, new in replacements:
        text = text.replace(old, new)

    # Normalize curly quotes used in code-like bit strings
    text = text.replace("”", '"').replace("“", '"')
    # Fallback: remove any stray replacement char if somehow left
    text = text.replace("\ufffd", "")
    return text


def format_inline(text: str) -> str:
    """Escape HTML and apply light semantic markup (bold labels, inline code)."""
    s = html.escape(text.strip())
    # Bold leading "Label:" in bullet items
    m = re.match(r"^([^:]{2,75}:)(\s+.*)$", s)
    if m and not m.group(1).startswith("http"):
        s = f"<strong>{m.group(1)}</strong>{m.group(2)}"
    # Highlight bit strings like 01111110 or IP/CIDR like 192.168.1.0/24
    s = re.sub(r"\b(\d{1,3}(?:\.\d{1,3}){3}(?:/\d{1,2})?)\b", r"<code>\1</code>", s)
    s = re.sub(r"\b([01]{6,})\b", r"<code>\1</code>", s)
    return s


# ---------------------------------------------------------------------------
# 2. Build data/study-theory.json from Lý Thuyết - bổ sung từ slide.pdf
# ---------------------------------------------------------------------------

CHAPTER_META = [
    ("ch1", "Ch.1", "Chương 1: Giới thiệu môn học & Tổng quan về mạng máy tính",
     "Chương 1:"),
    ("ch2", "Ch.2", "Chương 2: Các thành phần của mạng máy tính & Mô hình OSI",
     "Chương 2:"),
    ("ch3", "Ch.3", "Chương 3: Tầng vật lý (Physical Layer)",
     "Chương 3:"),
    ("ch4", "Ch.4", "Chương 4: Tầng liên kết dữ liệu (Data Link Layer)",
     "Chương 4:"),
    ("ch5", "Ch.5", "Chương 5: Tầng con MAC & LLC (IEEE 802)",
     "Chương 5:"),
    ("ch6", "Ch.6", "Chương 6: Tầng mạng (Network Layer)",
     "Chương 6:"),
    ("ch7", "Ch.7", "Chương 7: Tầng vận chuyển (Transport Layer)",
     "Chương 7:"),
    ("ch8", "Ch.8", "Chương 8: Tầng ứng dụng (Application Layer)",
     "Chương 8:"),
]

SUBHEADING_RE = re.compile(r"^[1-8]\.\d+\.\s+\S")
SUBSUBHEADING_RE = re.compile(r"^[a-z]\)\s+[A-ZÀ-Ỹ]")
TABLE_CAPTION_RE = re.compile(r"^Bảng\s+\d+\.\d+\s*:")


def is_heading_line(s: str) -> bool:
    return bool(SUBHEADING_RE.match(s) or SUBSUBHEADING_RE.match(s) or TABLE_CAPTION_RE.match(s))


WRAP_STYLE = 'style="overflow-x:auto; max-width:100%; contain:inline-size; padding-right:4px;"'

TABLE_OVERRIDES = {
    "Bảng 1.1": f'<div class="table-wrap" {WRAP_STYLE}><table>'
    '<thead><tr><th>Tiêu chí so sánh</th><th>Chuyển mạch kênh (Circuit Switching)</th><th>Chuyển mạch gói (Packet Switching)</th></tr></thead>'
    '<tbody>'
    '<tr><td><strong>Cơ chế thiết lập</strong></td><td>Phải thiết lập kênh truyền riêng biệt trước khi truyền dữ liệu.</td><td>Không cần thiết lập kênh truyền trước; truyền trực tiếp các gói tin.</td></tr>'
    '<tr><td><strong>Phương thức truyền</strong></td><td>Dữ liệu truyền liên tục trên kênh đã dành riêng.</td><td>Truyền theo cơ chế Lưu và chuyển tiếp (Store-and-Forward).</td></tr>'
    '<tr><td><strong>Sử dụng tài nguyên</strong></td><td>Tài nguyên được cấp phát cố định, dễ lãng phí khi kênh rảnh.</td><td>Dồn kênh thống kê; tối ưu hóa băng thông cho nhiều người dùng.</td></tr>'
    '<tr><td><strong>Độ trễ truyền dẫn</strong></td><td>Độ trễ cố định sau khi đã thiết lập kênh thành công.</td><td>Độ trễ biến đổi do thời gian chờ xử lý và hàng chờ tại Router.</td></tr>'
    '<tr><td><strong>Ảnh hưởng sự cố</strong></td><td>Nếu đường truyền đứt, toàn bộ kết nối bị ngắt hoàn toàn.</td><td>Router tự động chuyển hướng gói tin qua tuyến đường khác.</td></tr>'
    '</tbody></table></div>',

    "Bảng 2.1": f'<div class="table-wrap" {WRAP_STYLE}><table>'
    '<thead><tr><th>Loại mạng</th><th>Tên tiếng Anh gốc</th><th>Quy mô đường kính</th><th>Vị trí / Phạm vi hoạt động</th></tr></thead>'
    '<tbody>'
    '<tr><td><strong>PAN</strong></td><td>Personal Area Network</td><td>≤ 1 m</td><td>Phạm vi cá nhân trong diện tích 1 m².</td></tr>'
    '<tr><td><strong>LAN</strong></td><td>Local Area Network</td><td>10 m – 1 km</td><td>Phòng làm việc, tòa nhà, khuôn viên trường học (Campus).</td></tr>'
    '<tr><td><strong>MAN</strong></td><td>Metropolitan Area Network</td><td>≈ 10 km</td><td>Phạm vi một thành phố (ví dụ: Mạng truyền hình cáp).</td></tr>'
    '<tr><td><strong>WAN</strong></td><td>Wide Area Network</td><td>100 km – 1000 km</td><td>Quy mô một quốc gia hoặc một châu lục.</td></tr>'
    '<tr><td><strong>Internet</strong></td><td>Global Internetwork</td><td>&gt; 10000 km</td><td>Phạm vi toàn cầu, kết nối liên mạng đa dạng.</td></tr>'
    '</tbody></table></div>',

    "Bảng 2.2": f'<div class="table-wrap" {WRAP_STYLE}><table>'
    '<thead><tr><th>Tiêu chí so sánh</th><th>Dịch vụ Hướng kết nối (Connection-oriented)</th><th>Dịch vụ Không kết nối (Connectionless)</th></tr></thead>'
    '<tbody>'
    '<tr><td><strong>Mô hình thực tế</strong></td><td>Mô hình Mạng Điện thoại (Telephone network model).</td><td>Mô hình Bưu chính (Postal model).</td></tr>'
    '<tr><td><strong>Cơ chế hoạt động</strong></td><td>Phải thiết lập kết nối trước khi truyền và giải phóng kết nối sau khi hoàn tất.</td><td>Truyền trực tiếp các gói tin độc lập mà không cần thiết lập kết nối trước.</td></tr>'
    '<tr><td><strong>Địa chỉ gói tin</strong></td><td>Gói tin chỉ cần mang mã số đường đi logic (Virtual Circuit ID).</td><td>Mỗi gói tin bắt buộc chứa đầy đủ Địa chỉ nguồn &amp; Đích trong Header.</td></tr>'
    '<tr><td><strong>Thứ tự gói tin</strong></td><td>Đảm bảo dữ liệu đến đích theo đúng thứ tự đã gửi.</td><td>Gói tin có thể đến đích không đúng thứ tự ban đầu.</td></tr>'
    '</tbody></table></div>',

    "Bảng 2.3": f'<div class="table-wrap" {WRAP_STYLE}><table>'
    '<thead><tr><th>STT</th><th>Tên Tầng (Layer)</th><th>Chức năng cốt lõi</th><th>Đơn vị dữ liệu (PDU)</th><th>Thiết bị / Giao thức</th></tr></thead>'
    '<tbody>'
    '<tr><td><strong>7</strong></td><td>Tầng Ứng dụng (Application Layer)</td><td>Cung cấp giao diện trực tiếp cho các ứng dụng mạng người dùng.</td><td>Data / Message</td><td>HTTP, SMTP, POP3, DNS, FTP.</td></tr>'
    '<tr><td><strong>6</strong></td><td>Tầng Trình diễn (Presentation Layer)</td><td>Chuẩn hóa định dạng dữ liệu, nén và mã hóa/giải mã thông tin.</td><td>Data</td><td>ASCII, EBCDIC, JPEG, SSL/TLS.</td></tr>'
    '<tr><td><strong>5</strong></td><td>Tầng Phiên (Session Layer)</td><td>Thiết lập, quản lý và đồng bộ hóa các phiên giao tiếp giữa các tiến trình.</td><td>Data</td><td>NetBIOS, RPC, Sockets.</td></tr>'
    '<tr><td><strong>4</strong></td><td>Tầng Vận chuyển (Transport Layer)</td><td>Truyền dữ liệu tin cậy từ điểm-đến-điểm (End-to-End), phân luồng.</td><td>Segment (TCP) / Datagram (UDP)</td><td>TCP, UDP, Ports.</td></tr>'
    '<tr><td><strong>3</strong></td><td>Tầng Mạng (Network Layer)</td><td>Định tuyến gói tin qua liên mạng, quản lý địa chỉ IP logic.</td><td>Packet / Datagram</td><td>IP, ICMP, ARP, Router.</td></tr>'
    '<tr><td><strong>2</strong></td><td>Tầng Liên kết dữ liệu (Data Link Layer)</td><td>Đóng khung, kiểm soát lỗi và kiểm soát luồng giữa 2 nút lân cận.</td><td>Frame</td><td>Ethernet, HDLC, Switch, Bridge.</td></tr>'
    '<tr><td><strong>1</strong></td><td>Tầng Vật lý (Physical Layer)</td><td>Truyền chuỗi bit thô qua môi trường truyền dẫn vật lý.</td><td>Bit</td><td>Repeater, Hub, Cáp mạng, RJ45.</td></tr>'
    '</tbody></table></div>',

    "Bảng 6.1": f'<div class="table-wrap" {WRAP_STYLE}><table>'
    '<thead><tr><th>Vấn đề</th><th>Mạng Datagram (Datagram Network)</th><th>Mạng Mạch ảo (Virtual-Circuit Network)</th></tr></thead>'
    '<tbody>'
    '<tr><td><strong>Thiết lập mạch (Circuit Setup)</strong></td><td>Không cần thiết lập trước.</td><td>Bắt buộc phải thiết lập đường đi trước khi truyền.</td></tr>'
    '<tr><td><strong>Đánh địa chỉ (Addressing)</strong></td><td>Mỗi gói tin chứa đầy đủ địa chỉ nguồn và địa chỉ đích.</td><td>Mỗi gói tin chỉ mang một số hiệu mạch ảo ngắn (VC Number).</td></tr>'
    '<tr><td><strong>Thông tin trạng thái (State Info)</strong></td><td>Router không lưu thông tin trạng thái của các kết nối.</td><td>Mỗi VC đòi hỏi không gian bảng định tuyến trên Router cho mỗi kết nối.</td></tr>'
    '<tr><td><strong>Định tuyến (Routing)</strong></td><td>Mỗi gói tin được định tuyến độc lập và có thể đi qua các đường khác nhau.</td><td>Tuyến đường được chọn khi thiết lập VC; mọi gói tin đều đi theo tuyến đó.</td></tr>'
    '<tr><td><strong>Ảnh hưởng khi Router lỗi</strong></td><td>Không ảnh hưởng, ngoại trừ các gói tin bị mất ngay lúc sự cố.</td><td>Toàn bộ các VC đi qua Router bị lỗi đều bị chấm dứt.</td></tr>'
    '<tr><td><strong>Chất lượng dịch vụ &amp; Kiểm soát tắc nghẽn</strong></td><td>Khó thực hiện.</td><td>Dễ thực hiện nếu cấp phát trước đủ tài nguyên cho từng VC.</td></tr>'
    '</tbody></table></div>',

    "Bảng 6.2": f'<div class="table-wrap" {WRAP_STYLE}><table>'
    '<thead><tr><th>Loại Unicast</th><th>Tiền tố</th><th>Đặc điểm</th></tr></thead>'
    '<tbody>'
    '<tr><td><strong>Loopback</strong></td><td><code>::1/128</code></td><td>Tương ứng <code>127.0.0.0/8</code> của IPv4 (<code>::1 = 0:0:0:0:0:0:0:1</code>); gửi gói tin quay lại chính nguồn, chủ yếu để kiểm tra.</td></tr>'
    '<tr><td><strong>Link-Local</strong></td><td><code>FE80::/10</code></td><td>Tương ứng <code>169.254.0.0/16</code> của IPv4; chỉ hợp lệ trong một phân đoạn mạng cục bộ; router không chuyển tiếp gói có địa chỉ link-local.</td></tr>'
    '<tr><td><strong>Global</strong></td><td><code>2001::/16</code> (IANA cấp <code>2000::/3</code>)</td><td>Tương tự địa chỉ IPv4 công cộng; định tuyến được trên Internet IPv6; bắt đầu bằng <code>001</code>, hiện tại bắt đầu bằng <code>2001</code> (ví dụ <code>2001:4860:4860::8888</code>).</td></tr>'
    '<tr><td><strong>Unspecified</strong></td><td><code>::/128</code></td><td>Giống <code>0.0.0.0</code> của IPv4; dùng làm địa chỉ nguồn khi chưa có địa chỉ (ví dụ DHCP client); không gán cho interface, không dùng làm đích; trong định tuyến chỉ tuyến mặc định.</td></tr>'
    '<tr><td><strong>Site-Local → Unique Local</strong></td><td><code>FEC0::/10</code> → <code>FC00::/7</code></td><td>Tương đương địa chỉ IPv4 riêng (private); Site-local (bắt đầu <code>FEC0</code>) đã được thay bằng Unique Local Address (ULA): 8 bit <code>11111100</code> (<code>FC00::/7</code> hoặc <code>FD00::/7</code>) + 40 bit Organization ID sinh ngẫu nhiên + 16 bit Subnet ID + 64 bit Interface ID; chỉ định tuyến trong mạng riêng.</td></tr>'
    '<tr><td><strong>IPv4 Compatible</strong></td><td><code>0:0:0:0:0:0::/96</code></td><td>Gán cho thiết bị chạy cả IPv4 và IPv6: 96 bit <code>0</code> + 32 bit địa chỉ IPv4 (ví dụ <code>::123.25.135.1</code> = <code>::7B19:8701</code>).</td></tr>'
    '</tbody></table></div>',

    "Bảng 7.1": f'<div class="table-wrap" {WRAP_STYLE}><table>'
    '<thead><tr><th>Tiêu chí so sánh</th><th>Giao thức UDP (User Datagram Protocol)</th><th>Giao thức TCP (Transmission Control Protocol)</th></tr></thead>'
    '<tbody>'
    '<tr><td><strong>Hướng kết nối</strong></td><td>Không kết nối (Connectionless), không thiết lập trước.</td><td>Hướng kết nối (Connection-oriented), bắt tay 3 bước bằng cờ <code>SYN</code>.</td></tr>'
    '<tr><td><strong>Định hướng dữ liệu</strong></td><td>Gửi các phân đoạn (UDP Segment) độc lập.</td><td>Giao thức hướng byte (Byte-oriented), đánh số thứ tự từng byte.</td></tr>'
    '<tr><td><strong>Cấu trúc Header</strong></td><td><strong>Gọn nhẹ:</strong> SrcPort, DstPort, Length, Checksum.</td><td><strong>Phức tạp:</strong> thêm SequenceNum, Acknowledgment, HdrLen, Flags, AdvertisedWindow, UrgPtr, Options.</td></tr>'
    '<tr><td><strong>Các cờ điều khiển</strong></td><td>Không sử dụng cờ điều khiển.</td><td><strong>Sử dụng 6 cờ:</strong> SYN, FIN, RESET, PUSH, URG, ACK.</td></tr>'
    '<tr><td><strong>Kiểm soát luồng</strong></td><td>Không có cơ chế cửa sổ trượt.</td><td>Dùng cửa sổ trượt qua trường AdvertisedWindow (WIN).</td></tr>'
    '</tbody></table></div>',

    "Bảng 8.1": f'<div class="table-wrap" {WRAP_STYLE}><table>'
    '<thead><tr><th>Đặc tính</th><th>POP3</th><th>IMAP</th></tr></thead>'
    '<tbody>'
    '<tr><td><strong>Chuẩn RFC &amp; Cổng mặc định</strong></td><td>RFC 1939 — Cổng 110.</td><td>RFC 2060 — Cổng 143.</td></tr>'
    '<tr><td><strong>Nơi lưu trữ thư &amp; Cách đọc</strong></td><td>Lưu trên PC; đọc ngoại tuyến (Off-line).</td><td>Lưu trên Server; đọc trực tuyến (On-line).</td></tr>'
    '<tr><td><strong>Thời lượng kết nối &amp; Tải Server</strong></td><td>Kết nối ngắn; tải Server nhỏ.</td><td>Kết nối dài; tải Server lớn hơn.</td></tr>'
    '<tr><td><strong>Nhiều hộp thư đến &amp; Tải một phần</strong></td><td>Không hỗ trợ.</td><td>Có hỗ trợ nhiều hộp thư và tải một phần email.</td></tr>'
    '<tr><td><strong>Sao lưu &amp; Hỗ trợ di động</strong></td><td>Người dùng tự sao lưu; không tốt cho người dùng di động.</td><td>Nhà cung cấp (ISP) sao lưu; rất tốt cho người dùng di động.</td></tr>'
    '<tr><td><strong>Kiểm soát việc tải thư của người dùng</strong></td><td>Ít hơn.</td><td>Nhiều hơn.</td></tr>'
    '<tr><td><strong>Vấn đề hạn mức đĩa (Quota)</strong></td><td>Không.</td><td>Đôi khi.</td></tr>'
    '<tr><td><strong>Dễ cài đặt</strong></td><td>Có.</td><td>Không.</td></tr>'
    '<tr><td><strong>Mức độ hỗ trợ</strong></td><td>Được hỗ trợ rộng rãi.</td><td>Đang phát triển.</td></tr>'
    '</tbody></table></div>',
}


def parse_layout_table(raw_lines):
    """Parse a space-aligned table block from pdftotext -layout into HTML."""
    # Filter empty lines
    lines = [l.rstrip() for l in raw_lines if l.strip()]
    if not lines:
        return ""

    # Detect column start positions by finding whitespace gutters across lines
    max_len = max(len(l) for l in lines)
    padded = [l.ljust(max_len) for l in lines]

    # A position is a gutter if >= 80% of lines have space there
    is_space = []
    for col in range(max_len):
        spaces = sum(1 for l in padded if l[col] == " ")
        is_space.append(spaces >= max(1, int(len(padded) * 0.85)))

    # Find contiguous non-space column spans (require gutter width >= 2)
    cuts = [0]
    i = 0
    while i < max_len:
        if is_space[i]:
            j = i
            while j < max_len and is_space[j]:
                j += 1
            if j - i >= 2 and i > 0 and j < max_len:
                cuts.append((i + j) // 2)
            i = j
        else:
            i += 1
    cuts.append(max_len)

    # Extract cells per line
    rows = []
    for l in padded:
        cells = [l[cuts[k]:cuts[k + 1]].strip() for k in range(len(cuts) - 1)]
        if any(cells):
            rows.append(cells)

    if not rows:
        return ""

    # Merge wrapped lines into logical rows:
    # A line is a continuation of the previous row if col 0 is empty, OR if
    # we're in the header and col 0 is empty.
    merged = []
    for r in rows:
        if not merged:
            merged.append(r)
        elif not r[0] and len(r) > 1:
            # Continuation of previous row
            for k in range(len(r)):
                if r[k]:
                    merged[-1][k] = (merged[-1][k] + " " + r[k]).strip()
        else:
            merged.append(r)

    if len(merged) < 2:
        # Fallback to plain paragraphs if table detection failed
        return "".join(f"<p>{format_inline(' '.join(r))}</p>" for r in merged)

    header = merged[0]
    body = merged[1:]
    out = [f'<div class="table-wrap" {WRAP_STYLE}><table><thead><tr>']
    for h in header:
        out.append(f"<th>{html.escape(h)}</th>")
    out.append("</tr></thead><tbody>")
    for r in body:
        out.append("<tr>")
        for idx, c in enumerate(r):
            cell_html = format_inline(c)
            if idx == 0:
                out.append(f"<td><strong>{html.escape(c)}</strong></td>")
            else:
                out.append(f"<td>{cell_html}</td>")
        out.append("</tr>")
    out.append("</tbody></table></div>")
    return "".join(out)


def render_chapter_html(raw_lines):
    """Convert raw layout lines of one chapter into clean semantic HTML."""
    # Strip page numbers (lines containing only digits) and form-feeds
    cleaned = []
    for line in raw_lines:
        line = line.replace("\x0c", "")
        if re.match(r"^\s*\d{1,2}\s*$", line):
            continue
        cleaned.append(line.rstrip())

    html_parts = ["<section>"]
    i = 0
    n = len(cleaned)
    in_ul = False

    def close_ul():
        nonlocal in_ul
        if in_ul:
            html_parts.append("</ul>")
            in_ul = False

    while i < n:
        line = cleaned[i]
        stripped = line.strip()

        if not stripped:
            i += 1
            continue

        # Check for table caption: "Bảng X.Y: ..."
        if TABLE_CAPTION_RE.match(stripped):
            close_ul()
            caption = re.sub(r"\s+", " ", stripped)
            i += 1
            # Caption may wrap onto next line if not blank and not indented
            while i < n and cleaned[i].strip() and not re.search(r"\s{3,}", cleaned[i].strip()):
                nxt = cleaned[i].strip()
                if nxt[0].islower() or len(nxt) < 25:
                    caption += " " + nxt
                    i += 1
                else:
                    break
            html_parts.append(f"<h4>{html.escape(caption)}</h4>")

            # Skip blank lines before table body
            while i < n and not cleaned[i].strip():
                i += 1

            # Collect table lines until double blank line or a bullet or a heading
            tbl_lines = []
            blank_run = 0
            while i < n:
                cur = cleaned[i]
                cur_s = cur.strip()
                if not cur_s:
                    blank_run += 1
                    if blank_run >= 2:
                        break
                    i += 1
                    continue
                if cur_s.startswith("•") or is_heading_line(cur_s):
                    break
                # Also break if a non-indented full sentence starts after a blank line
                if blank_run >= 1 and not re.search(r"\s{3,}", cur_s) and len(cur_s) > 55:
                    break
                blank_run = 0
                tbl_lines.append(cur)
                i += 1
            tbl_key = caption.split(":", 1)[0].strip()
            html_parts.append(TABLE_OVERRIDES.get(tbl_key) or parse_layout_table(tbl_lines))
            continue

        # Check for bullet item
        if stripped.startswith("•"):
            if not in_ul:
                html_parts.append("<ul>")
                in_ul = True
            item_text = stripped[1:].strip()
            i += 1
            while i < n:
                nxt = cleaned[i]
                nxt_s = nxt.strip()
                if not nxt_s:
                    break
                if nxt_s.startswith("•") or is_heading_line(nxt_s):
                    break
                # Continuation of bullet item
                item_text += " " + nxt_s
                i += 1
            html_parts.append(f"<li>{format_inline(item_text)}</li>")
            continue

        # Check for numbered subheading (e.g., "1.1. ...")
        if SUBHEADING_RE.match(stripped):
            close_ul()
            heading = re.sub(r"\s+", " ", stripped)
            html_parts.append(f"<h3>{html.escape(heading)}</h3>")
            i += 1
            continue

        # Check for lettered sub-subheading (e.g., "a) ...")
        if SUBSUBHEADING_RE.match(stripped):
            close_ul()
            heading = re.sub(r"\s+", " ", stripped)
            html_parts.append(f"<h4>{html.escape(heading)}</h4>")
            i += 1
            continue

        # Regular paragraph: merge contiguous non-empty lines
        close_ul()
        para = stripped
        i += 1
        while i < n:
            nxt_s = cleaned[i].strip()
            if not nxt_s:
                break
            if nxt_s.startswith("•") or is_heading_line(nxt_s):
                break
            para += " " + nxt_s
            i += 1
        html_parts.append(f"<p>{format_inline(para)}</p>")

    close_ul()
    html_parts.append("</section>")
    return "\n".join(html_parts)


CHAPTER_SUPPLEMENTS = {
    "ch1": """<div class="alt-method-box">
  <div class="alt-method-title">📌 Bổ sung theo ngân hàng đề</div>
  <h4>Tổ chức chuẩn hóa mạng máy tính</h4>
  <ul>
    <li><strong>ISO (International Organization for Standardization):</strong> Tổ chức tiêu chuẩn hóa quốc tế, xây dựng mô hình tham chiếu <code>OSI 7 tầng</code> (ISO/IEC 7498).</li>
    <li><strong>IEEE (Institute of Electrical and Electronics Engineers):</strong> Ban hành bộ chuẩn <code>IEEE 802</code> cho mạng LAN/MAN/WLAN (802.3 Ethernet, 802.11 Wi-Fi, 802.15 Bluetooth…).</li>
    <li><strong>IETF (Internet Engineering Task Force):</strong> Phát triển các chuẩn giao thức Internet (TCP/IP, HTTP, DNS, OSPF…) dưới dạng tài liệu <code>RFC</code> (Request for Comments).</li>
    <li><strong>ITU (International Telecommunication Union):</strong> Liên minh Viễn thông Quốc tế (ITU-T), chuẩn hóa viễn thông, cáp quang, mạng điện thoại, chuyển mạch.</li>
    <li><strong>ANSI (American National Standards Institute):</strong> Viện Tiêu chuẩn Quốc gia Hoa Kỳ, đại diện Mỹ tại ISO và chuẩn hóa nhiều giao diện truyền thông (FDDI, ASCII, SONET).</li>
  </ul>
  <h4>Mạng truy nhập cáp quang FTTH</h4>
  <ul>
    <li><strong>FTTH (Fiber-to-the-Home):</strong> Công nghệ mạng truy nhập (Access Network) kéo cáp quang trực tiếp từ tổng đài nhà cung cấp dịch vụ (ISP) đến tận hộ gia đình, cung cấp băng thông rất cao (hàng trăm Mbps – hàng Gbps) và suy hao thấp hơn nhiều so với DSL/cáp đồng trục.</li>
  </ul>
</div>""",

    "ch2": """<div class="alt-method-box">
  <div class="alt-method-title">📌 Bổ sung theo ngân hàng đề</div>
  <h4>Mô hình TCP/IP (4 tầng) &amp; So sánh OSI vs TCP/IP</h4>
  <div class="table-wrap" style="overflow-x:auto; max-width:100%; contain:inline-size; padding-right:4px;"><table>
    <thead><tr><th>Tầng TCP/IP (4 tầng)</th><th>Tầng OSI tương ứng (7 tầng)</th><th>PDU</th><th>Giao thức / Ví dụ tiêu biểu</th></tr></thead>
    <tbody>
      <tr><td><strong>4. Application (Ứng dụng)</strong></td><td>7. Application, 6. Presentation, 5. Session</td><td>Data / Message</td><td>HTTP, HTTPS, DNS, SMTP, FTP, SSH, DHCP</td></tr>
      <tr><td><strong>3. Transport (Vận chuyển)</strong></td><td>4. Transport</td><td>Segment / Datagram</td><td>TCP, UDP</td></tr>
      <tr><td><strong>2. Internet (Liên mạng)</strong></td><td>3. Network</td><td>Packet / Datagram</td><td>IPv4, IPv6, ICMP, ARP, OSPF, BGP</td></tr>
      <tr><td><strong>1. Network Access (Truy nhập mạng)</strong></td><td>2. Data Link, 1. Physical</td><td>Frame / Bit</td><td>Ethernet (802.3), Wi-Fi (802.11), PPP, HDLC</td></tr>
    </tbody>
  </table></div>
  <h4>Miền đụng độ (Collision Domain) vs Miền quảng bá (Broadcast Domain)</h4>
  <div class="table-wrap" style="overflow-x:auto; max-width:100%; contain:inline-size; padding-right:4px;"><table>
    <thead><tr><th>Thiết bị</th><th>Tầng OSI</th><th>Miền đụng độ (Collision Domain)</th><th>Miền quảng bá (Broadcast Domain)</th></tr></thead>
    <tbody>
      <tr><td><strong>Hub / Repeater</strong></td><td>Tầng 1 (Physical)</td><td>Không chia (tất cả cổng chung 1 miền)</td><td>Không chia (chung 1 miền)</td></tr>
      <tr><td><strong>Bridge / Switch</strong></td><td>Tầng 2 (Data Link)</td><td><strong>Chia theo từng cổng</strong> (mỗi cổng là 1 miền riêng)</td><td>Không chia (trừ khi chia <code>VLAN</code>)</td></tr>
      <tr><td><strong>Router</strong></td><td>Tầng 3 (Network)</td><td><strong>Chia theo từng cổng</strong></td><td><strong>Chia theo từng cổng</strong> (mỗi cổng là 1 miền riêng)</td></tr>
    </tbody>
  </table></div>
</div>""",

    "ch3": """<div class="alt-method-box">
  <div class="alt-method-title">📌 Bổ sung theo ngân hàng đề</div>
  <h4>Mã hóa ký tự: Unicode, UTF-8 &amp; UTF-16</h4>
  <ul>
    <li><strong>Unicode:</strong> Bộ ký tự chuẩn toàn cầu, không gian mã gồm <code>1.112.064</code> điểm mã (code points, từ <code>U+0000</code> đến <code>U+10FFFF</code>), biểu diễn hầu hết ngôn ngữ trên thế giới.</li>
    <li><strong>UTF-8:</strong> Mã hóa độ dài biến đổi từ <code>1 đến 4 byte</code>/ký tự; tương thích ngược hoàn toàn với <code>ASCII</code> (ký tự ASCII dùng đúng 1 byte); phổ biến nhất trên Web.</li>
    <li><strong>UTF-16:</strong> Mã hóa độ dài biến đổi <code>2 hoặc 4 byte</code>/ký tự (ký tự thuộc BMP dùng 2 byte, ký tự bổ sung dùng cặp thay thế 4 byte).</li>
  </ul>
  <h4>Tỉ số tín hiệu trên nhiễu SNR (S/N) &amp; Độ trễ truyền (Transmission Delay)</h4>
  <ul>
    <li><strong>SNR (Signal-to-Noise Ratio):</strong> Tỉ số giữa công suất tín hiệu trung bình và công suất nhiễu: <code>S/N = P<sub>signal</sub> / P<sub>noise</sub></code>, tính theo dB là <code>SNR<sub>dB</sub> = 10 · log<sub>10</sub>(S/N)</code>. SNR càng lớn thì chất lượng đường truyền càng cao (dùng trong định lý Shannon: <code>C = W · log<sub>2</sub>(1 + S/N)</code>).</li>
    <li><strong>Độ trễ truyền (Transmission Delay):</strong> <code>d<sub>trans</sub> = L / R</code> (giây), với <code>L</code> là kích thước gói tin (tính theo <strong>bit</strong>, <code>1 byte = 8 bit</code>) và <code>R</code> là tốc độ truyền của kênh (<code>bps</code>). Ví dụ: <code>L = 1000 byte = 8000 bit</code>, <code>R = 8 Mbps = 8 × 10<sup>6</sup> bps ⇒ d<sub>trans</sub> = 1 ms</code>.</li>
  </ul>
  <h4>Mã hóa đường truyền AMI (Alternate Mark Inversion)</h4>
  <ul>
    <li><strong>AMI (Bipolar):</strong> Bit <code>0</code> được biểu diễn bằng mức điện áp <code>0 V</code>; bit <code>1</code> luân phiên đổi cực giữa <code>+V</code> và <code>-V</code>. Ưu điểm: không có thành phần một chiều (DC) và có khả năng phát hiện lỗi đơn cơ bản.</li>
  </ul>
  <h4>Thiết bị tầng Vật lý (Layer 1) &amp; PDU</h4>
  <ul>
    <li><strong>PDU tầng Vật lý:</strong> <strong>Bit</strong>.</li>
    <li><strong>Repeater (Bộ lặp) &amp; Hub:</strong> Hoạt động ở tầng 1 (Physical Layer), khuếch đại/tái tạo tín hiệu để mở rộng mạng; <strong>Hub</strong> là repeater nhiều cổng phát lại tín hiệu ra mọi cổng khác (không chia miền đụng độ — <em>Collision Domain</em>).</li>
  </ul>
  <h4>Chuẩn khoảng cách Ethernet, FTTH &amp; Đầu nối cáp quang (ST, SC, LC)</h4>
  <div class="table-wrap" style="overflow-x:auto; max-width:100%; contain:inline-size; padding-right:4px;"><table>
    <thead><tr><th>Chuẩn / Công nghệ</th><th>Môi trường &amp; Đặc điểm</th><th>Khoảng cách tối đa</th></tr></thead>
    <tbody>
      <tr><td><strong>10Base2</strong></td><td>Cáp đồng trục mỏng (Thin coax, RG58)</td><td><code>185 m</code></td></tr>
      <tr><td><strong>10Base5</strong></td><td>Cáp đồng trục dày (Thick coax, RG11)</td><td><code>500 m</code></td></tr>
      <tr><td><strong>10BaseT / 100BaseTX / 1000BaseT</strong></td><td>Cáp xoắn đôi UTP (<code>100BaseTX</code> dùng 4 dây / 2 cặp)</td><td><code>100 m</code></td></tr>
      <tr><td><strong>10GBASE-T</strong></td><td>Cáp xoắn đôi 10 Gbps (IEEE 802.3an)</td><td><code>55 m</code> (Cat 6) / <code>100 m</code> (Cat 6A)</td></tr>
      <tr><td><strong>1000Base-X / 1000Base-LX</strong></td><td>Cáp quang Gigabit dùng mã hóa <code>8B/10B</code>; <code>1000Base-LX</code> (SMF)</td><td><code>5.000 m</code> (5 km)</td></tr>
      <tr><td><strong>10GBASE-LR</strong></td><td>Cáp quang đơn mode SMF 10 Gbps (IEEE 802.3ae)</td><td><code>10 km</code> (10.000 m)</td></tr>
    </tbody>
  </table></div>
  <ul>
    <li><strong>FTTH (Fiber-to-the-Home):</strong> Công nghệ mạng truy nhập kéo cáp quang trực tiếp từ tổng đài nhà cung cấp dịch vụ đến tận hộ gia đình.</li>
    <li><strong>ST (Straight Tip):</strong> Đầu nối quang tròn kiểu khóa xoay (bayonet), phổ biến ở hệ thống đa mode cũ.</li>
    <li><strong>SC (Subscriber Connector / Square Connector):</strong> Đầu nối vuông kiểu cắm-rút (push-pull), dễ thao tác, dùng nhiều trong FTTH và thiết bị mạng.</li>
    <li><strong>LC (Lucent Connector):</strong> Đầu nối kích thước nhỏ (Small Form Factor — bằng một nửa SC), có chốt khóa giống RJ-45, phổ biến trên module quang SFP/SFP+.</li>
  </ul>
  <h4>Công nghệ vô tuyến tầm ngắn: NFC &amp; UHF RFID</h4>
  <ul>
    <li><strong>NFC (Near Field Communication):</strong> Giao tiếp tầm cực gần (vài cm — chạm thẻ thanh toán, CCCD gắn chip), hoạt động ở tần số chuẩn <code>13.56 MHz</code>.</li>
    <li><strong>UHF RFID:</strong> Nhận dạng qua tần số vô tuyến tầm đọc xa vài mét đến &gt;10 m (thu phí không dừng, kiểm kho), hoạt động trong dải tần <code>860 – 960 MHz</code>.</li>
  </ul>
</div>""",

    "ch4": """<div class="alt-method-box">
  <div class="alt-method-title">📌 Bổ sung theo ngân hàng đề</div>
  <h4>Cấu trúc tầng Liên kết dữ liệu — DLL (Data Link Layer)</h4>
  <p>Theo chuẩn IEEE 802, tầng <strong>DLL (Data Link Layer)</strong> được chia thành <strong>2 tầng con (sublayers)</strong>:</p>
  <ul>
    <li><strong>LLC (Logical Link Control — IEEE 802.2):</strong> Tầng con phía trên, giao tiếp trực tiếp với tầng Network; đảm nhiệm dồn/phân kênh giao thức tầng trên (nhận diện IPv4, IPv6, ARP…), kiểm soát luồng và kiểm soát lỗi mức logic.</li>
    <li><strong>MAC (Media Access Control):</strong> Tầng con phía dưới, giao tiếp với tầng Physical; đảm nhiệm đánh địa chỉ vật lý (<code>MAC 48-bit</code>), đóng khung (framing), kiểm tra lỗi khung (<code>FCS</code>) và điều khiển truy nhập môi trường truyền dùng chung (CSMA/CD, CSMA/CA…). <em>Xem chi tiết các giao thức đa truy nhập tại Chương 5.</em></li>
  </ul>
  <h4>Định giới bắt đầu khung (SOF / SFD) &amp; CRC-32</h4>
  <ul>
    <li><strong>SOF / SFD (Start of Frame / Start Frame Delimiter):</strong> Chuỗi bit đặc biệt đánh dấu điểm bắt đầu của một khung dữ liệu để bên nhận đồng bộ. Trong Ethernet IEEE 802.3, sau <code>7 byte Preamble</code> (<code>10101010</code>) là <code>1 byte SFD</code> có giá trị <code>10101011</code> (<code>0xAB</code>).</li>
    <li><strong>CRC-32:</strong> Chuẩn kiểm tra dư thừa vòng 32-bit (tạo trường <code>FCS = 4 byte</code> ở cuối khung Ethernet IEEE 802.3 và Wi-Fi 802.11), phát hiện cực kỳ hiệu quả các lỗi đơn, lỗi kép và lỗi chùm (burst errors).</li>
  </ul>
</div>""",

    "ch5": """<div class="alt-method-box">
  <div class="alt-method-title">📌 Bổ sung theo ngân hàng đề</div>
  <h4>VLAN, IEEE 802.1Q &amp; Cổng Trunk</h4>
  <ul>
    <li><strong>VLAN (Virtual LAN):</strong> Chia một Switch vật lý thành nhiều mạng LAN logic độc lập; mỗi VLAN là một <strong>miền quảng bá (Broadcast Domain) riêng</strong>, giúp cô lập lưu lượng và tăng bảo mật. Giao tiếp giữa các VLAN cần Router hoặc Switch Layer 3 (Inter-VLAN Routing).</li>
    <li><strong>IEEE 802.1Q &amp; Trunk:</strong> Chuẩn gắn thẻ (tagging) chèn thêm <code>4 byte</code> (gồm <code>VLAN ID 12-bit</code>) vào tiêu đề khung Ethernet để truyền lưu lượng của nhiều VLAN qua cùng một liên kết <strong>Trunk</strong> giữa các Switch/Router.</li>
  </ul>
  <h4>STP / RSTP &amp; Gộp kênh LAG / EtherChannel</h4>
  <ul>
    <li><strong>STP (Spanning Tree Protocol — IEEE 802.1D) &amp; RSTP (802.1w):</strong> Giao thức chống vòng lặp (Loop) tầng 2 trên mạng Switch có đường dự phòng bằng cách trao đổi gói tin <code>BPDU</code> (Bridge Protocol Data Unit), bầu chọn <em>Root Bridge</em> và khóa (Block) các cổng dư thừa. <code>RSTP</code> hội tụ nhanh hơn nhiều so với STP.</li>
    <li><strong>LAG (Link Aggregation) / EtherChannel / LACP (IEEE 802.3ad / 802.1AX):</strong> Gộp nhiều liên kết vật lý song song giữa hai thiết bị thành một liên kết logic duy nhất để tăng băng thông và dự phòng lỗi. <code>LACP</code> (Link Aggregation Control Protocol) là giao thức chuẩn mở để thương lượng gộp kênh tự động.</li>
  </ul>
  <h4>OUI, FDDI &amp; GSM</h4>
  <ul>
    <li><strong>OUI (Organizationally Unique Identifier):</strong> <code>24 bit đầu tiên</code> (3 byte đầu) của địa chỉ MAC 48-bit do IEEE cấp phát để định danh nhà sản xuất thiết bị mạng; 24 bit sau do nhà sản xuất tự gán.</li>
    <li><strong>FDDI (Fiber Distributed Data Interface):</strong> Chuẩn mạng LAN/MAN cáp quang tốc độ <code>100 Mbps</code> dùng cấu trúc <strong>vòng kép (dual ring)</strong> truyền thẻ bài (token passing) giúp tự phục hồi khi đứt cáp.</li>
    <li><strong>GSM (Global System for Mobile Communications):</strong> Hệ thống thông tin di động 2G, kết hợp chia sẻ kênh truy nhập <code>FDMA</code> (chia dải tần thành các kênh sóng mang) và <code>TDMA</code> (chia mỗi kênh thành 8 khe thời gian).</li>
  </ul>
  <h4>Bảng tóm tắt các chuẩn IEEE 802 thường gặp</h4>
  <div class="table-wrap" style="overflow-x:auto; max-width:100%; contain:inline-size; padding-right:4px;"><table>
    <thead><tr><th>Chuẩn IEEE</th><th>Nội dung / Đặc điểm chính</th></tr></thead>
    <tbody>
      <tr><td><strong>IEEE 802.2</strong></td><td>Tầng con LLC (Logical Link Control)</td></tr>
      <tr><td><strong>IEEE 802.3</strong></td><td>Ethernet (CSMA/CD): <code>802.3z</code> (1000BASE-X Gigabit cáp quang), <code>802.3ae</code> (10 Gigabit cáp quang), <code>802.3an</code> (10GBASE-T cáp xoắn đôi)</td></tr>
      <tr><td><strong>IEEE 802.5</strong></td><td>Token Ring (truyền thẻ bài trên mạng vòng)</td></tr>
      <tr><td><strong>IEEE 802.11</strong></td><td>Mạng không dây WLAN / Wi-Fi (CSMA/CA)</td></tr>
    </tbody>
  </table></div>
</div>""",

    "ch6": """<div class="alt-method-box">
  <div class="alt-method-title">📌 Bổ sung theo ngân hàng đề</div>
  <h4>NAT / PAT, VLSM &amp; MTU</h4>
  <ul>
    <li><strong>NAT (Network Address Translation) &amp; PAT (Port Address Translation):</strong> Chuyển đổi giữa địa chỉ IP riêng (Private IP) và IP công cộng (Public IP) tại Router biên để tiết kiệm IPv4. <code>PAT</code> (NAT Overload) ánh xạ nhiều IP nội bộ dùng chung 1 IP công cộng bằng cách phân biệt qua <strong>số hiệu cổng (Port)</strong>.</li>
    <li><strong>VLSM (Variable Length Subnet Mask):</strong> Kỹ thuật chia mạng con với mặt nạ mạng có độ dài khác nhau (chia nhỏ tiếp một subnet đã chia) để phân bổ địa chỉ IP vừa khít với nhu cầu từng phòng ban, tránh lãng phí IP.</li>
    <li><strong>MTU (Maximum Transmission Unit):</strong> Kích thước tối đa (tính bằng byte) của phần tải (payload) mà một khung tầng liên kết dữ liệu có thể mang (ví dụ Ethernet chuẩn có <code>MTU = 1500 byte</code>). Nếu gói IP lớn hơn MTU, Router phải thực hiện <strong>phân mảnh (Fragmentation)</strong>.</li>
  </ul>
  <h4>Chi tiết các giao thức hỗ trợ tầng Mạng: ARP/RARP, ICMP, DHCP</h4>
  <ul>
    <li><strong>ARP / RARP:</strong> <code>ARP</code> (Address Resolution Protocol) gửi khung <em>Broadcast</em> để phân giải từ <strong>IP → MAC</strong> trong cùng mạng LAN; <code>RARP</code> làm ngược lại (MAC → IP, nay thay bằng DHCP).</li>
    <li><strong>ICMP (Internet Control Message Protocol):</strong> Gửi thông báo lỗi và chẩn đoán mạng. Công cụ <code>Ping</code> dùng ICMP <em>Echo Request / Echo Reply</em> để kiểm tra kết nối; <code>Traceroute / tracert</code> tăng dần giá trị <code>TTL</code> (1, 2, 3…) để nhận lại ICMP <em>Time Exceeded</em> từ từng Router trung gian.</li>
    <li><strong>DHCP (Dynamic Host Configuration Protocol — UDP 67/68):</strong> Cấp phát tự động IP, Subnet Mask, Default Gateway, DNS theo quy trình 4 bước <strong>DORA</strong>: <code>Discover</code> (Broadcast) → <code>Offer</code> → <code>Request</code> (Broadcast) → <code>Acknowledge (ACK)</code>.</li>
  </ul>
  <h4>Giao thức định tuyến động (RIP, EIGRP, BGP)</h4>
  <ul>
    <li><strong>RIP (Routing Information Protocol):</strong> Giao thức định tuyến nội miền (IGP) kiểu <em>Distance-Vector</em>, dùng metric là <strong>Hop Count</strong> (tối đa <code>15 hop</code>, 16 là không tới được).</li>
    <li><strong>EIGRP (Enhanced Interior Gateway Routing Protocol):</strong> Giao thức lai / Distance-Vector nâng cao của Cisco, dùng thuật toán <code>DUAL</code>, hội tụ nhanh, tính metric dựa trên băng thông và độ trễ.</li>
    <li><strong>BGP (Border Gateway Protocol):</strong> Giao thức định tuyến ngoại miền (<code>EGP</code>) duy nhất kết nối các Hệ tự trị (<code>AS</code>) trên Internet, thuộc loại <em>Path-Vector</em>, chạy trên TCP cổng <code>179</code>.</li>
  </ul>
</div>""",

    "ch7": """<div class="alt-method-box">
  <div class="alt-method-title">📌 Bổ sung theo ngân hàng đề</div>
  <h4>Các cờ điều khiển TCP (TCP Flags)</h4>
  <ul>
    <li><strong>SYN (Synchronize):</strong> Khởi tạo kết nối và đồng bộ hóa số thứ tự ban đầu (ISN) trong bắt tay 3 bước.</li>
    <li><strong>ACK (Acknowledgment):</strong> Xác nhận đã nhận dữ liệu hợp lệ (trường Acknowledgment Number có hiệu lực).</li>
    <li><strong>FIN (Finish):</strong> Yêu cầu đóng kết nối một cách bình thường (graceful close) khi bên gửi đã truyền xong dữ liệu.</li>
    <li><strong>RST (Reset):</strong> Hủy/ngắt kết nối đột ngột ngay lập tức (khi gặp lỗi nghiêm trọng hoặc cổng đích không mở).</li>
    <li><strong>PSH (Push):</strong> Yêu cầu đẩy ngay dữ liệu từ bộ đệm lên tầng ứng dụng mà không chờ đầy đệm.</li>
    <li><strong>URG (Urgent):</strong> Báo hiệu đoạn dữ liệu có chứa thông tin khẩn cấp (kết hợp trường Urgent Pointer).</li>
  </ul>
  <h4>RTT &amp; Kiểm soát tắc nghẽn TCP (Congestion Control)</h4>
  <ul>
    <li><strong>RTT (Round-Trip Time):</strong> Thời gian khứ hồi từ lúc gửi một segment đến lúc nhận được ACK tương ứng; TCP ước lượng <code>EstimatedRTT</code> và <code>DevRTT</code> để đặt giá trị <code>Timeout</code> phù hợp.</li>
    <li><strong>Slow Start:</strong> Giai đoạn khởi đầu, cửa sổ tắc nghẽn <code>cwnd</code> tăng <strong>theo hàm mũ</strong> (gấp đôi sau mỗi RTT) cho đến khi đạt ngưỡng <code>ssthresh</code>.</li>
    <li><strong>Congestion Avoidance — AIMD (Additive Increase, Multiplicative Decrease):</strong> Khi <code>cwnd ≥ ssthresh</code>, tăng tuyến tính (<code>+1 MSS</code> mỗi RTT); khi phát hiện tắc nghẽn thì giảm mạnh theo hệ số nhân (chia đôi).</li>
    <li><strong>Fast Retransmit &amp; Fast Recovery:</strong> Khi nhận được <strong>3 ACK trùng lặp (3 Duplicate ACKs)</strong>, TCP phát lại ngay gói bị mất mà không chờ hết Timeout, đồng thời giảm <code>cwnd</code> xuống một nửa thay vì về <code>1 MSS</code>.</li>
  </ul>
  <h4>Giao thức QUIC</h4>
  <ul>
    <li><strong>QUIC:</strong> Giao thức vận chuyển hiện đại do Google phát triển (chuẩn hóa RFC 9000), chạy trên nền <strong>UDP</strong>, tích hợp sẵn mã hóa <code>TLS 1.3</code>, hỗ trợ đa luồng không bị tắc nghẽn đầu hàng (head-of-line blocking) và là nền tảng của <strong>HTTP/3</strong>.</li>
  </ul>
</div>""",

    "ch8": """<div class="alt-method-box">
  <div class="alt-method-title">📌 Bổ sung theo ngân hàng đề</div>
  <h4>TLS / SSL &amp; Bảng cổng giao thức bảo mật</h4>
  <p><strong>TLS (Transport Layer Security)</strong> — kế thừa từ <strong>SSL</strong> — cung cấp mã hóa, xác thực (chứng chỉ số) và toàn vẹn dữ liệu cho các giao thức tầng ứng dụng:</p>
  <div class="table-wrap" style="overflow-x:auto; max-width:100%; contain:inline-size; padding-right:4px;"><table>
    <thead><tr><th>Giao thức</th><th>Cổng mặc định</th><th>Chức năng &amp; Ghi chú</th></tr></thead>
    <tbody>
      <tr><td><strong>HTTPS</strong></td><td><code>443</code> (TCP)</td><td>HTTP bảo mật qua TLS/SSL</td></tr>
      <tr><td><strong>SMTPS</strong></td><td><code>465 / 587</code> (TCP)</td><td>Gửi email bảo mật (465: implicit TLS; 587: STARTTLS)</td></tr>
      <tr><td><strong>IMAPS</strong></td><td><code>993</code> (TCP)</td><td>Nhận/đồng bộ email bảo mật qua TLS (IMAP thường: 143)</td></tr>
      <tr><td><strong>POP3S</strong></td><td><code>995</code> (TCP)</td><td>Tải email bảo mật qua TLS (POP3 thường: 110)</td></tr>
      <tr><td><strong>FTPS</strong></td><td><code>990</code> (TCP)</td><td>Truyền tệp FTP bảo mật qua TLS/SSL (FTP thường: 20/21)</td></tr>
    </tbody>
  </table></div>
  <h4>Các giao thức quản trị &amp; truyền tải phổ biến khác</h4>
  <ul>
    <li><strong>SNMP (Simple Network Management Protocol — UDP 161/162):</strong> Giám sát và quản trị thiết bị mạng (Router, Switch, Server); cổng <code>161</code> dùng cho truy vấn (Get/Set), cổng <code>162</code> dùng cho cảnh báo tự động (<code>Trap</code>).</li>
    <li><strong>SSH (TCP 22) vs Telnet (TCP 23):</strong> Đều dùng để truy cập dòng lệnh từ xa, nhưng <strong>SSH mã hóa</strong> toàn bộ phiên làm việc (an toàn), còn <strong>Telnet truyền bản rõ (plaintext)</strong> nên dễ bị nghe lén mật khẩu.</li>
    <li><strong>TFTP (Trivial File Transfer Protocol — UDP 69):</strong> Giao thức truyền tệp đơn giản, không xác thực, dùng <code>UDP</code>, thường dùng để nạp firmware hoặc sao lưu cấu hình thiết bị mạng trong LAN.</li>
    <li><strong>HTTP/2 &amp; HTTP/3:</strong> <code>HTTP/2</code> dùng khung nhị phân, nén tiêu đề (HPACK) và ghép kênh (multiplexing) trên 1 kết nối TCP; <code>HTTP/3</code> chạy trên <strong>QUIC (UDP)</strong> giúp giảm độ trễ thiết lập kết nối và khắc phục lỗi nghẽn đầu hàng của TCP.</li>
  </ul>
</div>""",
}

CH9_TOPIC = {
    "id": "ch9",
    "short": "Ch.9",
    "title": "Chương 9: OSPF & Mạng không dây (CCNA)",
    "page": 1,
    "html": """<section>
<h3>9.1. Giao thức định tuyến động OSPFv2</h3>
<h4>a) Nguyên lý hoạt động (Link-State)</h4>
<ul>
  <li><strong>OSPF (Open Shortest Path First):</strong> Giao thức định tuyến nội miền (<code>IGP</code>) chuẩn mở thuộc loại <strong>Link-State</strong> (trạng thái liên kết), hỗ trợ VLSM/CIDR và hội tụ nhanh. <code>OSPFv2</code> dùng cho IPv4 (IP protocol <code>89</code>).</li>
  <li><strong>LSA (Link-State Advertisement):</strong> Thông điệp quảng bá trạng thái các liên kết trực tiếp của mỗi Router.</li>
  <li><strong>LSDB (Link-State Database):</strong> Cơ sở dữ liệu chứa toàn bộ bản đồ topo mạng; mọi Router trong cùng một vùng (Area) đều có <strong>LSDB giống hệt nhau</strong>.</li>
  <li><strong>Thuật toán SPF (Dijkstra):</strong> Mỗi Router tự chạy thuật toán Dijkstra trên LSDB để tính cây đường đi ngắn nhất đến mọi mạng đích và đưa vào bảng định tuyến.</li>
  <li><strong>Area 0 (Backbone Area):</strong> Vùng xương sống bắt buộc trong OSPF; trong cấu hình đơn vùng (Single-Area OSPF), mọi Router đều thuộc <code>Area 0</code>.</li>
</ul>
<h4>b) Chi phí (Cost), Bộ định thời &amp; Bầu chọn DR/BDR</h4>
<ul>
  <li><strong>Metric (Cost):</strong> Tính theo băng thông: <code>Cost = Reference Bandwidth / Interface Bandwidth</code> (mặc định băng thông tham chiếu là <code>10<sup>8</sup> bps = 100 Mbps</code>; Cost càng nhỏ đường càng ưu tiên).</li>
  <li><strong>Hello Interval &amp; Dead Interval:</strong> Trên mạng Broadcast/Point-to-Point mặc định <code>Hello = 10 giây</code>, <code>Dead = 40 giây</code> (gấp 4 lần Hello). Hai Router muốn thiết lập láng giềng (Neighbor) phải khớp <em>Hello/Dead interval</em>, <em>Area ID</em> và <em>Subnet Mask</em>.</li>
  <li><strong>Bầu chọn DR / BDR (Designated Router / Backup Designated Router):</strong> Chỉ diễn ra trên mạng đa truy nhập (<strong>Broadcast / Multi-access</strong> như Ethernet) nhằm giảm số lượng quan hệ kề (adjacency) và lưu lượng LSA; <strong>không bầu chọn DR/BDR trên liên kết Point-to-Point</strong>. Tiêu chí bầu chọn: ưu tiên <code>OSPF Priority</code> cao nhất (mặc định 1; đặt <code>0</code> thì không tham gia bầu chọn) → nếu bằng nhau xét <strong>Router ID</strong> cao nhất (cấu hình thủ công → IP Loopback cao nhất → IP cổng vật lý đang hoạt động cao nhất).</li>
</ul>
<h4>c) 5 loại gói tin OSPF</h4>
<div class="table-wrap" style="overflow-x:auto; max-width:100%; contain:inline-size; padding-right:4px;"><table>
  <thead><tr><th>Loại gói tin</th><th>Chức năng chính</th></tr></thead>
  <tbody>
    <tr><td><strong>1. Hello</strong></td><td>Khám phá láng giềng, duy trì kết nối (keepalive) và bầu chọn DR/BDR (gửi multicast <code>224.0.0.5</code>).</td></tr>
    <tr><td><strong>2. DBD (Database Description)</strong></td><td>Trao đổi bản tóm tắt LSDB giữa hai Router để kiểm tra xem bên nào còn thiếu LSA.</td></tr>
    <tr><td><strong>3. LSR (Link-State Request)</strong></td><td>Yêu cầu láng giềng gửi chi tiết các bản ghi LSA còn thiếu hoặc mới hơn.</td></tr>
    <tr><td><strong>4. LSU (Link-State Update)</strong></td><td>Gửi các bản ghi LSA chi tiết để cập nhật LSDB (phản hồi LSR hoặc khi có thay đổi topo).</td></tr>
    <tr><td><strong>5. LSAck (Link-State Acknowledgment)</strong></td><td>Xác nhận đã nhận thành công gói LSU (đảm bảo truyền tin cậy).</td></tr>
  </tbody>
</table></div>

<h3>9.2. Mạng không dây WLAN / Wi-Fi (IEEE 802.11)</h3>
<h4>a) Các chuẩn IEEE 802.11 phổ biến</h4>
<div class="table-wrap" style="overflow-x:auto; max-width:100%; contain:inline-size; padding-right:4px;"><table>
  <thead><tr><th>Chuẩn Wi-Fi</th><th>Tên gọi</th><th>Băng tần</th><th>Tốc độ lý thuyết tối đa &amp; Đặc điểm</th></tr></thead>
  <tbody>
    <tr><td><strong>802.11b</strong></td><td>Wi-Fi 1</td><td>2.4 GHz</td><td>11 Mbps (dễ nhiễu, tầm phủ tốt)</td></tr>
    <tr><td><strong>802.11a</strong></td><td>Wi-Fi 2</td><td>5 GHz</td><td>54 Mbps (ít nhiễu hơn, tầm phủ ngắn hơn)</td></tr>
    <tr><td><strong>802.11g</strong></td><td>Wi-Fi 3</td><td>2.4 GHz</td><td>54 Mbps (tương thích ngược 802.11b)</td></tr>
    <tr><td><strong>802.11n</strong></td><td>Wi-Fi 4</td><td>2.4 &amp; 5 GHz</td><td>600 Mbps (hỗ trợ <code>MIMO</code>)</td></tr>
    <tr><td><strong>802.11ac</strong></td><td>Wi-Fi 5</td><td>5 GHz</td><td>~1.3 – 6.9 Gbps (MU-MIMO, kênh rộng 80/160 MHz)</td></tr>
    <tr><td><strong>802.11ax</strong></td><td>Wi-Fi 6 / 6E</td><td>2.4, 5 &amp; 6 GHz</td><td>Hiệu năng cao mật độ dày (OFDMA, MU-MIMO hai chiều)</td></tr>
  </tbody>
</table></div>
<h4>b) Kiến trúc triển khai &amp; Khái niệm cơ bản</h4>
<ul>
  <li><strong>Autonomous AP (AP độc lập):</strong> Hoạt động tự chủ, quản trị và cấu hình riêng lẻ từng thiết bị; phù hợp mạng nhỏ.</li>
  <li><strong>Lightweight AP (LAP) + WLC + CAPWAP:</strong> Trong mạng doanh nghiệp, các <code>LAP</code> không tự cấu hình mà được quản lý tập trung bởi bộ điều khiển <strong>WLC (Wireless LAN Controller)</strong> thông qua đường hầm giao thức <strong>CAPWAP</strong> (Control and Provisioning of Wireless Access Points — UDP <code>5246</code> cho điều khiển, UDP <code>5247</code> cho dữ liệu).</li>
  <li><strong>SSID (Service Set Identifier):</strong> Tên mạng Wi-Fi mà người dùng nhìn thấy để kết nối.</li>
  <li><strong>BSSID (Basic Service Set Identifier):</strong> Địa chỉ <code>MAC</code> của giao diện radio trên Access Point.</li>
  <li><strong>BSS (Basic Service Set):</strong> Vùng phủ sóng của <strong>1 AP duy nhất</strong> cùng các máy trạm kết nối vào nó.</li>
  <li><strong>ESS (Extended Service Set):</strong> Tập hợp <strong>nhiều BSS</strong> kết nối với nhau qua mạng phân phối (Distribution System) dùng chung một <code>SSID</code> để hỗ trợ chuyển vùng (roaming).</li>
</ul>
<h4>c) Bảo mật mạng không dây (WEP, WPA, WPA2, WPA3, 802.1X/EAP)</h4>
<ul>
  <li><strong>WEP (Wired Equivalent Privacy):</strong> Chuẩn bảo mật đời đầu dùng mã hóa RC4, có nhiều lỗ hổng nghiêm trọng — <strong>không còn an toàn</strong>.</li>
  <li><strong>WPA (Wi-Fi Protected Access):</strong> Bản nâng cấp tạm thời thay WEP, dùng giao thức mã hóa <strong>TKIP</strong> (Temporal Key Integrity Protocol).</li>
  <li><strong>WPA2 (IEEE 802.11i):</strong> Chuẩn phổ biến, sử dụng thuật toán mã hóa mạnh <strong>AES (CCMP)</strong>.</li>
  <li><strong>WPA3:</strong> Thế hệ mới nhất, thay thế bắt tay PSK bằng <strong>SAE</strong> (Simultaneous Authentication of Equals), chống tấn công dò mật khẩu ngoại tuyến và tăng cường mã hóa.</li>
  <li><strong>Chế độ Personal (PSK) vs Enterprise (802.1X / EAP):</strong> <em>Personal</em> dùng chung một khóa chia sẻ trước (Pre-Shared Key); <em>Enterprise</em> xác thực từng người dùng riêng biệt qua máy chủ <strong>RADIUS</strong> bằng chuẩn <code>IEEE 802.1X</code> và giao thức xác thực <code>EAP</code> (Extensible Authentication Protocol).</li>
</ul>
</section>""",
}


CHAPTER_BODY_OVERRIDES = {
    "ch3": """<section>
<h3>3.1. Mô hình Truyền dữ liệu và Số hóa Thông tin</h3>
<ul>
<li><strong>Mô hình truyền dữ liệu cơ bản:</strong> Bên phát (Transmitter) → Tín hiệu (Signal) truyền trên Kênh truyền (Channel) → Bên nhận (Receiver). Dữ liệu (bit 0, 1) được truyền bằng tín hiệu tương tự hoặc tín hiệu số.</li>
<li><strong>Các vấn đề của hệ thống truyền dữ liệu:</strong> cách số hóa thông tin; loại kênh truyền dùng để truyền dữ liệu; sơ đồ nối kết các thiết bị truyền thông; phương pháp truyền bit thô giữa các máy.</li>
<li><strong>Số hóa (Digitization):</strong> chuyển văn bản, hình ảnh, âm thanh, video thành dữ liệu số.</li>
<li><strong>Văn bản:</strong> Mã Morse; mã <strong>ASCII</strong> (<em>American Standard Code for Information Interchange</em>) chuẩn dùng <code>7 bit</code> (<code>128</code> ký tự) và bản mở rộng Extended ASCII dùng <code>8 bit</code> (<code>256</code> ký tự — slide xếp chung nhóm mã 8 bit với <strong>EBCDIC</strong> — <em>Extended Binary-Coded Decimal Interchange Code</em>); mã <strong>Unicode</strong> (slide nêu dạng <code>16 bit</code> UCS-2/BMP cho <code>65.536</code> ký tự; chuẩn Unicode đầy đủ hiện nay gồm <code>1.112.064</code> điểm mã như <code>UTF-8</code>, xem thêm phần bổ sung).</li>
<li><strong>Hình ảnh:</strong> ảnh đen trắng dùng <code>1 bit/pixel</code> (<code>0</code>: đen, <code>1</code>: trắng); ảnh 256 mức xám: <code>8 bit/pixel</code>; ảnh màu RGB: <code>1 pixel = aR + bG + cB</code>, chuẩn màu thật dùng <code>24 bit/pixel</code> (<code>3 byte/pixel</code>, mỗi kênh R, G, B chiếm 8 bit).</li>
<li><strong>Âm thanh và phim:</strong> 3 bước: (1) Lấy mẫu (Sampling) theo thời gian; (2) Lượng tử hóa (Quantizing) giá trị biên độ; (3) Số hóa (Digitizing). Kích thước và chất lượng tập tin kết quả phụ thuộc tần số lấy mẫu <code>f</code> và số bit <code>p</code> dùng biểu diễn biên độ.</li>
</ul>
<h3>3.2. Tín hiệu và Đặc trưng Truyền dẫn</h3>
<ul>
<li><strong>Tín hiệu số (Digital Signal):</strong> Là tín hiệu rời rạc theo thời gian, sử dụng các mức điện áp cố định để biểu diễn trực tiếp các bit nhị phân &quot;0&quot; và &quot;1&quot;.</li>
<li><strong>Tín hiệu tương tự (Analog Signal):</strong> Là tín hiệu liên tục theo thời gian, thường được biểu diễn bằng dạng Sóng hình sin (Sine Wave) với 3 đại lượng đặc trưng:</li>
<li><strong>Biên độ (Amplitude - A):</strong> Độ lớn đỉnh của xung sóng.</li>
<li><strong>Tần số (Frequency - f):</strong> Số chu kỳ dao động trong một giây (<code>Hz</code>).</li>
<li><strong>Pha (Phase - θ):</strong> Góc lệch ban đầu của sóng tín hiệu tại thời điểm xuất phát.</li>
<li><strong>Sóng hình sin:</strong> là tín hiệu tương tự tạo ra đơn giản, dễ dàng. Theo phân tích Fourier, mọi tín hiệu đều gồm các thành phần sóng hình sin có tần số, biên độ, pha khác nhau: tín hiệu tuần hoàn gồm các thành phần tần số rời rạc (bội số của một tần số cơ bản); tín hiệu không tuần hoàn gồm dải tần số liên tục.</li>
<li><strong>Đặc trưng kênh truyền:</strong> <code>v<sub>in</sub>(t) = V<sub>in</sub>·sin(ωt)</code>, <code>v<sub>out</sub>(t) = V<sub>out</sub>·sin(ωt + φ)</code>, với <code>f = ω/(2π)</code>, <code>T = 1/f</code>. Theo định luật điện từ: <code>V<sub>out</sub>/V<sub>in</sub> = (1 + R²C²ω²)<sup>−1/2</sup></code>, <code>φ = atan(−RCω)</code> ⇒ tín hiệu ra bị suy giảm biên độ (Attenuation) và lệch pha.</li>
<li><strong>Suy hao tín hiệu:</strong> <code>P<sub>in</sub>/P<sub>out</sub></code>, tính theo decibel: <code>A(ω) = 10·log<sub>10</sub>(P<sub>in</sub>/P<sub>out</sub>)</code> (dB). Tần số tín hiệu càng gần <code>f<sub>0</sub></code> thì suy hao càng ít.</li>
<li><strong>Băng thông (Bandwidth - W):</strong> Trong vật lý truyền dẫn (<strong>băng thông tương tự</strong>), là dải tần từ <code>f<sub>1</sub></code> đến <code>f<sub>2</sub></code> mà các sóng hình sin có thể đi qua kênh truyền (<code>W = f<sub>2</sub> − f<sub>1</sub></code>, đơn vị <strong>Hz</strong>); sóng có tần số nhỏ hơn <code>f<sub>1</sub></code> hoặc lớn hơn <code>f<sub>2</sub></code> coi như bị mất. Ví dụ: kênh điện thoại truyền tần số <code>300 Hz – 3400 Hz ⇒ W ≈ 3100 Hz</code>. <em>(Lưu ý: Trong mạng máy tính, <strong>băng thông số</strong> chỉ tốc độ truyền dữ liệu của kênh, đo bằng đơn vị <strong>bps</strong>).</em></li>
<li><strong>Tốc độ baud (Baud rate - R) &amp; Tốc độ dữ liệu (Data rate / Bit rate - D):</strong> <code>R = 1/t</code> (baud) là số lần thay đổi trạng thái tín hiệu trên đường truyền trong 1 giây (<code>t</code> là độ dài một tín hiệu). <code>D = n·R</code> (bps) là số bit truyền mỗi giây, với <code>n = log<sub>2</sub>(M)</code> là số bit mỗi tín hiệu mang (<code>M</code> mức tín hiệu). Ví dụ <code>R = 1200 baud</code>, <code>D = 1200 bit/s ⇒ mỗi tín hiệu mang 1 bit</code>.</li>
<li><strong>Tăng tốc độ dữ liệu &amp; Định lý Nyquist (1928, kênh không nhiễu):</strong> Tăng <code>n</code> (bị giới hạn bởi nhiễu) hoặc tăng <code>R</code> (bị giới hạn bởi <code>R<sub>max</sub></code>). Định lý Nyquist: tốc độ baud tối đa lý thuyết <code>R<sub>max</sub> = 2W</code> (baud; thực tế <code>R<sub>max</sub> = 1,25W</code>), và <strong>tốc độ bit tối đa</strong> trên kênh không nhiễu có <code>M</code> mức tín hiệu là <code>C = 2W · log<sub>2</sub>(M)</code> (bps).</li>
<li><strong>Nhiễu (Noise):</strong> 3 loại: nhiễu xác định (phụ thuộc đặc tính kênh), nhiễu không xác định, nhiễu nhiệt (do chuyển động của electron). Tỉ số tín hiệu/nhiễu (ký hiệu <code>S/B</code> trên slide tương đương <code>S/N</code> — SNR, với <code>P<sub>S</sub></code> là công suất tín hiệu và <code>P<sub>B</sub></code> là công suất nhiễu): <code>(S/N)<sub>dB</sub> = 10·log<sub>10</sub>(P<sub>S</sub>/P<sub>B</sub>)</code> (dB).</li>
<li><strong>Dung lượng kênh (Channel Capacity) – Định lý Shannon (1948, kênh có nhiễu):</strong> <code>C = W · log<sub>2</sub>(1 + P<sub>S</sub>/P<sub>B</sub>) = W · log<sub>2</sub>(1 + S/N)</code> là tốc độ bit tối đa mà kênh hỗ trợ. Ví dụ kênh điện thoại <code>W = 3100 Hz</code>, <code>S/B = 20 dB ⇒ P<sub>S</sub>/P<sub>B</sub> = 100 ⇒ C = 3100 · log<sub>2</sub>(101) ≈ 20.600 b/s</code>.</li>
<li><strong>Lưu lượng (Traffic):</strong> lượng dữ liệu di chuyển trên mạng tại một thời điểm; thể hiện hiệu suất sử dụng kênh và là cơ sở chọn kênh (băng thông) phù hợp.</li>
<li><strong>Mật độ lưu lượng:</strong> <code>E = T·N<sub>c</sub>/3600</code> (Erlang; <code>T</code>: thời gian trung bình một phiên (s), <code>N<sub>c</sub></code>: số phiên trung bình mỗi giờ). Một phiên gồm <code>N<sub>t</sub></code> giao dịch, mỗi giao dịch dài trung bình <code>p</code> bit, xen kẽ khoảng lặng; với <code>D</code> là tốc độ bit của kênh: tốc độ thực <code>d = p·N<sub>t</sub>/T</code>, hiệu suất sử dụng kênh <code>θ = d/D</code>.</li>
<li><strong>Ví dụ:</strong> <code>p = 900 bit</code>, <code>N<sub>t</sub> = 200</code>, <code>T = 2700 s</code>, <code>N<sub>c</sub> = 0,8</code>, <code>D = 1200 b/s</code> ⇒ <code>E = 0,6</code>; <code>d = 900·200/2700 ≈ 66,67 b/s</code> ⇒ <code>θ = 66,67/1200 ≈ 0,0556</code> (slide làm tròn thành <code>0,05</code>).</li>
</ul>
<h3>3.3. Phương pháp Mã hóa Đường truyền Tín hiệu Số</h3>
<p>Mã hóa đường truyền (Line Coding) là kỹ thuật biến đổi chuỗi bit nhị phân &quot;0&quot; và &quot;1&quot; thành tín hiệu điện thế số để truyền qua kênh thông tin:</p>
<h4>Bảng 3.1: So sánh các phương pháp Mã hóa Đường truyền Tín hiệu số</h4>
<div class="table-wrap" style="overflow-x:auto; max-width:100%; contain:inline-size; padding-right:4px;"><table><thead><tr><th>Phương pháp mã hóa</th><th>Thuật ngữ tiếng Anh</th><th>Cơ chế biểu diễn bit &quot;0&quot; và bit &quot;1&quot;</th></tr></thead><tbody><tr><td><strong>NRZ</strong></td><td>Non-Return to Zero (Unipolar NRZ / NRZ-L)</td><td>Theo slide (đơn cực): Bit &quot;0&quot; dùng mức <code>0V</code>; Bit &quot;1&quot; dùng mức dương <code>+V₀</code> suốt chu kỳ bit. Lưu ý biến thể lưỡng cực <strong>NRZ-L</strong> dùng hai mức điện áp đối xứng <code>±V</code> (dễ mất đồng bộ khi gặp chuỗi dài bit 0 hoặc 1 liên tiếp).</td></tr><tr><td><strong>RZ</strong></td><td>Return to Zero</td><td>Bit &quot;0&quot; giữ mức <code>0V</code> suốt chu kỳ; Bit &quot;1&quot; có điện áp <code>+V₀</code> ở nửa đầu chu kỳ và quay về <code>0V</code> ở nửa sau chu kỳ bit.</td></tr><tr><td><strong>Bipolar NRZ</strong></td><td>Bipolar NRZ (AMI)</td><td>Bit &quot;0&quot; dùng điện áp <code>0V</code>; các bit &quot;1&quot; liên tiếp luân phiên đổi dấu bằng mức dương <code>+V₀</code> và âm <code>−V₀</code> suốt chu kỳ bit.</td></tr><tr><td><strong>Bipolar RZ</strong></td><td>Bipolar Return to Zero</td><td>Bit &quot;0&quot; giữ mức <code>0V</code> suốt chu kỳ; Bit &quot;1&quot; chuyển từ điện áp khác 0 (<code>+V₀</code> đầu tiên, rồi âm/dương luân phiên) về <code>0V</code> ở giữa chu kỳ bit.</td></tr><tr><td><strong>Manchester</strong></td><td>Manchester (Biphase)</td><td>Luôn có chuyển mức ở chính giữa mỗi chu kỳ bit (tự đồng bộ xung nhịp — <em>self-clocking</em>). Theo slide: Bit &quot;0&quot; chuyển từ Cao xuống Thấp; Bit &quot;1&quot; chuyển từ Thấp lên Cao ở giữa chu kỳ.</td></tr><tr><td><strong>Manchester Vi sai</strong></td><td>Differential Manchester</td><td>Luôn có chuyển mức ở giữa chu kỳ để tự đồng bộ. Theo slide: tại đầu chu kỳ, Bit &quot;0&quot; giữ nguyên pha (nhảy pha <code>0°</code>), Bit &quot;1&quot; đảo pha <code>180°</code>. <em>(Lưu ý chuẩn IEEE 802.5 quy ước ngược lại: bit &quot;0&quot; chuyển mức ở đầu chu kỳ, bit &quot;1&quot; không chuyển mức ở đầu chu kỳ).</em></td></tr></tbody></table></div>
<h3>3.4. Phương pháp Điều chế Tín hiệu Tương tự</h3>
<p>Khi truyền dữ liệu nhị phân (ví dụ chuỗi bit dạng <strong>NRZ</strong>) qua các môi trường truyền dẫn tương tự (như mạng điện thoại hay vô tuyến), dữ liệu số được <strong>điều chế sang tín hiệu tương tự</strong> (<em>Digital-to-Analog Modulation</em>) bằng sóng mang hình sin. Các phương pháp trên slide gồm: <strong>NRZ</strong> (tín hiệu số gốc), <strong>Điều chế biên độ</strong>, <strong>Điều chế tần số</strong>, <strong>Điều chế pha</strong> và <strong>Điều chế hai pha (Bi-phase)</strong>:</p>
<h4>Bảng 3.2: So sánh các kỹ thuật Điều chế Tín hiệu Tương tự</h4>
<div class="table-wrap" style="overflow-x:auto; max-width:100%; contain:inline-size; padding-right:4px;"><table><thead><tr><th>Kỹ thuật điều chế</th><th>Ký hiệu</th><th>Cơ chế hoạt động (điều chế số sang tương tự)</th></tr></thead><tbody><tr><td><strong>Điều chế Biên độ</strong></td><td>ASK (Amplitude-Shift Keying) / AM</td><td>Giữ nguyên tần số và pha; thay đổi biên độ sóng mang theo bit dữ liệu. Slide 44b dùng 2 mức biên độ khác 0 (<code>v₀</code> cho bit &quot;0&quot;, <code>V₀</code> cho bit &quot;1&quot;); dạng đặc biệt <strong>OOK</strong> (On-Off Keying) dùng biên độ <code>0</code> cho bit &quot;0&quot; và <code>V₀</code> cho bit &quot;1&quot;.</td></tr><tr><td><strong>Điều chế Tần số</strong></td><td>FSK (Frequency-Shift Keying) / FM</td><td>Giữ nguyên biên độ; thay đổi tần số sóng mang giữa 2 giá trị <code>f₁</code> (bit &quot;0&quot;) và <code>f₂</code> (bit &quot;1&quot;).</td></tr><tr><td><strong>Điều chế Pha</strong></td><td>PSK (Phase-Shift Keying) / PM</td><td>Giữ nguyên biên độ và tần số; thay đổi pha tuyệt đối của sóng mang theo giá trị bit (ví dụ: pha <code>φ₁</code> cho bit &quot;0&quot; và đảo pha <code>φ₂ = φ₁ + 180°</code> cho bit &quot;1&quot;).</td></tr><tr><td><strong>Điều chế Hai pha</strong></td><td>Bi-phase Modulation (Biến điệu pha lưỡng cực / DPSK)</td><td>Biên độ và tần số sóng mang không đổi; chỉ đảo pha tương đối so với chu kỳ trước: nhảy pha <code>0°</code> (giữ nguyên pha) cho bit &quot;0&quot; và nhảy pha <code>φ = 180°</code> (đảo pha) cho bit &quot;1&quot; (Slide 44e &amp; đồ thị e trong <code>de04-51</code>).</td></tr></tbody></table></div>
<h3>3.5. Môi trường Truyền dẫn Vật lý</h3>
<p>Môi trường truyền dẫn được chia thành hai nhóm chính:</p>
<ul>
<li><strong>Môi trường truyền dẫn có hướng (Guided Media):</strong></li>
<li><strong>Cáp xoắn đôi (Twisted Pair):</strong> Xoắn các cặp dây đồng quanh nhau để giảm nhiễu điện từ (EMI) và <strong>chống nhiễu xuyên âm (crosstalk)</strong> giữa các cặp dây; dùng phổ biến trong mạng LAN hình sao với đầu nối <strong>RJ45</strong> (8 chân). Gồm 2 loại: <strong>UTP</strong> (<em>Unshielded Twisted Pair</em> — không bọc kim, giá rẻ, dễ thi công) và <strong>STP</strong> (<em>Shielded Twisted Pair</em> — có lớp bọc kim chắn nhiễu, chống nhiễu tốt hơn nhưng đắt hơn).</li>
<li><strong>Phân loại cáp xoắn đôi:</strong> <code>CAT 1, 2</code>: 1 Mbps (điện thoại); <code>CAT 3</code>: 10 Mbps (<code>10BaseT</code>); <code>CAT 5</code>: 100 Mbps (<code>100BaseTX</code> dùng 4 dây / 2 cặp: 1-2 truyền, 3-6 nhận); <code>CAT 5E, 6</code>: 1000 Mbps (<code>1000BaseT</code>, dùng đủ 4 cặp / 8 dây).</li>
<li><strong>Cáp đồng trục (Coaxial Cable):</strong> Khả năng chống nhiễu tốt hơn cáp xoắn đôi, băng thông cao; gồm cáp đồng trục dày (<strong>Thick</strong>, <code>RG11</code>) và cáp đồng trục mỏng (<strong>Thin</strong>, <code>RG58</code>).</li>
<li><strong>Cáp quang (Optical Fiber):</strong> Truyền tín hiệu bằng ánh sáng, băng thông cực lớn, miễn nhiễm nhiễu điện từ và suy hao rất thấp trên khoảng cách xa. Tia sáng laser/LED truyền nhờ phản xạ toàn phần giữa lõi (chiết suất <code>n₁</code>) và lớp vỏ phản xạ (chiết suất <code>n₂</code>) với điều kiện <strong><code>n₁ &gt; n₂</code></strong>. Gồm 2 loại: <strong>Single-mode (SMF — đơn mode)</strong> lõi nhỏ (~8–10 µm), truyền 1 tia laser, suy hao rất thấp, đi rất xa; và <strong>Multi-mode (MMF — đa mode)</strong> lõi lớn hơn (~50–62,5 µm), truyền nhiều mode tia sáng, phù hợp khoảng cách ngắn trong tòa nhà/campus.</li>
<li><strong>Tiêu chí chọn cáp:</strong> giá thành, đường kính mạng, số lượng máy trong mạng, yêu cầu về tốc độ bit, yêu cầu về băng thông.</li>
<li><strong>Môi trường truyền dẫn vô hướng (Unguided Media):</strong></li>
<li><strong>Sóng vô tuyến (Radio Waves):</strong> Truyền tín hiệu qua không gian theo mọi hướng (Wireless LAN / Wi-Fi, Bluetooth).</li>
<li><strong>Viba mặt đất (Terrestrial Microwave):</strong> Truyền tín hiệu định hướng khoảng cách xa theo đường truyền thẳng (<em>line-of-sight</em>) giữa các trạm thu phát trên mặt đất.</li>
<li><strong>Vệ tinh (Satellite Microwave):</strong> Truyền tín hiệu định hướng khoảng cách rất xa qua trạm trung chuyển là vệ tinh nhân tạo.</li>
<li><strong>Quan hệ giữa vận tốc ánh sáng c, tần số f và bước sóng λ của sóng vô tuyến:</strong> <code>c = λ·f</code> (<code>c ≈ 3 × 10<sup>8</sup> m/s</code>).</li>
</ul>
</section>""",

    "ch4": """<section>
<h3>4.1. Chức năng Tầng Liên kết Dữ liệu và Cấu trúc Khung</h3>
<p>Tầng liên kết dữ liệu chuyển đổi đường truyền bit thô từ Tầng vật lý thành một liên kết dữ liệu tin cậy giữa hai nút kết nối trực tiếp.</p>
<ul>
<li><strong>Chức năng:</strong> cung cấp giao diện dịch vụ rõ ràng cho tầng mạng; xử lý lỗi truyền; điều tiết luồng dữ liệu để máy nhận chậm không bị máy gửi nhanh làm tràn; nhận gói tin từ tầng mạng và đóng gói thành khung để truyền.</li>
<li><strong>Dịch vụ cung cấp cho tầng mạng:</strong> Không kết nối không xác nhận (dùng trong LAN); Không kết nối có xác nhận (dùng trong LAN không dây); Hướng kết nối có xác nhận (dùng trong WAN).</li>
<li><strong>Lý do phải đóng khung:</strong> dòng bit nhận từ tầng vật lý không đảm bảo không lỗi (giá trị bit có thể sai; số bit nhận có thể ít hơn, bằng hoặc nhiều hơn số bit gửi). Tầng liên kết dữ liệu chia dòng bit thành các khung rời rạc, tính checksum cho mỗi khung và đính kèm vào khung; bên nhận tính lại checksum, nếu khác thì biết có lỗi và xử lý.</li>
<li><strong>Cấu trúc Khung (Frame Structure):</strong> Dữ liệu nhận từ tầng mạng được đóng gói vào phần tải tin (Payload field) nằm giữa phần đầu (Header) và phần đuôi (Trailer).</li>
</ul>
<pre style="overflow-x:auto; max-width:100%; contain:inline-size; padding:0.75rem 0.9rem; margin:0.75rem 0; background:var(--surface-alt); color:var(--ink); border:var(--border-sm); border-left:6px solid var(--accent-cyan); font-family:var(--font-mono); font-size:0.82rem; line-height:1.45;">+----------+-----------+-----------------------------+-----------+----------+
|   FLAG   |  Header   | Payload Field (Data / SDU)  |  Trailer  |   FLAG   |
| (8 bits) | (Address) |                             | (CRC/FCS) | (8 bits) |
+----------+-----------+-----------------------------+-----------+----------+</pre>

<h3>4.2. Các Phương pháp Đóng khung</h3>
<p>Đóng khung (Framing) là kỹ thuật phân định ranh giới bắt đầu và kết thúc của từng khung tin:</p>
<h4>Bảng 4.1: So sánh các Phương pháp Đóng khung</h4>
<div class="table-wrap" style="overflow-x:auto; max-width:100%; contain:inline-size; padding-right:4px;"><table><thead><tr><th>Phương pháp đóng khung</th><th>Kỹ thuật thực hiện</th><th>Ưu điểm &amp; Nhược điểm</th></tr></thead><tbody><tr><td><strong>Đếm ký tự (Byte Count)</strong></td><td>Dùng 1 trường ở Header ghi tổng số byte trong khung.</td><td><strong>Nhược điểm:</strong> Nếu byte đếm bị lỗi, phía nhận sẽ mất đồng bộ toàn bộ các khung sau.</td></tr><tr><td><strong>Chèn byte (Byte Stuffing)</strong></td><td>Dùng ký tự cờ <code>FLAG</code> phân ranh giới. Chèn ký tự thoát <code>ESC</code> vào trước ký tự <code>FLAG</code> hay <code>ESC</code> ngẫu nhiên xuất hiện trong dữ liệu (Data).</td><td><strong>Ưu điểm:</strong> Phù hợp với dữ liệu dạng chuỗi ký tự/byte.<br><strong>Nhược điểm:</strong> Kích thước khung tăng lên biến đổi.</td></tr><tr><td><strong>Chèn bit (Bit Stuffing)</strong></td><td>Dùng cờ bit chuẩn <code>01111110</code>. Tự động chèn 1 bit <code>0</code> vào sau 5 bit <code>1</code> liên tiếp trong dữ liệu.</td><td><strong>Ưu điểm:</strong> Áp dụng cho dữ liệu nhị phân bất kỳ, độ tin cậy đồng bộ khung rất cao.</td></tr></tbody></table></div>
<ul>
<li><strong>Bên nhận (chèn bit):</strong> tự động xóa bit <code>0</code> đứng sau chuỗi 5 bit <code>1</code> liên tiếp (<em>Destuffing</em>) để khôi phục dữ liệu gốc trong bộ nhớ.</li>
</ul>

<h3>4.3. Cơ chế Phát hiện và Sửa lỗi</h3>
<p>Do kênh vật lý luôn có nhiễu, Tầng liên kết dữ liệu sử dụng các mã kiểm soát lỗi:</p>
<ul>
<li><strong>Lỗi truyền (Transmission errors):</strong> bit <code>1</code> thành bit <code>0</code> và ngược lại. Tỷ lệ lỗi <code>τ = số bit lỗi / số bit truyền</code>, khoảng <code>10⁻⁵</code> đến <code>10⁻⁸</code>; trong đó <strong>88%</strong> là lỗi 1 bit, <strong>10%</strong> là lỗi 2 bit liền kề.</li>
<li><strong>Nguyên lý mã phát hiện lỗi:</strong> bên gửi thêm dữ liệu kiểm soát (Control data) vào dữ liệu hữu ích (Useful data); bên nhận giải mã dữ liệu kiểm soát để xác định dữ liệu hữu ích đúng hay sai.</li>
<li><strong>Phân biệt Mã sửa lỗi và Mã phát hiện lỗi:</strong>
  <ul>
    <li><strong>Mã sửa lỗi (Error-correcting Codes):</strong> Cho phép bên nhận tự phát hiện và sửa các bit bị lỗi mà không cần xin gửi lại (tốn chi phí tính toán cao).</li>
    <li><strong>Mã phát hiện lỗi (Error-detecting Codes):</strong> Phía nhận kiểm tra dữ liệu, nếu phát hiện có lỗi thì hủy khung và yêu cầu bên gửi truyền lại (<strong>ARQ</strong> — Automatic Repeat Request). Mạng máy tính ưu tiên dùng mã phát hiện lỗi.</li>
  </ul>
</li>
<li><strong>Các kỹ thuật phát hiện lỗi phổ biến:</strong>
  <ul>
    <li><strong>Kiểm tra chẵn lẻ (Parity Check):</strong> Thêm 1 bit Parity vào sau khối bit sao cho tổng số bit <code>1</code> là số chẵn (Parity chẵn) hoặc lẻ (Parity lẻ). <em>Ví dụ:</em> <code>G = 1110001</code>, parity chẵn ⇒ <code>p = 0</code>, truyền <code>11100010</code>. Nhận <code>11000010</code> (3 bit 1) ⇒ phát hiện lỗi; nhận <code>11000110</code> (4 bit 1) ⇒ không phát hiện được lỗi 2 bit (hạn chế của Parity 1 bit).</li>
    <li><strong>Kiểm tra dư thừa theo chiều dọc (LRC — Longitudinal Redundancy Check):</strong> Xếp các khối dữ liệu thành các hàng (mỗi hàng có thể có một bit parity riêng), sau đó tính bit parity (chẵn) cho từng cột để tạo thành hàng LRC gửi kèm cuối khối (kiểm tra chẵn lẻ theo hai chiều).</li>
    <li><strong>Tổng kiểm tra (Checksum):</strong> Cộng các khối dữ liệu theo phép cộng số bù 1 (hoặc modulo) và lấy phần bù để gắn vào khung; bên nhận cộng tất cả các khối kèm Checksum để kiểm tra tính toàn vẹn.</li>
    <li><strong>Kiểm tra dư tuần hoàn (CRC — Cyclic Redundancy Check):</strong> Sử dụng phép chia đa thức nhị phân (phép toán XOR không nhớ). Chuỗi bit dữ liệu <code>M</code> được dịch trái <code>r</code> bit (với <code>r</code> là bậc của đa thức sinh <code>P</code> — tương ứng thêm <code>r</code> bit <code>0</code> vào cuối <code>M</code>), sau đó chia theo phép XOR cho <code>P</code> để lấy phần dư <code>r</code> bit gọi là <strong>FCS (Frame Check Sequence)</strong> đính kèm vào trailer.</li>
    <li><strong>Ký hiệu &amp; Công thức CRC:</strong> <code>M</code> (<code>k</code> bit) là thông điệp; <code>P</code> (<code>r + 1</code> bit, bậc <code>r</code>) là đa thức sinh (số chia); <code>F</code> (<code>r</code> bit) là FCS; khung truyền <code>T = M·2<sup>r</sup> ⊕ F</code> (cộng modulo 2) dài <code>k + r</code> bit, với <code>r &lt; k</code>. Số bit của <code>P</code> luôn lớn hơn <code>F</code> 1 bit; bit cao nhất và bit thấp nhất của <code>P</code> bắt buộc bằng <code>1</code>.</li>
    <li><strong>Bên nhận chia <code>T</code> cho <code>P</code>:</strong> số dư bằng <code>0</code> ⇒ không phát hiện lỗi (<code>M</code> là <code>k</code> bit cao của <code>T</code>); số dư khác <code>0</code> ⇒ khung bị lỗi.</li>
    <li><strong>Các cách cài đặt &amp; Ví dụ:</strong> Modulo 2, Đa thức (<code>T(x) = x<sup>r</sup>·M(x) ⊕ R(x)</code>), Thanh ghi dịch (Shift register), Cổng XOR. <em>Ví dụ:</em> <code>M = 1010001101</code>, <code>P = 110101</code> (6 bit ⇒ <code>r = 5</code>) ⇒ <code>F = 01110</code>, <code>T = 101000110101110</code>.</li>
    <li><strong>4 đa thức sinh <code>P</code> chuẩn phổ biến (Slide 35):</strong>
      <ul>
        <li><code>CRC-12</code> = <code>x<sup>12</sup> + x<sup>11</sup> + x<sup>3</sup> + x<sup>2</sup> + x + 1</code></li>
        <li><code>CRC-16</code> = <code>x<sup>16</sup> + x<sup>15</sup> + x<sup>2</sup> + 1</code></li>
        <li><code>CRC-CCITT</code> = <code>x<sup>16</sup> + x<sup>12</sup> + x<sup>5</sup> + 1</code></li>
        <li><code>CRC-32</code> = <code>x<sup>32</sup> + x<sup>26</sup> + x<sup>23</sup> + x<sup>22</sup> + x<sup>16</sup> + x<sup>12</sup> + x<sup>11</sup> + x<sup>10</sup> + x<sup>8</sup> + x<sup>7</sup> + x<sup>5</sup> + x<sup>4</sup> + x<sup>2</sup> + x + 1</code></li>
      </ul>
    </li>
  </ul>
</li>
</ul>

<h3>4.4. Cơ chế Điều khiển Luồng, Cửa sổ Trượt và Giao thức HDLC</h3>
<p>Kiểm soát luồng (Flow Control) đảm bảo phía gửi không phát dữ liệu quá nhanh làm tràn bộ đệm phía nhận.</p>
<h4>a) Kiểm soát lỗi, Kiểm soát luồng &amp; Cửa sổ trượt</h4>
<ul>
<li><strong>Kiểm soát lỗi (Error Control):</strong> để mọi khung đến tầng mạng bên đích đúng thứ tự: bên nhận gửi khung xác nhận dương/âm (<code>ACK</code>/<code>NACK</code>); dùng bộ định thời (Timer) và time-out cho mỗi khung để bên gửi không chờ mãi khi ACK bị mất; đánh số thứ tự (Sequence number) cho mỗi khung để tránh nhận trùng.</li>
<li><strong>Hai cách kiểm soát luồng:</strong> dựa trên phản hồi (<em>Feedback-based</em>: bên nhận gửi thông tin cho phép bên gửi gửi thêm) và dựa trên tốc độ (<em>Rate-based</em>: giao thức có sẵn cơ chế giới hạn tốc độ gửi, không cần phản hồi từ bên nhận).</li>
<li><strong>Cửa sổ trượt (Sliding Window):</strong> cho phép bên gửi gửi nhiều khung liên tiếp trước khi nhận ACK. Cửa sổ gửi (<code>W<sub>s</sub></code>) theo dõi các khung đã gửi đang chờ ACK; cửa sổ nhận (<code>W<sub>r</sub></code>) chứa số thứ tự các khung được phép nhận. Cửa sổ có mép trước (<em>Front leaf</em>) và mép sau (<em>Back leaf</em>) di chuyển cùng chiều; mép trước di chuyển thì cửa sổ rộng ra, mép sau di chuyển thì cửa sổ hẹp lại. Dùng <code>k</code> bit đánh số thứ tự khung (<code>0 → 2<sup>k</sup> − 1</code>); kích thước cửa sổ nhận tối đa bằng kích thước bộ đệm bên nhận.</li>
</ul>
<h4>Bảng 4.2: So sánh các Giao thức Điều khiển Luồng và Truyền tin cậy</h4>
<div class="table-wrap" style="overflow-x:auto; max-width:100%; contain:inline-size; padding-right:4px;"><table><thead><tr><th>Cơ chế</th><th>Cửa sổ Gửi (Ws)</th><th>Cửa sổ Nhận (Wr)</th><th>Xử lý khi mất/lỗi khung</th></tr></thead><tbody><tr><td><strong>Dừng và Chờ (Stop-and-Wait)</strong></td><td><code>1</code></td><td><code>1</code></td><td>Gửi 1 khung, dừng lại chờ ACK. Nếu hết giờ (Time-out) hoặc nhận NACK, phát lại duy nhất khung đó.</td></tr><tr><td><strong>Go-Back-N ARQ</strong></td><td><code>N &gt; 1</code><br>(<code>W<sub>s</sub> ≤ 2<sup>k</sup> − 1</code>)</td><td><code>1</code></td><td>Cho phép gửi liên tiếp tối đa <code>W<sub>s</sub></code> khung. Nếu khung <code>k</code> bị mất/lỗi, bên nhận hủy khung <code>k</code> và mọi khung đến sau; bên gửi phát lại tất cả khung từ <code>k</code> trở đi.</td></tr><tr><td><strong>Lặp lại có chọn lọc (Selective Repeat)</strong></td><td><code>N &gt; 1</code><br>(<code>W<sub>s</sub> ≤ 2<sup>k−1</sup></code>)</td><td><code>W<sub>r</sub> &gt; 1</code><br>(thường <code>W<sub>r</sub> = W<sub>s</sub> ≤ 2<sup>k−1</sup></code>)</td><td>Bên nhận <strong>lưu tạm vào bộ đệm các khung không lỗi đến sai thứ tự</strong> (<em>error-free out-of-order frames</em>) sau khung bị mất/lỗi và gửi <code>NACK</code>; bên gửi chỉ phát lại đúng khung bị lỗi.</td></tr></tbody></table></div>
<ul>
<li><strong>Kích thước cửa sổ trượt tối đa (với <code>k</code> bit số thứ tự, tổng <code>2<sup>k</sup></code> số thứ tự từ <code>0</code> đến <code>2<sup>k</sup> − 1</code>):</strong>
  <ul>
    <li><strong>Go-Back-N:</strong> <code>W<sub>s</sub> ≤ 2<sup>k</sup> − 1</code> (bằng số thứ tự tối đa trừ 1; ví dụ <code>k = 3</code> bit ⇒ tối đa <code>2<sup>3</sup> − 1 = 7</code> khung) để tránh bên nhận không phân biệt được khung <code>0</code> cũ (khi toàn bộ ACK bị mất) với khung <code>0</code> mới.</li>
    <li><strong>Selective Repeat:</strong> Để cửa sổ nhận mới không chồng lên cửa sổ cũ, kích thước tối đa bằng một nửa số lượng số thứ tự: <strong><code>W<sub>s</sub>, W<sub>r</sub> ≤ 2<sup>k−1</sup></code></strong>. Ví dụ: <code>3 bit</code> (<code>0–7</code>) ⇒ tối đa <strong><code>4</code></strong>; <code>4 bit</code> (<code>0–15</code>) ⇒ tối đa <strong><code>8</code></strong>. Nếu dùng kích thước <code>7</code> với <code>3 bit</code>: ACK bị mất, bên gửi phát lại khung <code>0</code>, bên nhận (đang chờ <code>7, 0, 1…</code>) nhận nhầm khung <code>0</code> cũ là khung mới ⇒ tầng mạng nhận trùng. Kích thước bộ đệm = <code>W<sub>r</sub></code> tối đa.</li>
  </ul>
</li>
<li><strong>Truyền song công (Duplex) &amp; Ghép trang (Piggybacking):</strong> Stop-and-Wait là truyền đơn công (Simplex); để khai thác tối đa kênh truyền cần duy trì truyền khung liên tục, định nghĩa các loại khung <code>DATA</code>, <code>ACK</code>, <code>NACK</code> và dùng kỹ thuật <strong>Piggybacking</strong> — ghép trực tiếp thông tin xác nhận (ACK) vào tiêu đề của khung dữ liệu gửi đi chiều ngược lại để tiết kiệm băng thông. Nếu bên nhận không có dữ liệu gửi về khi bộ định thời (timer) hết hạn, nó sẽ gửi khung <code>ACK</code> riêng cho khung tương ứng.</li>
</ul>

<h4>b) Giao thức HDLC (High-Level Data Link Control)</h4>
<ul>
<li><strong>Tổng quan &amp; Phân loại Trạm (Stations):</strong> HDLC là giao thức tầng liên kết dữ liệu chuẩn hóa quốc tế, gồm 3 loại trạm: <strong>Trạm chính</strong> (<em>Primary Station</em> — điều khiển liên kết, gửi khung lệnh <em>Command</em>, duy trì nhiều liên kết logic tới các trạm phụ), <strong>Trạm phụ</strong> (<em>Secondary Station</em> — bị điều khiển, gửi khung phản hồi <em>Response</em>), và <strong>Trạm kết hợp</strong> (<em>Combined Station</em> — gửi được cả lệnh và phản hồi).</li>
<li><strong>Cấu hình liên kết:</strong> Không cân bằng (<em>Unbalanced</em>: 1 trạm chính + 1 hoặc nhiều trạm phụ) và Cân bằng (<em>Balanced</em>: 2 trạm kết hợp); cả hai đều hỗ trợ truyền bán song công (half-duplex) và toàn song công (full-duplex).</li>
<li><strong>3 chế độ truyền dữ liệu (Transfer Modes):</strong>
  <ul>
    <li><strong>NRM (Normal Response Mode):</strong> Cấu hình không cân bằng; trạm phụ chỉ được gửi dữ liệu khi trạm chính cho phép (dùng trong mô hình Host–Terminal trên cáp nhiều dây).</li>
    <li><strong>ABM (Asynchronous Balanced Mode):</strong> Cấu hình cân bằng dùng hai trạm kết hợp; bất kỳ trạm nào cũng có thể chủ động truyền dữ liệu mà không cần xin phép (dùng phổ biến nhất).</li>
    <li><strong>ARM (Asynchronous Response Mode):</strong> Cấu hình không cân bằng; trạm phụ có thể chủ động truyền dữ liệu mà không cần lệnh từ trạm chính (ít dùng; trạm chính vẫn duy trì liên kết).</li>
  </ul>
</li>
<li><strong>Cấu trúc khung HDLC:</strong> Truyền đồng bộ, dùng chung một cấu trúc khung cho dữ liệu và điều khiển:
  <code>Flag (8 bit, 01111110, dùng chèn bit)</code> | <code>Address (8 bit, địa chỉ trạm phụ được phép gửi/nhận)</code> | <code>Control (8 bit chuẩn hoặc 16 bit mở rộng)</code> | <code>Information (thường 128–1024 byte)</code> | <code>FCS (<strong>16 bit</strong> dùng CRC-CCITT = x<sup>16</sup> + x<sup>12</sup> + x<sup>5</sup> + 1)</code> | <code>Flag (8 bit)</code>.
</li>
<li><strong>3 loại khung theo trường Control (Định dạng 8-bit chuẩn &amp; 16-bit mở rộng — Slides 96):</strong>
  <div class="table-wrap" style="overflow-x:auto; max-width:100%; contain:inline-size; padding-right:4px;"><table><thead><tr><th>Loại khung</th><th>Cấu trúc Control 8-bit</th><th>Định dạng mở rộng 16-bit</th><th>Chức năng chính</th></tr></thead><tbody><tr><td><strong>I-frame</strong> (Information)</td><td><code>0 | N(S) [3b] | P/F | N(R) [3b]</code></td><td><code>0 | N(S) [7b] | P/F | N(R) [7b]</code></td><td>Mang dữ liệu tầng trên và thông tin xác nhận ACK ghép (<em>piggybacking</em>).</td></tr><tr><td><strong>S-frame</strong> (Supervisory)</td><td><code>10 | SS [2b] | P/F | N(R) [3b]</code></td><td><code>10 | SS [2b] | 0000 | P/F | N(R) [7b]</code></td><td>Khung giám sát: báo nhận/từ chối/kiểm soát luồng khi không có dữ liệu gửi về.</td></tr><tr><td><strong>U-frame</strong> (Unnumbered)</td><td><code>11 | MM [2b] | P/F | MMM [3b]</code></td><td>—</td><td>Thiết lập, cấu hình chế độ truyền và giải phóng liên kết (không đánh số thứ tự).</td></tr></tbody></table></div>
</li>
<li><strong>Bit Poll/Final (<code>P/F</code>):</strong> Trong khung lệnh (<em>Command</em>) là bit <strong>Poll</strong> (<code>P = 1</code>: yêu cầu bên kia gửi dữ liệu/phản hồi); trong khung phản hồi (<em>Response</em>) là bit <strong>Final</strong> (<code>F = 1</code>: báo đã gửi xong / không còn dữ liệu gửi tiếp).</li>
<li><strong>4 lệnh khung S (Supervisory — trường <code>SS</code> 2 bit, Slide 98):</strong>
  <ul>
    <li><strong><code>RR</code> (Receive Ready, <code>SS = 00</code>):</strong> Báo đã nhận tốt tới khung <code>N(R) − 1</code> và sẵn sàng chờ nhận khung tiếp theo <code>N(R)</code>.</li>
    <li><strong><code>REJ</code> (Reject, <code>SS = 01</code>):</strong> Khung báo lỗi theo Go-Back-N, yêu cầu bên gửi truyền lại từ khung <code>N(R)</code> trở đi.</li>
    <li><strong><code>RNR</code> (Receive Not Ready, <code>SS = 10</code>):</strong> Xác nhận đã nhận tới <code>N(R) − 1</code> nhưng tạm thời <strong>chưa sẵn sàng nhận thêm</strong> khung mới (trạng thái bận / đầy bộ đệm).</li>
    <li><strong><code>SREJ</code> (Selective Reject, <code>SS = 11</code>):</strong> Yêu cầu truyền lại <strong>chỉ đúng khung bị lỗi</strong> có số thứ tự <code>N(R)</code> (Selective Repeat).</li>
  </ul>
</li>
<li><strong>Các khung U tiêu biểu (Unnumbered, Slide 99–100):</strong>
  <code>SABM</code> (<code>1111P100</code>) / <code>SABME</code> (thiết lập kết nối chế độ ABM; <code>SABME</code> dùng khung mở rộng 16-bit), <code>SNRM</code> (<code>1100P001</code>, chế độ NRM), <code>SARM</code> (<code>1111P000</code>, chế độ ARM), <code>DISC</code> (<code>1100P010</code>, giải phóng/ngắt kết nối), <code>UA</code> (<code>1100F110</code>, xác nhận đã nhận và chấp nhận lệnh U như <code>SABM</code>/<code>SABME</code>/<code>DISC</code>), <code>CMDR/FRMR</code> (<code>1100F001</code>, từ chối một lệnh đã nhận hợp lệ nhưng không thực thi được).</li>
<li><strong>Cách đọc biểu đồ trao đổi 2 chiều <code>(I, N(S), N(R))</code> (Slides 100–101):</strong>
  <ul>
    <li><strong><code>N(S)</code> (Send Sequence Number):</strong> Số thứ tự của khung dữ liệu <code>I</code> đang được bên phát gửi đi (tăng dần <code>0, 1, 2…</code>).</li>
    <li><strong><code>N(R)</code> (Receive Sequence Number):</strong> Số thứ tự của <strong>khung tiếp theo mong đợi nhận</strong> từ đối phương — đồng thời đóng vai trò <strong>ACK ngầm</strong> xác nhận đã nhận đúng mọi khung trước <code>N(R)</code> (từ <code>N(R) − 1</code> trở về trước).</li>
    <li><em>Ví dụ đọc nhanh:</em> A gửi <code>I, 0, 0</code> (gửi khung 0, chờ khung 0 từ B) → B gửi <code>I, 0, 1</code> (gửi khung 0 của B, xác nhận đã nhận khung 0 của A và chờ khung 1) → A gửi liên tiếp <code>I, 1, 1</code> và <code>I, 2, 1</code> → B trả lời <code>I, 1, 3</code> (gửi khung 1 của B, xác nhận đã nhận khung 1 &amp; 2 của A, chờ khung 3). Nếu một bên không có dữ liệu gửi về thì phản hồi bằng khung giám sát như <code>RR, N(R)</code> hoặc <code>REJ, N(R)</code>.</li>
  </ul>
</li>
</ul>

<h4>c) Giao thức PPP (Point-to-Point Protocol)</h4>
<ul>
<li><strong>Vai trò &amp; Thành phần:</strong> Dùng để truyền dữ liệu điểm–điểm trực tiếp giữa các Router hoặc nối máy tính tại nhà người dùng tới mạng của nhà cung cấp dịch vụ Internet (ISP); gồm <strong>LCP</strong> (<em>Link Control Protocol</em> — thiết lập, cấu hình và ngắt liên kết) và <strong>NCP</strong> (<em>Network Control Protocol</em> — thương lượng và chọn giao thức dùng ở tầng mạng như IPv4/IPv6).</li>
<li><strong>Đóng khung PPP (Byte Stuffing — RFC 1662):</strong> Sử dụng cờ đánh dấu đầu/cuối khung là byte <code>0x7E</code> (<code>01111110</code>) và byte thoát (Control Escape) là <code>0x7D</code> (<code>01111101</code>). Khi gặp byte <code>0x7E</code> hoặc <code>0x7D</code> bên trong phần dữ liệu, bên gửi chèn <code>0x7D</code> vào trước và XOR byte đó với <code>0x20</code> (<code>0x7E → 0x7D 0x5E</code>; <code>0x7D → 0x7D 0x5D</code>).</li>
</ul>
</section>""",
}


def build_study_theory():
    pdf_name = "Lý Thuyết - bổ sung từ slide.pdf"
    pdf_path = os.path.join(ROOT, pdf_name)
    raw = subprocess.check_output(["pdftotext", "-layout", pdf_path, "-"]).decode("utf-8")
    raw = clean_pdf_symbols(raw)
    raw_lines_keepends = raw.splitlines(keepends=True)
    lines = [l.rstrip("\r\n\x0c") for l in raw_lines_keepends]

    # Locate the start of each chapter after the TOC (TOC ends at line 47)
    starts = []
    search_from = 47
    for cid, short, title, marker in CHAPTER_META:
        found = None
        for idx in range(search_from, len(lines)):
            if lines[idx].strip().startswith(marker):
                found = idx
                break
        if found is None:
            raise RuntimeError(f"Could not find chapter marker: {marker}")
        starts.append(found)
        search_from = found + 1

    # Compute 1-based PDF page number for each line using form-feed (\x0c) splits
    line_pages = []
    cur_page = 1
    for raw_line in raw_lines_keepends:
        line_pages.append(cur_page)
        cur_page += raw_line.count("\x0c")

    topics = []
    for k, (cid, short, title, marker) in enumerate(CHAPTER_META):
        start_idx = starts[k]
        end_idx = starts[k + 1] if k + 1 < len(starts) else len(lines)
        body_start = start_idx + 1
        chapter_html = CHAPTER_BODY_OVERRIDES.get(cid) or render_chapter_html(lines[body_start:end_idx])
        if cid == "ch2":
            chapter_html = re.sub(
                r"<p>Máy X \(Sending Host\).*?Môi trường truyền dẫn vật lý</p>",
                f'<pre {WRAP_STYLE[:-1]}; padding:0.75rem 0.9rem; margin:0.75rem 0; background:var(--surface-alt); color:var(--ink); border:var(--border-sm); border-left:6px solid var(--accent-cyan); font-family:var(--font-mono); font-size:0.82rem; line-height:1.45;">'
                "  Máy X (Sending Host)                     Máy Y (Receiving Host)\n"
                "+-----------------------+                  +-----------------------+\n"
                "| Layer A (Application) | &lt;-- Protocol --&gt; | Layer A (Application) |\n"
                "+-----------------------+                  +-----------------------+\n"
                "            | Interface                                | Interface\n"
                "+-----------------------+                  +-----------------------+\n"
                "| Layer B (Frame Layer) | &lt;-- Protocol --&gt; | Layer B (Frame Layer) |\n"
                "+-----------------------+                  +-----------------------+\n"
                "            | Interface                                | Interface\n"
                "+-----------------------+                  +-----------------------+\n"
                "| Layer C (Bit Layer)   | &lt;-- Protocol --&gt; | Layer C (Bit Layer)   |\n"
                "+-----------------------+                  +-----------------------+\n"
                "            ============================================\n"
                "                    Môi trường truyền dẫn vật lý</pre>",
                chapter_html,
                flags=re.S,
            )
        elif cid == "ch6":
            chapter_html = re.sub(
                r"(?<![\"'>/])\b([0-9A-Fa-f]{1,4}(?::[0-9A-Fa-f]{0,4}){3,}(?:/\d{1,3})?)\b",
                r'<code style="overflow-wrap:anywhere;">\1</code>',
                chapter_html,
            )
            chapter_html = chapter_html.replace(
                "<li>",
                '<li style="overflow-wrap:anywhere;">',
            )
        supp = CHAPTER_SUPPLEMENTS.get(cid)
        if supp:
            chapter_html = chapter_html.replace("</section>", f"\n{supp}\n</section>")
        topics.append({
            "id": cid,
            "short": short,
            "title": title,
            "page": line_pages[start_idx],
            "html": chapter_html,
        })

    topics.append(CH9_TOPIC)

    out = {
        "pdf": pdf_name,
        "title": "Lý Thuyết Mạng Máy Tính",
        "topics": topics,
    }
    out_path = os.path.join(DATA_DIR, "study-theory.json")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)
    return out


# ---------------------------------------------------------------------------
# 3. Build data/study-calc.json from Tính Toán.pdf
# ---------------------------------------------------------------------------

def build_study_calc():
    """
    Structured, clean HTML extraction of Tính Toán.pdf:
    13 numbered formula/calculation topics + 1 conceptual summary section (c1-c14).
    Every formula is inside <div class="formula-box">...</div> with clean Unicode & HTML.
    """
    topics = [
        {
            "id": "c1",
            "short": "1. Tần số",
            "title": "1. Tần số và chu kỳ",
            "page": 1,
            "html": """<section>
<div class="formula-box">
  <strong>f = 1 / T</strong> &nbsp;&nbsp;|&nbsp;&nbsp; <strong>λ = c · T = c / f</strong> &nbsp;(c ≈ 3 × 10<sup>8</sup> m/s)
</div>
<ul>
  <li><strong>f</strong>: Tần số (Hz) — số chu kỳ trong 1 giây.</li>
  <li><strong>T</strong>: Chu kỳ (s) — thời gian thực hiện 1 chu kỳ.</li>
  <li><strong>λ</strong>: Bước sóng (m) — khoảng cách sóng đi được trong 1 chu kỳ.</li>
</ul>
<h4>Ví dụ</h4>
<p>Cho <code>T = 2 ns = 2 × 10<sup>−9</sup> s</code>:</p>
<ul>
  <li><code>f = 1 / (2 × 10<sup>−9</sup>) = 5 × 10<sup>8</sup> Hz</code></li>
  <li><code>λ = c · T = 3 × 10<sup>8</sup> × 2 × 10<sup>−9</sup> = 0,6 m</code></li>
</ul>
<div class="tip-box"><strong>Lưu ý:</strong> Luôn đổi đơn vị thời gian (ms, μs, ns) về giây (s) trước khi tính.</div>
<div class="alt-method-box">
  <div class="alt-method-title">💡 Cách giải khác dễ hiểu &amp; mẹo kiểm tra nhanh</div>
  <ul>
    <li><strong>Bậc thang đổi đơn vị ngược nhau (mỗi bậc ×10<sup>3</sup>):</strong> <code>1 s ↔ 1 Hz</code>, <code>1 ms (10<sup>−3</sup> s) ↔ 1 kHz (10<sup>3</sup> Hz)</code>, <code>1 μs (10<sup>−6</sup> s) ↔ 1 MHz (10<sup>6</sup> Hz)</code>, <code>1 ns (10<sup>−9</sup> s) ↔ 1 GHz (10<sup>9</sup> Hz)</code>. Nhờ đó <code>T = 2 ns</code> thì nhẩm ngay <code>f = 1/2 GHz = 0,5 GHz = 500 MHz</code> mà không cần bấm lũy thừa.</li>
    <li><strong>Mẹo tính nhanh bước sóng:</strong> Với sóng điện từ trong chân không/không khí (<code>c = 3 × 10<sup>8</sup> m/s</code>), lấy <code>λ (m) = 300 / f (MHz)</code>. Ví dụ <code>f = 500 MHz ⇒ λ = 300 / 500 = 0,6 m</code>.</li>
    <li><strong>⚠️ Bẫy hay gặp:</strong> Trong cáp đồng/cáp quang vận tốc lan truyền thường là <code>v ≈ 2 × 10<sup>8</sup> m/s</code> (nhỏ hơn <code>c</code>); đọc kỹ đề xem cho <code>c</code> hay <code>v</code>.</li>
  </ul>
  <p class="alt-method-src">Nguồn đối chiếu: Forouzan — Data Communications and Networking, Ch. 3 (Data and Signals).</p>
</div>
</section>""",
        },
        {
            "id": "c2",
            "short": "2. Băng thông",
            "title": "2. Băng thông (Bandwidth)",
            "page": 1,
            "html": """<section>
<div class="formula-box">
  <strong>W = f<sub>2</sub> − f<sub>1</sub></strong> &nbsp;(f<sub>1</sub>, f<sub>2</sub> là hai tần số biên)
</div>
<p>Băng thông là khoảng tần số mà kênh truyền có thể truyền tải tín hiệu mà không bị suy hao quá mức.</p>
<h4>Ví dụ</h4>
<p>Kênh thoại có <code>f<sub>1</sub> = 300 Hz</code> và <code>f<sub>2</sub> = 3400 Hz</code>:</p>
<ul>
  <li><code>W = 3400 − 300 = 3100 Hz</code></li>
</ul>
<div class="alt-method-box">
  <div class="alt-method-title">💡 Cách giải khác dễ hiểu &amp; mẹo kiểm tra nhanh</div>
  <ul>
    <li><strong>Bậc thang đơn vị tần số:</strong> Đưa cả <code>f<sub>1</sub></code> và <code>f<sub>2</sub></code> về <em>cùng một đơn vị</em> (<code>Hz → kHz → MHz → GHz</code>, mỗi bậc chia <code>10<sup>3</sup></code>) rồi mới trừ: <code>W = f<sub>max</sub> − f<sub>min</sub></code>.</li>
    <li><strong>Mẹo kiểm tra nhanh:</strong> Băng thông tương tự (Hz) luôn dương và nhỏ hơn hoặc bằng <code>f<sub>2</sub></code>; với tín hiệu băng cơ sở (baseband, <code>f<sub>1</sub> = 0</code>) thì <code>W = f<sub>2</sub></code>.</li>
    <li><strong>⚠️ Bẫy hay gặp:</strong> Đừng nhầm <em>băng thông tương tự</em> (đơn vị <code>Hz</code>, khoảng tần số) với <em>băng thông số / tốc độ truyền</em> (đơn vị <code>bps</code>, số bit/giây).</li>
  </ul>
  <p class="alt-method-src">Nguồn đối chiếu: Forouzan — Data Communications and Networking, Ch. 3; Tanenbaum — Computer Networks, Ch. 2.</p>
</div>
</section>""",
        },
        {
            "id": "c3",
            "short": "3. Suy hao",
            "title": "3. Suy hao tín hiệu (Attenuation)",
            "page": 1,
            "html": """<section>
<div class="formula-box">
  <strong>A = 10 · log<sub>10</sub>(P<sub>in</sub> / P<sub>out</sub>)</strong> &nbsp;(dB)
</div>
<p>Suy hao (Signal Attenuation) là sự giảm sút năng lượng tín hiệu theo khoảng cách và tần số. Tần số càng cao, suy hao càng lớn.</p>
<h4>Ví dụ</h4>
<p>Cho <code>P<sub>in</sub> = 100 W</code>, <code>P<sub>out</sub> = 1 W</code>:</p>
<ul>
  <li><code>A = 10 · log<sub>10</sub>(100 / 1) = 10 × 2 = 20 dB</code></li>
</ul>
<div class="alt-method-box">
  <div class="alt-method-title">💡 Cách giải khác dễ hiểu &amp; mẹo kiểm tra nhanh</div>
  <ul>
    <li><strong>Quy tắc nhẩm nhanh không cần máy tính:</strong> <code>+3 dB ≈ gấp 2 lần công suất</code> (<code>−3 dB ≈ giảm một nửa</code>); <code>+10 dB = gấp 10 lần</code>; <code>+20 dB = gấp 100 lần</code>; <code>+30 dB = gấp 1000 lần</code>. Ví dụ mất <code>13 dB = 10 dB + 3 dB</code> ⇒ công suất giảm <code>10 × 2 = 20 lần</code>.</li>
    <li><strong>Phân biệt công suất vs điện áp:</strong> Công suất dùng <code>10 · log<sub>10</sub>(P<sub>in</sub> / P<sub>out</sub>)</code>, còn biên độ/điện áp dùng <code>20 · log<sub>10</sub>(V<sub>in</sub> / V<sub>out</sub>)</code> (vì <code>P ∝ V<sup>2</sup></code>).</li>
    <li><strong>⚠️ Bẫy hay gặp:</strong> Chú ý quy ước dấu — một số sách (như Forouzan) viết <code>dB = 10 · log<sub>10</sub>(P<sub>out</sub> / P<sub>in</sub>)</code> nên suy hao mang dấu âm (<code>−20 dB</code>), còn bài tập CT112 viết <code>A = 10 · log<sub>10</sub>(P<sub>in</sub> / P<sub>out</sub>)</code> nên suy hao mang dấu dương (<code>+20 dB</code>).</li>
  </ul>
  <p class="alt-method-src">Nguồn đối chiếu: Forouzan — Data Communications and Networking, Ch. 3 (Transmission Impairment).</p>
</div>
</section>""",
        },
        {
            "id": "c4",
            "short": "4. Baud & Bit",
            "title": "4. Baud rate và Data rate",
            "page": 1,
            "html": """<section>
<div class="formula-box">
  <strong>D = n · R</strong> &nbsp;&nbsp;|&nbsp;&nbsp; <strong>R = 1 / t</strong> &nbsp;&nbsp;|&nbsp;&nbsp; <strong>n = log<sub>2</sub> M</strong> &nbsp;&nbsp;|&nbsp;&nbsp; <strong>R = D / log<sub>2</sub> M</strong>
</div>
<ul>
  <li><strong>D (Bit rate / Data rate)</strong>: Tốc độ truyền thông tin, đơn vị <code>bps</code> (bits/s).</li>
  <li><strong>R (Baud rate)</strong>: Tốc độ biến đổi trạng thái tín hiệu, đơn vị <code>baud</code>.</li>
  <li><strong>n</strong>: Số bit được mã hóa trong một đơn vị tín hiệu (<code>n = log<sub>2</sub> M</code>, với <code>M</code> là số mức tín hiệu).</li>
</ul>
<h4>Ví dụ 1</h4>
<p>Cho <code>D = 4800 bps</code>, <code>M = 8</code>:</p>
<ul>
  <li><code>n = log<sub>2</sub> 8 = 3</code> bit/baud</li>
  <li><code>R = 4800 / 3 = 1600 baud</code></li>
</ul>
<h4>Ví dụ 2</h4>
<p>Mỗi lần thay đổi tín hiệu (1 baud) mang <code>n = 4</code> bit, tốc độ <code>R = 1200 baud</code>:</p>
<ul>
  <li><code>D = 1200 × 4 = 4800 bps</code></li>
</ul>
<div class="alt-method-box">
  <div class="alt-method-title">💡 Cách giải khác dễ hiểu &amp; mẹo kiểm tra nhanh</div>
  <ul>
    <li><strong>Bảng tra nhanh số mức tín hiệu <code>M = 2<sup>n</sup></code>:</strong> <code>M = 2 → n = 1</code>; <code>M = 4 → n = 2</code>; <code>M = 8 → n = 3</code>; <code>M = 16 → n = 4</code>; <code>M = 64 → n = 6</code>; <code>M = 256 → n = 8</code> bit/baud.</li>
    <li><strong>Hình dung trực quan:</strong> Coi <em>Baud rate (R)</em> là số "xe tải" (xung tín hiệu) chạy qua trong 1 giây, còn <em>n</em> là số bit mỗi xe chở được ⇒ tổng số bit/giây <code>D = n × R</code>.</li>
    <li><strong>⚠️ Bẫy hay gặp:</strong> <code>D ≥ R</code> luôn đúng khi mỗi mức mang ≥ 1 bit (<code>M ≥ 2</code>). Nếu tính ra Baud rate lớn hơn Bit rate khi <code>M &gt; 2</code> là đã nhân/chia ngược công thức.</li>
  </ul>
  <p class="alt-method-src">Nguồn đối chiếu: Forouzan — Data Communications and Networking, Ch. 4; Tanenbaum — Computer Networks, Ch. 2.</p>
</div>
</section>""",
        },
        {
            "id": "c5",
            "short": "5. Parity",
            "title": "5. Parity check (Kiểm tra chẵn/lẻ)",
            "page": 1,
            "html": """<section>
<div class="formula-box">
  <strong>Parity chẵn:</strong> tổng số bit 1 là số chẵn &nbsp;&nbsp;|&nbsp;&nbsp; <strong>Parity lẻ:</strong> tổng số bit 1 là số lẻ
</div>
<p><strong>Cách làm:</strong> Đếm số bit 1 trong dữ liệu gốc, rồi chọn bit parity <code>p</code> (0 hoặc 1) ghép vào cuối để tổng số bit 1 thỏa điều kiện.</p>
<h4>Ví dụ</h4>
<p>Cho dữ liệu <code>G = 1110001</code> (có 4 bit 1):</p>
<ul>
  <li><strong>Dùng parity chẵn:</strong> Số bit 1 đã là 4 (chẵn) → ghép <code>p = 0</code> → Khung truyền: <code>11100010</code>.</li>
  <li><strong>Dùng parity lẻ:</strong> Số bit 1 là 4 (chẵn) → ghép <code>p = 1</code> → Khung truyền: <code>11100011</code>.</li>
</ul>
<div class="alt-method-box">
  <div class="alt-method-title">💡 Cách giải khác dễ hiểu &amp; mẹo kiểm tra nhanh</div>
  <ul>
    <li><strong>Mẹo tính bằng phép XOR:</strong> <code>p<sub>chẵn</sub> = XOR tất cả các bit dữ liệu</code> (cứ hai bit <code>1</code> triệt tiêu nhau thành <code>0</code>); còn <code>p<sub>lẻ</sub> = NOT(p<sub>chẵn</sub>)</code>.</li>
    <li><strong>Kiểm tra nhanh kết quả:</strong> Sau khi ghép <code>p</code>, đếm lại toàn bộ khung truyền — parity chẵn phải có số bit <code>1</code> chia hết cho 2; parity lẻ phải chia 2 dư 1.</li>
    <li><strong>⚠️ Bẫy hay gặp:</strong> Parity 1 bit chỉ phát hiện được <em>số lẻ</em> bit lỗi (1, 3, 5… bit bị đảo); nếu có 2 bit cùng bị lỗi, tổng số bit 1 giữ nguyên tính chẵn/lẻ nên không phát hiện được.</li>
  </ul>
  <p class="alt-method-src">Nguồn đối chiếu: Forouzan — Data Communications and Networking, Ch. 10 (Error Detection and Correction).</p>
</div>
</section>""",
        },
        {
            "id": "c6",
            "short": "6. LRC",
            "title": "6. LRC (Longitudinal Redundancy Check)",
            "page": 2,
            "html": """<section>
<div class="formula-box">
  <strong>LRC:</strong> Xếp các chuỗi dữ liệu thành từng hàng, sau đó tính bit parity chẵn cho từng cột.
</div>
<h4>Ví dụ</h4>
<p>Cho <code>C1 = 1001101</code>, <code>C2 = 1100110</code>, <code>C3 = 0110011</code>.</p>
<p><strong>Bước 1:</strong> Xếp các chuỗi thành hàng:</p>
<div class="table-wrap"><table>
  <thead><tr><th>Chuỗi</th><th>Cột 1</th><th>Cột 2</th><th>Cột 3</th><th>Cột 4</th><th>Cột 5</th><th>Cột 6</th><th>Cột 7</th></tr></thead>
  <tbody>
    <tr><td><strong>C1</strong></td><td>1</td><td>0</td><td>0</td><td>1</td><td>1</td><td>0</td><td>1</td></tr>
    <tr><td><strong>C2</strong></td><td>1</td><td>1</td><td>0</td><td>0</td><td>1</td><td>1</td><td>0</td></tr>
    <tr><td><strong>C3</strong></td><td>0</td><td>1</td><td>1</td><td>0</td><td>0</td><td>1</td><td>1</td></tr>
    <tr><td><strong>LRC</strong></td><td><strong>0</strong></td><td><strong>0</strong></td><td><strong>1</strong></td><td><strong>1</strong></td><td><strong>0</strong></td><td><strong>0</strong></td><td><strong>0</strong></td></tr>
  </tbody>
</table></div>
<p><strong>Bước 2:</strong> Cộng số bit 1 theo từng cột (chẵn → 0, lẻ → 1) → Kết quả: <code>LRC = 0011000</code>.</p>
<div class="alt-method-box">
  <div class="alt-method-title">💡 Cách giải khác dễ hiểu &amp; mẹo kiểm tra nhanh</div>
  <ul>
    <li><strong>Cách tính nhanh bằng XOR từng hàng:</strong> Không cần kẻ bảng lớn — chỉ cần XOR hai chuỗi đầu rồi lấy kết quả XOR tiếp chuỗi thứ ba: <code>(1001101 ⊕ 1100110) = 0101011</code>; <code>0101011 ⊕ 0110011 = 0011000</code>.</li>
    <li><strong>Kiểm tra nhanh:</strong> XOR tất cả các hàng dữ liệu <em>cùng với</em> chuỗi LRC vừa tìm được bắt buộc phải ra toàn bộ bit <code>0</code> (<code>0000000</code>).</li>
    <li><strong>⚠️ Bẫy hay gặp:</strong> LRC không phát hiện được lỗi khi 2 bit ở <em>cùng một vị trí cột</em> của hai hàng khác nhau cùng bị đảo (tổng cột vẫn chẵn).</li>
  </ul>
  <p class="alt-method-src">Nguồn đối chiếu: Forouzan — Data Communications and Networking, Ch. 10 (Two-Dimensional Parity / LRC).</p>
</div>
</section>""",
        },
        {
            "id": "c7",
            "short": "7. Stuffing",
            "title": "7. Bit stuffing (nhồi bit) và Byte stuffing (nhồi byte)",
            "page": 2,
            "html": """<section>
<div class="formula-box">
  <strong>Bit stuffing:</strong> Sau mỗi 5 bit 1 liên tiếp, chèn thêm 1 bit 0 (tránh trùng cờ FLAG <code>01111110</code>).
</div>
<h4>Ví dụ Bit stuffing</h4>
<p>Dữ liệu gốc: <code>1111110</code> (sáu bit 1 liên tiếp).</p>
<ul>
  <li>Sau năm bit 1 đầu tiên, chèn <code>0</code>: <code>11111 0 1 0</code></li>
  <li>Kết quả: <code>11111010</code></li>
</ul>
<div class="formula-box">
  <strong>Byte stuffing:</strong> Trước mỗi byte <code>FLAG</code> hoặc <code>ESC</code> xuất hiện trong dữ liệu, chèn thêm 1 byte <code>ESC</code>.
</div>
<h4>Ví dụ Byte stuffing</h4>
<p>Dữ liệu gốc: <code>A ESC FLAG B</code></p>
<ol>
  <li>Quét từ trái sang phải, gặp <code>A</code> → giữ nguyên.</li>
  <li>Gặp <code>ESC</code> → chèn <code>ESC</code> vào trước ⇒ <code>A ESC ESC FLAG B</code>.</li>
  <li>Gặp <code>FLAG</code> → chèn <code>ESC</code> vào trước ⇒ <code>A ESC ESC ESC FLAG B</code>.</li>
  <li>Gặp <code>B</code> → giữ nguyên.</li>
</ol>
<p>Kết quả sau nhồi byte: <code>A ESC ESC ESC FLAG B</code>.</p>
<div class="alt-method-box">
  <div class="alt-method-title">💡 Cách giải khác dễ hiểu &amp; mẹo kiểm tra nhanh</div>
  <ul>
    <li><strong>Quy tắc trực quan cho Bit stuffing (HDLC):</strong> Quét từ trái sang phải, đếm liên tiếp bit <code>1</code> — cứ chạm mốc <strong>5 số 1 liên tiếp → chèn ngay 1 số 0</strong> rồi đặt lại bộ đếm về 0. Phía nhận làm ngược lại: cứ thấy 5 số 1 liên tiếp theo sau là <code>0</code> thì <em>xóa bỏ</em> số 0 đó (destuffing).</li>
    <li><strong>Quy tắc cho Byte stuffing:</strong> Chỉ chèn <code>ESC</code> vào <em>ngay trước</em> mỗi byte đặc biệt (<code>FLAG</code> hoặc <code>ESC</code>) trong phần dữ liệu; không chèn trước các byte thường (<code>A</code>, <code>B</code>) và không nhồi hai cờ <code>FLAG</code> ở hai đầu khung.</li>
    <li><strong>⚠️ Bẫy hay gặp:</strong> Chuỗi <code>111110</code> (đã có sẵn số 0 sau năm số 1) <em>vẫn phải</em> chèn thêm 1 số 0 thành <code>1111100</code>, nếu không phía nhận sẽ tưởng số 0 có sẵn là bit nhồi và xóa nhầm.</li>
  </ul>
  <p class="alt-method-src">Nguồn đối chiếu: Tanenbaum — Computer Networks, Ch. 3 (Framing); Forouzan — Ch. 11 (HDLC).</p>
</div>
</section>""",
        },
        {
            "id": "c8",
            "short": "8. CRC",
            "title": "8. CRC modulo 2",
            "page": 3,
            "html": """<section>
<div class="formula-box">
  <strong>T = M · 2<sup>r</sup> + F</strong> &nbsp;(cộng/trừ modulo 2 = phép XOR)
</div>
<ul>
  <li><strong>T</strong>: Khung truyền đi (k + r bit).</li>
  <li><strong>M</strong>: Dữ liệu gốc (k bit).</li>
  <li><strong>P</strong>: Đa thức sinh, có <code>r + 1</code> bit (bit đầu và bit cuối phải là 1).</li>
  <li><strong>r</strong>: Số bit của FCS (<code>r = số bit của P − 1</code>).</li>
  <li><strong>F</strong>: Phần dư FCS (r bit) khi chia <code>M · 2<sup>r</sup></code> cho <code>P</code> theo phép XOR.</li>
</ul>
<h4>Các bước thực hiện</h4>
<ol>
  <li>Nhân <code>M</code> với <code>2<sup>r</sup></code> (thêm <code>r</code> bit <code>0</code> vào cuối <code>M</code>).</li>
  <li>Chia nhị phân (phép XOR) cho <code>P</code> để lấy số dư <code>F</code>.</li>
  <li>Ghép khung truyền: <code>T = M · 2<sup>r</sup> + F</code>.</li>
  <li>Phía nhận chia <code>T</code> cho <code>P</code>: số dư bằng <code>0</code> nghĩa là không có lỗi.</li>
</ol>
<h4>Ví dụ</h4>
<p>Cho <code>M = 1010001101</code>, <code>P = 110101</code> (6 bit → <code>r = 5</code>):</p>
<ul>
  <li><code>M · 2<sup>5</sup> = 101000110100000</code></li>
  <li>Chia XOR cho <code>P</code> thu được số dư <code>F = 01110</code></li>
  <li>Khung truyền: <code>T = 101000110101110</code></li>
</ul>
<div class="tip-box"><strong>Lưu ý:</strong> Số bit của đa thức sinh <code>P</code> luôn bằng <code>r + 1</code>.</div>
<div class="alt-method-box">
  <div class="alt-method-title">💡 Cách giải khác dễ hiểu &amp; mẹo kiểm tra nhanh</div>
  <ul>
    <li><strong>Mẹo chia XOR không bao giờ sai:</strong> Luôn căn bit <code>1</code> đầu tiên của <code>P</code> thẳng hàng với bit <code>1</code> ngoài cùng bên trái hiện tại rồi XOR (giống nhau → <code>0</code>, khác nhau → <code>1</code>). Nếu bit đầu tiên là <code>0</code> thì <em>bỏ qua</em> (dịch sang phải tới bit <code>1</code> kế tiếp), không trừ theo kiểu số học thập phân.</li>
    <li><strong>Đổi nhanh đa thức sang nhị phân:</strong> Bậc cao nhất của <code>G(x)</code> chính là <code>r</code>. Ví dụ <code>G(x) = x<sup>5</sup> + x<sup>4</sup> + x<sup>2</sup> + 1</code> → viết đủ từ <code>x<sup>5</sup></code> đến <code>x<sup>0</sup></code>: hệ số có mặt là <code>1</code>, thiếu là <code>0</code> ⇒ <code>P = 110101</code> (6 bit, <code>r = 5</code>).</li>
    <li><strong>⚠️ Bẫy hay gặp:</strong> Phần dư <code>F</code> phải lấy đủ đúng <code>r</code> bit (nếu thiếu ở bên trái phải thêm số <code>0</code> vào đầu, ví dụ <code>1110</code> với <code>r = 5</code> phải viết là <code>01110</code>).</li>
  </ul>
  <p class="alt-method-src">Nguồn đối chiếu: Tanenbaum — Computer Networks, Ch. 3 (CRC); Kurose &amp; Ross — Ch. 6.</p>
</div>
</section>""",
        },
        {
            "id": "c9",
            "short": "9. Nyquist & Shannon",
            "title": "9. Định lý Nyquist và Shannon",
            "page": 3,
            "html": """<section>
<div class="formula-box">
  <strong>Nyquist (kênh không nhiễu):</strong> &nbsp;R<sub>max</sub> = 2W &nbsp;&nbsp;|&nbsp;&nbsp; <strong>C = 2W · log<sub>2</sub> M</strong>
</div>
<h4>Ví dụ Nyquist</h4>
<p>Cho <code>W = 3000 Hz</code>, <code>M = 4</code> mức tín hiệu:</p>
<ul>
  <li><code>C = 2 × 3000 × log<sub>2</sub> 4 = 2 × 3000 × 2 = 12000 bps</code></li>
</ul>
<div class="formula-box">
  <strong>Shannon (kênh có nhiễu):</strong> &nbsp;<strong>C = W · log<sub>2</sub>(1 + S/N)</strong> &nbsp;&nbsp;|&nbsp;&nbsp; Đổi dB: <strong>S/N = 10<sup>(SNR<sub>dB</sub> / 10)</sup></strong>
</div>
<h4>Ví dụ Shannon</h4>
<p>Cho <code>W = 3100 Hz</code>, <code>SNR = 20 dB</code>:</p>
<ul>
  <li><code>S/N = 10<sup>20/10</sup> = 10<sup>2</sup> = 100</code></li>
  <li><code>C = 3100 × log<sub>2</sub>(101) ≈ 3100 × 6,66 ≈ 20600 bps</code></li>
</ul>
<div class="tip-box"><strong>Cách chọn công thức:</strong> Nếu đề cho số mức tín hiệu <code>M</code> (kênh lý tưởng) → dùng <strong>Nyquist</strong>. Nếu đề cho tỉ số <code>S/N</code> (dB) và hỏi dung lượng kênh có nhiễu → dùng <strong>Shannon</strong>.</div>
<div class="alt-method-box">
  <div class="alt-method-title">💡 Cách giải khác dễ hiểu &amp; mẹo kiểm tra nhanh</div>
  <ul>
    <li><strong>Quy trình 2 bước cho Shannon khi đề cho dB:</strong> (1) Đổi <code>SNR<sub>dB</sub></code> sang tỉ số tuyến tính <code>S/N = 10<sup>(SNR<sub>dB</sub>/10)</sup></code> (nhẩm nhanh: <code>10 dB → 10</code>, <code>20 dB → 100</code>, <code>30 dB → 1000</code>); (2) Bấm <code>log<sub>2</sub>(1 + S/N) = ln(1 + S/N) / ln(2)</code> rồi nhân với <code>W</code> (Hz).</li>
    <li><strong>Kết hợp cả hai định lý:</strong> Khi đề cho cả <code>W</code>, <code>SNR</code> và hỏi số mức tín hiệu tối đa <code>M</code> hợp lý, tính <code>C<sub>Shannon</sub></code> trước, sau đó cho <code>2W · log<sub>2</sub> M ≤ C<sub>Shannon</sub></code> để suy ra <code>M</code>.</li>
    <li><strong>⚠️ Bẫy hay gặp:</strong> Lỗi phổ biến nhất là thay trực tiếp giá trị <code>SNR (dB)</code> vào <code>log<sub>2</sub>(1 + SNR)</code> mà quên đổi sang dạng tuyến tính <code>10<sup>(dB/10)</sup></code>.</li>
  </ul>
  <p class="alt-method-src">Nguồn đối chiếu: Tanenbaum — Computer Networks, Ch. 2 (Maximum Data Rate of a Channel); Forouzan — Ch. 3.</p>
</div>
</section>""",
        },
        {
            "id": "c10",
            "short": "10. CSMA/CD",
            "title": "10. CSMA/CD và Binary Exponential Backoff",
            "page": 4,
            "html": """<section>
<div class="formula-box">
  Sau <strong>n</strong> lần va chạm: chọn <strong>K</strong> ngẫu nhiên trong <strong>{0, 1, …, 2<sup>min(n, 10)</sup> − 1}</strong><br>
  <strong>Thời gian chờ = K × 512 bit-time</strong>
</div>
<h4>Ví dụ</h4>
<p>Sau <code>n = 2</code> lần va chạm:</p>
<ul>
  <li><code>K</code> được chọn ngẫu nhiên trong <code>{0, 1, 2, 3}</code>.</li>
  <li>Nếu <code>K = 2</code> → thời gian chờ là <code>2 × 512 = 1024 bit-time</code>.</li>
</ul>
<div class="alt-method-box">
  <div class="alt-method-title">💡 Cách giải khác dễ hiểu &amp; mẹo kiểm tra nhanh</div>
  <ul>
    <li><strong>Trực giác kích thước khung tối thiểu (CSMA/CD):</strong> Để phát hiện va chạm kịp lúc đang truyền, thời gian phát khung phải ≥ thời gian đi-về (<code>2 · T<sub>prop</sub></code>) ⇒ <code>L<sub>min</sub> / R ≥ 2 · d / v</code> ⇒ <strong><code>L<sub>min</sub> = 2 · d · R / v</code></strong>. Với Ethernet 10 Mbps chuẩn IEEE 802.3, <code>1 slot time = 512 bit-time = 51,2 μs</code>, tương ứng khung tối thiểu <code>64 byte (512 bit)</code>.</li>
    <li><strong>Quy tắc giới hạn của Backoff:</strong> Khoảng chọn <code>K</code> tăng gấp đôi sau mỗi lần va chạm nhưng <em>dừng tăng</em> từ lần thứ 10 (<code>2<sup>10</sup> − 1 = 1023</code>); sau <strong>16 lần</strong> va chạm liên tiếp, trạm hủy khung và báo lỗi.</li>
    <li><strong>⚠️ Bẫy hay gặp:</strong> Đừng quên <code>1 bit-time = 1 / R</code> (ví dụ ở 10 Mbps là <code>0,1 μs</code>, ở 100 Mbps là <code>0,01 μs</code>); luôn kiểm tra đề hỏi đơn vị <code>bit-time</code> hay <code>μs</code>.</li>
  </ul>
  <p class="alt-method-src">Nguồn đối chiếu: IEEE 802.3 (CSMA/CD &amp; Truncated BEB); Kurose &amp; Ross — Computer Networking, Ch. 6.</p>
</div>
</section>""",
        },
        {
            "id": "c11",
            "short": "11. Traffic",
            "title": "11. Lưu lượng (Traffic) trên kênh",
            "page": 4,
            "html": """<section>
<div class="formula-box">
  <strong>E = (T · N<sub>c</sub>) / 3600</strong> &nbsp;(Erlang)
</div>
<ul>
  <li><strong>E</strong>: Lưu lượng trên kênh (Erlang).</li>
  <li><strong>T</strong>: Thời gian trung bình mỗi cuộc gọi/phiên (giây).</li>
  <li><strong>N<sub>c</sub></strong>: Số cuộc gọi/yêu cầu trung bình trong 1 giờ.</li>
</ul>
<h4>Ví dụ</h4>
<p>Cho <code>T = 2700 s</code>, <code>N<sub>c</sub> = 0,8</code>:</p>
<ul>
  <li><code>E = (2700 × 0,8) / 3600 = 0,6 Erlang</code></li>
</ul>
<div class="alt-method-box">
  <div class="alt-method-title">💡 Cách giải khác dễ hiểu &amp; mẹo kiểm tra nhanh</div>
  <ul>
    <li><strong>Trực giác đơn vị Erlang:</strong> <code>1 Erlang</code> = 1 kênh bị chiếm dụng liên tục 100% trong 1 giờ (<code>3600 giây</code>). Vì vậy chỉ cần tính <em>tổng thời gian chiếm kênh trong 1 giờ</em> (<code>T × N<sub>c</sub></code>) rồi chia cho <code>3600</code> (nếu <code>T</code> tính bằng phút thì chia cho <code>60</code>).</li>
    <li><strong>Kiểm tra nhanh:</strong> Nếu chỉ có 1 kênh duy nhất thì lưu lượng thực tế không vượt quá <code>1 Erlang</code>; nếu kết quả là <code>6 Erlang</code> nghĩa là giờ cao điểm cần tương đương 6 kênh chạy hết công suất.</li>
    <li><strong>⚠️ Bẫy hay gặp:</strong> Kiểm tra kỹ đơn vị của <code>T</code> (giây hay phút) và khoảng thời gian thống kê của <code>N<sub>c</sub></code> (số cuộc gọi trong 1 giờ hay trong 1 phút) trước khi chia cho <code>3600</code>.</li>
  </ul>
  <p class="alt-method-src">Nguồn đối chiếu: ITU-T E.600 (Terms and Definitions of Traffic Engineering); Stallings — Data and Computer Communications.</p>
</div>
</section>""",
        },
        {
            "id": "c12",
            "short": "12. Go-Back-N",
            "title": "12. Go-Back-N & Cửa sổ trượt (Sliding Window)",
            "page": 4,
            "html": """<section>
<div class="formula-box">
  <strong>Số thứ tự (k bit):</strong> 0 … 2<sup>k</sup> − 1<br>
  <strong>Go-Back-N:</strong> W<sub>S</sub> ≤ 2<sup>k</sup> − 1, &nbsp;W<sub>R</sub> = 1 &nbsp;&nbsp;|&nbsp;&nbsp;
  <strong>Selective Repeat:</strong> W<sub>S</sub> = W<sub>R</sub> ≤ 2<sup>k−1</sup>
</div>
<ul>
  <li><strong>Go-Back-N (GBN):</strong> Khi khung thứ <code>i</code> bị lỗi hoặc mất, bên nhận hủy tất cả khung sau <code>i</code>; bên gửi phải phát lại từ khung <code>i</code> trở đi.</li>
  <li><strong>Selective Repeat (SR):</strong> Bên nhận có bộ đệm lưu các khung đến đúng thứ tự sau khung lỗi; bên gửi chỉ phát lại đúng khung bị lỗi.</li>
  <li><strong>Hiệu suất kênh (Stop-and-Wait):</strong> <code>U = T<sub>frame</sub> / (T<sub>frame</sub> + 2 · T<sub>prop</sub>) = 1 / (1 + 2a)</code> với <code>a = T<sub>prop</sub> / T<sub>frame</sub></code>.</li>
</ul>
<div class="alt-method-box">
  <div class="alt-method-title">💡 Cách giải khác dễ hiểu &amp; mẹo kiểm tra nhanh</div>
  <ul>
    <li><strong>Tại sao GBN chỉ tối đa <code>2<sup>k</sup> − 1</code> còn SR là <code>2<sup>k−1</sup></code>?</strong> Với <code>k</code> bit số thứ tự (tổng <code>2<sup>k</sup></code> nhãn), nếu GBN dùng đủ <code>2<sup>k</sup></code> khung mà toàn bộ ACK bị mất, bên nhận không phân biệt được khung <code>0</code> mới hay khung <code>0</code> gửi lại. Tương tự, SR cần <code>W<sub>S</sub> + W<sub>R</sub> ≤ 2<sup>k</sup></code> nên chia đôi <code>W<sub>S</sub> = W<sub>R</sub> ≤ 2<sup>k−1</sup></code>.</li>
    <li><strong>Mẹo tính nhanh hiệu suất Sliding Window:</strong> Với kích thước cửa sổ <code>W</code>, hiệu suất là <code>U = min(1, W / (1 + 2a))</code>. Muốn đạt hiệu suất 100% (<code>U = 1</code>) cần <code>W ≥ 1 + 2a</code>.</li>
    <li><strong>⚠️ Bẫy hay gặp:</strong> Đề cho <code>k = 3 bit</code> ⇒ có <code>2<sup>3</sup> = 8</code> số thứ tự (<code>0…7</code>), nhưng cửa sổ GBN tối đa chỉ là <code>7</code> (không phải <code>8</code>) và SR tối đa là <code>4</code>.</li>
  </ul>
  <p class="alt-method-src">Nguồn đối chiếu: Kurose &amp; Ross — Computer Networking, Ch. 3 (Pipelined Protocols); Tanenbaum — Ch. 3.</p>
</div>
</section>""",
        },
        {
            "id": "c13",
            "short": "13. IP & Subnet",
            "title": "13. Địa chỉ IP, Netmask, Subnetting & Broadcast",
            "page": 5,
            "html": """<section>
<h3>1. Phân lớp IPv4 (A/B/C/D/E) &amp; Dải Private (RFC 1918)</h3>
<p>Địa chỉ <strong>IPv4</strong> dài <code>32 bit</code>, chia làm 4 octet (mỗi octet 8 bit, giá trị <code>0–255</code>) gồm phần <strong>Network ID</strong> (nhận dạng mạng) và phần <strong>Host ID</strong> (nhận dạng máy trạm).</p>
<div class="table-wrap" style="overflow-x:auto; max-width:100%; contain:inline-size; padding-right:4px;"><table>
  <thead><tr><th>Lớp</th><th>Bit đầu</th><th>Octet 1</th><th>Default Mask</th><th>CIDR</th></tr></thead>
  <tbody>
    <tr><td><strong>A</strong></td><td><code>0</code></td><td><code>1 – 126</code></td><td><code>255.0.0.0</code></td><td><code>/8</code></td></tr>
    <tr><td><strong>B</strong></td><td><code>10</code></td><td><code>128 – 191</code></td><td><code>255.255.0.0</code></td><td><code>/16</code></td></tr>
    <tr><td><strong>C</strong></td><td><code>110</code></td><td><code>192 – 223</code></td><td><code>255.255.255.0</code></td><td><code>/24</code></td></tr>
    <tr><td><strong>D</strong></td><td><code>1110</code></td><td><code>224 – 239</code></td><td>Multicast</td><td>—</td></tr>
    <tr><td><strong>E</strong></td><td><code>1111</code></td><td><code>240 – 255</code></td><td>Dự phòng (nghiên cứu)</td><td>—</td></tr>
  </tbody>
</table></div>
<ul>
  <li><strong>Dải Private (RFC 1918 — dùng trong LAN, không định tuyến trực tiếp trên Internet):</strong>
    <ul>
      <li>Lớp A: <code>10.0.0.0/8</code> (<code>10.0.0.0 – 10.255.255.255</code>)</li>
      <li>Lớp B: <code>172.16.0.0/12</code> (<code>172.16.0.0 – 172.31.255.255</code>)</li>
      <li>Lớp C: <code>192.168.0.0/16</code> (<code>192.168.0.0 – 192.168.255.255</code>)</li>
    </ul>
  </li>
  <li><strong>Loopback (tự kiểm tra TCP/IP nội bộ):</strong> <code>127.0.0.0/8</code> (phổ biến nhất là <code>127.0.0.1</code> — vì vậy lớp A dừng ở <code>126</code>; dải <code>0.0.0.0/8</code> dành riêng cho định tuyến mặc định / mạng hiện tại).</li>
  <li><strong>Phân biệt 3 khái niệm cốt lõi:</strong> <strong>Network ID</strong> = giữ phần Network, bit Host toàn <code>0</code>; <strong>Broadcast</strong> = giữ phần Network, bit Host toàn <code>1</code>; <strong>Subnet Mask</strong> = bit Network toàn <code>1</code>, bit Host toàn <code>0</code>.</li>
</ul>

<h3>2. Công thức cốt lõi Subnetting &amp; CIDR</h3>
<div class="formula-box"><strong>Network ID = IP AND Subnet Mask</strong>
<strong>Bit host:</strong> h = 32 − n &nbsp;|&nbsp; <strong>Bit mượn:</strong> s = n − n<sub>gốc</sub>
<strong>Số host dùng được:</strong> 2<sup>h</sup> − 2 &nbsp;(ngoại lệ /31 = 2 host P2P; /32 = 1 host)
<strong>Số mạng con:</strong> 2<sup>s</sup> (CIDR, RFC 4632) &nbsp;|&nbsp; 2<sup>s</sup> − 2 (phân lớp hoàn toàn, RFC 950)
<strong>Bước nhảy (Block Size):</strong> B = 256 − octet_mask_lẻ</div>
<ul>
  <li><strong>Prefix <code>/n</code>:</strong> Số bit <code>1</code> ở phần mạng (<code>n<sub>gốc</sub></code> là prefix ban đầu: lớp A = <code>8</code>, lớp B = <code>16</code>, lớp C = <code>24</code>, hoặc tiền tố mạng đề cho).</li>
  <li><strong>Quy đổi số bit <code>1</code> lẻ trong 1 octet sang thập phân:</strong> <code>1→128</code>, <code>2→192</code>, <code>3→224</code>, <code>4→240</code>, <code>5→248</code>, <code>6→252</code>, <code>7→254</code>, <code>8→255</code>.</li>
  <li><strong>Octet thú vị (interesting octet):</strong> Là octet của Subnet Mask khác <code>255</code> và khác <code>0</code> (giá trị từ <code>128</code> đến <code>254</code>). Bước nhảy <code>B = 256 − octet_mask_lẻ</code> áp dụng tại đúng octet đó.</li>
  <li><strong>Chọn prefix khi thiết kế mạng (Subnetting / VLSM):</strong>
    <ul>
      <li>Cần <code>H</code> host dùng được → chọn <code>h</code> nhỏ nhất sao cho <code>2<sup>h</sup> − 2 ≥ H</code> ⇒ <code>n = 32 − h</code>.</li>
      <li>Cần <code>S</code> mạng con → chọn <code>s</code> nhỏ nhất sao cho <code>2<sup>s</sup> ≥ S</code> (hoặc <code>2<sup>s</sup> − 2 ≥ S</code> nếu đề ghi <em>theo chuẩn phân lớp hoàn toàn</em>) ⇒ <code>n = n<sub>gốc</sub> + s</code>.</li>
    </ul>
  </li>
</ul>
<div class="tip-box"><strong>Lưu ý &amp; ngoại lệ chuẩn RFC:</strong> Với mỗi subnet từ <code>/0</code> đến <code>/30</code>, địa chỉ đầu tiên là <strong>Network ID</strong> và địa chỉ cuối cùng là <strong>Broadcast</strong> — cả hai không gán cho host nên phải trừ 2 (<code>2<sup>h</sup> − 2</code>). Ngoại lệ: <code>/31</code> (RFC 3021, liên kết Point-to-Point không cần Broadcast) dùng được cả <strong>2</strong> IP; <code>/32</code> (RFC 4632, host route) đại diện cho <strong>1</strong> host duy nhất.</div>

<h3>3. Bảng tra nhanh <code>/24</code> → <code>/30</code></h3>
<div class="table-wrap" style="overflow-x:auto; max-width:100%; contain:inline-size; padding-right:4px;"><table>
  <thead><tr><th>Prefix</th><th>Subnet Mask</th><th>Bước nhảy (B)</th><th>Tổng IP</th><th>Host dùng được</th></tr></thead>
  <tbody>
    <tr><td><strong><code>/24</code></strong></td><td><code>255.255.255.0</code></td><td><code>256</code></td><td><code>256</code></td><td><code>254</code></td></tr>
    <tr><td><strong><code>/25</code></strong></td><td><code>255.255.255.128</code></td><td><code>128</code></td><td><code>128</code></td><td><code>126</code></td></tr>
    <tr><td><strong><code>/26</code></strong></td><td><code>255.255.255.192</code></td><td><code>64</code></td><td><code>64</code></td><td><code>62</code></td></tr>
    <tr><td><strong><code>/27</code></strong></td><td><code>255.255.255.224</code></td><td><code>32</code></td><td><code>32</code></td><td><code>30</code></td></tr>
    <tr><td><strong><code>/28</code></strong></td><td><code>255.255.255.240</code></td><td><code>16</code></td><td><code>16</code></td><td><code>14</code></td></tr>
    <tr><td><strong><code>/29</code></strong></td><td><code>255.255.255.248</code></td><td><code>8</code></td><td><code>8</code></td><td><code>6</code></td></tr>
    <tr><td><strong><code>/30</code></strong></td><td><code>255.255.255.252</code></td><td><code>4</code></td><td><code>4</code></td><td><code>2</code></td></tr>
  </tbody>
</table></div>
<p><strong>Mở rộng nhanh cho <code>/17</code>–<code>/23</code> (bước nhảy ở octet 3):</strong> <code>/19 = 255.255.224.0</code> (<code>B = 32</code>, <code>8.190</code> host) • <code>/20 = 255.255.240.0</code> (<code>B = 16</code>, <code>4.094</code> host) • <code>/21 = 255.255.248.0</code> (<code>B = 8</code>, <code>2.046</code> host) • <code>/22 = 255.255.252.0</code> (<code>B = 4</code>, <code>1.022</code> host) • <code>/23 = 255.255.254.0</code> (<code>B = 2</code>, <code>510</code> host).</p>

<h3>4. 4 Ví dụ giải chi tiết từng bước</h3>

<h4>Ví dụ 1 (Octet 4 — <code>/26</code> và <code>/29</code>): Tìm Network, Broadcast, First Host, Last Host</h4>
<p><strong>a) Cho địa chỉ <code>192.168.10.75/26</code>:</strong></p>
<ol>
  <li><strong>Subnet Mask:</strong> <code>/26 = 24 + 2</code> bit <code>1</code> → <code>255.255.255.192</code> (octet thú vị là <strong>octet 4</strong> = <code>192</code>).</li>
  <li><strong>Bước nhảy:</strong> <code>B = 256 − 192 = 64</code> → các mốc subnet ở octet 4: <code>0, 64, 128, 192</code>.</li>
  <li><strong>Xác định khối chứa <code>.75</code>:</strong> Vì <code>64 ≤ 75 &lt; 128</code> nên rơi vào khối <code>[64 .. 127]</code>.</li>
  <li><strong>Kết quả:</strong> Network ID = <code>192.168.10.64</code> • Broadcast = <code>192.168.10.127</code> • First Host = <code>192.168.10.65</code> • Last Host = <code>192.168.10.126</code> (gồm <code>2<sup>6</sup> − 2 = 62</code> host dùng được).</li>
</ol>
<p><strong>b) Cho mạng con <code>181.16.21.8/29</code>:</strong></p>
<ol>
  <li><strong>Subnet Mask:</strong> <code>/29 = 24 + 5</code> bit <code>1</code> → <code>255.255.255.248</code>.</li>
  <li><strong>Bước nhảy:</strong> <code>B = 256 − 248 = 8</code> → các mốc ở octet 4: <code>0, 8, 16, 24…</code></li>
  <li><strong>Xác định khối:</strong> <code>.8</code> là đầu khối <code>[8 .. 15]</code> (mốc kế tiếp là <code>16</code>, trừ 1 ra <code>15</code>).</li>
  <li><strong>Kết quả:</strong> Network ID = <code>181.16.21.8</code> • Broadcast = <code>181.16.21.15</code> • First Host = <code>181.16.21.9</code> • Last Host = <code>181.16.21.14</code> (gồm <code>2<sup>3</sup> − 2 = 6</code> host dùng được).</li>
</ol>

<h4>Ví dụ 2 (Octet 3 — <code>/20</code>): Bước nhảy nằm ở octet thứ 3</h4>
<p><strong>Đề bài:</strong> Cho địa chỉ <code>10.1.20.5/20</code>. Tìm Subnet Mask, Network ID, Broadcast, dải Host và số host dùng được.</p>
<ol>
  <li><strong>Subnet Mask:</strong> <code>/20 = 16 + 4</code> bit <code>1</code> → <code>255.255.240.0</code> (octet thú vị là <strong>octet 3</strong> = <code>240</code>; octet 4 = <code>0</code>).</li>
  <li><strong>Bước nhảy tại octet 3:</strong> <code>B = 256 − 240 = 16</code> → các mốc ở octet 3: <code>0, 16, 32, 48…</code></li>
  <li><strong>Xác định khối chứa octet 3 = <code>20</code>:</strong> Vì <code>16 ≤ 20 &lt; 32</code> nên octet 3 trải từ <code>16</code> đến <code>31</code> (<code>32 − 1</code>).</li>
  <li><strong>Xử lý octet 4:</strong> Với Network ID đặt octet 4 = <code>0</code>; với Broadcast đặt octet 4 = <code>255</code>.</li>
  <li><strong>Kết quả:</strong>
    <ul>
      <li>Network ID: <code>10.1.16.0</code> &nbsp;|&nbsp; Broadcast: <code>10.1.31.255</code></li>
      <li>Dải Host dùng được: <code>10.1.16.1 – 10.1.31.254</code></li>
      <li>Số host dùng được: <code>h = 32 − 20 = 12</code> bit → <code>2<sup>12</sup> − 2 = 4.094</code> host.</li>
    </ul>
  </li>
</ol>

<h4>Ví dụ 3 (Chia mạng theo số host / VLSM): Phòng 50 host &amp; Liên kết Point-to-Point</h4>
<p><strong>a) Phòng thực hành cần cấp IP cho 50 máy tính (kèm 1 cổng Gateway của Router = 51 IP):</strong></p>
<ol>
  <li>Tìm số bit host <code>h</code> nhỏ nhất sao cho <code>2<sup>h</sup> − 2 ≥ 51</code>: thử <code>h = 5 → 30</code> (thiếu); thử <code>h = 6 → 2<sup>6</sup> − 2 = 62 ≥ 51</code> (vừa đủ, tiết kiệm nhất).</li>
  <li>Tính prefix &amp; mask: <code>n = 32 − 6 = /26</code> → Subnet Mask = <code>255.255.255.192</code> (<code>B = 64</code>).</li>
  <li>Nếu chia từ mạng <code>192.168.100.0/24</code> (mượn <code>s = 26 − 24 = 2</code> bit → <code>2<sup>2</sup> = 4</code> mạng con): lấy mạng con đầu tiên <code>192.168.100.0/26</code> (host <code>192.168.100.1 – 192.168.100.62</code>, broadcast <code>192.168.100.63</code>).</li>
</ol>
<p><strong>b) Liên kết Point-to-Point giữa 2 Router (cần đúng 2 IP host):</strong></p>
<ol>
  <li>Chọn <code>h</code> nhỏ nhất sao cho <code>2<sup>h</sup> − 2 ≥ 2</code> ⇒ <code>h = 2</code> (<code>2<sup>2</sup> − 2 = 2</code> host).</li>
  <li>Prefix: <code>n = 32 − 2 = /30</code> → Subnet Mask = <code>255.255.255.252</code> (<code>B = 4</code>).</li>
  <li>Cắt tiếp từ vùng còn trống theo VLSM: <code>192.168.100.64/30</code> → Network <code>192.168.100.64</code>, 2 IP cho 2 cổng Router là <code>192.168.100.65</code> và <code>192.168.100.66</code>, Broadcast <code>192.168.100.67</code>.</li>
</ol>

<h4>Ví dụ 4 (Kiểm tra 2 IP có cùng mạng con không &amp; AND nhị phân)</h4>
<p><strong>Đề bài:</strong> Hai máy tính <code>A: 192.168.1.60/26</code> và <code>B: 192.168.1.70/26</code> nối chung vào một Switch. Hai máy có cùng mạng con (ping trực tiếp không cần Router) không?</p>
<ol>
  <li><strong>Cách 1 — So sánh nhanh bằng Bước nhảy:</strong> Prefix <code>/26</code> có <code>B = 64</code>, các khối ở octet 4 là <code>[0..63]</code>, <code>[64..127]</code>, <code>[128..191]</code>, <code>[192..255]</code>.
    <ul>
      <li>Máy A (<code>.60</code>) thuộc khối <code>[0..63]</code> ⇒ Network ID = <code>192.168.1.0/26</code>.</li>
      <li>Máy B (<code>.70</code>) thuộc khối <code>[64..127]</code> ⇒ Network ID = <code>192.168.1.64/26</code>.</li>
    </ul>
  </li>
  <li><strong>Cách 2 — Kiểm chứng bằng phép AND nhị phân tại octet 4 (<code>Mask = 192 = 11000000<sub>2</sub></code>):</strong>
    <ul>
      <li>Máy A: <code>60 = 00111100<sub>2</sub></code> AND <code>11000000<sub>2</sub></code> = <code>00000000<sub>2</sub></code> = <code>0</code> ⇒ <code>192.168.1.0</code>.</li>
      <li>Máy B: <code>70 = 01000110<sub>2</sub></code> AND <code>11000000<sub>2</sub></code> = <code>01000000<sub>2</sub></code> = <code>64</code> ⇒ <code>192.168.1.64</code>.</li>
    </ul>
  </li>
  <li><strong>Kết luận:</strong> Hai Network ID khác nhau (<code>192.168.1.0 ≠ 192.168.1.64</code>) ⇒ <strong>KHÔNG cùng mạng con</strong>; Switch tầng 2 không định tuyến được giữa hai máy, bắt buộc phải đi qua <strong>Router</strong>.</li>
</ol>

<div class="alt-method-box">
  <div class="alt-method-title">💡 Mẹo tính nhẩm 10 giây bằng Block Size &amp; Các bẫy đi thi hay gặp</div>
  <ol>
    <li><strong>Quy trình nhẩm 10 giây không cần đổi nhị phân:</strong>
      <ul>
        <li><em>Bước 1 — Chia đôi lấy bước nhảy <code>B</code>:</em> Nhớ mốc <code>/24 = 256</code> rồi chia đôi dần: <code>/25 → 128</code>, <code>/26 → 64</code>, <code>/27 → 32</code>, <code>/28 → 16</code>, <code>/29 → 8</code>, <code>/30 → 4</code> (suy ra ngay octet mask = <code>256 − B</code>).</li>
        <li><em>Bước 2 — Khoanh khối chứa IP:</em> Tìm bội số lớn nhất của <code>B</code> nhỏ hơn hoặc bằng giá trị tại octet thú vị → đó là <strong>Network ID</strong>; lấy mốc kế tiếp trừ <code>1</code> → đó là <strong>Broadcast</strong>.</li>
        <li><em>Bước 3 — Suy ra Host:</em> <strong>First Host</strong> = Network + <code>1</code>; <strong>Last Host</strong> = Broadcast − <code>1</code>.</li>
      </ul>
    </li>
    <li><strong>⚠️ Bẫy 1 — Classful <code>2<sup>s</sup> − 2</code> vs CIDR <code>2<sup>s</sup></code>:</strong> Nếu câu hỏi ghi rõ <em>"theo chuẩn phân lớp hoàn toàn"</em> (RFC 950) thì trừ 2 mạng con toàn <code>0</code> và toàn <code>1</code> (ví dụ mượn <code>3</code> bit → <code>2<sup>3</sup> − 2 = 6</code> mạng con). Ngược lại, bài chia mạng CIDR hiện đại (RFC 4632) dùng trọn <code>2<sup>s</sup></code> (<code>3</code> bit → <code>8</code> mạng con).</li>
    <li><strong>⚠️ Bẫy 2 — Nhầm Broadcast với Last Host (hoặc gán Network ID cho máy):</strong> Trong khối <code>192.168.1.0/26</code> (<code>.0 .. .63</code>), địa chỉ <code>.0</code> là Network ID và <code>.63</code> là Broadcast — cả hai <strong>không hợp lệ</strong> cho máy trạm; dải gán được chỉ là <code>.1 – .62</code>.</li>
    <li><strong>⚠️ Bẫy 3 — Quên đổi octet 3 &amp; đặt octet 4 khi <code>/17</code>–<code>/23</code>:</strong> Với <code>/20</code> (<code>255.255.240.0</code>), bước nhảy <code>B = 16</code> nằm ở <strong>octet 3</strong>, còn octet 4 của Network phải bằng <code>0</code> và của Broadcast phải bằng <code>255</code> (<code>10.1.16.0 – 10.1.31.255</code>, không phải <code>10.1.16.255</code>!).</li>
    <li><strong>⚠️ Bẫy 4 — Thiếu cổng Gateway khi chia VLSM:</strong> Nếu đề nói "50 máy tính + 1 cổng Router Gateway", tổng IP cần dùng là <code>51</code> (vẫn vừa <code>/26 = 62</code> host, nhưng nếu là <code>62</code> máy + <code>1</code> Gateway = <code>63</code> IP thì <code>/26</code> sẽ thiếu và phải lên <code>/25</code>!).</li>
  </ol>
  <p class="alt-method-src">Nguồn đối chiếu: RFC 1918 (Private IPv4), RFC 950 (Classful Subnetting), RFC 4632 (CIDR), RFC 3021 (/31 Point-to-Point); Kurose &amp; Ross — Computer Networking, Ch. 4.</p>
</div>
</section>""",
        },
        {
            "id": "c14",
            "short": "14. Khái niệm & OSI",
            "title": "14. Tóm tắt Khái niệm Cốt lõi & Mô hình OSI",
            "page": 6,
            "html": """<section>
<h3>4 đặc trưng của sóng hình sin</h3>
<ul>
  <li><strong>Biên độ (Amplitude - A):</strong> Cường độ mạnh yếu của sóng.</li>
  <li><strong>Tần số (Frequency - f):</strong> Số chu kỳ trong 1 giây (Hz).</li>
  <li><strong>Pha (Phase - φ):</strong> Vị trí tương đối của sóng tại thời điểm <code>t = 0</code>.</li>
  <li><strong>Bước sóng (Wavelength - λ):</strong> Khoảng cách sóng đi được trong 1 chu kỳ (<code>λ = v × T = v / f</code>).</li>
</ul>
<h3>Chuyển mạch &amp; Phân loại mạng</h3>
<ul>
  <li><strong>Circuit switching:</strong> Thiết lập đường truyền dành riêng (dedicated) trước khi truyền; giữ tài nguyên suốt phiên.</li>
  <li><strong>Packet switching:</strong> Chia dữ liệu thành các gói (packets), dùng chung đường truyền, hiệu quả cao hơn nhưng có thể tắc nghẽn.</li>
  <li><strong>Phân loại theo phạm vi:</strong> <code>PAN</code> (cá nhân, Bluetooth) → <code>LAN</code> (phòng/tòa nhà) → <code>MAN</code> (đô thị) → <code>WAN</code> (diện rộng).</li>
</ul>
<h3>Đóng gói dữ liệu (Encapsulation) &amp; 7 tầng OSI</h3>
<div class="formula-box">
  <strong>PDU = Header + SDU</strong> &nbsp;&nbsp;|&nbsp;&nbsp; Application → Presentation → Session → Transport → Network → Data Link → Physical
</div>
<div class="table-wrap"><table>
  <thead><tr><th>Tầng OSI</th><th>PDU</th><th>Chức năng chính</th></tr></thead>
  <tbody>
    <tr><td><strong>7. Application</strong></td><td>Data</td><td>Cung cấp giao thức ứng dụng mạng: HTTP, SMTP, FTP, DNS.</td></tr>
    <tr><td><strong>6. Presentation</strong></td><td>Data</td><td>Chuẩn hóa biểu diễn (Little/Big Endian), nén và mã hóa dữ liệu.</td></tr>
    <tr><td><strong>5. Session</strong></td><td>Data</td><td>Quản lý phiên giao tiếp (session) và đồng bộ dữ liệu.</td></tr>
    <tr><td><strong>4. Transport</strong></td><td>Segment</td><td>Truyền đầu cuối (end-to-end), dồn/phân kênh, kiểm soát mất/trùng.</td></tr>
    <tr><td><strong>3. Network</strong></td><td>Packet</td><td>Định tuyến (routing), chuyển tiếp (forwarding), kiểm soát tắc nghẽn.</td></tr>
    <tr><td><strong>2. Data Link</strong></td><td>Frame</td><td>Đóng khung (framing), kiểm soát lỗi, kiểm soát luồng, MAC.</td></tr>
    <tr><td><strong>1. Physical</strong></td><td>Bit</td><td>Truyền dòng bit thô qua môi trường vật lý.</td></tr>
  </tbody>
</table></div>
<div class="alt-method-box">
  <div class="alt-method-title">💡 Cách nhớ nhanh 7 tầng OSI &amp; mẹo loại trừ trắc nghiệm</div>
  <ul>
    <li><strong>Câu thần chú nhớ thứ tự từ tầng 1 → 7:</strong> <em>"<strong>P</strong>lease <strong>D</strong>o <strong>N</strong>ot <strong>T</strong>hrow <strong>S</strong>ausage <strong>P</strong>izza <strong>A</strong>way"</em> (Physical → Data Link → Network → Transport → Session → Presentation → Application).</li>
    <li><strong>Ghép nhanh Tầng ↔ Thiết bị ↔ Địa chỉ:</strong> Tầng 1 (Hub/Repeater, Bit) • Tầng 2 (Switch/Bridge, địa chỉ <code>MAC</code>, Frame) • Tầng 3 (Router, địa chỉ <code>IP</code>, Packet) • Tầng 4 (<code>Port</code> TCP/UDP, Segment).</li>
    <li><strong>Mẹo phân biệt chiều Encapsulation vs Decapsulation:</strong> <em>Gửi đi</em> đi từ trên xuống (7 → 1, thêm Header ở mỗi tầng, riêng tầng 2 thêm cả Trailer/FCS); <em>nhận về</em> đi từ dưới lên (1 → 7, gỡ bỏ Header tương ứng).</li>
  </ul>
  <p class="alt-method-src">Nguồn đối chiếu: ISO/IEC 7498-1 (OSI Reference Model); Tanenbaum — Computer Networks, Ch. 1.</p>
</div>
</section>""",
        },
        {
            "id": "c15",
            "short": "15. Độ trễ L/R",
            "title": "15. Độ trễ truyền tải & Truyền file (T = L/R)",
            "page": 1,
            "html": """<section>
<div class="formula-box">
  <strong>d<sub>trans</sub> = L / R</strong> &nbsp;&nbsp;|&nbsp;&nbsp; <strong>d<sub>prop</sub> = d / s</strong> &nbsp;&nbsp;|&nbsp;&nbsp; <strong>R<sub>user</sub> = R<sub>total</sub> / N</strong>
</div>
<ul>
  <li><strong>L</strong>: Kích thước gói tin hoặc tệp dữ liệu (<strong>bit</strong> — lưu ý <code>1 Byte = 8 bit</code>, <code>1 KB = 10<sup>3</sup> B</code> hoặc <code>2<sup>10</sup> B</code> tùy đề).</li>
  <li><strong>R</strong>: Tốc độ truyền của liên kết (<strong>bps</strong> — <code>1 kbps = 10<sup>3</sup> bps</code>, <code>1 Mbps = 10<sup>6</sup> bps</code>, <code>1 Gbps = 10<sup>9</sup> bps</code>).</li>
  <li><strong>d<sub>trans</sub></strong>: Độ trễ truyền tải (Transmission Delay — thời gian đẩy toàn bộ L bit lên đường truyền).</li>
  <li><strong>d<sub>prop</sub></strong>: Độ trễ lan truyền (Propagation Delay — thời gian tín hiệu đi hết quãng đường <code>d</code> với vận tốc lan truyền <code>s ≈ 2 × 10<sup>8</sup> m/s</code> trong cáp hoặc <code>3 × 10<sup>8</sup> m/s</code> trong không gian).</li>
  <li><strong>Chuyển mạch gói (Store-and-Forward) qua N chặng (N−1 Router):</strong> Truyền 1 gói kích thước <code>L</code> qua <code>N</code> liên kết cùng tốc độ <code>R</code> mất <code>T = N · (L / R)</code>. Nếu chia tệp thành <code>P</code> gói nhỏ (pipeline), thời gian truyền là <code>(N + P − 1) · (L<sub>gói</sub> / R)</code>.</li>
  <li><strong>Chia sẻ băng thông (Chuyển mạch kênh TDM/FDM):</strong> Liên kết tổng tốc độ <code>R<sub>total</sub></code> chia đều cho <code>N</code> người dùng đồng thời ⇒ mỗi người dùng được <code>R<sub>user</sub> = R<sub>total</sub> / N</code>.</li>
</ul>
<h4>Ví dụ</h4>
<p>Truyền tệp dung lượng <code>L = 640 KB</code> (<code>1 KB = 1000 B</code>) qua liên kết tốc độ <code>R = 2 Mbps</code>:</p>
<ul>
  <li>Đổi sang bit: <code>L = 640 × 1000 × 8 = 5.120.000 bit = 5,12 × 10<sup>6</sup> bit</code></li>
  <li>Thời gian truyền tải: <code>d<sub>trans</sub> = L / R = (5,12 × 10<sup>6</sup>) / (2 × 10<sup>6</sup>) = 2,56 giây</code></li>
</ul>
<div class="alt-method-box">
  <div class="alt-method-title">💡 Cách giải nhanh &amp; tránh bẫy đổi đơn vị Byte ↔ bit</div>
  <ul>
    <li><strong>Quy tắc nhân 8 trước khi chia:</strong> Đề cho tệp tính theo <code>MB / KB</code> còn tốc độ tính theo <code>Mbps / kbps</code> (chữ <code>B</code> hoa = Byte, chữ <code>b</code> thường = bit). Chỉ cần lấy <code>Dung lượng (MB) × 8 ÷ Tốc độ (Mbps) = Thời gian (giây)</code> — không cần đổi ra 10<sup>6</sup> vì cả tử và mẫu đều triệt tiêu!</li>
    <li><strong>Phân biệt nhanh:</strong> Tăng tốc độ mạng <code>R</code> chỉ giảm <code>d<sub>trans</sub></code>, <strong>không</strong> làm giảm <code>d<sub>prop</sub></code> (độ trễ lan truyền chỉ phụ thuộc chiều dài cáp <code>d</code> và vận tốc <code>s</code>).</li>
  </ul>
  <p class="alt-method-src">Nguồn đối chiếu: Kurose &amp; Ross — Computer Networking: A Top-Down Approach, Ch. 1 (Sec. 1.3–1.4); Forouzan — Data Communications and Networking, Ch. 3.</p>
</div>
</section>""",
        },
        {
            "id": "c16",
            "short": "16. TCP SEQ/ACK",
            "title": "16. Tính số thứ tự TCP (SEQ/ACK, 3-Way Handshake, Slow Start)",
            "page": 1,
            "html": """<section>
<div class="formula-box">
  <strong>ACK<sub>nhận</sub> = SEQ<sub>gửi</sub> + Length<sub>data</sub></strong> &nbsp;&nbsp;|&nbsp;&nbsp; <strong>SYN / FIN: +1</strong> &nbsp;&nbsp;|&nbsp;&nbsp; <strong>Slow Start: cwnd<sub>k</sub> = cwnd<sub>0</sub> × 2<sup>k</sup></strong>
</div>
<ul>
  <li><strong>Truyền dữ liệu thông thường:</strong> Khi bên gửi truyền một segment có số thứ tự <code>SEQ = x</code> và mang <code>L</code> byte dữ liệu, bên nhận phản hồi <code>ACK = x + L</code> (báo hiệu byte tiếp theo mong đợi). Segment kế tiếp của bên gửi sẽ bắt đầu từ <code>SEQ<sub>mới</sub> = x + L</code>.</li>
  <li><strong>Bắt tay 3 bước (3-Way Handshake) &amp; Đóng kết nối (FIN):</strong> Cờ <code>SYN</code> và <code>FIN</code> tuy không mang dữ liệu nhưng <strong>tiêu tốn 1 số thứ tự</strong>:
    <ul>
      <li>Bước 1 (Client → Server): <code>SYN = 1, SEQ = c</code></li>
      <li>Bước 2 (Server → Client): <code>SYN = 1, ACK = 1, SEQ = s, ACK_num = c + 1</code></li>
      <li>Bước 3 (Client → Server): <code>ACK = 1, SEQ = c + 1, ACK_num = s + 1</code></li>
    </ul>
  </li>
  <li><strong>Kiểm soát tắc nghẽn TCP Slow Start:</strong> Khởi đầu <code>cwnd = 1 MSS</code>. Sau mỗi <code>1 RTT</code> không mất gói, <code>cwnd</code> <strong>tăng gấp đôi</strong> (<code>1 → 2 → 4 → 8 → 16… MSS</code>) cho đến khi chạm ngưỡng <code>ssthresh</code>, sau đó chuyển sang <em>Congestion Avoidance</em> (tăng tuyến tính <code>+1 MSS / RTT</code>).</li>
</ul>
<h4>Ví dụ</h4>
<p>Host A gửi liên tiếp 2 segment tới Host B: segment 1 có <code>SEQ = 92</code> mang <code>8 byte</code>; segment 2 có <code>SEQ = 100</code> mang <code>20 byte</code>.</p>
<ul>
  <li>Sau khi nhận segment 1, Host B gửi lại <code>ACK = 92 + 8 = 100</code>.</li>
  <li>Sau khi nhận segment 2, Host B gửi lại <code>ACK = 100 + 20 = 120</code>.</li>
</ul>
<div class="alt-method-box">
  <div class="alt-method-title">💡 Mẹo kiểm tra nhanh bài toán TCP SEQ/ACK &amp; cwnd</div>
  <ul>
    <li><strong>Nhớ quy tắc "byte kế tiếp":</strong> Giá trị <code>ACK</code> luôn là <em>số thứ tự của byte đầu tiên chưa nhận được</em> (tức là <code>SEQ cuối + số byte dữ liệu</code>). Nếu chỉ có cờ <code>ACK</code> thuần (không dữ liệu, không SYN/FIN) thì <code>SEQ</code> <strong>không tăng</strong>.</li>
    <li><strong>Bẫy Slow Start:</strong> Khi mất gói do <em>Timeout</em>: đặt <code>ssthresh = cwnd / 2</code> và đưa <code>cwnd = 1 MSS</code>. Khi mất gói do <em>3 Duplicate ACKs</em> (TCP Reno): đặt <code>ssthresh = cwnd / 2</code> và <code>cwnd = ssthresh</code> (Fast Recovery).</li>
  </ul>
  <p class="alt-method-src">Nguồn đối chiếu: RFC 9293 (TCP, thay thế RFC 793); RFC 5681 (TCP Congestion Control); Kurose &amp; Ross, Ch. 3 (Sec. 3.5–3.7).</p>
</div>
</section>""",
        },
        {
            "id": "c17",
            "short": "17. Miền xung đột",
            "title": "17. Đếm Miền xung đột (Collision Domain) & Miền quảng bá (Broadcast Domain)",
            "page": 1,
            "html": """<section>
<div class="formula-box">
  <strong>Hub / Repeater:</strong> Không chia gì &nbsp;|&nbsp; <strong>Switch / Bridge:</strong> Chia <em>Collision</em> theo cổng &nbsp;|&nbsp; <strong>Router / VLAN:</strong> Chia cả <em>Collision</em> &amp; <em>Broadcast</em>
</div>
<div class="table-wrap"><table>
  <thead><tr><th>Thiết bị</th><th>Tầng OSI</th><th>Miền xung đột (Collision Domain)</th><th>Miền quảng bá (Broadcast Domain)</th></tr></thead>
  <tbody>
    <tr><td><strong>Hub / Repeater</strong></td><td>Tầng 1</td><td><strong>1 miền chung</strong> cho mọi cổng</td><td><strong>1 miền chung</strong> cho mọi cổng</td></tr>
    <tr><td><strong>Bridge / Switch (mặc định)</strong></td><td>Tầng 2</td><td><strong>Mỗi cổng đang nối</strong> là 1 miền riêng</td><td><strong>1 miền chung</strong> (chỉ chia nếu có <code>VLAN</code>)</td></tr>
    <tr><td><strong>Router</strong></td><td>Tầng 3</td><td><strong>Mỗi cổng đang nối</strong> là 1 miền riêng</td><td><strong>Mỗi cổng đang nối</strong> là 1 miền riêng</td></tr>
  </tbody>
</table></div>
<h4>Ví dụ</h4>
<p>Một Router nối ra 2 cổng: cổng 1 nối tới Switch có 4 máy tính; cổng 2 nối tới Hub có 3 máy tính.</p>
<ul>
  <li><strong>Miền quảng bá (Broadcast Domain):</strong> Router có 2 cổng đang hoạt động ⇒ <strong>2 miền quảng bá</strong> (Switch và Hub đều không chia miền quảng bá).</li>
  <li><strong>Miền xung đột (Collision Domain):</strong> Bên nhánh Switch có 1 liên kết Router–Switch + 4 liên kết Switch–PC = <strong>5 miền</strong>; bên nhánh Hub có 1 liên kết Router–Hub nối chung 3 PC = <strong>1 miền</strong>. Tổng cộng: <code>5 + 1 = 6</code> miền xung đột.</li>
</ul>
<div class="alt-method-box">
  <div class="alt-method-title">💡 Quy tắc tô màu đồ thị để đếm không bao giờ nhầm</div>
  <ul>
    <li><strong>Đếm Broadcast Domain:</strong> Xóa toàn bộ <strong>Router</strong> (và ranh giới <strong>VLAN</strong>) khỏi sơ đồ → đếm số cụm liên thông còn lại. Mỗi cụm là <strong>1 Broadcast Domain</strong>.</li>
    <li><strong>Đếm Collision Domain:</strong> Xóa toàn bộ <strong>Router, Switch và Bridge</strong> khỏi sơ đồ (giữ nguyên Hub/Repeater) → đếm số đoạn dây / cụm liên thông còn lại (tính cả đoạn nối trực tiếp giữa hai Switch hoặc Switch–Router). Mỗi đoạn/cụm là <strong>1 Collision Domain</strong>.</li>
  </ul>
  <p class="alt-method-src">Nguồn đối chiếu: Forouzan — Data Communications and Networking, Ch. 15; Cisco CCNA 200-301 Official Cert Guide, Vol. 1.</p>
</div>
</section>""",
        },
        {
            "id": "c18",
            "short": "18. Số hóa & 2ⁿ",
            "title": "18. Dung lượng số hóa ảnh & Số mức mã hóa (2ⁿ)",
            "page": 1,
            "html": """<section>
<div class="formula-box">
  <strong>Dung lượng ảnh = W × H × (b / 8)</strong> (Byte) &nbsp;&nbsp;|&nbsp;&nbsp; <strong>M = 2<sup>n</sup></strong> &nbsp;⇔&nbsp; <strong>n = ⌈log<sub>2</sub>(M)⌉</strong>
</div>
<ul>
  <li><strong>W × H</strong>: Độ phân giải ảnh (chiều rộng × chiều cao tính theo điểm ảnh — <code>pixel</code>).</li>
  <li><strong>b</strong>: Độ sâu màu (<code>bit/pixel</code>) — ví dụ ảnh màu 24-bit RGB dùng <code>3 byte/pixel</code> (mỗi kênh R, G, B chiếm 8 bit); ảnh xám 8-bit dùng <code>1 byte/pixel</code>.</li>
  <li><strong>M = 2<sup>n</sup></strong>: Với <code>n</code> bit mã hóa (hoặc <code>n</code> bit lượng tử hóa PCM), có thể biểu diễn tối đa <code>2<sup>n</sup></code> mức tín hiệu / giá trị / ký tự khác nhau. Ngược lại, để biểu diễn <code>M</code> trạng thái cần ít nhất <code>n = ⌈log<sub>2</sub>(M)⌉</code> bit.</li>
</ul>
<h4>Ví dụ</h4>
<p>Một bức ảnh không nén có độ phân giải <code>1024 × 768 pixel</code>, mỗi điểm ảnh dùng <code>3 byte</code> (24-bit màu):</p>
<ul>
  <li>Tổng số điểm ảnh: <code>1024 × 768 = 786.432 pixel</code></li>
  <li>Dung lượng ảnh: <code>786.432 × 3 = 2.359.296 Byte ≈ 2,25 MB</code> (chia <code>1024<sup>2</sup></code>) hoặc <code>≈ 2,36 MB</code> (chia <code>10<sup>6</sup></code>).</li>
</ul>
<div class="alt-method-box">
  <div class="alt-method-title">💡 Mẹo tính nhanh lũy thừa 2 &amp; đổi đơn vị nhị phân</div>
  <ul>
    <li><strong>Thuộc lòng các mốc 2<sup>n</sup>:</strong> <code>2<sup>7</sup> = 128</code> (ASCII 7-bit), <code>2<sup>8</sup> = 256</code> (1 Byte), <code>2<sup>10</sup> = 1024</code> (1 KiB), <code>2<sup>16</sup> = 65.536</code>, <code>2<sup>20</sup> ≈ 10<sup>6</sup></code> (1 MiB).</li>
    <li><strong>Bẫy đơn vị KB/MB:</strong> Nếu đề cho kích thước chia hết cho <code>1024</code> (như <code>1024 × 768</code>), hãy thử chia <code>1024</code> (ra số đẹp: <code>1024 × 768 × 3 / 1024<sup>2</sup> = 768 × 3 / 1024 = 2,25 MB</code>) và so với các đáp án trắc nghiệm.</li>
  </ul>
  <p class="alt-method-src">Nguồn đối chiếu: Forouzan — Data Communications and Networking, Ch. 4 (PCM / Digitization); Tanenbaum — Computer Networks, Ch. 2.</p>
</div>
</section>""",
        },
        {
            "id": "c19",
            "short": "19. IPv6 & Tiền tố",
            "title": "19. Rút gọn, Mở rộng & Tiền tố địa chỉ IPv6 (RFC 5952)",
            "page": 1,
            "html": """<section>
<div class="formula-box">
  <strong>IPv6 = 128 bit = 8 nhóm × 16 bit (4 chữ số Hex/nhóm)</strong> &nbsp;|&nbsp; <strong>Bỏ số 0 đầu</strong> &nbsp;|&nbsp; <strong>Dùng <code>::</code> tối đa 1 lần</strong>
</div>
<ul>
  <li><strong>Quy tắc 1 — Bỏ các số 0 đứng đầu (Leading Zeros) trong mỗi nhóm 4 ký tự hex:</strong> Ví dụ <code>0db8 → db8</code>, <code>0000 → 0</code>, <code>00a0 → a0</code> (tuyệt đối <strong>không</strong> bỏ số 0 ở cuối nhóm!).</li>
  <li><strong>Quy tắc 2 — Nén chuỗi nhóm 0 liên tiếp bằng <code>::</code>:</strong> Thay một chuỗi các nhóm toàn <code>0</code> liên tiếp bằng <code>::</code>. Chỉ được dùng <code>::</code> <strong>tối đa 1 lần</strong> trong toàn bộ địa chỉ để tránh nhập nhằng. Theo RFC 5952, ưu tiên nén chuỗi dài nhất (từ 2 nhóm trở lên); nếu bằng nhau thì nén chuỗi đầu tiên bên trái.</li>
  <li><strong>Mở rộng (Expand) IPv6:</strong> Đếm số nhóm hiện có <code>k</code> → thay <code>::</code> bằng <code>(8 − k)</code> nhóm <code>0000</code>, sau đó thêm số <code>0</code> vào đầu mỗi nhóm cho đủ 4 ký tự hex.</li>
  <li><strong>Tiền tố mạng (Prefix <code>/64</code>):</strong> 64 bit đầu = <strong>4 nhóm hex đầu tiên</strong> là phần mạng (Network Prefix); 64 bit sau = 4 nhóm hex cuối là Interface ID.</li>
</ul>
<h4>Ví dụ</h4>
<p>Rút gọn địa chỉ <code>2001:0db8:0000:0000:0000:ff00:0042:8329</code>:</p>
<ul>
  <li>Bước 1 (bỏ số 0 đầu mỗi nhóm): <code>2001:db8:0:0:0:ff00:42:8329</code></li>
  <li>Bước 2 (nén 3 nhóm <code>0</code> liên tiếp thành <code>::</code>): <code>2001:db8::ff00:42:8329</code></li>
  <li>Tiền tố <code>/64</code> của địa chỉ trên: <code>2001:db8::/64</code> (4 nhóm đầu là <code>2001:0db8:0000:0000</code>).</li>
</ul>
<div class="alt-method-box">
  <div class="alt-method-title">💡 Mẹo loại trừ nhanh trắc nghiệm IPv6</div>
  <ul>
    <li><strong>Loại ngay đáp án sai cú pháp:</strong> Bất kỳ lựa chọn nào có <strong>2 dấu <code>::</code></strong> (ví dụ <code>2001::db8::1</code>), có ký tự ngoài <code>0–9, a–f</code>, có nhóm dài hơn 4 ký tự, hoặc có nhiều hơn 8 nhóm đều <strong>sai chắc chắn</strong>.</li>
    <li><strong>Kiểm tra số 0 cuối nhóm:</strong> <code>0040</code> rút gọn thành <code>40</code> (không phải <code>4</code>); <code>0000</code> rút gọn thành <code>0</code>.</li>
  </ul>
  <p class="alt-method-src">Nguồn đối chiếu: RFC 4291 (IPv6 Addressing Architecture); RFC 5952 (A Recommendation for IPv6 Address Text Representation).</p>
</div>
</section>""",
        },
    ]

    out = {
        "pdf": "Tính Toán.pdf",
        "title": "Công Thức & Tính Toán",
        "topics": topics,
    }
    out_path = os.path.join(DATA_DIR, "study-calc.json")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)
    return out


# ---------------------------------------------------------------------------
# 4. Build data/question-tags.json from data/exams.json
# ---------------------------------------------------------------------------

# Calc topic regexes (matched against lowercased question + explanation + options)
CALC_TOPIC_RULES = [
    ("c1", [
        r"\btần số\b", r"\bchu kỳ\b", r"\bbước sóng\b", r"\bfrequency\b", r"\bwavelength\b",
        r"\bf\s*=\s*1/t", r"\b\d+\s*(?:khz|mhz|ghz|hz|ns|ms|μs|us)\b",
    ]),
    ("c2", [
        r"\bbăng thông\b", r"\bbandwidth\b", r"\btần số biên\b", r"\bf2\s*[-−]\s*f1",
    ]),
    ("c3", [
        r"\bsuy hao\b", r"\battenuation\b", r"\bdecibel\b", r"\b\d+\s*db\b", r"\b10\s*log",
    ]),
    ("c4", [
        r"\bbaud\b", r"\bbit\s*rate\b", r"\bdata\s*rate\b", r"\btốc độ bit\b",
        r"\btốc độ truyền\b", r"\bmức tín hiệu\b", r"\b\d+\s*(?:bps|kbps|mbps|gbps)\b",
    ]),
    ("c5", [
        r"\bparity\b", r"\bchẵn lẻ\b", r"\bbit chẵn\b", r"\bbit lẻ\b", r"\bkiểm tra chẵn\b",
    ]),
    ("c6", [
        r"\blrc\b", r"\blongitudinal\b", r"\bkiểm tra dọc\b", r"\bchecksum\b",
    ]),
    ("c7", [
        r"\bstuffing\b", r"\bnhồi bit\b", r"\bnhồi byte\b", r"\bchèn bit\b", r"\bchèn byte\b",
        r"\b01111110\b", r"\bflag\b.*\besc\b",
    ]),
    ("c8", [
        r"\bcrc\b", r"\bđa thức sinh\b", r"\bmodulo\s*2\b", r"\bfcs\b", r"\bhamming\b",
        r"\bx\^\d+",
    ]),
    ("c9", [
        r"\bnyquist\b", r"\bshannon\b", r"\bs/n\b", r"\bsnr\b", r"\bdung lượng kênh\b",
        r"\bkênh không nhiễu\b", r"\bkênh có nhiễu\b",
    ]),
    ("c10", [
        r"\bcsma/cd\b", r"\bbackoff\b", r"\bva chạm\b", r"\bcollision\b", r"\bbit-time\b",
        r"\bslot\s*time\b", r"\baloha\b",
    ]),
    ("c11", [
        r"\berlang\b", r"\btraffic\b", r"\blưu lượng\b", r"\bcuộc gọi\b",
    ]),
    ("c12", [
        r"\bgo-back-n\b", r"\bselective repeat\b", r"\bcửa sổ trượt\b", r"\bsliding window\b",
        r"\bstop-and-wait\b", r"\bstop and wait\b", r"\bsequence number\b", r"\bsố thứ tự\b",
        r"\bkích thước cửa sổ\b", r"\bwindow size\b",
    ]),
    ("c13", [
        r"\bsubnet\b", r"\bnetmask\b", r"\bsubnet mask\b", r"\bmặt nạ mạng\b", r"\bchia mạng con\b",
        r"\bcidr\b", r"\bbroadcast\b", r"\bnetwork id\b", r"\bđịa chỉ mạng\b",
        r"\b\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}(?:/\d{1,2})?\b", r"\bipv4\b", r"\bipv6\b",
        r"\blớp\s+[abcde]\b", r"\bclass\s+[abcde]\b",
    ]),
    ("c14", [
        r"\bosi\b", r"\bencapsulation\b", r"\bpdu\b", r"\bsdu\b", r"\bsap\b",
    ]),
]

# Theory chapter regexes (ch1-ch8)
THEORY_TOPIC_RULES = [
    ("ch1", [
        r"\bchuyển mạch kênh\b", r"\bchuyển mạch gói\b", r"\bcircuit\s*switch", r"\bpacket\s*switch",
        r"\bstore-and-forward\b", r"\bmạng lõi\b", r"\bnetwork core\b", r"\bnetwork edge\b",
        r"\baccess network\b", r"\bmorse\b", r"\bmainframe\b", r"\bkhái niệm mạng\b",
        r"\blợi ích.*mạng\b", r"\bclient-server\b", r"\bpeer-to-peer\b", r"\bp2p\b",
        r"\btopo\b", r"\btopology\b", r"\bhình sao\b", r"\bstar\b", r"\bring\b", r"\bbus\b", r"\bmesh\b",
    ]),
    ("ch2", [
        r"\bosi\b", r"\b7 tầng\b", r"\bmô hình tham chiếu\b", r"\btcp/ip\b",
        r"\bpan\b", r"\blan\b", r"\bman\b", r"\bwan\b", r"\bbroadcast network\b", r"\bpoint-to-point\b",
        r"\bpdu\b", r"\bsdu\b", r"\bsap\b", r"\bhàm nguyên thủy\b", r"\bprimitive\b",
        r"\bhướng kết nối\b", r"\bkhông kết nối\b", r"\bconnection-oriented\b", r"\bconnectionless\b",
        r"\btầng phiên\b", r"\bsession layer\b", r"\btầng trình diễn\b", r"\bpresentation layer\b",
        r"\bencapsulation\b", r"\bđóng gói\b",
    ]),
    ("ch3", [
        r"\btầng vật lý\b", r"\bphysical layer\b", r"\btín hiệu\b", r"\bsignal\b",
        r"\bmã hóa\b", r"\bnrz\b", r"\bmanchester\b", r"\bami\b", r"\bđiều chế\b",
        r"\bask\b", r"\bfsk\b", r"\bpsk\b", r"\bqam\b", r"\bcáp đồng trục\b", r"\bcáp xoắn\b",
        r"\bcáp quang\b", r"\bfiber\b", r"\bcoaxial\b", r"\btwisted pair\b", r"\butp\b", r"\bstp\b",
        r"\bnyquist\b", r"\bshannon\b", r"\bbaud\b", r"\bsuy hao\b", r"\bbăng thông\b",
        r"\btần số\b", r"\bbước sóng\b", r"\bhub\b", r"\brepeater\b", r"\bfdm\b", r"\btdm\b", r"\bwdm\b",
    ]),
    ("ch4", [
        r"\btầng liên kết\b", r"\bdata link\b", r"\bđóng khung\b", r"\bframing\b",
        r"\bstuffing\b", r"\bnhồi bit\b", r"\bnhồi byte\b", r"\bparity\b", r"\blrc\b", r"\bcrc\b",
        r"\bhamming\b", r"\bphát hiện lỗi\b", r"\bsửa lỗi\b", r"\bđiều khiển luồng\b", r"\bflow control\b",
        r"\bcửa sổ trượt\b", r"\bsliding window\b", r"\bgo-back-n\b", r"\bselective repeat\b",
        r"\bstop-and-wait\b", r"\bhdlc\b", r"\bppp\b", r"\bframe\b", r"\bkhung\b",
    ]),
    ("ch5", [
        r"\bmac\b", r"\bllc\b", r"\bieee\s*802\b", r"\b802\.3\b", r"\b802\.11\b", r"\b802\.15\b",
        r"\bethernet\b", r"\bcsma/cd\b", r"\bcsma/ca\b", r"\baloha\b", r"\btoken ring\b",
        r"\btoken bus\b", r"\bpolling\b", r"\bfdma\b", r"\btdma\b", r"\bcdma\b",
        r"\bđa truy cập\b", r"\bmultiple access\b", r"\bđịa chỉ vật lý\b", r"\bswitch\b", r"\bbridge\b",
        r"\bwireless\b", r"\bwi-?fi\b", r"\bvlan\b", r"\bstp\b", r"\bspanning tree\b",
    ]),
    ("ch6", [
        r"\btầng mạng\b", r"\bnetwork layer\b", r"\bđịnh tuyến\b", r"\brouting\b", r"\brouter\b",
        r"\bbộ định tuyến\b", r"\bforwarding\b", r"\bchuyển tiếp\b", r"\bdijkstra\b", r"\bbellman\b",
        r"\blink-?state\b", r"\bdistance-?vector\b", r"\bospf\b", r"\brip\b", r"\bbgp\b",
        r"\bipv4\b", r"\bipv6\b", r"\bsubnet\b", r"\bnetmask\b", r"\bcidr\b", r"\bnat\b",
        r"\bicmp\b", r"\barp\b", r"\brarp\b", r"\bdhcp\b", r"\bdatagram\b", r"\bvirtual circuit\b",
        r"\b\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}\b", r"\bttl\b", r"\bphân mảnh\b", r"\bfragmentation\b",
    ]),
    ("ch7", [
        r"\btầng vận chuyển\b", r"\btầng giao vận\b", r"\btransport layer\b",
        r"\btcp\b", r"\budp\b", r"\bport\b", r"\bcổng\b", r"\bsocket\b", r"\btsap\b",
        r"\bbắt tay 3 bước\b", r"\bthree-way handshake\b", r"\b3-way\b", r"\bsyn\b", r"\bfin\b",
        r"\bkiểm soát tắc nghẽn\b", r"\bcongestion\b", r"\bslow start\b", r"\baimd\b",
        r"\bdồn kênh\b", r"\bphân kênh\b", r"\bmultiplexing\b", r"\bdemultiplexing\b",
        r"\bsegment\b",
    ]),
    ("ch8", [
        r"\btầng ứng dụng\b", r"\bapplication layer\b", r"\bdns\b", r"\btên miền\b", r"\bdomain name\b",
        r"\bhttp\b", r"\bhttps\b", r"\bweb\b", r"\burl\b", r"\bcookie\b", r"\bproxy\b",
        r"\bsmtp\b", r"\bpop3\b", r"\bimap\b", r"\bemail\b", r"\bthư điện tử\b",
        r"\bftp\b", r"\btruyền tệp\b", r"\btelnet\b", r"\bssh\b", r"\bsnmp\b",
    ]),
    ("ch9", [
        r"\bospf\b", r"\bospfv2\b", r"\blsa\b", r"\blsdb\b", r"\bspf\b",
        r"\bdr/bdr\b", r"\bdesignated router\b", r"\barea\s*0\b",
        r"\bdead interval\b", r"\bhello interval\b", r"\bdbd\b", r"\blsr\b", r"\blsu\b", r"\blsack\b",
        r"\b802\.11[a-z]*\b", r"\bwi-?fi\b", r"\bwlan\b", r"\bwireless\b", r"\bkhông dây\b",
        r"\bcapwap\b", r"\bwlc\b", r"\blightweight ap\b", r"\bautonomous ap\b", r"\baccess point\b",
        r"\bssid\b", r"\bbssid\b", r"\bbss\b", r"\bess\b",
        r"\bwep\b", r"\bwpa2?\b", r"\bwpa3\b", r"\btkip\b", r"\b802\.1x\b", r"\beap\b",
    ]),
]

# Strong indicators that a question is a calculation / numerical problem
CALC_SIGNAL_PATTERNS = [
    r"\btính\b", r"\bbao nhiêu\b", r"\bkết quả\b", r"\bgiá trị\b", r"\bchuyển đổi\b",
    r"\bnhị phân\b", r"\bthập phân\b", r"\bthập lục phân\b", r"\bhex\b",
    r"\bsubnet\b", r"\bnetmask\b", r"\bsubnet mask\b", r"\bchia mạng con\b", r"\bcidr\b",
    r"\bnetwork id\b", r"\bđịa chỉ mạng\b", r"\bđịa chỉ broadcast\b", r"\bsố host\b",
    r"\b\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}/\d{1,2}\b",
    r"\bcrc\b", r"\bđa thức sinh\b", r"\bparity\b", r"\blrc\b", r"\bhamming\b",
    r"\bstuffing\b", r"\bnhồi bit\b", r"\bnhồi byte\b",
    r"\bnyquist\b", r"\bshannon\b", r"\bbaud\b", r"\berlang\b",
    r"\bbackoff\b", r"\bbit-time\b",
    r"\b\d+\s*(?:bps|kbps|mbps|gbps|hz|khz|mhz|ghz|db|byte|bytes|bit|bits|ms|ns|μs|km)\b",
    r"\b[01]{6,}\b",
    r"\b2\^\d+\b",
]


def match_rules(text: str, rules):
    matched = []
    for tid, patterns in rules:
        for pat in patterns:
            if re.search(pat, text, re.IGNORECASE):
                matched.append(tid)
                break
    return matched


def build_question_tags():
    exams_path = os.path.join(DATA_DIR, "exams.json")
    data = json.load(open(exams_path, encoding="utf-8"))

    by_id = {}
    seen_dup_labels = set()

    for ex in data["exams"]:
        prefix = ex["title"].split(" (")[0].split(" –")[0]
        for q in ex["questions"]:
            qid = q["id"]
            label = f"{prefix} - Câu {q['num']}"

            # Deduplication: keep first occurrence, skip subsequent ones
            if label in seen_dup_labels:
                dedup_skip = True
            else:
                dedup_skip = False
                for dup in q.get("duplicates", []):
                    seen_dup_labels.add(dup)

            has_image_options = bool(q.get("optionsInImage"))

            # Build searchable text
            parts = [q.get("question", ""), q.get("explanation", ""), q.get("answerText", "")]
            if q.get("options"):
                parts.extend(q["options"])
            full_text = " ".join(p for p in parts if p).lower()
            q_only = q.get("question", "").lower()

            theory_topics = match_rules(full_text, THEORY_TOPIC_RULES)
            calc_topics = match_rules(full_text, CALC_TOPIC_RULES)

            # Determine category: calc vs theory
            calc_hits = sum(1 for pat in CALC_SIGNAL_PATTERNS if re.search(pat, q_only, re.IGNORECASE))
            full_calc_hits = sum(1 for pat in CALC_SIGNAL_PATTERNS if re.search(pat, full_text, re.IGNORECASE))
            # Also check if options themselves are numbers/IPs/bitstrings
            opts = q.get("options") or []
            numeric_opts = sum(
                1 for o in opts
                if re.search(r"^\s*(?:[01]{4,}|\d+(?:[.,]\d+)?\s*(?:bps|kbps|mbps|gbps|hz|khz|mhz|db|bit|bits|byte|bytes|s|ms|ns|m|km|baud|erlang|host|mạng|tầng|lớp)?|\d{1,3}(?:\.\d{1,3}){3}(?:/\d{1,2})?)\s*$", o.strip(), re.IGNORECASE)
            )
            has_core_calc_topic = any(c in calc_topics for c in ("c1", "c2", "c3", "c4", "c5", "c6", "c7", "c8", "c9", "c10", "c11", "c12", "c13"))
            is_calc = (
                calc_hits >= 1
                or (full_calc_hits >= 2 and has_core_calc_topic)
                or (numeric_opts >= 2 and has_core_calc_topic)
            )

            category = "calc" if is_calc else "theory"

            # Ensure every question has at least one theoryTopic if possible
            if not theory_topics:
                if any(c in calc_topics for c in ("c1", "c2", "c3", "c4", "c9")):
                    theory_topics = ["ch3"]
                elif any(c in calc_topics for c in ("c5", "c6", "c7", "c8", "c12")):
                    theory_topics = ["ch4"]
                elif "c10" in calc_topics:
                    theory_topics = ["ch5"]
                elif "c13" in calc_topics:
                    theory_topics = ["ch6"]
                else:
                    theory_topics = ["ch1"]

            by_id[qid] = {
                "category": category,
                "theoryTopics": theory_topics,
                "calcTopics": calc_topics,
                "dedupSkip": dedup_skip,
                "hasImageOptions": has_image_options,
            }

    out = {"byId": by_id}
    out_path = os.path.join(DATA_DIR, "question-tags.json")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)
    return out


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    if "--theory-only" in sys.argv[1:]:
        theory = build_study_theory()
        raw = open(os.path.join(DATA_DIR, "study-theory.json"), encoding="utf-8").read()
        if "\ufffd" in raw:
            print("ERROR: U+FFFD found in study-theory.json!", file=sys.stderr)
            sys.exit(1)
        print(f"study-theory.json: {len(theory['topics'])} topics (theory-only)")
        for t in theory["topics"]:
            print(f"  - {t['id']} ({t['short']}): {t['title']} [page={t['page']}, {len(t['html'])} chars]")
        print("Zero U+FFFD replacement characters in study-theory.json.")
        return

    theory = build_study_theory()
    calc = build_study_calc()
    build_question_tags()
    # Gán lại chương (mỗi câu 1 chương) và đánh dấu câu trùng bằng script riêng,
    # để chạy lại file này không trả về cách gắn nhãn cũ.
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import build_question_tags as bqt
    bqt.main()
    tags = json.load(open(os.path.join(DATA_DIR, "question-tags.json"), encoding="utf-8"))

    # Print verification summary
    print(f"study-theory.json: {len(theory['topics'])} topics")
    for t in theory["topics"]:
        print(f"  - {t['id']} ({t['short']}): {t['title']} [{len(t['html'])} chars]")

    print(f"\nstudy-calc.json: {len(calc['topics'])} topics")
    for t in calc["topics"]:
        print(f"  - {t['id']} ({t['short']}): {t['title']} [{len(t['html'])} chars]")

    by_id = tags["byId"]
    total = len(by_id)
    calc_cnt = sum(1 for v in by_id.values() if v["category"] == "calc")
    theory_cnt = total - calc_cnt
    dedup_cnt = sum(1 for v in by_id.values() if v["dedupSkip"])
    img_opt_cnt = sum(1 for v in by_id.values() if v["hasImageOptions"])

    print(f"\nquestion-tags.json: {total} questions")
    print(f"  category: theory={theory_cnt}, calc={calc_cnt}")
    print(f"  dedupSkip={dedup_cnt}, unique={total - dedup_cnt}, hasImageOptions={img_opt_cnt}")

    print("\n  theoryTopics distribution:")
    for t in theory["topics"]:
        tid = t["id"]
        cnt = sum(1 for v in by_id.values() if tid in v["theoryTopics"])
        uniq = sum(1 for v in by_id.values() if tid in v["theoryTopics"] and not v["dedupSkip"])
        print(f"    {tid}: {cnt} total ({uniq} unique)")

    print("\n  calcTopics distribution:")
    for t in calc["topics"]:
        cid = t["id"]
        cnt = sum(1 for v in by_id.values() if cid in v["calcTopics"])
        uniq = sum(1 for v in by_id.values() if cid in v["calcTopics"] and not v["dedupSkip"])
        print(f"    {cid}: {cnt} total ({uniq} unique)")

    # Check for any U+FFFD in all 3 generated files
    for fname in ("study-theory.json", "study-calc.json", "question-tags.json"):
        raw = open(os.path.join(DATA_DIR, fname), encoding="utf-8").read()
        if "\ufffd" in raw:
            print(f"ERROR: U+FFFD found in {fname}!", file=sys.stderr)
            sys.exit(1)
    print("\nZero U+FFFD replacement characters in all 3 JSON files.")


if __name__ == "__main__":
    main()
