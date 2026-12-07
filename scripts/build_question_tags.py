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

Chỉ đổi theoryTopics và dedupSkip; category/calcTopics/hasImageOptions giữ nguyên.
Chạy: python3 scripts/build_question_tags.py
"""
import collections, difflib, json, os, re, unicodedata

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")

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
 ('ch3',5,r"\bnrz|manchester|\bami\b|điều chế|modulat|\bask\b|\bfsk\b|\bpsk\b|\bqam\b|\bmodem\b|mã hóa đường|line cod|lấy mẫu|lượng tử|sampling|\bpcm\b|số hóa|ascii|ebcdic|unicode|fourier"),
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
def strip_accents(s):
    s = s.replace("đ", "d").replace("Đ", "D")
    return "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn")


def norm(s):
    s = strip_accents((s or "").lower())
    s = re.sub(r"[-–>_*]+", " ", s)
    s = re.sub(r"[^\w\s]", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def norm_stem(s):
    s = (s or "").lower()
    s = re.sub(r"^\s*(câu\s*\d+[:.)]?\s*)", "", s)
    s = re.sub(r"[^\w\s.:/]", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def anstext(q):
    o = q.get("options") or []
    if o and q.get("answer"):
        return norm(" ".join(o[i] for i in q["answer"] if i < len(o)))
    return norm(q.get("answerText"))


def ratio(a, b):
    return difflib.SequenceMatcher(None, a, b).ratio()


def is_letter(x):
    return len(x) == 1 and x in "abcd"


def compatible(qa, qb):
    """Hai câu có thể coi là cùng một câu (thân câu gần giống, đáp án khớp)."""
    a, b = anstext(qa).replace(" ", ""), anstext(qb).replace(" ", "")
    sr = ratio(norm(qa.get("question")), norm(qb.get("question")))
    if sr < 0.75:
        return False
    if is_letter(a) or is_letter(b):  # đáp án OCR chỉ còn chữ cái
        return sr >= 0.85
    if re.findall(r"\d+", a) != re.findall(r"\d+", b):
        return False
    if a == b or (a and b and (a in b or b in a)):
        return True
    return ratio(a, b) >= (0.6 if min(len(a), len(b)) <= 5 else 0.75)


# Câu OCR (Đề 09) mà số trong thân câu bị lẫn số của các lựa chọn, đã đối chiếu tay.
OCR_LINKS = {
    "de09-2": "de04-147", "de09-3": "de04-102", "de09-9": "de04-125", "de09-11": "de04-208",
    "de09-18": "de04-164", "de09-22": "de04-170", "de09-37": "de04-129", "de09-73": "de04-152",
    "de09-80": "de04-144", "de09-87": "de04-98", "de09-88": "de04-167", "de09-89": "de04-190",
    "de09-98": "de04-130",
}


def find_duplicate_groups(exams):
    order, Q, label = [], {}, {}
    for e in exams:
        prefix = e["title"].split(" (")[0].split(" –")[0]
        for q in e["questions"]:
            order.append(q["id"])
            Q[q["id"]] = q
            label[f"{prefix} - Câu {q['num']}"] = q["id"]

    par = {i: i for i in order}

    def find(i):
        while par[i] != i:
            par[i] = par[par[i]]
            i = par[i]
        return i

    def union(i, j):
        par[find(i)] = find(j)

    # 1) thân câu gần giống + lựa chọn/đáp án giống
    keys = {}
    for i in order:
        q = Q[i]
        opts = sorted(norm_stem(o) for o in (q.get("options") or []))
        if q.get("options"):
            ans = sorted(norm_stem(q["options"][k]) for k in q.get("answer", []) if k < len(q["options"]))
        else:
            ans = [norm_stem(q.get("answerText"))]
        keys[i] = (norm_stem(q.get("question")), opts, ans)
    index = collections.defaultdict(list)
    for i in order:
        for w in set(keys[i][0].split()):
            if len(w) > 3:
                index[w].append(i)
    df = {w: len(v) for w, v in index.items()}
    pos = {i: n for n, i in enumerate(order)}
    cand = set()
    for i in order:
        words = sorted((w for w in set(keys[i][0].split()) if len(w) > 3), key=lambda w: df[w])[:4]
        for w in words:
            for j in index[w]:
                if pos[j] > pos[i]:
                    cand.add((i, j))
    for i, j in sorted(cand, key=lambda p: (pos[p[0]], pos[p[1]])):
        si, oi, ai = keys[i]
        sj, oj, aj = keys[j]
        if not si or not sj:
            continue
        r = ratio(si, sj)
        if r < 0.85:
            continue
        if oi and oj:
            if ratio(" | ".join(oi), " | ".join(oj)) < 0.8:
                continue
        elif bool(oi) != bool(oj):
            continue
        ai_, aj_ = " | ".join(ai), " | ".join(aj)
        ra = ratio(ai_, aj_)
        if ra < 0.75:
            continue
        if re.findall(r"\d+", si) != re.findall(r"\d+", sj) and not (r >= 0.9 and ra >= 0.95):
            continue
        if re.findall(r"\d+", ai_) != re.findall(r"\d+", aj_):
            continue
        pi = re.findall(r"\(([^)]*)\)", Q[i].get("question", "").lower())
        pj = re.findall(r"\(([^)]*)\)", Q[j].get("question", "").lower())
        if pi and pj and ratio(" ".join(pi), " ".join(pj)) < 0.7:
            continue
        union(i, j)

    # 2) liên kết `duplicates` có sẵn trong exams.json, chỉ khi đáp án khớp
    #    (nhiều liên kết cũ nối nhầm câu khác nhau, ví dụ TCP/UDP, cổng DNS/SMTP)
    for i in order:
        for lab in Q[i].get("duplicates", []):
            j = label.get(lab)
            if not j or find(i) == find(j):
                continue
            if compatible(Q[i], Q[j]):
                union(i, j)

    # 2b) câu chụp ảnh (OCR) có lựa chọn nằm trong ảnh: thân câu OCR lẫn rác nên
    #     so phần đầu thân câu với câu dạng chữ, yêu cầu các số trong câu khớp.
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

    groups = collections.defaultdict(list)
    for i in order:
        groups[find(i)].append(i)

    # 3) tách lại để mọi câu trong nhóm khớp với câu đầu nhóm
    final = []
    for g in groups.values():
        if len(g) < 2:
            continue
        clusters = []
        for x in sorted(g, key=lambda k: bool(Q[k].get("optionsInImage"))):
            for c in clusters:
                if Q[x].get("optionsInImage") or compatible(Q[c[0]], Q[x]):
                    c.append(x)
                    break
            else:
                clusters.append([x])
        final += [c for c in clusters if len(c) > 1]
    return final, Q, order


def main():
    exams = json.load(open(os.path.join(DATA, "exams.json"), encoding="utf-8"))["exams"]
    tags_path = os.path.join(DATA, "question-tags.json")
    tags = json.load(open(tags_path, encoding="utf-8"))
    by_id = tags["byId"]
    overrides = json.load(open(os.path.join(DATA, "chapter-overrides.json"), encoding="utf-8"))

    groups, Q, order = find_duplicate_groups(exams)
    pos = {i: n for n, i in enumerate(order)}

    def keep_score(i):
        q, src = Q[i], i.rsplit("-", 1)[0]
        s = 0
        if by_id[i].get("hasImageOptions"):
            s -= 100
        if q.get("type") == "mcq":
            s += 20
        if src.startswith(("ct112-html", "de09", "thapcam")):  # bản chép lại/OCR nhiều lỗi chính tả
            s -= 10
        if q.get("explanation"):
            s += 5
        if q.get("originalAnswer"):
            s += 3
        return (s, -pos[i])

    rep_of = {}
    for g in groups:
        keep = max(g, key=keep_score)
        for x in g:
            rep_of[x] = keep

    chapter = {i: overrides.get(i) or classify(Q[i]) for i in order}
    for g in groups:  # cả nhóm trùng dùng chung một chương
        ch = next((overrides[x] for x in g if x in overrides), None) or chapter[rep_of[g[0]]]
        for x in g:
            chapter[x] = ch

    calc_fallback = [
        (("c1", "c2", "c3", "c4", "c9"), "ch3"),
        (("c5", "c6", "c7", "c8", "c12"), "ch4"),
        (("c10",), "ch5"),
        (("c13",), "ch6"),
    ]
    for i in order:
        ch = chapter[i]
        if not ch:
            ch = next((t for cs, t in calc_fallback if any(c in by_id[i]["calcTopics"] for c in cs)), "ch1")
        by_id[i]["theoryTopics"] = [ch]
        by_id[i]["dedupSkip"] = i in rep_of and rep_of[i] != i

    with open(tags_path, "w", encoding="utf-8") as f:
        json.dump(tags, f, ensure_ascii=False, indent=2)

    cnt = collections.Counter()
    for i in order:
        v = by_id[i]
        if v["category"] == "theory" and not v["dedupSkip"] and not v["hasImageOptions"]:
            cnt[v["theoryTopics"][0]] += 1
    print(f"nhóm trùng: {len(groups)}, câu bị ẩn do trùng: {sum(len(g) - 1 for g in groups)}")
    print("câu lý thuyết (không trùng) theo chương:", dict(sorted(cnt.items())))


if __name__ == "__main__":
    main()
