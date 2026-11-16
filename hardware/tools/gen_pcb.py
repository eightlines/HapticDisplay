"""Generate HapticKnob.kicad_pcb: footprints placed, board outline, planes. No routing.

Usage: python3 gen_pcb.py <kicad share dir> <hardware dir>
Run gen_schematic.py first; it writes reports/parts.json. Coordinates below are mm from
the board centre (the motor axis): x to the right, y down. Rotation is counter-clockwise.
"""
import sys, os, json, math, uuid, copy
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sx, fpgeom
KSHARE, OUT = sys.argv[1], sys.argv[2]
NAME = 'HapticKnob'; CX, CY = 100.0, 100.0
R_BOARD, R_MOTOR = 32.5, 17.25
parts = json.load(open(f'{OUT}/reports/parts.json', encoding='utf-8'))
_n = [0]
def uid():
    _n[0] += 1
    return str(uuid.uuid5(uuid.NAMESPACE_DNS, 'hapticknob.pcb.%d' % _n[0]))
q = lambda s: '"' + str(s).replace('\\', '\\\\').replace('"', '\\"') + '"'

# ---------------- placement: ref -> (x, y, rotation) ----------------
P = {
 # centre: encoder
 'U4': (0, 0, 0), 'C18': (-2, -4.2, 0), 'C19': (1, -4.2, 0), 'R16': (-2, 4.2, 0), 'R17': (1, 4.2, 0),
 'JP1': (-3.5, 7.5, 0), 'JP2': (3.5, 7.5, 0), 'R18': (-1.5, 10.5, 0), 'R19': (1.5, 10.5, 0),
 'H1': (-8.75, 0, 0), 'H2': (8.75, 0, 0),
 # north: MCU module, antenna at the rim
 'U2': (0, -18.65, 0),
 'C10': (-10.4, -24.4, 90), 'R4': (-10.4, -22.3, 90), 'C11': (-10.4, -20.2, 90), 'C9': (-12.9, -22.6, 90),
 'R5': (-10.4, -14.6, 90), 'R6': (-10.4, -16.8, 90),
 'R7': (10.4, -22.0, 90), 'R8': (10.4, -19.8, 90), 'D7': (10.7, -16.8, 90),
 # west: power input and 3.3 V buck
 'J1': (-27.3, 1.27, 90), 'F1': (-20.5, 8.0, 90), 'D1': (-16, 6, 90), 'D2': (-12, 7.5, 90),
 'U1': (-17, -3, 0), 'D3': (-22.3, -2.4, 90), 'D4': (-22.3, 2.4, 90), 'C4': (-18.6, 0.9, 0), 'C5': (-13.8, 0.9, 0),
 'C6': (-13.2, -3, 90), 'D5': (-17, -7, 0), 'L1': (-16.2, -11.6, 0), 'C7': (-12.6, -10.5, 90), 'C8': (-12.6, -14.3, 90),
 'R1': (-20.2, -10.2, 0), 'R2': (-20.2, -11.6, 0), 'D6': (-20.2, -13.4, 0), 'R3': (-20.2, -15.0, 0),
 # east: motor driver
 # motor driver, turned 180 degrees so the outputs (pins 5, 8, 9) face the motor connector
 'U3': (18.5, 7, 180), 'C13': (13.3, 4.5, 90), 'C14': (13.3, 9.5, 90),
 'C17': (15.0, 0.8, 0), 'R12': (17.0, 0.8, 0), 'R13': (19.0, 0.8, 0), 'R11': (21.0, 0.8, 0),
 'D8': (16.0, -0.8, 0), 'R15': (19.0, -0.8, 0),
 'C15': (22.7, 11.7, 90), 'C16': (22.7, 9.82, 90), 'R14': (17.5, 14.2, 0),
 'J2': (27.5, 7.3, 90), 'C1': (17.5, -17.5, 0), 'C2': (25.5, -1.5, 90), 'C3': (23.0, -1.5, 90),
 # south: USB, buttons, external encoder header
 'J4': (0, 28.2, 0), 'U5': (0, 19.5, 0), 'R20': (-4, 20.5, 0), 'R21': (4, 20.5, 0),
  'J3': (-15.5, 16.5, 0),
 'R9': (-7, 12.5, 0), 'R10': (-7, 13.9, 0), 'C12': (-7, 15.3, 0),
}
def polar(r, deg): return (round(r * math.cos(math.radians(deg)), 2), round(r * math.sin(math.radians(deg)), 2), 0)
P['H3'], P['H4'], P['H5'] = polar(28.0, 200), polar(28.0, -20), polar(28.0, 50)
# side-push RESET and BOOT at the rim either side of USB-C; the plunger points outward
def edge_switch(theta, r=30.4):
    x, y, _ = polar(r, theta)
    return (x, y, round(90 - theta, 2))
