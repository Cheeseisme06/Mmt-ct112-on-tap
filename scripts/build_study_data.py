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
    out = ['<div class="table-wrap"><table><thead><tr>']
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
            html_parts.append(parse_layout_table(tbl_lines))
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
        chapter_html = render_chapter_html(lines[body_start:end_idx])
        topics.append({
            "id": cid,
            "short": short,
            "title": title,
            "page": line_pages[start_idx],
            "html": chapter_html,
        })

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
<div class="formula-box">
  <strong>Network ID = IP AND Netmask</strong><br>
  <strong>Số mạng con = 2<sup>m</sup></strong> &nbsp;|&nbsp; <strong>Số host khả dụng / subnet = 2<sup>h</sup> − 2</strong> &nbsp;(m + h = số bit phần Host ban đầu)
</div>
<h4>Mẹo tính nhanh Netmask &amp; Network ID</h4>
<ul>
  <li>Octet nào có Netmask là <code>255</code> → khi AND với IP thì giữ nguyên octet đó của IP.</li>
  <li>Octet nào có Netmask là <code>0</code> → khi AND với IP thì octet đó bằng <code>0</code>.</li>
  <li><strong>Chuyển Netmask nhị phân sang thập phân:</strong> Nhóm theo từng 8 bit (octet), ví dụ <code>/24</code> = <code>255.255.255.0</code>, <code>/26</code> = <code>255.255.255.192</code>.</li>
  <li><strong>Địa chỉ Broadcast:</strong> Giữ nguyên phần Network, đặt tất cả các bit phần Host bằng <code>1</code>.</li>
  <li><strong>Tìm mạng chung (Supernetting / Route Aggregation):</strong> Chuyển danh sách IP sang nhị phân, tìm tiền tố chung dài nhất (longest common prefix).</li>
</ul>
<div class="tip-box"><strong>Lưu ý:</strong> Địa chỉ đầu tiên của subnet là <strong>Network ID</strong>, địa chỉ cuối cùng là <strong>Broadcast</strong> — cả hai không gán cho host nên phải trừ 2.</div>
<div class="alt-method-box">
  <div class="alt-method-title">💡 Cách giải khác dễ hiểu &amp; mẹo kiểm tra nhanh (Phương pháp Block Size / Magic Number)</div>
  <ol>
    <li><strong>Tìm octet "nhạy cảm" (interesting octet):</strong> Là octet đầu tiên của Netmask khác <code>255</code> (ví dụ <code>/26 = 255.255.255.192</code> → octet thứ 4 là <code>192</code>).</li>
    <li><strong>Tính bước nhảy (Block Size):</strong> <code>B = 256 − giá_trị_mask_octet</code>. Với <code>192</code>: <code>B = 256 − 192 = 64</code>.</li>
    <li><strong>Liệt kê các subnet bằng bội số của <code>B</code>:</strong> <code>0, 64, 128, 192</code>. Ví dụ IP <code>192.168.1.135/26</code> nằm trong khoảng <code>[128, 191]</code> ⇒ <strong>Network ID</strong> = <code>.128</code>, <strong>Broadcast</strong> = <code>.191</code> (số kế tiếp trừ 1), <strong>Host khả dụng</strong> = <code>.129 – .190</code>. Không cần đổi sang nhị phân!</li>
    <li><strong>⚠️ Bẫy hay gặp &amp; ngoại lệ chuẩn RFC:</strong> Công thức <code>2<sup>h</sup> − 2</code> áp dụng cho <code>/0</code> đến <code>/30</code>. Riêng <code>/31</code> (RFC 3021, liên kết point-to-point) dùng được cả <strong>2</strong> địa chỉ; <code>/32</code> (RFC 4632, host route) đại diện cho <strong>1</strong> host duy nhất.</li>
  </ol>
  <p class="alt-method-src">Nguồn đối chiếu: RFC 4632 (CIDR), RFC 3021 (/31 Point-to-Point); Kurose &amp; Ross — Ch. 4.</p>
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
