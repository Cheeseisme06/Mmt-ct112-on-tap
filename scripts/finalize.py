import json,re,difflib,os,unicodedata
M=json.load(open('inter/merged.json'))['decks']
def norm(x): x=unicodedata.normalize('NFC',x.lower()); return re.sub(r'[^0-9a-zà-ỹđ]+',' ',x).strip()
dec={}
for f in ['dec1','dec2','dec3']:
    for l in open(f'inter/{f}.txt'):
        if '|' not in l: continue
        a,b,c=l.rstrip('\n').split('|',2); dec[int(a)]=(b,c)
d9={int(x.split()[0]):x.split()[1] for x in open('inter/de09dec.txt').read().strip().split('|')}
groups={}
for d in M:
    for q in d['questions']: groups.setdefault(q['cluster'],[]).append((d['id'],q))
# overrides
for d in M:
    for q in d['questions']:
        if q['cluster']==41: q['options']=['(2^k − 1)/2','2^k','2^k/2','2^k − 1']; q['marks']=[None,None,None,'red']
        if q['cluster']==165 and len(q['options'])<4:
            q['options']=['Là tiến trình ứng dụng kỹ thuật số vào trong mạng máy tính','Là tiến trình thay thế các thiết bị truyền tải dữ liệu dạng tuần tự bằng các thiết bị kỹ thuật số','Là tiến trình mã hóa các loại dữ liệu khác nhau như văn bản, âm thanh, hình ảnh, phim ảnh bằng mã nhị phân','Là tiến trình cho phép truyền tải dữ liệu là các con số thập phân']; q['marks']=[None]*4; q['notes']=[]
def rep(g): return max(g,key=lambda x:(len(x[1]['options'])>0, any(x[1]['marks']), len(x[1]['notes'])))[1]
def clean(s):
    s=re.sub(r'\s*(Giải\s*th?ích|Giải ích|Chapter \d+).*$','',s,flags=re.S)
    s=re.sub(r'\s+(GTP|p|P)\d+(-\d+)?\s*$','',s.strip())
    return s.strip()
L='abcdef'; out=[]; stats={'fixed':[], 'q':0}
DROP={242,535}
for d in M:
    deck={'id':d['id'],'title':d['title'],'questions':[]}
    n=0
    for q in d['questions']:
        c=q['cluster']
        if c in DROP: continue
        g=groups[c]; r=rep(g); dc=dec.get(c)
        opts=[clean(o) for o in q['options']]
        item={'question':clean(q['question']),'images':['data/assets/images/'+i for i in q['images']]}
        own=[i for i,m in enumerate(q['marks']) if m in ('hl','bold')] or [i for i,m in enumerate(q['marks']) if m]
        if d['id']=='De09':
            ok=len(opts)==4 and all(len(o)>0 for o in opts)
            if not ok:
                opts=['A','B','C','D'] if d9.get(q['num'],'a') in 'abcd' else opts
                item['optionsInImage']=True
            if q['num']==27 or q['num'] not in d9:
                item['type']='open'; item['answerText']='Truy cập mạng: các kênh truyền hữu tuyến/vô tuyến · Lõi mạng: hệ thống bộ chọn đường và kết nối tốc độ cao · Rìa mạng: các máy chủ/trạm làm việc và ứng dụng mạng' if q['num']==27 else ''
                item['explanation']=dc[1] if dc else ''
            else:
                item['type']='mcq'; item['options']=opts; item['answer']=['abcd'.index(d9[q['num']])]
                item['explanation']=dc[1] if dc and not dc[0].startswith('=') else 'Xem câu tương tự trong các đề khác.'
                if own and own!=item['answer']: item['originalAnswer']=[L[i].upper() for i in own]
            item['ocr']=True
        elif opts and len(opts)>=2:
            item['type']='mcq'; item['options']=opts
            ans=None
            if dc and not dc[0].startswith('='):
                letters=[L.index(x) for x in dc[0].split(',')]
                qs=difflib.SequenceMatcher(None,norm(clean(q['question'])),norm(clean(r['question']))).ratio()
                if q is r: ans=letters
                elif qs<0.95: ans=None
                else:
                    ro=[norm(clean(o)) for o in r['options']]; mo=[norm(o) for o in opts]; ans=[]
                    for li in letters:
                        if li>=len(ro): ans=None;break
                        best=max(range(len(mo)),key=lambda j:difflib.SequenceMatcher(None,ro[li],mo[j]).ratio())
                        if difflib.SequenceMatcher(None,ro[li],mo[best]).ratio()<0.75: ans=None;break
                        ans.append(best)
                if ans: item['explanation']=dc[1]
            if not ans:
                ans=own[:1] if own else None
                item.setdefault('explanation','')
            if ans is None: ans=[0]; item['unverified']=True
            item['answer']=sorted(set(ans))
            if own and sorted(own)!=item['answer'] and len(own)<len(opts):
                item['originalAnswer']=[L[i].upper() for i in own]; stats['fixed'].append(f"{d['title']} - Câu {n+1}: gốc {','.join(item['originalAnswer'])} → {','.join(L[i].upper() for i in item['answer'])}")
            if len(item['answer'])>1: item['multi']=True
        else:
            item['type']='open'
            lines=item['question'].split('\n')
            at=''
            if dc and dc[0].startswith('='): at=dc[0][1:]; item['explanation']=dc[1]
            elif q.get('fill'): at=q['fill']
            elif q.get('answerText'): at=q['answerText']
            elif len(lines)>1: item['question']=lines[0]; at='\n'.join(lines[1:])
            if not at and q['notes']: at='\n'.join(q['notes'])
            if not at and q['options']: at='\n'.join(q['options'])
            item['answerText']=at.strip()
            if not item['answerText'] and not item['images']: continue
        if q['notes'] and item['type']=='mcq':
            nt=' '.join(x for x in q['notes'] if not re.fullmatch(r'[-\s]+',x) and not x.startswith(('Chương','Tự luận','Note :','Các câu TN')))
            nt=re.sub(r'-{5,}','',nt).strip()
            if nt: item['sourceNote']=nt[:600]
        n+=1; item['id']=f"{d['id'].lower()}-{n}"; item['num']=n; item['_c']=c
        rq=norm(clean(r['question'])); item['_k']=difflib.SequenceMatcher(None,norm(item['question']),rq).ratio()>=0.95 and ' '.join(sorted(norm(o) for o in opts))[:0]=='' and (sorted(norm(o) for o in opts)==sorted(norm(clean(o)) for o in r['options']) or not opts or d['id']=='De09')
        deck['questions'].append(item)
    out.append(deck)
