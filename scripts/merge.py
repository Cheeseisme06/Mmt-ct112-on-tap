import json,re,unicodedata,difflib
T=json.load(open('inter/tonghop.json'))
decks=[]
seen=set()
for s in T:
    sid=s['id']
    if sid in seen: sid=sid+'-ver2'
    seen.add(sid)
    if sid=='De09': continue
    s['id']=sid; decks.append(s)
byid={d['id']:d for d in decks}
def norm(x):
    x=unicodedata.normalize('NFC',x.lower()); x=re.sub(r'p\d+\b','',x)
    return re.sub(r'[^0-9a-zà-ỹđ]+',' ',x).strip()
for f in ['De07','De08']:
    P=json.load(open(f'inter/{f}.json'))[0]; old=byid[f]
    keys={norm(q['question'])[:80] for q in P['questions']}
    extra=[q for q in old['questions'] if norm(q['question'])[:80] not in keys]
    P['questions']+=extra; P['title']=f+' (PDF'+(' + bổ sung từ Tổng hợp' if extra else '')+')'
    decks[decks.index(old)]=P
for f in ['De09','De10','ThapCam']: decks.append(json.load(open(f'inter/{f}.json'))[0])
titles={'de07':'Đề 07','de08':'Đề 08','de10':'Đề 10 (CCNA – OSPF, IPv6, Wireless)','De01':'Đề 01','De01-ver2':'Đề 01 (ver2)','De02':'Đề 02','De03':'Đề 03 (KTGK thầy Hùng)','De04':'Đề 04 – Quiz theo chương','De05':'Đề 05','De06':'Đề 06','De07':'Đề 07','De08':'Đề 08','De09':'Đề 09 (ảnh chụp Moodle)','De10':'Đề 10 (CCNA – OSPF, IPv6, Wireless)','ThapCam':'Thập cẩm (thẻ hỏi–đáp)'}
allq=[]
for d in decks:
    d['title']=titles.get(d['id'],d['title'])
    keep=[]
    for q in d['questions']:
        qt=q['question'].strip()
        if re.match(r'^\(?\s*Trùng câu',qt): continue
        if not qt and not q['images']: continue
        keep.append(q)
    d['questions']=keep
    for i,q in enumerate(keep):
        q['uid']=f"{d['id']}-{i+1}"; q['idx']=i+1; allq.append((d,q))
# clustering
def key(q): return norm(q['question'])
groups=[];rep=[]
for d,q in allq:
    k=key(q); ok=' | '.join(sorted(norm(o) for o in q['options']))
    hit=None
    for gi,(rk,ro) in enumerate(rep):
        if abs(len(rk)-len(k))>40: continue
        if difflib.SequenceMatcher(None,rk,k).ratio()>0.88 and (not ro or not ok or difflib.SequenceMatcher(None,ro,ok).ratio()>0.75):
            hit=gi;break
    if hit is None: groups.append([]); rep.append((k,ok)); hit=len(groups)-1
    groups[hit].append((d['id'],q)); q['cluster']=hit
json.dump({'decks':decks},open('inter/merged.json','w'),ensure_ascii=False)
print('decks',len(decks),'questions',len(allq),'clusters',len(groups),'dupclusters',sum(1 for g in groups if len(g)>1))
# review listing per cluster (representative = one with options and marks)
with open('inter/review.txt','w') as f:
    for gi,g in enumerate(groups):
        dq=max(g,key=lambda x:(len(x[1]['options'])>0, any(x[1]['marks']), len(x[1]['notes'])))
        q=dq[1]
        f.write(f"#{gi} [{','.join(x[0] for x in g)}] {q['question'][:400]}\n")
        for i,o in enumerate(q['options']): f.write(f"  {'abcdef'[i]}{'*' if q['marks'][i] else ' '}{(q['marks'][i] or '')[:2]} {o[:160]}\n")
        if q.get('fill'): f.write(f"  FILL: {q['fill']}\n")
        if q.get('answerText'): f.write(f"  ANS: {q['answerText'][:300]}\n")
        if q['notes']: f.write(f"  NOTE: {' / '.join(q['notes'])[:300]}\n")
        # conflicts among cluster members
        ans=set()
        for _,x in g:
            if x['options']:
                ans.add(tuple(norm(x['options'][i]) for i,m in enumerate(x['marks']) if m))
        if len(ans)>1: f.write(f"  CONFLICT: {ans}\n")
        if q['images']: f.write(f"  IMG: {q['images']}\n")
