"""Write JLCPCB assembly files (BOM + CPL) from the routed board.
Origin = board centre (100,100), Y up; same origin as the Gerbers (aux axis origin set to board centre).
Rotation offsets follow the common KiCad->JLC corrections; verify polarised parts in JLC's placement preview."""
import sys, csv, math, re, os
sys.path.insert(0, 'tools'); import sx, fpgeom, lcsc_parts
CX, CY = 100.0, 100.0
ROT_FIX = [(r'^Package_TO_SOT_SMD:(TSOT|SOT)-23', 180), (r'^Package_SO:SOIC-', 270), (r'^Package_SO:HTSSOP-', 270)]
# 2026-11-16 JLC preview: CP_Elec needs no offset (C1 was turned back 180 there); the SOT-23/SOIC/HTSSOP
# entries above were each turned a further 90 deg left in JLC's preview - confirm final values from JLC's DFM images.
HAND = {'J1'}
ORIGIN = {'U2', 'J2', 'J3', 'J4'}   # JLC models sit on the KiCad footprint origin (JLC preview 2026-11-16; J4 also needed a small nudge north)
root = sx.parse(open('HapticKnob.kicad_pcb', encoding='utf-8').read())[0]
bom, cpl = {}, []
for fp in sx.find(root, 'footprint'):
    name = sx.uq(fp[1]); attr = sx.find(fp, 'attr'); attr = attr[0][1:] if attr else []
    pr = {sx.uq(p[1]): sx.uq(p[2]) for p in sx.find(fp, 'property')}
    ref = pr['Reference']
    if 'exclude_from_bom' in attr or ref in HAND: continue
    at = sx.find(fp, 'at')[0]; X, Y = float(at[1]), float(at[2]); rot = float(at[3]) if len(at) > 3 else 0.0
    side = 'Top' if sx.uq(sx.find(fp, 'layer')[0][1]) == 'F.Cu' else 'Bottom'
    try: x0, y0, x1, y1 = fpgeom.crt_bbox(fp, ('F.Fab', 'B.Fab'))
    except ValueError: x0, y0, x1, y1 = fpgeom.crt_bbox(fp)
    lx, ly = (x0 + x1) / 2, (y0 + y1) / 2; t = math.radians(rot)
    if ref in ORIGIN: lx = ly = 0.0
    bx = X + lx * math.cos(t) + ly * math.sin(t); by = Y - lx * math.sin(t) + ly * math.cos(t)
    fix = next((d for pat, d in ROT_FIX if re.match(pat, name)), 0)
    cpl.append((ref, f'{bx - CX:.3f}mm', f'{CY - by:.3f}mm', side, f'{(rot + fix) % 360:g}'))
    key = (name.split(':')[1], pr.get('LCSC', ''))   # one line per LCSC part (JLC flags duplicates)
    e = bom.setdefault(key, [[], []]); e[0].append(ref)
    if pr['Value'] not in e[1]: e[1].append(pr['Value'])
nat = lambda r: (re.match(r'\D+', r).group(0), int(re.search(r'\d+', r).group(0)))
os.makedirs('jlcpcb', exist_ok=True)
with open('jlcpcb/HapticKnob_BOM.csv', 'w', newline='') as f:
    w = csv.writer(f); w.writerow(['Comment', 'Designator', 'Footprint', 'LCSC Part #'])
    for (fpn, l), (refs, vals) in sorted(bom.items(), key=lambda kv: nat(sorted(kv[1][0], key=nat)[0])):
        w.writerow(['/'.join(vals), ','.join(sorted(refs, key=nat)), fpn, l])
with open('jlcpcb/HapticKnob_CPL.csv', 'w', newline='') as f:
    w = csv.writer(f); w.writerow(['Designator', 'Mid X', 'Mid Y', 'Layer', 'Rotation'])
    for r in sorted(cpl, key=lambda r: nat(r[0])): w.writerow(r)
basic = sum(1 for (fpn, l) in bom if any(x[0] == l and x[2] for x in lcsc_parts.LCSC.values()))
print(f'BOM lines {len(bom)} ({basic} basic, {len(bom)-basic} extended), placements {len(cpl)}, missing LCSC:',
      [r for k, r in bom.items() if not k[1]])
