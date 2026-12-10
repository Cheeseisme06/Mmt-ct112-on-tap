#!/usr/bin/env python3
"""Gán chương lý thuyết (theoryTopics) và đánh dấu câu trùng (dedupSkip)
cho data/question-tags.json.

Chương trên trang (ch1..ch9) khớp tab "Bài học":
  ch1 Tổng quan (EN-1) · ch2 Thành phần mạng + OSI (EN-2, EN-3) · ch3 Vật lý (EN-4)
  ch4 Liên kết dữ liệu (EN-5) · ch5 MAC/LAN (EN-6) · ch6 Tầng mạng (EN-7, IPv6)
  ch7 Vận chuyển (EN-8) · ch8 Ứng dụng (EN-9) · ch9 OSPF & Mạng không dây (CCNA)

Mỗi câu chỉ thuộc MỘT chương: chấm điểm từ khóa (thân câu x3, đáp án đúng x2,
các lựa chọn x1, giải thích x1) rồi lấy chương điểm cao nhất. Các câu đã đối
chiếu tay với slide nằm trong data/chapter-overrides.json.

Câu trùng: gom các câu có thân câu gần giống và cùng đáp án (bỏ qua lỗi chính
tả/dấu), cộng thêm liên kết `duplicates` có sẵn nếu đáp án khớp. Mỗi nhóm giữ
1 câu (ưu tiên trắc nghiệm, đề gốc sạch, có giải thích); các câu còn lại
dedupSkip=true nên không lặp lại trong phần ôn theo chương. Tab Đề thi vẫn đủ.

Chỉ đổi theoryTopics, dedupSkip, category, calcTopics, inSlides và slideScope; hasImageOptions giữ nguyên.
Chạy: python3 scripts/build_question_tags.py
"""
import collections, difflib, json, os, re, unicodedata

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")

# ---------------------------------------------------------------- phân loại tính toán (c1..c19)
# Các câu thuần lý thuyết dễ bị dính từ khóa tính toán -> loại trừ về theory.
PURE_THEORY_CALC_EXCLUDE = re.compile(
    r"(?:"
    r"mã hóa đường truyền|line cod|băng tần\s+(?:ism|wi-?fi|2\.4|5\s*ghz)|"
    r"khoảng cách tối đa.*10gbase|10gbase-t.*khoảng cách|"
    r"khả năng phát hiện lỗi của.*parity|(?:parity|kiểm tra ch[ẵẳ]n l[ẽẻ]).*(?:khắc phục|sửa) được bao nhiêu %|parity.*chỉnh sửa|"
    r"nhược điểm của rip|ripv2.*metric|ospfv2.*cost.*dựa trên|"
    r"công thức (?:nyquist|shannon) (?:là|nào)|định lý (?:nyquist|shannon) (?:phát biểu|nào)|"
    r"cáp quang.*(?:phản xạ|vật lý|nguyên lý)|"
    r"baud là gì|định nghĩa.*baud|giao thức.*nghĩa là gì|"
    r"tại sao.*(?:/30|point-to-point)|"
    r"checksum.*udp.*dài bao nhiêu|chiều dài.*checksum|"
    r"liệt kê.*mã phát hiện lỗi|phương pháp phát hiện lỗi.*tầng liên kết|"
    r"trailer.*fcs.*tầng nào|tầng nào.*trailer|"
    r"kích thước.*payload.*ethernet.*(?:tối thiểu|tối đa)|"
    r"thứ tự đóng gói.*osi|encapsulation.*thứ tự|"
    r"hdlc.*phương pháp định khung|hdlc.*sử dụng (?:bao nhiêu|mấy) (?:loại )?khung|byte.*(?:sof|sfd|bắt đầu khung).*ethernet|"
    r"không phải.*phương pháp định khung|"
    r"thời gian chờ có giới hạn|tối đa bao nhiêu máy.*truyền đồng thời.*bus|"
    r"hdlc.*trường.*số thứ tự.*bao nhiêu bit|ý nghĩa.*sequence number.*tcp|"
    r"kênh quảng bá là gì|dhcp.*cung cấp.*tham số|địa chỉ mac.*bao nhiêu bit|"
    r"cạn kiệt.*ipv4|ipv4.*bao nhiêu bit|ipv6.*bao nhiêu bit|chiều dài.*địa chỉ ip|"
    r"phương pháp.*môi trường truyền dùng chung|phân kênh.*port.*tình huống|"
    r"traceroute.*trường nào|khai thác trường nào.*ipv4|"
    r"cổng mặc định|default port|port của (?:smtp|pop3|http|https|ftp|dns|ssh|telnet|imap)"
    r")",
    re.I,
)

# Dấu hiệu câu thực sự yêu cầu tính toán / đếm / chuyển đổi / xác định giá trị
HAS_CALC_ACTION = re.compile(
    r"(?:"
    r"\btính\b(?!\s+chất\b)|\bbao nhiêu\b|\bbao lâu\b|\bkết quả\b|\bgiá trị\b|\bxác định\b|"
    r"\bchuyển đổi\b|\bđổi\b|\brút gọn\b|\bbung\b|\bmở rộng\b|\bnhồi\b|\bchèn\b|"
    r"\bchia mạng\b|\bsubnet\b|\bnetmask\b|\bmặt nạ\b|\bcidr\b|\bnetwork id\b|"
    r"\bđịa chỉ mạng\b|\bđịa chỉ broadcast\b|\bsố host\b|\bsố máy\b|\bnhị phân\b|"
    r"\bthập phân\b|\bthập lục phân\b|\bđa thức\b|\bcrc\b|\bparity\b|\blrc\b|\bhamming\b|"
    r"\bnyquist\b|\bshannon\b|\bbaud\b|\bbackoff\b|\bslow start\b|\bcwnd\b|"
    r"\bseq\s*=|\back\s*=|\bsequence number\s*=|\backnowledg|\bmiền đụng độ\b|\bcollision domain\b|\bbroadcast domain\b|"
    r"\bsố hóa\b|\bpixel\b|\bđiểm ảnh\b|\b[01]{6,}\b|\b2\^\d+\b|"
    r"địa chỉ ipv6 nào|chia mạng con.*ipv6|đường truyền có tốc độ.*người dùng|"
    r"với đoạn dữ liệu gốc như bên dưới|đoạn dữ liệu chuyển lên kênh truyền|"
    r"\b\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}(?:/\d{1,2})?\b|"
    r"[0-9a-f]{1,4}::|::[0-9a-f]{1,4}|(?:[0-9a-f]{1,4}:){3,}[0-9a-f]{1,4}"
    r")",
    re.I,
)

