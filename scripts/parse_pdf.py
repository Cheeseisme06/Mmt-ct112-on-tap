import pymupdf, re, sys, json, os
src,out,imgdir,tag=sys.argv[1:5]
d=pymupdf.open(src)
QRE=re.compile(r'^\s*(?:Câu\s*)?(\d{1,3})\s*[\.:\)](?!\d)\s*(.*)$')
ORE=re.compile(r'^\s*([a-dA-D])\s*[\.\)]\s*(.*)$')
JUNK=('Downloaded by','lOMoARcPSD','Scan to open','Studocu','Mang may tinh (Tr')
lines=[]
for pi,p in enumerate(d):
    marks=[]
    for dr in p.get_drawings():
        r=dr['rect']
        if dr.get('fill') and dr['fill']!=(1,1,1) and r.width>20 and 5<r.height<40: marks.append(('fill',r))
        elif r.height<2 and r.width>15: marks.append(('ul',r))
    for a in p.annots():
        if a.type[1]=='Highlight':
            for i in range(0,len(a.vertices or []),4):
                q=pymupdf.Quad(*a.vertices[i:i+4]).rect; marks.append(('fill',q))
            if not a.vertices: marks.append(('fill',a.rect))
    for b in p.get_text('dict')['blocks']:
        if b['type']==1:
            lines.append({'img':b, 'page':pi, 'y':b['bbox'][1]}); continue
        for l in b['lines']:
            txt=''.join(s['text'] for s in l['spans'])
            if not txt.strip() or any(j in txt for j in JUNK): continue
            bb=pymupdf.Rect(l['bbox'])
            m=None
            body=[s for s in l['spans'] if s['text'].strip() and not re.fullmatch(r'\s*[a-dA-D]\.\s*',s['text'])]
            if body and all(s['flags']&16 for s in body): m='bold'
            for k,r in marks:
                if k=='fill' and r.intersects(bb) and (r & bb).height>bb.height*0.5: m='hl'
                if k=='ul' and bb.x0-5<=r.x0<=bb.x1 and bb.y1-4<=r.y0<=bb.y1+4: m=m or 'ul'
            lines.append({'t':txt.strip(),'m':m,'page':pi,'y':bb.y0})
qs=[];q=None;n=0
for L in lines:
    if 'img' in L:
        if q is None: continue
        b=L['img']; 
        if b['width']<40 or b['height']<40: continue
        n+=1; name=f"{tag}_img{n:03d}.{b['ext']}"; open(os.path.join(imgdir,name),'wb').write(b['image'])
        (q['images'] if not q['options'] else q.setdefault('noteImages',[])).append(name); continue
    t=L['t']; om=ORE.match(t); qm=QRE.match(t)
    if qm and not om:
        if q: qs.append(q)
        q={'num':int(qm.group(1)),'question':qm.group(2),'options':[],'marks':[],'images':[],'notes':[]}
    elif om and q is not None and len(q['options'])<6:
        q['options'].append(om.group(2)); q['marks'].append(L['m'])
    elif q is not None:
        if q['options'] and len(q['options'])<6 and not re.match(r'^(CHƯƠNG|Chương)',t): q['options'][-1]+=' '+t; q['marks'][-1]=q['marks'][-1] or L['m']
        elif not q['options']: q['question']+=' '+t
for x in ([q] if q else []): qs.append(x)
json.dump([{'id':tag,'title':tag,'questions':qs}],open(out,'w'),ensure_ascii=False,indent=1)
print(tag,len(qs),'answered',sum(1 for x in qs if any(x['marks'])),'imgs',sum(len(x['images']) for x in qs))
from collections import Counter; print(Counter(m for x in qs for m in x['marks']))
