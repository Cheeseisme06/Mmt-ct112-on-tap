import pymupdf, subprocess, json, re, sys, os
d=pymupdf.open('/mnt/user-data/uploads/De/De09.pdf')
items=[]
for pi,p in enumerate(d):
    for b in p.get_text('dict')['blocks']:
        if b['type']==1 and b['width']>500 and b['height']>150 and b['width']<1100:
            items.append(('img',pi,b['bbox'][1],b))
        elif b['type']==0:
            for l in b['lines']:
                t=''.join(s['text'] for s in l['spans']).strip()
                if re.fullmatch(r'[A-D]',t): items.append(('ans',pi,l['bbox'][1],t))
items.sort(key=lambda x:(x[1],x[2]))
out=[];n=0
for it in items:
    if it[0]=='img':
        n+=1; fn=f'de09/q{n:03d}.{it[3]["ext"]}'; open(fn,'wb').write(it[3]['image'])
        txt=subprocess.run(['tesseract',fn,'-','-l','vie+eng','--psm','6'],capture_output=True,text=True).stdout
        out.append({'n':n,'file':fn,'ocr':txt,'ans':None})
    elif out and out[-1]['ans'] is None: out[-1]['ans']=it[3]
json.dump(out,open('inter/de09_ocr.json','w'),ensure_ascii=False,indent=1)
print(len(out), sum(1 for o in out if o['ans']))