P['SW1'], P['SW2'] = edge_switch(110), edge_switch(70)
BACK = {'J1'}   # mounted on the underside
SILK_REFS = ('J', 'TP')   # other references go to the fab layer only

# test points go wherever there is room near these anchors (ref of a related part)
TP_ANCHOR = {'VIN_RAW': 'J1', 'VM': 'C2', 'VBUS': 'J4', '+3V3': 'L1', 'GND': 'J4', 'PWM_A': 'U3', 'PWM_B': 'U3', 'PWM_C': 'U3', 'DRV_EN': 'U3',
             'DRV_NFAULT': 'D8', 'DRV_NRST': 'U3', 'DRV_NSLP': 'U3', 'I2C_SDA': 'J3', 'I2C_SCL': 'J3', 'ENC_OUT': 'J3', 'MOT_U': 'J2', 'MOT_V': 'J2',
             'MOT_W': 'J2', 'UART_TX': 'SW2', 'UART_RX': 'SW2', 'IO2': 'D7', 'VM_SENSE': 'R9', 'MCU_EN': 'SW1', 'BOOT': 'SW1'}

# ---------------- footprint loading and geometry ----------------
_fp = {}
def load_fp(fpid):
    if fpid not in _fp:
        lib, n = fpid.split(':')
        path = f'{OUT}/{lib}.pretty/{n}.kicad_mod' if lib == NAME else f'{KSHARE}/footprints/{lib}.pretty/{n}.kicad_mod'
        _fp[fpid] = sx.parse(open(path, encoding='utf-8').read())[0]
    return _fp[fpid]
def rot(x, y, a):
    c, s = math.cos(math.radians(a)), math.sin(math.radians(a))
    return (x * c + y * s, -x * s + y * c)
BODY = {'RF_Module:ESP32-C3-WROOM-02': (-9.75, -6.85, 9.75, 7.15)}   # module body; the antenna keep-out is checked separately
def bbox(ref):
    x, y, a = P[ref]; fpid = parts[ref]['footprint']
    b = BODY.get(fpid) or fpgeom.crt_bbox(load_fp(fpid))
    if ref in BACK: b = (b[0], -b[3], b[2], -b[1])
    pts = [rot(px, py, a) for px in (b[0], b[2]) for py in (b[1], b[3])]
    return (x + min(p[0] for p in pts), y + min(p[1] for p in pts), x + max(p[0] for p in pts), y + max(p[1] for p in pts))
def overlap(a, b, gap=0.0): return a[0] < b[2] + gap and b[0] < a[2] + gap and a[1] < b[3] + gap and b[1] < a[3] + gap
ANT = (-14.25, P['U2'][1] - 18.35, 14.25, P['U2'][1] - 6.85)   # antenna keep-out of U2, board coordinates

# auto-place test points on rings outside the motor
def free(b, boxes): return not any(overlap(b, o) for o in boxes) and not overlap(b, ANT)
tps = [r for r in parts if r.startswith('TP')]
boxes = {r: bbox(r) for r in P}
cands = []
for r in (29.6, 27.0, 24.4, 21.8, 19.9, 17.3, 14.7):
    n = int(2 * math.pi * r / 1.3)
    cands += [(r * math.cos(2 * math.pi * i / n), r * math.sin(2 * math.pi * i / n)) for i in range(n)]
