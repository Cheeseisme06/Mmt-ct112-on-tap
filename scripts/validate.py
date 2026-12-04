"""Kiểm tra toàn vẹn data/exams.json: cú pháp, đáp án, đường dẫn ảnh."""
import json, os, sys
root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
data = json.load(open(os.path.join(root, 'data', 'exams.json'), encoding='utf-8'))
err = []; imgs = set(); n = 0
for ex in data['exams']:
    for q in ex['questions']:
        n += 1
        if q['type'] == 'mcq':
            if not q.get('answer') or any(i >= len(q['options']) for i in q['answer']): err.append(f"{q['id']}: thiếu/sai đáp án")
            if len(q['options']) < 2: err.append(f"{q['id']}: < 2 lựa chọn")
        elif not q.get('answerText') and not q.get('images'): err.append(f"{q['id']}: thẻ hỏi-đáp thiếu đáp án")
        for p in q.get('images', []):
            imgs.add(p)
            if not os.path.isfile(os.path.join(root, p)): err.append(f"{q['id']}: thiếu ảnh {p}")
            if p != p.lower() or ' ' in p: err.append(f"{q['id']}: tên ảnh không chuẩn {p}")
print(f"Đề: {len(data['exams'])} | Câu: {n} | Ảnh dùng: {len(imgs)} | Lỗi: {len(err)}")
for e in err: print('  -', e)
sys.exit(1 if err else 0)