# Quy tắc gán ĐÚNG 1 chủ đề calcTopics (ưu tiên từ cụ thể -> tổng quát)
CALC_SPECIFIC_RULES = [
    # c19: IPv6 compression/expansion/prefix/addressing
    ("c19", re.compile(
        r"(?:ipv6|[0-9a-f]{1,4}::|::[0-9a-f]{1,4}|(?:[0-9a-f]{1,4}:){3,}[0-9a-f]{1,4})",
        re.I,
    )),
    # c17: Collision Domain & Broadcast Domain counting
    ("c17", re.compile(
        r"(?:miền đụng độ|miền xung đột|collision domain|miền quảng bá|broadcast domain)",
        re.I,
    )),
    # c15: Transmission delay L/R & file transfer time & shared link bandwidth (before c16 so "[TCP - Trễ truyền]" -> c15)
    ("c15", re.compile(
        r"(?:bao nhiêu giây.*(?:gởi|gửi|truyền)|mất thời gian bao lâu|trễ truyền|transmission delay|"
        r"tập tin có dung lượng|gửi một gói tin có kích thước|đường truyền có tốc độ.*người dùng)",
        re.I,
    )),
    # c16: TCP SEQ/ACK, 3-way handshake, Slow Start
    ("c16", re.compile(
        r"(?:\btcp\b.*(?:seq|ack|sequence|bắt tay|slow start|cwnd|giá trị|segment|trao đổi dữ liệu|gửi.*byte)|"
        r"(?:slow start|cwnd|acksyn|\bseq\s*=.*\back\s*=))",
        re.I,
    )),
    # c18: Image digitization & 2^n encoding levels
    ("c18", re.compile(
        r"(?:ảnh màu|điểm ảnh|\bpixel\b|số hóa ảnh|số hoá ảnh|mẫu tín hiệu khác nhau|mang\s+0?\d+\s+bit dữ liệu)",
        re.I,
    )),
    # c9: Nyquist & Shannon (priority over c1/c2/c3/c4)
    ("c9", re.compile(
        r"(?:\bnyquist\b|\bshannon\b|khả năng của một kênh truyền|kênh truyền không nhiễu|kênh truyền có nhiễu|dung lượng kênh|\bs/n\b|\bsnr\b)",
        re.I,
    )),
    # c8: CRC & Hamming
    ("c8", re.compile(
        r"(?:\bcrc\b|cycle redundancy check|cyclic redundancy check|phần dư tuần hoàn|đa thức sinh|modulo\s*2|\bhamming\b|\bx\^\d+)",
        re.I,
    )),
    # c7: Bit/Byte Stuffing & Character Count framing
    ("c7", re.compile(
        r"(?:\bstuffing\b|nhồi bit|nhồi byte|chèn bit|chèn byte|định khung đếm ký tự|\b01111110\b|\bflag\b.*\besc\b|đoạn dữ liệu gốc.*kênh truyền)",
        re.I,
    )),
    # c6: LRC / Checksum
    ("c6", re.compile(
        r"(?:\blrc\b|longitudinal|kiểm tra dọc|\bchecksum\b)",
        re.I,
    )),
    # c5: Parity
    ("c5", re.compile(
        r"(?:\bparity\b|bit chẵn lẻ|bit chẵn|bit lẻ|kiểm tra chẵn|chẵn lẻ)",
        re.I,
    )),
    # c12: Go-Back-N / Selective Repeat / Stop-and-Wait / HDLC sliding window
    ("c12", re.compile(
        r"(?:go-back-n|selective repeat|cửa sổ trượt|sliding window|stop-and-wait|stop and wait|"
        r"\bhdlc\b.*(?:kịch bản|trao đổi|x,\s*y|giá trị|cửa sổ|khung)|kích thước cửa sổ|window size)",
        re.I,
    )),
    # c10: CSMA/CD / Backoff / Slot time / ALOHA
    ("c10", re.compile(
        r"(?:csma/cd|\bbackoff\b|bit-time|slot\s*time|\baloha\b|kích thước khung tối thiểu.*(?:ethernet|csma))",
        re.I,
    )),
    # c11: Traffic / Erlang
    ("c11", re.compile(
        r"(?:\berlang\b|\btraffic\b|lưu lượng.*cuộc gọi)",
        re.I,
    )),
    # c3: Attenuation / Decibel
    ("c3", re.compile(
        r"(?:\bsuy hao\b|\battenuation\b|\bdecibel\b|\b\d+\s*db\b|10\s*log)",
        re.I,
    )),
    # c13: IPv4 & Subnetting & Binary/Decimal conversion
    ("c13", re.compile(
        r"(?:\bsubnet\b|\bnetmask\b|mặt nạ mạng|chia mạng con|\bcidr\b|network id|địa chỉ mạng|"
        r"địa chỉ broadcast|số host|số máy|\b\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}(?:/\d{1,2})?\b|"
        r"lớp\s+[abcde]\b|class\s+[abcde]\b|nhị phân.*thập phân|thập phân.*nhị phân)",
        re.I,
    )),
    # c4: Baud & Bit rate
    ("c4", re.compile(
        r"(?:\bbaud\b|bit\s*rate|data\s*rate|tốc độ bit|tốc độ truyền|mức tín hiệu|\b\d+(?:[.,]\d+)?\s*(?:bps|kbps|mbps|gbps)\b)",
        re.I,
    )),
    # c2: Bandwidth
    ("c2", re.compile(
        r"(?:\bbăng thông\b|\bbandwidth\b|tần số biên|f2\s*[-−]\s*f1)",
        re.I,
    )),
    # c1: Frequency / Period / Wavelength
    ("c1", re.compile(
        r"(?:\btần số\b|\bchu kỳ\b|\bbước sóng\b|\bfrequency\b|\bwavelength\b|\b\d+(?:[.,]\d+)?\s*(?:khz|mhz|ghz|hz|ns|ms|μs|us)\b)",
        re.I,
    )),
]

# Câu lý thuyết IPv4/IPv6 hoặc khái niệm mạng không cần tính toán
IP_THEORY_ONLY = re.compile(
    r"(?:"
    r"là gì\??$|có chức năng gì|dùng để làm gì|hoạt động ở tầng nào|thuộc tầng nào|"
    r"giao thức nào|phương pháp nào|thiết bị nào|nhược điểm|ưu điểm|đặc điểm|"
    r"khác nhau giữa|so sánh|mục đích của|vai trò của|nhiệm vụ của|"
    r"không phải là|phát biểu nào.*(?:đúng|sai)|câu nào.*(?:đúng|sai)|"
    r"tại sao|vì sao|khi nào|ai là người|tổ chức nào|chuẩn nào"
    r")",
    re.I,
)