for tp in tps:
    net = parts[tp]['value']; ax, ay, _ = P[TP_ANCHOR[net]]
    # prefer spots outside the motor, so they can be probed with the motor fitted
    for cx, cy in sorted(cands, key=lambda c: math.hypot(c[0] - ax, c[1] - ay) + (25 if math.hypot(c[0], c[1]) < R_MOTOR + 2.5 else 0)):
        b = (cx - 1.3, cy - 1.3, cx + 1.3, cy + 1.3)
        if free(b, boxes.values()) and math.hypot(cx, cy) + 1.3 <= R_BOARD - 1.0:
            P[tp] = (round(cx, 2), round(cy, 2), 0); boxes[tp] = b; break
    else: raise SystemExit('no room for ' + tp)

# ---------------- placement checks ----------------
problems = []
missing = [r for r in parts if r not in P]
if missing: problems.append('not placed: ' + ' '.join(missing))
refs = sorted(P)
for i, a in enumerate(refs):
    for b in refs[i + 1:]:
        if overlap(boxes[a], boxes[b]): problems.append(f'overlap {a} {b}')
for r in refs:
    b = boxes[r]
    far = max(math.hypot(px, py) for px in (b[0], b[2]) for py in (b[1], b[3]))
    if r[0] == 'H': far = math.hypot(*P[r][:2]) + (b[2] - b[0]) / 2
    if far > R_BOARD - 0.4 and r not in ('U2', 'J2', 'J4', 'SW1', 'SW2'): problems.append(f'{r} reaches r={far:.1f}')
    if r != 'U2' and overlap(b, ANT): problems.append(f'{r} in antenna keep-out')
if math.hypot(*P['C1'][:2]) - 3.15 < R_MOTOR + 1.2: problems.append('C1 (tall) under the motor')
print('placement problems:', problems or 'none')

# ---------------- board file ----------------
def set_angle(at, a):
    base = float(at[3]) if len(at) > 3 else 0.0
    v = round((base + a) % 360, 4)
    del at[3:]
    if v: at.append(f'{v:g}')
def strip_uuid(x):
    x[:] = [i for i in x if not (isinstance(i, list) and i and i[0] == 'uuid')]
    for i in x:
        if isinstance(i, list): strip_uuid(i)
FLIP = {'F.Cu': 'B.Cu', 'F.SilkS': 'B.SilkS', 'F.Fab': 'B.Fab', 'F.CrtYd': 'B.CrtYd', 'F.Mask': 'B.Mask', 'F.Paste': 'B.Paste', 'F.Adhes': 'B.Adhes'}
FLIP.update({v: k for k, v in list(FLIP.items())})
def mirror(node):
    """Flip footprint-local geometry top to bottom (as KiCad does) and swap front and back layers."""
    for it in node:
        if not isinstance(it, list) or not it: continue
        if it[0] in ('at', 'start', 'end', 'center', 'mid', 'xy') and len(it) >= 3:
            it[2] = f'{-float(it[2]) + 0:g}'
            if it[0] == 'at' and len(it) > 3: it[3] = f'{(-float(it[3])) % 360:g}'
        elif it[0] in ('layer', 'layers'):
            it[1:] = [q(FLIP.get(sx.uq(l), sx.uq(l))) if isinstance(l, str) else l for l in it[1:]]
        elif it[0] == 'effects' and not sx.find(it, 'justify'):
            it.append(['justify', 'mirror'])
        elif it[0] == 'model': continue
        mirror(it)
