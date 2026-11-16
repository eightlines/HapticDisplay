"""Copy Value/LCSC/MPN from reports/parts.json into the routed board's footprints (no placement/routing change)."""
import json, sys, uuid, copy
sys.path.insert(0, 'tools'); import sx
pcb = 'HapticKnob.kicad_pcb'
parts = json.load(open('reports/parts.json'))
root = sx.parse(open(pcb, encoding='utf-8').read())[0]
q = lambda s: '"' + s.replace('\\', '\\\\').replace('"', '\\"') + '"'
changed = 0
for fp in sx.find(root, 'footprint'):
    props = sx.find(fp, 'property')
    ref = next(sx.uq(p[2]) for p in props if sx.uq(p[1]) == 'Reference')
    if ref not in parts: continue
    d = parts[ref]
    want = {'Value': d['value'], **{k: v for k, v in d['fields'].items() if k in ('LCSC', 'MPN')}}
    vprop = next(p for p in props if sx.uq(p[1]) == 'Value')
    for k, v in want.items():
        p = next((p for p in props if sx.uq(p[1]) == k), None)
        if p is None:
            p = copy.deepcopy(vprop); p[1] = q(k)
            for i in p:
                if isinstance(i, list) and i[0] == 'uuid': i[1] = q(str(uuid.uuid4()))
                if isinstance(i, list) and i[0] == 'layer': i[1] = '"F.Fab"' if 'F.' in i[1] else '"B.Fab"'
            p[:] = [i for i in p if not (isinstance(i, list) and i[0] == 'hide')]
            p.insert(4, ['hide', 'yes'])
            fp.insert(fp.index(vprop) + 1, p); props.append(p)
        if sx.uq(p[2]) != v: p[2] = q(v); changed += 1
open(pcb, 'w', encoding='utf-8', newline='\n').write(sx.dump(root) + '\n')
print('fields changed', changed)