def classify_calc(q):
    """Trả về ('calc', ['cX']) nếu câu thực sự là bài toán tính toán, ngược lại ('theory', [])."""
    q_text = (q.get("question") or "").strip()
    opts = q.get("options") or []
    expl = q.get("explanation") or ""
    ans_text = q.get("answerText") or ""
    full_text = " ".join([q_text, " ".join(opts), expl, ans_text])

    # 1. Loại trừ các câu thuần lý thuyết đã biết
    if PURE_THEORY_CALC_EXCLUDE.search(q_text):
        return "theory", []

    # 2. Phải có dấu hiệu tính toán / đếm / chuyển đổi / địa chỉ cụ thể trong câu hỏi
    has_action = bool(HAS_CALC_ACTION.search(q_text))
    has_number = bool(re.search(r"\d", q_text))
    if not has_action and not (has_number and re.search(r"\b(?:tính|bao nhiêu|giá trị|kết quả)\b", full_text, re.I)):
        return "theory", []

    # 3. Nếu câu hỏi chỉ hỏi khái niệm ("là gì", "giao thức nào", "tầng nào"...) và không có số/IP/bitstring cụ thể -> theory
    has_concrete_data = bool(
        re.search(
            r"\b\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}|[0-9a-f]{1,4}::|::[0-9a-f]{1,4}|"
            r"(?:[0-9a-f]{1,4}:){3,}[0-9a-f]{1,4}|\b[01]{5,}\b|\bp\s*=\s*[01]{4,}\b|\bx\^\d+|"
            r"\b\d+(?:[.,]\d+)?\s*(?:hz|khz|mhz|ghz|bps|kbps|mbps|gbps|db|ms|ns|μs|us|byte|bytes|bit|bits|kb|mb|gb|pixel|m|km)\b|"
            r"\b(?:seq|ack)\s*=\s*\d+|\b\d+\s*x\s*\d+\b",
            q_text,
            re.I,
        )
    )
    if IP_THEORY_ONLY.search(q_text) and not has_concrete_data:
        # Ngoại lệ: câu hỏi đếm miền xung đột / quảng bá có hình, hoặc câu hỏi IPv6 chọn địa chỉ cụ thể trong options
        if not re.search(r"miền đụng độ|collision domain|broadcast domain|miền quảng bá|số hóa|số hoá|bắt tay|kịch bản|đoạn dữ liệu gốc", q_text, re.I):
            if not (re.search(r"ipv6", q_text, re.I) and any(":" in o for o in opts)):
                return "theory", []

    # 4. Khớp đúng 1 chủ đề calcTopics theo thứ tự ưu tiên
    for cid, pat in CALC_SPECIFIC_RULES:
        if pat.search(q_text):
            # Với c1/c2/c3/c4/c13: yêu cầu có dữ liệu số/địa chỉ cụ thể hoặc hỏi tính toán rõ ràng
            if cid in ("c1", "c2", "c3", "c4") and not has_concrete_data:
                continue
            if cid == "c13" and not (
                has_concrete_data
                or re.search(r"chia mạng|subnet|netmask|mặt nạ|nhị phân|thập phân|số host|số máy|lớp\s+[abc]", q_text, re.I)
            ):
                continue
            if cid == "c19" and not (
                has_concrete_data
                or any(":" in o for o in opts)
                or re.search(r"chia mạng|tiền tố|rút gọn|mở rộng|bung|unicast|id toàn cầu", q_text, re.I)
            ):
                continue
            return "calc", [cid]

    # Fallback: tìm trong full_text nếu thân câu có từ khóa tính toán rõ ràng (ví dụ thapcam-49 "Số hoá ảnh này")
    for cid, pat in CALC_SPECIFIC_RULES:
        if pat.search(full_text):
            if cid in ("c1", "c2", "c3", "c4", "c13") and not has_concrete_data:
                continue
            return "calc", [cid]

    return "theory", []

# (chương, trọng số, regex)
R = [
 # ch1: Overview (EN-1)
 ('ch1',5,r"chuyển mạch kênh|chuyển mạch gói|circuit[ -]?switch|packet[ -]?switch|chuyển mạch thông báo|message switch"),
 ('ch1',5,r"\bmorse\b|điện báo|telegraph|mainframe|dumb terminal|đầu cuối thụ động|samuel"),
 ('ch1',5,r"mạng lõi|network core|vùng biên|network edge|mạng truy cập|access network|biên mạng|lõi mạng"),
 ('ch1',4,r"client[ -/]server|khách[ -/]chủ|peer[ -]to[ -]peer|\bp2p\b|ngang hàng"),
 ('ch1',4,r"lợi ích|ưu điểm của mạng|mục đích.{0,30}mạng máy tính|chia sẻ tài nguyên|định nghĩa.{0,20}mạng máy tính|mạng máy tính là"),
 ('ch1',3,r"store[ -]and[ -]forward|lưu và chuyển tiếp|adsl"),
 # ch2: Components + OSI (EN-2, EN-3)
 ('ch2',4,r"\bosi\b|7 tầng|bảy tầng|mô hình tham chiếu|reference model|\bpdu\b|\bsdu\b|\bsap\b|đóng gói dữ liệu|encapsulat"),
 ('ch2',5,r"tầng phiên|session layer|tầng trình diễn|tầng trình bày|presentation layer"),
 ('ch2',4,r"\bpan\b|\blan\b|\bman\b|\bwan\b|metropolitan|wide area|local area|personal area|đường kính mạng|phạm vi địa lý|liên mạng|internetwork"),
 ('ch2',4,r"topo|hình trạng|hình sao|dạng sao|\bstar\b|\bring\b|\bbus\b|\bmesh\b|mạng vòng|dạng vòng|dạng lưới|mạng hình|kiểu kết nối"),
 ('ch2',4,r"mạng quảng bá|broadcast network|point[ -]to[ -]point network|mạng điểm[ -]điểm|mạng chuyển mạch|switched network|phương thức truyền dữ liệu"),
 ('ch2',5,r"hàm nguyên thủy|primitive|\blisten\b.*\bconnect\b|dịch vụ.{0,25}giao diện.{0,25}giao thức|giao thức là|\binterface\b|giao diện"),
 ('ch2',3,r"hướng kết nối|hướng nối kết|có nối kết|có kết nối|không nối kết|không kết nối|connection[ -]?oriented|connectionless|phân tầng|thực thể|entity|ngang cấp|peer[ -]to[ -]peer protocol"),
 ('ch2',2,r"tầng thấp hơn|tầng cao hơn|tầng trên|tầng dưới|header"),
 # ch3: Physical (EN-4)
 ('ch3',4,r"tầng vật lý|physical layer|tín hiệu|signal|biên độ|amplitude|tần số|frequency|chu kỳ|bước sóng|pha\b|phase"),
 ('ch3',5,r"\bnrz|manchester|\bami\b|điều chế|modulat|\bask\b|\bfsk\b|\bpsk\b|\bqam\b|\bmodem\b|mã hóa đường|line cod|lấy mẫu|lượng tử|sampling|\bpcm\b|số h(?:óa|oá)|ascii|ebcdic|unicode|fourier"),
 ('ch3',5,r"cáp đồng trục|cáp xoắn|cáp quang|fiber|fibre|coaxial|coax|twisted|\butp\b|\bstp\b|cat\s?\d|rj-?45|đa mode|đơn mode|multimode|single[ -]mode|vô tuyến|sóng vi ba|microwave|vệ tinh|satellite|hồng ngoại|infrared|môi trường truyền"),
 ('ch3',5,r"nyquist|shannon|\bbaud|suy hao|suy giảm|attenuation|băng thông|bandwidth|\bdb\b|decibel|nhiễu|noise|méo|distortion|tốc độ bit|bit rate|data rate"),
 ('ch3',4,r"\bhub\b|repeater|bộ lặp|\bfdm\b|\btdm\b|\bwdm\b|ghép kênh|multiplex|đơn công|bán song công|song công|simplex|duplex|đồng bộ|bất đồng bộ|synchronous|asynchronous|truyền song song|truyền nối tiếp|parallel|serial"),
 ('ch3',4,r"10base|100base|1000base|10gbase|base-?t\b|base-?5|base-?2|base-?f"),
 # ch4: Data link (EN-5)
 ('ch4',4,r"tầng liên kết|data link|liên kết dữ liệu|đóng khung|framing|\bframe\b|khung"),
 ('ch4',5,r"stuffing|nhồi bit|nhồi byte|chèn bit|chèn byte|đếm ký tự|byte count|01111110|\bflag\b|\besc\b"),
 ('ch4',5,r"parity|chẵn lẻ|\blrc\b|\bvrc\b|\bcrc\b|checksum|hamming|đa thức sinh|phát hiện lỗi|sửa lỗi|kiểm soát lỗi|error detect|error correct|\bfcs\b|modulo"),
 ('ch4',5,r"điều khiển luồng|kiểm soát luồng|flow control|cửa sổ trượt|sliding window|go[ -]back[ -]n|selective repeat|lặp lại có chọn lựa|stop[ -]and[ -]wait|dừng và chờ|piggyback|\bnak\b|timeout|hết giờ|\back\b"),
 ('ch4',6,r"\bhdlc\b|\bppp\b|\bslip\b|\bnrm\b|\babm\b|\barm\b|i-frame|s-frame|u-frame|khung i|khung s|khung u|\bsrej\b|\brej\b|\brnr\b|\brr\b"),
 # ch5: MAC/LAN (EN-6)
 ('ch5',5,r"\bmac\b|\bllc\b|tầng con|sublayer|ieee\s*802|\b802\.\d|ethernet|token|thẻ bài|polling|thăm dò"),
 ('ch5',6,r"csma|aloha|\bfdma\b|\btdma\b|\bcdma\b|đa truy cập|truy cập môi trường|multiple access|medium access|va chạm|collision|đụng độ|backoff|lắng nghe sóng mang|carrier sense|jam"),
 ('ch5',5,r"địa chỉ vật lý|physical address|địa chỉ mac|\bswitch\b|bộ chuyển mạch|\bbridge\b|cầu nối|\bvlan\b|spanning tree|bluetooth|miền đụng độ|collision domain|broadcast domain|miền quảng bá"),
 # ch6: Network (EN-7 + IPv6)
 ('ch6',5,r"tầng mạng|network layer|định tuyến|routing|router|bộ định tuyến|forwarding|bảng định tuyến|routing table|dijkstra|bellman|link[ -]?state|distance[ -]?vector|trạng thái liên kết|vector khoảng cách|\brip\b|\bbgp\b|\beigrp\b|\bigp\b|\begp\b|autonomous|hệ tự trị|đường đi ngắn nhất|shortest path|flooding|ngập lụt"),
 ('ch6',5,r"\bip\b|ipv4|ipv6|địa chỉ ip|ip address|subnet|netmask|mạng con|mặt nạ|\bcidr\b|\bnat\b|\bicmp\b|\barp\b|\brarp\b|\bdhcp\b|\bping\b|traceroute|tracert|\bttl\b|phân mảnh|fragment|datagram|mạch ảo|virtual circuit|\blớp [abcde]\b|\bclass [abcde]\b|loopback|anycast|multicast|unicast|link-local|eui-?64|\bslaac\b|dual[ -]stack|tunnel|tắc nghẽn|congestion|\bvc\b|gói tin ip|header ip|ip header|private|riêng"),
 ('ch6',4,r"\b\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}\b|[0-9a-f]{1,4}::|::[0-9a-f]{1,4}|fe80|2001:"),
 # ch7: Transport (EN-8)
 ('ch7',5,r"tầng vận chuyển|tầng giao vận|transport layer|\btcp\b|\budp\b|\bport\b|số hiệu cổng|cổng\b|socket|\btsap\b|\bnsap\b|\btpdu\b|bắt tay ba|bắt tay 3|three[ -]way|3-way|\bsyn\b|\bfin\b|slow start|\baimd\b|dồn kênh|phân kênh|demultiplex|segment|đoạn tin|process[ -]to[ -]process|tiến trình|end[ -]to[ -]end|đầu cuối đến đầu cuối|crash recovery|giải phóng kết nối|bind\b|accept\b"),
 # ch8: Application (EN-9)
 ('ch8',5,r"tầng ứng dụng|application layer|\bdns\b|tên miền|domain|name server|\bhttp|\bweb\b|\bwww\b|\burl\b|cookie|proxy|\bsmtp\b|\bpop3?\b|\bimap\b|\bemail\b|e-mail|thư điện tử|\bmail\b|\bftp\b|\btftp\b|truyền tệp|truyền tập tin|telnet|\bssh\b|\bsnmp\b|\bhtml\b|trình duyệt|browser|\bget\b|\bpost\b|\bmime\b|user agent|\bmua\b|\bmta\b"),
 # ch9: OSPF & Wireless (CCNA)
 ('ch9',7,r"\bospf\b|\blsa\b|\blsdb\b|area\s*0|designated router|\bdr/bdr\b|\bbdr\b|hello interval|dead interval|wildcard mask|router[- ]id|passive[- ]interface"),
 ('ch9',7,r"802\.11|wi-?fi|\bwlan\b|wireless|không dây|access point|\bssid\b|\bbss\b|\bess\b|\bwpa[23]?\b|\bwep\b|csma/ca|rts/cts|hidden node|nút ẩn|ad[- ]?hoc|infrastructure mode"),
]
CR = [(c, w, re.compile(p, re.I)) for c, w, p in R]