PADS = []
def place(ref):
    info = parts[ref]; x, y, a = P[ref]
    src = copy.deepcopy(load_fp(info['footprint'])); strip_uuid(src)
    if ref in BACK: mirror(src)
    a = a % 360
    out = ['footprint', q(info['footprint'])]
    for it in src[2:]:
        if not isinstance(it, list): continue
        k = it[0]
        if k in ('version', 'generator', 'generator_version'): continue
        if k == 'layer':
            out += [it, ['uuid', q(uid())], ['at', f'{CX + x:g}', f'{CY + y:g}'] + ([f'{a:g}'] if a else [])]
            continue
        if k == 'property':
            name = sx.uq(it[1])
            if name == 'Reference': it[2] = q(ref)
            if name == 'Value': it[2] = q(info['value'])
            if name == 'Reference' and not ref.startswith(SILK_REFS):
                it[:] = [i for i in it if not (isinstance(i, list) and i[0] == 'hide')]; it.insert(4, ['hide', 'yes'])
            if name == 'Reference' and ref.startswith('TP'):
                for f in sx.find(sx.find(sx.find(it, 'effects')[0], 'font')[0], 'size'): f[1:] = ['0.8', '0.8']
            set_angle(sx.find(it, 'at')[0], a); it.append(['uuid', q(uid())])
        elif k == 'pad':
            at = sx.find(it, 'at')[0]
            px, py = rot(float(at[1]), float(at[2]), a)
            pang = (float(at[3]) if len(at) > 3 else 0) + a
            set_angle(at, a)
            net = info['pads'].get(sx.uq(it[1]))
            sz = sx.find(it, 'size')[0]; dr = sx.find(it, 'drill')
            lys = [sx.uq(l) for l in sx.find(it, 'layers')[0][1:]]
            PADS.append(dict(ref=ref, num=sx.uq(it[1]), net=net, x=x + px, y=y + py, ang=pang, w=float(sz[1]), h=float(sz[2]), smd=it[2] == 'smd',
                             top=any(l in ('F.Cu', '*.Cu') for l in lys), npth=it[2] == 'np_thru_hole', drill=bool(dr)))
            if net: it.append(['net', q(net)])
            it.append(['uuid', q(uid())])
        elif k == 'fp_text':
            set_angle(sx.find(it, 'at')[0], a); it.append(['uuid', q(uid())])
        elif k == 'zone':
            for poly in sx.find(it, 'polygon'):
                for xy in sx.find(sx.find(poly, 'pts')[0], 'xy'):
                    gx, gy = rot(float(xy[1]), float(xy[2]), a)
                    xy[1], xy[2] = f'{CX + x + gx:g}', f'{CY + y + gy:g}'
            it[1:] = [l for l in it[1:] if not (isinstance(l, list) and l[0] == 'layers')]
            it.insert(1, ['layers', '"F.Cu"', '"In1.Cu"', '"In2.Cu"', '"B.Cu"']); it.append(['uuid', q(uid())])
        elif k.startswith('fp_'):
            it.append(['uuid', q(uid())])
        out.append(it)
    idx = next(i for i, it in enumerate(out) if isinstance(it, list) and it[0] == 'attr') if any(isinstance(it, list) and it[0] == 'attr' for it in out) else len(out)
    if ref in BACK:
        for i, it in enumerate(out):
            if isinstance(it, list) and it[0] == 'layer': out[i] = ['layer', '"B.Cu"']
    out[idx:idx] = [['path', q('/' + info['uuid'])], ['sheetname', '"/"'], ['sheetfile', q(NAME + '.kicad_sch')]]
    fablayer = q('B.Fab' if ref in BACK else 'F.Fab')
    for k, v in [('Datasheet', info.get('datasheet', '')), ('Description', info.get('description', ''))] + list(info['fields'].items()):
        out.insert(idx, sx.parse(f'(property {q(k)} {q(v)} (at 0 0 0) (unlocked yes) (layer {fablayer}) (hide yes) (uuid {q(uid())}) (effects (font (size 1 1) (thickness 0.15))))')[0])
    return sx.dump(out, 1)
def zone(net, layer, name):
    s = 32
    pts = ' '.join(f'(xy {CX + a} {CY + b})' for a, b in ((-s, -s), (s, -s), (s, s), (-s, s)))
    return (f'(zone (net {q(net)}) (layer {q(layer)}) (uuid {q(uid())}) (name {q(name)}) (hatch edge 0.5) (connect_pads (clearance 0.2)) (min_thickness 0.2) '
            f'(fill (thermal_gap 0.3) (thermal_bridge_width 0.4) (island_removal_mode 0)) (polygon (pts {pts})))')
