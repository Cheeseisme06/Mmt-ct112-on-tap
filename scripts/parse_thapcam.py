import re,json
t=open('./raw/Thập cẩm.txt').read()
qs=[]
part1,_,rest=t.partition('ÔN TẬP LÝ THUYẾT')
for b in re.findall(r'^-\s+(.*?)(?=\n\n|\Z)',part1,re.M|re.S):
    b=' '.join(b.split()); b=b.replace('Select one:','')
    i=b.rfind('?')
    if i<0 or i==len(b)-1: continue
    q,a=b[:i+1].strip(),b[i+1:].strip()
    if a: qs.append({'question':q,'answerText':a})
lines=[l.rstrip() for l in rest.split('\n')]
cur=None; chap=''
for l in lines:
    s=l.strip()
    if not s: continue
    if re.match(r'^Chương \d+',s): chap=s; continue
    m=re.match(r'^(\d+)\.\s+(.*)$',s)
    if m and not l.startswith('    '):
        if cur and cur['answerText']: qs.append(cur)
        cur={'question':m.group(2),'answerText':''}
    elif cur is not None:
        if not cur['answerText'] and not cur['question'].rstrip().endswith(('?',':')) and len(cur['question'])>100 and False: pass
        cur['answerText']+=(('\n' if cur['answerText'] else '')+s)
if cur and cur['answerText']: qs.append(cur)
for i,q in enumerate(qs): q.update(num=i+1,options=[],marks=[],images=[],notes=[])
json.dump([{'id':'ThapCam','title':'Thập cẩm','questions':qs}],open('inter/ThapCam.json','w'),ensure_ascii=False,indent=1)
print(len(qs))