OV=json.load(open('inter/over.json'))
for dk in out:
    for it in dk['questions']:
        o=OV.get(it['id'])
        if o:
            na=[L.index(x) for x in o[0].split(',')]
            if na!=it['answer'] and 'originalAnswer' not in it: it['originalAnswer']=[L[i].upper() for i in it['answer']]
            it['answer']=na; it['explanation']=o[1]; it.pop('unverified',None)
        if it['type']=='mcq' and len(it['options'])==2 and it['options'][0].startswith('Cửa sổ trượt sẽ'):
            it.pop('unverified',None); it['type']='open'; it['answerText']='a) 2^4 = 16 vị trí, số thứ tự 0–15.\nb) Bộ đệm chỉ chứa 4 khung → kích thước cửa sổ = 4.'; it['question']+='\n(a) '+it['options'][0]+'\n(b) '+it['options'][1]; del it['options'],it['answer']; it.pop('sourceNote',None)
OT=json.load(open('inter/overt.json'))
for dk in out:
    for it in dk['questions']:
        o=OT.get(it['id'])
        if o: it['originalAnswer']=[it['answerText']]; it['answerText']=o[0]; it['explanation']=o[1]; stats['fixed'].append(f"{dk['title']} - Câu {it['num']}: gốc {it['originalAnswer'][0]} → {o[0]}")
# duplicates
where={}
for dk in out:
    for it in dk['questions']: where.setdefault((it['_c'],it.get('_k')),[]).append(f"{dk['title'].split(' (')[0].split(' –')[0]} - Câu {it['num']}")
dupcount=0
for dk in out:
    for it in dk['questions']:
        o=[w for w in where[(it['_c'],it.get('_k'))] if w!=f"{dk['title'].split(' (')[0].split(' –')[0]} - Câu {it['num']}"]
        if o: it['duplicates']=o; dupcount+=1
        del it['_c']; it.pop('_k',None)
json.dump({'generated':'2026-12-04','exams':out},open('./data/exams.json','w'),ensure_ascii=False)
tot=sum(len(d['questions']) for d in out)
print('exams',len(out),'questions',tot,'dup-flagged',dupcount,'fixed',len(stats['fixed']),'unverified',sum(1 for d in out for q in d['questions'] if q.get('unverified')))
open('inter/fixed.txt','w').write('\n'.join(stats['fixed']))
for d in []: print(d['id'],len(d['questions']), sum(1 for q in d['questions'] if q['type']=='mcq'))