def score(text):
    s = collections.Counter()
    for c, w, p in CR:
        if p.search(text):
            s[c] += w
    return s


def classify(q):
    opts = q.get("options") or []
    ans = [opts[i] for i in q.get("answer", []) if i < len(opts)] if opts else []
    if q.get("answerText"):
        ans.append(q["answerText"])
    s = collections.Counter()
    for c, v in score(q.get("question", "") or "").items():
        s[c] += 3 * v
    for c, v in score(" ".join(ans)).items():
        s[c] += 2 * v
    for c, v in score(" ".join(opts)).items():
        s[c] += v
    for c, v in score(q.get("explanation", "") or "").items():
        s[c] += v
    return s.most_common(1)[0][0] if s else None


# ---------------------------------------------------------------- trùng lặp
DECK_SHORT_BY_ID = {
    "De01": "Đề 01",
    "De01-ver2": "Đề 01 (ver2)",
    "De02": "Đề 02",
    "De03": "Đề 03",
    "De04": "Đề 04",
    "De05": "Đề 05",
    "De06": "Đề 06",
    "de07": "Đề 07",
    "de08": "Đề 08",
    "De09": "Đề 09",
    "de10": "Đề 10",
    "ThapCam": "Thập cẩm",
    "CT112-HTML-P1": "CT112-HTML P1",
    "CT112-HTML-P2": "CT112-HTML P2",
}


def deck_short_title(ex):
    if ex.get("short"):
        return ex["short"]
    if ex.get("id") in DECK_SHORT_BY_ID:
        return DECK_SHORT_BY_ID[ex["id"]]
    title = str(ex.get("title") or "").strip()
    title = re.sub(r"\s*[–—-]\s+.*$", "", title)
    title = re.sub(r"\s*\([^)]*\)\s*$", "", title).strip()
    return title or str(ex.get("title") or "")


def strip_accents(s):
    s = (s or "").replace("đ", "d").replace("Đ", "D")
    return "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn")


