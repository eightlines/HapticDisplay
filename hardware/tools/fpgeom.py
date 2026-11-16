import sx, math
def crt_bbox(fp, layers=('F.CrtYd',)):
    pts=[]
    for it in fp:
        if not isinstance(it,list): continue
        lay=[sx.uq(l[1]) for l in sx.find(it,'layer')]
        if it[0].startswith('fp_') and lay and lay[0] in layers:
            for k in ('start','end','center','mid'):
                for s in sx.find(it,k): pts.append((float(s[1]),float(s[2])))
            for p in sx.find(it,'pts'):
                for xy in sx.find(p,'xy'): pts.append((float(xy[1]),float(xy[2])))
            if it[0]=='fp_circle':
                c=sx.find(it,'center')[0]; e=sx.find(it,'end')[0]; r=math.hypot(float(e[1])-float(c[1]),float(e[2])-float(c[2]))
                pts+= [(float(c[1])-r,float(c[2])-r),(float(c[1])+r,float(c[2])+r)]
    if not pts:
        for p in sx.find(fp,'pad'):
            a=sx.find(p,'at')[0]; s=sx.find(p,'size')[0]
            pts+=[(float(a[1])-float(s[1])/2,float(a[2])-float(s[2])/2),(float(a[1])+float(s[1])/2,float(a[2])+float(s[2])/2)]
    xs=[p[0] for p in pts]; ys=[p[1] for p in pts]
    return (min(xs),min(ys),max(xs),max(ys))