layers = '''(layers (0 "F.Cu" signal) (4 "In1.Cu" power) (6 "In2.Cu" power) (2 "B.Cu" signal) (9 "F.Adhes" user "F.Adhesive") (11 "B.Adhes" user "B.Adhesive")
 (13 "F.Paste" user) (15 "B.Paste" user) (5 "F.SilkS" user "F.Silkscreen") (7 "B.SilkS" user "B.Silkscreen") (1 "F.Mask" user) (3 "B.Mask" user)
 (17 "Dwgs.User" user "User.Drawings") (19 "Cmts.User" user "User.Comments") (21 "Eco1.User" user "User.Eco1") (23 "Eco2.User" user "User.Eco2")
 (25 "Edge.Cuts" user) (27 "Margin" user) (31 "F.CrtYd" user "F.Courtyard") (29 "B.CrtYd" user "B.Courtyard") (35 "F.Fab" user) (33 "B.Fab" user))'''
def circle(r, layer, w=0.1):
    return f'(gr_circle (center {CX} {CY}) (end {CX + r} {CY}) (stroke (width {w}) (type solid)) (fill no) (layer {q(layer)}) (uuid {q(uid())}))'
head = (f'(kicad_pcb (version 20260206) (generator "pcbnew") (generator_version "10.0") (general (thickness 1.6) (legacy_teardrops no)) (paper "A4")\n'
        f'(title_block (title "HapticKnob controller") (rev "0.1") (comment 1 "Generated by hardware/tools/gen_pcb.py"))\n'
        + sx.dump(sx.parse(layers)[0]) + '\n(setup (pad_to_mask_clearance 0) (allow_soldermask_bridges_in_footprints no))\n')
body = [place(r) for r in parts]
exec(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'fanout.py'), encoding='utf-8').read())
extra = [circle(R_BOARD, 'Edge.Cuts'), circle(R_MOTOR, 'Cmts.User', 0.15), circle(35.0, 'Cmts.User', 0.15),
         f'(gr_text "Motor 34.5 mm (inner), dial 70 mm (outer)" (at {CX} {CY + 37}) (layer "Cmts.User") (uuid {q(uid())}) (effects (font (size 1 1) (thickness 0.15))))',
         *[f'(gr_text {q(t)} (at {CX + px} {CY + py} {ang % 360}) (layer {q(ly)}) (uuid {q(uid())}) (effects (font (size 0.9 0.9) (thickness 0.15)){mj}))'
           for t, px, py, ang, ly, mj in [('RST', *polar(26.4, 110)[:2], -20, 'F.SilkS', ''), ('BOOT', *polar(26.4, 70)[:2], 20, 'F.SilkS', ''),
                                          ('+', -22.4, 1.27, 0, 'B.SilkS', ' (justify mirror)'), ('-', -22.4, -1.27, 0, 'B.SilkS', ' (justify mirror)'), ('12-24V DC', -20.6, 0, 90, 'B.SilkS', ' (justify mirror)'),
                                          ('HapticKnob r0.1', 0, 18, 0, 'B.SilkS', ' (justify mirror)')]],
         *FANOUT, *SLOT_KEEPOUTS,
         zone('/GND', 'In1.Cu', 'GND plane'), zone('/VM', 'In2.Cu', 'VM plane')]
pcb = head + '\n'.join(body) + '\n' + '\n'.join(sx.dump(sx.parse(e)[0]) for e in extra) + '\n(embedded_fonts no)\n)\n'
sx.parse(pcb)
open(f'{OUT}/{NAME}.kicad_pcb', 'w', encoding='utf-8', newline='\n').write(pcb)
print('wrote board with', len(body), 'footprints')
print('test points:', ' '.join(f"{t}={parts[t]['value']}@{P[t][0]:.0f},{P[t][1]:.0f}" for t in tps))
