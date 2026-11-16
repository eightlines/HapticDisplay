import re
def parse(t):
    tok=re.compile(r'\(|\)|"(?:[^"\\]|\\.)*"|[^\s()]+')
    st=[[]]
    for m in tok.finditer(t):
        s=m.group(0)
        if s=='(': st.append([])
        elif s==')':
            x=st.pop(); st[-1].append(x)
        else: st[-1].append(s)
    return st[0]
def dump(x,ind=0):
    if isinstance(x,str): return x
    if all(isinstance(i,str) for i in x): return '('+' '.join(x)+')'
    pad='\t'*(ind+1)
    out='('+x[0]
    for i in x[1:]:
        if isinstance(i,str): out+=' '+i
        else: out+='\n'+pad+dump(i,ind+1)
    return out+'\n'+'\t'*ind+')'
def uq(s): return s[1:-1] if s.startswith('"') else s
_cache={}
def lib(path):
    if path not in _cache:
        t=parse(open(path,encoding='utf-8').read())[0]
        _cache[path]={uq(s[1]):s for s in t[1:] if isinstance(s,list) and s[0]=='symbol'}
    return _cache[path]
def find(x,k): return [i for i in x if isinstance(i,list) and i[0]==k]
def pins(sym):
    out=[]
    for u in find(sym,'symbol'):
        m=re.match(r'.*_(\d+)_(\d+)$',uq(u[1])); unit=int(m.group(1))
        for p in find(u,'pin'):
            at=find(p,'at')[0]
            out.append(dict(unit=unit,type=p[1],x=float(at[1]),y=float(at[2]),a=int(float(at[3])) if len(at)>3 else 0,name=uq(find(p,'name')[0][1]),num=uq(find(p,'number')[0][1])))
    return out