def norm(s):
    s = strip_accents((s or "").lower())
    s = re.sub(r"[-–>_*]+", " ", s)
    s = re.sub(r"[^\w\s]", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def norm_dedup_stem(s):
    """Chuẩn hóa thân câu để gom trùng/gần trùng (bỏ dấu, bỏ số câu, bỏ ghi chú đuôi)."""
    s = strip_accents((s or "").lower())
    # bỏ số trang/nhiễu OCR đứng sau dấu '?' ở cuối câu (vd "...nào? 37", "...sai? 2")
    s = re.sub(r"\?\s*\d+\s*$", "?", s)
    # bỏ ghi chú thêm cuối câu như "-> 10.5.10" hoặc công thức dòng riêng
    s = re.sub(r"\s*->.*$", "", s)
    s = re.sub(r"\n\s*[\d.\s*=xX+-]+$", "", s)
    # bỏ tiền tố "Câu N:"
    s = re.sub(r"^\s*cau\s*\d+\s*[:.)-]?\s*", "", s)
    # bỏ phần dẫn nhập không làm đổi nghĩa câu hỏi
    s = re.sub(r"^\s*theo phan lop dia chi ip\s*,?\s*", "", s)
    s = re.sub(r'^\s*(?:phat bieu|menh de)\s+(?=["“\'`])', "", s)
    # bỏ đuôi hướng dẫn chọn đáp án
    s = re.sub(r"\s*[-–]?\s*chon\s+(?:mot\s+)?(?:cau tra loi|dap an|phuong an)[^?]*[:?.]?\s*$", "", s)
    # chuẩn hóa chuẩn Ethernet & IEEE: 10Base-2 -> 10base2, 10GBASE-T -> 10gbaset, ieee802 -> ieee 802
    s = re.sub(r"\b(\d+g?base)-([a-z0-9]+)\b", r"\1\2", s)
    s = re.sub(r"\bieee(\d)", r"ieee \1", s)
    # chuẩn hóa "hai máy tính/nút mạng/bên/tầng" -> "2 ..." và số có 0 đầu (02 -> 2)
    s = re.sub(r"\bhai\s+(?=(?:may tinh|nut mang|ben|tang|nguoi)\b)", "2 ", s)
    s = re.sub(r"\b0([1-9])\b", r"\1", s)
    # đồng nghĩa phủ định hỏi câu sai
    s = re.sub(r"\bkhong dung\b", "sai", s)
    s = re.sub(r"\bla sai\b", "sai", s)
    s = re.sub(r"[^\w\s]", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def raw_ans_text(q):
    o = q.get("options") or []
    if o and q.get("answer"):
        return " ".join(o[i] for i in q["answer"] if i < len(o))
    return q.get("answerText") or ""


def norm_dedup_ans(txt, strip_parens=False):
    s = strip_accents((txt or "").lower())
    if strip_parens:
        s = re.sub(r"\([^)]*\)", " ", s)
    s = re.sub(r"\bieee(\d)", r"ieee \1", s)
    s = re.sub(r"\b0([1-9])\b", r"\1", s)
    s = re.sub(r"[^\w\s]", " ", s)
    s = re.sub(r"_+", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def ratio(a, b):
    return difflib.SequenceMatcher(None, a, b, autojunk=False).ratio()


def fast_ratio(a, b, min_r=0.70):
    sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
    if sm.quick_ratio() < min_r:
        return 0.0
    return sm.ratio()


def is_letter(x):
    return len(x) == 1 and x in "abcd"


def is_all_true_ans(a):
    return bool(re.match(r"^(?:tat ca|ca \d+|ca ba|ca bon)\b", a)) and "sai" not in a.split()


# Các cặp thuật ngữ đối lập: không bao giờ gộp hai câu hỏi/đáp án khác nhau về cặp này
CONTRAST_GROUPS = (
    frozenset(("tcp", "udp")),
    frozenset(("lan", "wan", "man", "pan")),
    frozenset(("router", "switch", "hub", "bridge", "repeater")),
    frozenset(("smtp", "smtps")),
    frozenset(("pop3", "pop3s")),
    frozenset(("http", "https")),
    frozenset(("csma", "cdma", "tdma", "fdma")),
    frozenset(("nrz", "rz")),
)

LAYER_PATS = (
    ("vat_ly", re.compile(r"tang\s+va[nt]g?\s*ly|physical\s+layer")),
    ("lien_ket", re.compile(r"tang\s+lien\s+ket|data\s*link")),
    ("mang", re.compile(r"tang\s+mang|network\s+layer")),
    ("van_chuyen", re.compile(r"tang\s+(?:van\s+chuyen|giao\s+van)|transport\s+layer")),
    ("phien", re.compile(r"tang\s+phien|session\s+layer")),
    ("trinh_dien", re.compile(r"tang\s+trinh\s+(?:dien|bay)|presentation\s+layer")),
    ("ung_dung", re.compile(r"tang\s+ung\s+dung|application\s+layer")),
)


# Câu OCR (Đề 09) mà số trong thân câu bị lẫn số của các lựa chọn, đã đối chiếu tay.
OCR_LINKS = {
    "de09-2": "de04-147", "de09-3": "de04-102", "de09-9": "de04-125", "de09-11": "de04-208",
    "de09-18": "de04-164", "de09-22": "de04-170", "de09-37": "de04-129", "de09-73": "de04-152",
    "de09-80": "de04-144", "de09-84": "de04-89", "de09-87": "de04-98", "de09-88": "de04-167", "de09-89": "de04-190",
    "de09-98": "de04-130",
}

# Các cặp trùng có lỗi gõ số/nhiễu OCR trong thân câu (vd '?' -> '2', '101110111' thay '10111011'), đã đối chiếu tay.
MANUAL_TYPO_LINKS = {
    "ct112-html-264": "de04-143",
    "ct112-html-265": "de04-144",
    "de09-67": "de04-188",
    "ct112-html-269": "de04-148",
    "de09-13": "de04-52",
    "de08-32": "de03-15",
    "de08-10": "de03-2",
    "thapcam-49": "de04-63",
    "de07-44": "de04-120",
    "thapcam-106": "de04-120",
    "de04-118": "de04-93",
}


def find_duplicate_groups(exams):
    order, Q, label, deck_short_of = [], {}, {}, {}
    for e in exams:
        prefix = e["title"].split(" (")[0].split(" –")[0]
        short = deck_short_title(e)
        for q in e["questions"]:
            qid = q["id"]
            order.append(qid)
            Q[qid] = q
            deck_short_of[qid] = short
            label[f"{prefix} - Câu {q['num']}"] = qid
            label[f"{short} · Câu {q['num']}"] = qid

    stems = {i: norm_dedup_stem(Q[i].get("question")) for i in order}
    tok_sets = {i: set(stems[i].split()) for i in order}
    stem_nums = {i: re.findall(r"\b\d+\b", stems[i]) for i in order}
    stem_eth = {i: set(re.findall(r"\b\d+g?base[a-z0-9]*\b", stems[i])) for i in order}
    stem_cls = {i: set(re.findall(r"\blop\s+([abcde])\b", stems[i])) for i in order}
    stem_lay = {i: {name for name, pat in LAYER_PATS if pat.search(stems[i])} for i in order}
    stem_par = {
        i: [strip_accents(x.lower()) for x in re.findall(r"\(([^)]*)\)", Q[i].get("question") or "")]
        for i in order
    }
    ans_raw = {i: raw_ans_text(Q[i]) for i in order}
    ans_full = {i: norm_dedup_ans(ans_raw[i], False) for i in order}
    ans_core = {i: norm_dedup_ans(ans_raw[i], True) or ans_full[i] for i in order}

    def stem_guard_ok(ia, ib):
        qa, qb = Q[ia], Q[ib]
        # 1) Hai câu cùng bộ đề có hình minh họa khác nhau (vd de04-38/39/40) -> KHÔNG BAO GIỜ gộp
        i_a, i_b = qa.get("images") or [], qb.get("images") or []
        if i_a and i_b and not qa.get("optionsInImage") and not qb.get("optionsInImage"):
            if ia.rsplit("-", 1)[0] == ib.rsplit("-", 1)[0] and i_a != i_b:
                return False
        # 2) Các số độc lập trong thân câu phải khớp
        if stem_nums[ia] != stem_nums[ib]:
            return False
        # 3) Chuẩn Ethernet phải khớp (tránh gộp 10Base-T với 10GBASE-T)
        if stem_eth[ia] != stem_eth[ib]:
            return False
        # 4) Lớp IP trong thân câu phải khớp (tránh gộp lớp A/B/C)
        if stem_cls[ia] != stem_cls[ib]:
            return False
        # 5) Tầng OSI nêu rõ trong thân câu phải khớp
        if stem_lay[ia] and stem_lay[ib] and stem_lay[ia] != stem_lay[ib]:
            return False
        # 6) Phủ định trong thân câu phải khớp
        ta, tb = tok_sets[ia], tok_sets[ib]
        if ("khong" in ta) != ("khong" in tb):
            return False
        # 7) Thuật ngữ đối lập trong thân câu (chỉ từ chối khi rời nhau hoàn toàn)
        for cg in CONTRAST_GROUPS:
            xa, xb = ta & cg, tb & cg
            if xa and xb and not (xa & xb):
                return False
        if ("router" in ta) != ("router" in tb) and ("ip" in ta) != ("ip" in tb):
            return False
        # 8) Nội dung trong ngoặc đơn (vd Broadcast Address vs Network Address)
        pa, pb = stem_par[ia], stem_par[ib]
        if pa and pb and ratio(" ".join(pa), " ".join(pb)) < 0.65:
            return False
        # 9) Không gộp câu đầu nối RJ45 với câu không nhắc RJ45 (vd mạng hình sao)
        if ("rj45" in ta) != ("rj45" in tb):
            return False
        if ("hinh sao" in stems[ia]) != ("hinh sao" in stems[ib]):
            return False
        return True

    def ans_compatible(ia, ib, stem_r):
        a0, b0 = ans_full[ia], ans_full[ib]
        ap, bp = ans_core[ia], ans_core[ib]

        if is_letter(a0) or is_letter(b0):  # đáp án OCR chỉ còn chữ cái
            return stem_r >= 0.85
        if not a0 or not b0:
            return False

        # Trường hợp đáp án có kèm giải thích dài sau "Đúng"/"Sai" (vd de07-70)
        if stem_r >= 0.90:
            for short_w in ("sai", "dung"):
                if (a0 == short_w and b0.startswith(short_w + " ") and len(b0) > 25) or (
                    b0 == short_w and a0.startswith(short_w + " ") and len(a0) > 25
                ):
                    return True

        # Trường hợp một bản chỉ ghi số ("2"), bản hỏi-đáp ghi "Có 2 cấu hình: ..."
        if stem_r >= 0.92:
            if a0.isdigit() and re.match(r"^(?:co\s+)?" + re.escape(a0) + r"\b", b0):
                return True
            if b0.isdigit() and re.match(r"^(?:co\s+)?" + re.escape(b0) + r"\b", a0):
                return True

        # Cả hai đều là đáp án "Tất cả ... đúng / phương án"
        if is_all_true_ans(a0) and is_all_true_ans(b0):
            return stem_r >= 0.80

        # Các chữ số độc lập trong phần đáp án chính phải khớp (ghép chuỗi số để nhận diện IP mất dấu chấm do OCR)
        if "".join(re.findall(r"\b\d+\b", ap)) != "".join(re.findall(r"\b\d+\b", bp)):
            return False
        if ("khong" in ap.split()) != ("khong" in bp.split()):
            return False

        tap, tbp = set(ap.split()), set(bp.split())
        for cg in CONTRAST_GROUPS:
            xa, xb = tap & cg, tbp & cg
            if xa and xb and not (xa & xb):
                return False

        if ap == bp or a0 == b0:
            return True

        ac, bc = ap.replace(" ", ""), bp.replace(" ", "")
        r_ans = ratio(ac, bc)
        if r_ans >= 0.80:
            return True
        if stem_r >= 0.92 and r_ans >= 0.75:
            return True
        # Đáp án này chứa trọn vẹn đáp án kia khi thân câu rất giống nhau
        if stem_r >= 0.88 or (stem_r >= 0.75 and min(len(ap), len(bp)) >= 12):
            if re.search(r"\b" + re.escape(ap) + r"\b", b0) or re.search(r"\b" + re.escape(bp) + r"\b", a0):
                return True
        return False

    par = {i: i for i in order}

    def find(i):
        while par[i] != i:
            par[i] = par[par[i]]
            i = par[i]
        return i

    def union(i, j):
        par[find(i)] = find(j)

    # 1) So sánh tất cả cặp câu không phải ảnh-lựa-chọn (gộp cả MCQ <-> Thẻ hỏi-đáp Thập cẩm)
    non_ocr = [i for i in order if stems[i] and not Q[i].get("optionsInImage")]
    for idx_a in range(len(non_ocr)):
        ia = non_ocr[idx_a]
        sa, ta = stems[ia], tok_sets[ia]
        la = len(sa)
        for idx_b in range(idx_a + 1, len(non_ocr)):
            ib = non_ocr[idx_b]
            sb, tb = stems[ib], tok_sets[ib]
            lb = len(sb)
            if min(la, lb) / max(la, lb) < 0.62:
                continue
            inter = len(ta & tb)
            jacc = inter / (len(ta) + len(tb) - inter)
            if jacc < 0.45:
                continue
            if not stem_guard_ok(ia, ib):
                continue
            r = fast_ratio(sa, sb, 0.70)
            if r >= 0.82 or (r >= 0.80 and ans_core[ia] == ans_core[ib]):
                if ans_compatible(ia, ib, r):
                    union(ia, ib)
            elif r >= 0.70:
                # Thân câu diễn đạt lại nhẹ nhưng đáp án dài khớp gần như tuyệt đối
                ap, bp = ans_core[ia], ans_core[ib]
                if len(ap) >= 6 and len(bp) >= 6 and ratio(ap, bp) >= 0.95 and ans_compatible(ia, ib, r):
                    if jacc >= 0.50 or sa in sb or sb in sa:
                        union(ia, ib)

    # 2) Liên kết `duplicates` có sẵn trong exams.json, chỉ khi đáp án & ngữ nghĩa khớp
    for i in order:
        for lab in Q[i].get("duplicates", []):
            j = label.get(lab)
            if not j or find(i) == find(j):
                continue
            r = fast_ratio(stems[i], stems[j], 0.70)
            if r >= 0.72 and stem_guard_ok(i, j) and ans_compatible(i, j, r):
                union(i, j)

    # 2b) Câu chụp ảnh (OCR) có lựa chọn nằm trong ảnh: so phần đầu thân câu với câu dạng chữ
    text_ids = [i for i in order if not Q[i].get("optionsInImage")]
    text_norm = {i: norm(Q[i].get("question")) for i in text_ids}
    for i in order:
        if not Q[i].get("optionsInImage"):
            continue
        s = norm(re.split(r"select one", Q[i].get("question", ""), flags=re.I)[0])
        best = None
        for j in text_ids:
            o = text_norm[j]
            if not o:
                continue
            r = ratio(s[: len(o) + 5], o)
            if r >= 0.9 and re.findall(r"\d+", s[: len(o) + 5]) == re.findall(r"\d+", o):
                if not best or r > best[0]:
                    best = (r, j)
        if not best and i in OCR_LINKS:
            best = (1.0, OCR_LINKS[i])
        if best:
            union(i, best[1])

    # 2c) Các cặp trùng có lỗi số/OCR đã đối chiếu tay
    manual_pairs = set()
    for a, b in MANUAL_TYPO_LINKS.items():
        if a in Q and b in Q:
            union(a, b)
            manual_pairs.add((a, b))
            manual_pairs.add((b, a))

    groups = collections.defaultdict(list)
    for i in order:
        groups[find(i)].append(i)

    # 3) Tách lại để mọi câu trong nhóm đều trực tiếp khớp với câu đầu nhóm (tránh gộp bắc cầu sai)
    final = []
    for g in groups.values():
        if len(g) < 2:
            continue
        clusters = []
        for x in sorted(g, key=lambda k: bool(Q[k].get("optionsInImage"))):
            for c in clusters:
                if Q[x].get("optionsInImage") or any((x, m) in manual_pairs for m in c):
                    c.append(x)
                    break
                r = ratio(stems[c[0]], stems[x])
                if r >= 0.70 and stem_guard_ok(c[0], x) and ans_compatible(c[0], x, r):
                    c.append(x)
                    break
            else:
                clusters.append([x])
        final += [c for c in clusters if len(c) > 1]
    return final, Q, order, deck_short_of, label


# ---------------------------------------------------------------- phạm vi Slide bài giảng (Slides/)
# Danh sách đối chiếu tay với 10 file PDF trong Slides/ (EN-1..EN-9):
#   - SLIDE_OUT_CAT_A (229 câu): hoàn toàn ngoài Slide (Wi-Fi 802.11, IPv6, OSPF, Linux/Kathará,
#     HTTPS/TLS ports, VLAN/STP, RIP/BGP, DHCP, NAT/PAT, UDP pseudo-header, v.v.) -> slideScope="out", inSlides=False
#   - SLIDE_PARTIAL_CAT_B: chỉ nhắc thoáng qua hoặc chi tiết nâng cao vượt Slide -> slideScope="partial", inSlides=False
#   - SLIDE_OUT_CAT_C: ảnh/OCR không đọc được (hiện 0 câu; de09-84 đã đọc rõ, trùng de04-89) -> slideScope="out", inSlides=False
#   - Các câu còn lại: nằm trong Slide -> slideScope="in", inSlides=True
SLIDE_OUT_CAT_A = {
    "ct112-html-1", "ct112-html-3", "ct112-html-13", "ct112-html-16", "ct112-html-22", "ct112-html-27", "ct112-html-29", "ct112-html-35",
    "ct112-html-43", "ct112-html-44", "ct112-html-52", "ct112-html-67", "ct112-html-77", "ct112-html-90", "ct112-html-100", "ct112-html-101",
    "ct112-html-103", "ct112-html-108", "ct112-html-110", "ct112-html-112", "ct112-html-121", "ct112-html-126", "ct112-html-133", "ct112-html-243",
    "ct112-html-272", "ct112-html-307", "ct112-html-320", "ct112-html-321", "ct112-html-324", "ct112-html-325", "ct112-html-326", "ct112-html-327",
    "ct112-html-328", "ct112-html-337", "ct112-html-338", "ct112-html-342", "ct112-html-345", "ct112-html-359", "ct112-html-368", "ct112-html-376",
    "ct112-html-378", "ct112-html-382", "ct112-html-387", "ct112-html-388", "ct112-html-389", "ct112-html-390", "ct112-html-392", "ct112-html-393",
    "ct112-html-394", "ct112-html-395", "ct112-html-396", "ct112-html-397", "ct112-html-398", "ct112-html-399", "ct112-html-400", "ct112-html-401",
    "ct112-html-402", "ct112-html-403", "ct112-html-404", "ct112-html-405", "ct112-html-406", "ct112-html-407", "ct112-html-408", "ct112-html-409",
    "ct112-html-410", "ct112-html-411", "ct112-html-412", "ct112-html-413", "ct112-html-414", "ct112-html-416", "ct112-html-417", "ct112-html-418",
    "ct112-html-419", "ct112-html-420", "ct112-html-421", "ct112-html-422", "ct112-html-423", "ct112-html-424", "ct112-html-425", "ct112-html-426",
    "ct112-html-427", "ct112-html-428", "ct112-html-429", "ct112-html-430", "ct112-html-435", "ct112-html-436", "ct112-html-437", "ct112-html-438",
    "ct112-html-439", "ct112-html-441", "ct112-html-447", "ct112-html-461", "ct112-html-463", "ct112-html-466", "ct112-html-468", "ct112-html-469",
    "ct112-html-471", "ct112-html-472", "ct112-html-473", "ct112-html-474", "ct112-html-475", "ct112-html-476", "ct112-html-477", "ct112-html-478",
    "ct112-html-479", "ct112-html-480", "ct112-html-483", "ct112-html-486", "de02-31", "de04-42", "de04-122", "de04-151",
    "de04-188", "de04-201", "de04-202", "de04-205", "de04-206", "de04-207", "de04-208", "de04-209",
    "de04-218", "de04-219", "de04-223", "de04-226", "de05-5", "de05-6", "de05-10", "de05-13",
    "de05-16", "de05-17", "de05-30", "de05-37", "de05-38", "de06-13", "de06-29", "de06-35",
    "de06-37", "de07-76", "de09-11", "de09-35", "de09-58", "de09-67", "de10-1", "de10-2",
    "de10-3", "de10-4", "de10-5", "de10-6", "de10-7", "de10-8", "de10-9", "de10-10",
    "de10-11", "de10-12", "de10-13", "de10-14", "de10-15", "de10-16", "de10-17", "de10-18",
    "de10-19", "de10-20", "de10-21", "de10-22", "de10-23", "de10-24", "de10-25", "de10-26",
    "de10-27", "de10-28", "de10-29", "de10-30", "de10-31", "de10-32", "de10-33", "de10-34",
    "de10-35", "de10-36", "de10-37", "de10-38", "de10-39", "de10-40", "de10-41", "de10-42",
    "de10-43", "de10-44", "de10-45", "de10-46", "de10-47", "de10-48", "de10-49", "de10-50",
    "de10-51", "de10-52", "de10-53", "de10-54", "de10-55", "de10-56", "de10-57", "de10-58",
    "de10-59", "de10-60", "de10-61", "de10-62", "de10-63", "de10-64", "de10-65", "de10-66",
    "de10-67", "de10-68", "de10-69", "de10-70", "de10-71", "de10-72", "de10-73", "de10-74",
    "thapcam-8", "thapcam-19", "thapcam-20", "thapcam-21", "thapcam-28", "thapcam-34", "thapcam-48", "thapcam-50",
    "thapcam-141", "thapcam-152", "thapcam-154", "thapcam-161", "thapcam-167",
}

SLIDE_PARTIAL_CAT_B = {
    "ct112-html-17", "ct112-html-18", "ct112-html-28", "ct112-html-33", "ct112-html-40", "ct112-html-51", "ct112-html-53", "ct112-html-92",
    "ct112-html-97", "ct112-html-116", "ct112-html-120", "ct112-html-122", "ct112-html-170", "ct112-html-185", "ct112-html-187", "ct112-html-190",
    "ct112-html-191", "ct112-html-192", "ct112-html-197", "ct112-html-224", "ct112-html-242", "ct112-html-245", "ct112-html-246", "ct112-html-247", "ct112-html-248",
    "ct112-html-249", "ct112-html-266", "ct112-html-267", "ct112-html-335", "ct112-html-336", "ct112-html-353", "ct112-html-355", "ct112-html-358",
    "ct112-html-361", "ct112-html-383", "ct112-html-384", "ct112-html-431", "ct112-html-440", "ct112-html-459", "ct112-html-460", "ct112-html-470",
    "ct112-html-484", "de01-21", "de01-28", "de02-17", "de02-27", "de04-34", "de04-48", "de04-50",
    "de04-59", "de04-61", "de04-64", "de04-65", "de04-66", "de04-70", "de04-71", "de04-100",
    "de04-121", "de04-124", "de04-125", "de04-126", "de04-127", "de04-128", "de04-145", "de04-146",
    "de04-181", "de04-216", "de04-217", "de05-9", "de05-15", "de05-24", "de05-29", "de05-33",
    "de06-1", "de06-14", "de07-35", "de07-39", "de07-40", "de07-41", "de07-43", "de07-85",
    "de08-1", "de08-31", "de09-9", "de09-12", "de09-21", "de09-26", "de09-42", "de09-68",
    "de09-75", "de09-76", "de09-92", "thapcam-18", "thapcam-23", "thapcam-86", "thapcam-90", "thapcam-101", "thapcam-102",
    "thapcam-103", "thapcam-105", "thapcam-151", "thapcam-156",
}

SLIDE_OUT_CAT_C = set()


def get_slide_coverage(qid):
    """Trả về (inSlides: bool, slideScope: 'in' | 'partial' | 'out')."""
    if qid in SLIDE_OUT_CAT_A or qid in SLIDE_OUT_CAT_C:
        return False, "out"
    if qid in SLIDE_PARTIAL_CAT_B:
        return False, "partial"
    return True, "in"


def main():
    exams = json.load(open(os.path.join(DATA, "exams.json"), encoding="utf-8"))["exams"]
    tags_path = os.path.join(DATA, "question-tags.json")
    tags = json.load(open(tags_path, encoding="utf-8"))
    by_id = tags["byId"]
    overrides = json.load(open(os.path.join(DATA, "chapter-overrides.json"), encoding="utf-8"))

    groups, Q, order, deck_short_of, label = find_duplicate_groups(exams)
    pos = {i: n for n, i in enumerate(order)}

    def keep_score(i):
        q, src = Q[i], i.rsplit("-", 1)[0]
        in_slides, _ = get_slide_coverage(i)
        s = 0
        if by_id[i].get("hasImageOptions"):
            s -= 500
        if in_slides:
            s += 200
        if q.get("type") == "mcq":
            s += 40
        if q.get("explanation"):
            s += 12
        if src.startswith(("ct112-html", "de09", "thapcam")):  # bản chép lại/OCR nhiều lỗi chính tả
            s -= 6
        if q.get("originalAnswer"):
            s += 3
        return (s, -pos[i])

    rep_of = {}
    group_of = {}
    for g in groups:
        keep = max(g, key=keep_score)
        for x in g:
            rep_of[x] = keep
            group_of[x] = g

    chapter = {i: overrides.get(i) or classify(Q[i]) for i in order}
    for g in groups:  # cả nhóm trùng dùng chung một chương
        ch = next((overrides[x] for x in g if x in overrides), None) or chapter[rep_of[g[0]]]
        for x in g:
            chapter[x] = ch

    calc_info = {i: classify_calc(Q[i]) for i in order}
    for g in groups:  # cả nhóm trùng dùng chung category và calcTopics của câu đại diện
        rep = rep_of[g[0]]
        for x in g:
            calc_info[x] = calc_info[rep]

    def fmt_peer(qid):
        return f"{deck_short_of[qid]} · Câu {Q[qid]['num']}"

    calc_fallback = [
        (("c1", "c2", "c3", "c4", "c9", "c15", "c18"), "ch3"),
        (("c5", "c6", "c7", "c8", "c12"), "ch4"),
        (("c10", "c17"), "ch5"),
        (("c13", "c19"), "ch6"),
        (("c16",), "ch7"),
    ]
    for i in order:
        cat, ctopics = calc_info[i]
        by_id[i]["category"] = cat
        by_id[i]["calcTopics"] = list(ctopics)
        ch = chapter[i]
        if not ch:
            ch = next((t for cs, t in calc_fallback if any(c in ctopics for c in cs)), "ch1")
        by_id[i]["theoryTopics"] = [ch]
        is_skip = i in rep_of and rep_of[i] != i
        by_id[i]["dedupSkip"] = is_skip
        in_slides, slide_scope = get_slide_coverage(i)
        by_id[i]["inSlides"] = in_slides
        by_id[i]["slideScope"] = slide_scope

        # Gắn dupPeers cho câu đại diện (dedupSkip=False) nếu có ít nhất 1 bản trùng
        if not is_skip and i in group_of:
            self_label = fmt_peer(i)
            peers = []
            seen = {self_label}
            for x in sorted(group_of[i], key=lambda k: pos[k]):
                if x == i:
                    continue
                lbl = fmt_peer(x)
                if lbl not in seen:
                    seen.add(lbl)
                    peers.append(lbl)
            # Bổ sung liên kết q.duplicates đã đối chiếu (chỉ các câu đã cùng nhóm)
            for raw_lab in Q[i].get("duplicates", []):
                j = label.get(raw_lab)
                if j and j in group_of.get(i, ()):
                    lbl = fmt_peer(j)
                    if lbl not in seen:
                        seen.add(lbl)
                        peers.append(lbl)
            if peers:
                by_id[i]["dupPeers"] = peers
            else:
                by_id[i].pop("dupPeers", None)
        else:
            by_id[i].pop("dupPeers", None)

    with open(tags_path, "w", encoding="utf-8") as f:
        json.dump(tags, f, ensure_ascii=False, indent=2)

    cnt = collections.Counter()
    calc_cnt = collections.Counter()
    for i in order:
        v = by_id[i]
        if v["dedupSkip"] or v["hasImageOptions"]:
            continue
        if v["category"] == "theory":
            cnt[v["theoryTopics"][0]] += 1
        elif v["category"] == "calc":
            calc_cnt[v["calcTopics"][0] if v["calcTopics"] else "EMPTY"] += 1
    scope_cnt = collections.Counter(by_id[i]["slideScope"] for i in order)
    in_slides_cnt = sum(1 for i in order if by_id[i]["inSlides"])
    print(f"nhóm trùng: {len(groups)}, câu bị ẩn do trùng: {sum(len(g) - 1 for g in groups)}")
    print(f"phạm vi Slides: inSlides=True {in_slides_cnt}, False {len(order) - in_slides_cnt} ({dict(scope_cnt)})")
    print("câu lý thuyết (không trùng) theo chương:", dict(sorted(cnt.items())))
    print("câu tính toán (không trùng) theo chủ đề:", dict(sorted(calc_cnt.items(), key=lambda kv: int(kv[0][1:]) if kv[0].startswith("c") and kv[0][1:].isdigit() else 999)))


if __name__ == "__main__":
    main()
