import json,re,shutil,os
o=json.load(open('inter/de09_ocr.json')); qs=[]
IMG='./data/assets/images'
for x in o:
    lines=[l.strip() for l in x['ocr'].split('\n') if l.strip()]
    lines=[l for l in lines if not re.search(r'Question \d+|Flag question|Clear my choice|Marked out',l)]
    opts=[];stem=[]
    for l in lines:
        m=re.match(r'^[O0o©@®eGQ]?\s*[\.,]?\s*([abcd])\s*[\.,]+\s*(.*)$',l)
        m2=re.match(r'^[O0o©@®Ge]?\s*([abcd])[\.,]\s*(.*)$',l)
        mm=m or m2
        if mm and len(opts)<4 and 'abcd'[len(opts)]==mm.group(1): opts.append(mm.group(2).strip())
        elif opts and len(opts)<4: opts[-1]+=' '+l
        elif not opts: stem.append(l)
    ext=os.path.splitext(x['file'])[1]; name=f"de09_q{x['n']:03d}{ext}"; shutil.copy(x['file'],f'{IMG}/{name}')
    qs.append({'num':x['n'],'question':' '.join(stem),'options':opts,'marks':[('hl' if x['ans'] and 'ABCD'.index(x['ans'])==i else None) for i in range(len(opts))],'images':[name],'notes':[],'ocr':True})
json.dump([{'id':'De09','title':'De09','questions':qs}],open('inter/De09.json','w'),ensure_ascii=False,indent=1)
print(len(qs), sum(1 for q in qs if len(q['options'])==4))
for q in qs:
    if len(q['options'])!=4: print(q['num'],len(q['options']),q['question'][:80])
