import docx, re, sys, json, os, hashlib
from docx.enum.text import WD_COLOR_INDEX
NS={'a':'http://schemas.openxmlformats.org/drawingml/2006/main','r':'http://schemas.openxmlformats.org/officeDocument/2006/relationships','v':'urn:schemas-microsoft-com:vml'}
src, out, imgdir, prefix = sys.argv[1:5]
d=docx.Document(src)
QRE=re.compile(r'^\s*(?:Câu\s*)?(\d{1,3})\s*[\.:\)](?!\d)\s*(.*)$', re.S)
ORE=re.compile(r'^\s*([a-dA-D])\s*[\.\)]\s*(.*)$', re.S)
SECRE=re.compile(r'^(De\d\d)\b(.*)$')
def para_images(p):
    res=[]
    for blip in p._p.iter('{%s}blip'%NS['a']):
        rid=blip.get('{%s}embed'%NS['r'])
        if rid and rid in d.part.related_parts: res.append(d.part.related_parts[rid])
    for im in p._p.iter('{%s}imagedata'%NS['v']):
        rid=im.get('{%s}id'%NS['r'])
        if rid and rid in d.part.related_parts: res.append(d.part.related_parts[rid])
    return res
def mark(p):
    runs=[r for r in p.runs if r.text.strip()]
    if not runs: return None
    if any(r.font.highlight_color not in (None, WD_COLOR_INDEX.AUTO) for r in runs): return 'hl'
    def red(r):
        try: return r.font.color is not None and r.font.color.rgb is not None and str(r.font.color.rgb).upper() in ('FF0000','C00000','E00000','EE0000')
        except Exception: return False
    if all(red(r) for r in runs): return 'red'
    if all(r.bold for r in runs): return 'bold'
    return None
sections=[]; cur=None; q=None; imgn=[0]
def flush():
    global q
    if q and cur is not None: cur['questions'].append(q)
    q=None
def save_img(part, tag):
    imgn[0]+=1
    ext=os.path.splitext(part.partname)[1].lower() or '.png'
    if ext in ('.emf','.wmf'): return None
    name=f"{tag}_img{imgn[0]:03d}{ext}"
    open(os.path.join(imgdir,name),'wb').write(part.blob)
    return name
for p in d.paragraphs:
    t=p.text.strip()
    m=SECRE.match(t)
    if m and len(t)<60:
        flush(); cur={'id':m.group(1),'title':t,'questions':[]}; sections.append(cur); continue
    if cur is None:
        if prefix!='-': cur={'id':prefix,'title':prefix,'questions':[]}; sections.append(cur)
        else: continue
    imgs=para_images(p)
    tag=f"{prefix if prefix!='-' else ''}{cur['id']}".lower().replace(' ','')
    om=ORE.match(t)
    qm=QRE.match(t)
    if qm and not om and (p.runs and (p.runs[0].bold or True)):
        flush(); q={'num':int(qm.group(1)),'question':qm.group(2).strip(),'options':[],'marks':[],'images':[],'notes':[]}
    elif om and q is not None and len(q['options'])<6 and not q['notes']:
        q['options'].append(om.group(2).strip()); q['marks'].append(mark(p))
    elif t and q is not None:
        if t.lower().startswith('answer:'): q['fill']=t.split(':',1)[1].strip()
        elif not q['options']: q['question']+=('\n'+t)
        else: q['notes'].append(t)
    for part in imgs:
        if q is None: continue
        n=save_img(part, tag)
        if n: (q['images'] if not q['options'] else q.setdefault('noteImages',[])).append(n)
flush()
json.dump(sections, open(out,'w'), ensure_ascii=False, indent=1)
for s in sections:
    qs=s['questions']; print(s['id'], len(qs), 'answered', sum(1 for x in qs if any(x['marks']) or x.get('fill')), 'imgs', sum(len(x['images']) for x in qs))
