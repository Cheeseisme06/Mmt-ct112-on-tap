#!/usr/bin/env python3
"""
Import exam questions from TRAC_NGHIEM_MANG_MAY_TINH_CT112.html into data/exams.json.
Extracts embedded base64 images to data/assets/images/ (deduplicated, lowercase filenames).
Idempotent: replaces existing deck with id 'CT112-HTML' if already present.
"""

import base64
import hashlib
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HTML_PATH = os.path.join(ROOT, "TRAC_NGHIEM_MANG_MAY_TINH_CT112.html")
EXAMS_PATH = os.path.join(ROOT, "data", "exams.json")
IMG_DIR = os.path.join(ROOT, "data", "assets", "images")

DECK_ID = "CT112-HTML"


def extract_title(html_text: str) -> str:
    m = re.search(r"<title>(.*?)</title>", html_text, re.S | re.I)
    if m:
        return re.sub(r"\s+", " ", m.group(1)).strip()
    return "Ôn Tập Trắc Nghiệm Mạng Máy Tính - CT112 (Cả Học Kỳ GK + CK)"


def extract_quiz_data(html_text: str) -> list:
    m = re.search(r"const\s+quizData\s*=\s*(\[.*?\]);\s*\n", html_text, re.S)
    if not m:
        raise RuntimeError("Could not locate 'const quizData = [...];' in HTML")
    return json.loads(m.group(1))


def save_data_uri_image(data_uri: str, hash_to_relpath: dict) -> str:
    m = re.match(r"^data:image/([a-zA-Z0-9+.-]+);base64,(.+)$", data_uri.strip(), re.S)
    if not m:
        raise ValueError(f"Unsupported image data URI: {data_uri[:60]}")
    ext = m.group(1).lower()
    if ext == "jpeg":
        ext = "jpg"
    raw = base64.b64decode(m.group(2))
    digest = hashlib.sha256(raw).hexdigest()[:12]
    if digest in hash_to_relpath:
        return hash_to_relpath[digest]

    os.makedirs(IMG_DIR, exist_ok=True)
    filename = f"ct112_html_{digest}.{ext}"
    abs_path = os.path.join(IMG_DIR, filename)
    if not os.path.isfile(abs_path):
        with open(abs_path, "wb") as f:
            f.write(raw)
    rel_path = f"data/assets/images/{filename}"
    hash_to_relpath[digest] = rel_path
    return rel_path


def main() -> int:
    with open(HTML_PATH, "r", encoding="utf-8") as f:
        html_text = f.read()

    deck_title = extract_title(html_text)
    raw_items = extract_quiz_data(html_text)

    hash_to_relpath: dict = {}
    questions = []
    for idx, item in enumerate(raw_items, 1):
        opts_raw = item.get("options") or []
        options = [str(o.get("text", "")).strip() for o in opts_raw]
        keys = [str(o.get("key", "")).strip().upper() for o in opts_raw]

        correct_raw = str(item.get("correct", "")).strip().upper()
        # Support single or comma-separated multi-select answers if present
        correct_keys = [k.strip() for k in re.split(r"[,;\s]+", correct_raw) if k.strip()]
        answer_indices = []
        for ck in correct_keys:
            if ck not in keys:
                raise ValueError(f"Question {item.get('id')} has invalid correct key '{ck}' not in {keys}")
            answer_indices.append(keys.index(ck))

        images = []
        if item.get("image"):
            images.append(save_data_uri_image(item["image"], hash_to_relpath))

        q_obj = {
            "question": str(item.get("question", "")).strip(),
            "images": images,
            "type": "mcq",
            "options": options,
            "explanation": str(item.get("explanation", "")).strip(),
            "answer": answer_indices,
            "id": f"ct112-html-{idx}",
            "num": idx,
        }
        questions.append(q_obj)

    with open(EXAMS_PATH, "r", encoding="utf-8") as f:
        exams_data = json.load(f)

    # Remove previous import of this deck if present, preserving all other decks
    existing_exams = [ex for ex in exams_data["exams"] if ex.get("id") != DECK_ID]

    # Verify zero duplicate question IDs across all decks
    seen_ids = set()
    for ex in existing_exams:
        for q in ex["questions"]:
            seen_ids.add(q["id"])
    for q in questions:
        if q["id"] in seen_ids:
            raise ValueError(f"Duplicate question ID detected: {q['id']}")
        seen_ids.add(q["id"])

    new_deck = {
        "id": DECK_ID,
        "title": deck_title,
        "questions": questions,
    }
    existing_exams.append(new_deck)
    exams_data["exams"] = existing_exams

    with open(EXAMS_PATH, "w", encoding="utf-8") as f:
        json.dump(exams_data, f, ensure_ascii=False)

    print(f"Imported deck '{DECK_ID}' ({deck_title}): {len(questions)} questions, {len(hash_to_relpath)} unique images")
    print(f"Total decks in exams.json: {len(exams_data['exams'])}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
