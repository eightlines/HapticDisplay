"""Generate the HapticKnob KiCad schematic from a netlist description.

Usage: python3 gen_schematic.py <kicad share dir> <output dir>
Every pin gets a net label instead of drawn wires. Edit the PARTS section and re-run.
"""
import sys, os, uuid, json, copy, csv
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sx, lcsc_parts

KSHARE, OUT = sys.argv[1], sys.argv[2]
NAME = 'HapticKnob'
ROOT = str(uuid.uuid5(uuid.NAMESPACE_DNS, 'hapticknob.root'))
_n = [0]
def uid():
    _n[0] += 1
    return str(uuid.uuid5(uuid.NAMESPACE_DNS, 'hapticknob.%d' % _n[0]))
q = lambda s: '"' + str(s).replace('\\', '\\\\').replace('"', '\\"') + '"'

# ---------- project symbols (not in the stock KiCad library) ----------
def _pin(typ, x, y, a, name, num, length=2.54):
    f = '(effects (font (size 1.27 1.27)))'
    return f'(pin {typ} line (at {x} {y} {a}) (length {length}) (name {q(name)} {f}) (number {q(num)} {f}))'
def _prop(k, v, hide=True):
    return f'(property {q(k)} {q(v)} (at 0 0 0) (show_name no) (do_not_autoplace no) {"(hide yes)" if hide else ""} (effects (font (size 1.27 1.27))))'
def custom(name, ref, fp, ds, desc, w, h, pins):
    body = f'(symbol "{name}_0_1" (rectangle (start {-w} {h}) (end {w} {-h}) (stroke (width 0.254) (type default)) (fill (type background))))'
    ps = ' '.join(_pin(*p) for p in pins)
    return (f'(symbol {q(name)} (pin_names (offset 1.016)) (exclude_from_sim no) (in_bom yes) (on_board yes) (in_pos_files yes) '
            f'(duplicate_pin_numbers_are_jumpers no) {_prop("Reference", ref, False)} {_prop("Value", name, False)} '
            f'{_prop("Footprint", fp)} {_prop("Datasheet", ds)} {_prop("Description", desc)} {body} '
            f'(symbol "{name}_1_1" {ps}) (embedded_fonts no))')
L, Rr = -17.78, 17.78
drv_left = [('input', 'IN1', '27'), ('input', 'EN1', '26'), ('input', 'IN2', '25'), ('input', 'EN2', '24'), ('input', 'IN3', '23'),
            ('input', 'EN3', '22'), ('input', '~{RESET}', '16'), ('input', '~{SLEEP}', '17'), ('input', 'COMPP', '12'), ('input', 'COMPN', '13')]
drv_right = [('output', 'OUT1', '5'), ('output', 'OUT2', '8'), ('output', 'OUT3', '9'), ('open_collector', '~{FAULT}', '18'),
             ('open_collector', '~{COMPO}', '19'), ('power_out', 'V3P3OUT', '15'), ('passive', 'CP1', '1'), ('passive', 'CP2', '2'),
             ('passive', 'VCP', '3'), ('no_connect', 'NC', '21')]
drv_pins = [(t, L, 12.7 - 2.54 * i, 0, n, num) for i, (t, n, num) in enumerate(drv_left)]
drv_pins += [(t, Rr, 12.7 - 2.54 * i, 180, n, num) for i, (t, n, num) in enumerate(drv_right)]
drv_pins += [('power_in', -2.54, 20.32, 270, 'VM', '4'), ('power_in', 2.54, 20.32, 270, 'VM', '11')]
drv_pins += [('power_in', -7.62 + 2.54 * i, -20.32, 90, n, num) for i, (n, num) in enumerate(
    [('GND', '14'), ('GND', '20'), ('GND', '28'), ('EP', '29'), ('PGND1', '6'), ('PGND2', '7'), ('PGND3', '10')])]
CUSTOM = {
    'DRV8313PWP': custom('DRV8313PWP', 'U', 'Package_SO:HTSSOP-28-1EP_4.4x9.7mm_P0.65mm_EP3.4x9.5mm_Mask2.4x6.17mm_ThermalVias',
                         'https://www.ti.com/lit/ds/symlink/drv8313.pdf', 'Triple half-bridge driver, 8 to 60 V, 2.5 A peak, HTSSOP-28', 15.24, 17.78, drv_pins),
    'AS5600': custom('AS5600', 'U', 'Package_SO:SOIC-8_3.9x4.9mm_P1.27mm', 'https://look.ams-osram.com/m/7059eac7531a86fd/original/AS5600-DS000365.pdf',
                     '12-bit magnetic rotary position sensor, I2C, SOIC-8', 7.62, 7.62,
                     [('power_in', -2.54, 10.16, 270, 'VDD5V', '1'), ('power_in', 2.54, 10.16, 270, 'VDD3V3', '2'),
                      ('bidirectional', -10.16, 2.54, 0, 'SDA', '6'), ('input', -10.16, 0, 0, 'SCL', '7'), ('input', -10.16, -2.54, 0, 'DIR', '8'),
                      ('output', 10.16, 2.54, 180, 'OUT', '3'), ('bidirectional', 10.16, 0, 180, 'PGO', '5'), ('power_in', 0, -10.16, 90, 'GND', '4')]),
}
custom_lib = '(kicad_symbol_lib (version 20251024) (generator "gen_schematic") (generator_version "10.0") ' + ' '.join(CUSTOM.values()) + ')'
CUSTOM_PARSED = {k: sx.parse(v)[0] for k, v in CUSTOM.items()}

# ---------- symbol lookup ----------
used = {}
def get_symbol(lib_id):
    if lib_id in used: return used[lib_id]
    lib, name = lib_id.split(':')
    if lib == NAME:
        sym = copy.deepcopy(CUSTOM_PARSED[name])
    else:
        d = sx.lib(f'{KSHARE}/symbols/{lib}.kicad_sym')
        sym = copy.deepcopy(d[name])
        ext = sx.find(sym, 'extends')
        if ext:
            base_name = sx.uq(ext[0][1]); base = copy.deepcopy(d[base_name])
            assert not sx.find(base, 'extends'), lib_id
            props = sx.find(sym, 'property')
            new = [x for x in base if not (isinstance(x, list) and x[0] == 'property')]
            idx = next(i for i, x in enumerate(new) if isinstance(x, list) and x[0] == 'symbol')
            new[idx:idx] = props
            for x in new:
                if isinstance(x, list) and x[0] == 'symbol':
                    x[1] = q(name + sx.uq(x[1])[len(base_name):])
            sym = new
    sym[1] = q(lib_id)
    used[lib_id] = sym
    return sym

# ---------- schematic items ----------
items, labels, refs, bom, NC_PINS, PCB = [], {}, {}, [], [], {}
def prop(k, v, x, y, hide=False, just=None):
    j = f'(justify {just})' if just else ''
    return f'(property {q(k)} {q(v)} (at {x:.2f} {y:.2f} 0) {"(hide yes)" if hide else ""} (show_name no) (do_not_autoplace no) (effects (font (size 1.27 1.27)) {j}))'
LAB = {0: (180, 'right bottom'), 180: (0, 'left bottom'), 270: (90, 'left bottom'), 90: (270, 'right bottom')}
def part(lib_id, value, x, y, nets, fp=None, **fields):
    """Place a symbol. nets maps pin number or pin name to a net name; None means not connected."""
    sym = get_symbol(lib_id)
    P = {sx.uq(p[1]): sx.uq(p[2]) for p in sx.find(sym, 'property')}
    prefix = P['Reference']
    refs[prefix] = refs.get(prefix, 0) + 1
    ref = f'{prefix}{refs[prefix]:02d}' if prefix.startswith('#') else f'{prefix}{refs[prefix]}'
    fp = fp if fp is not None else P.get('Footprint', '')
    pins = sx.pins(sym)
    xs = [p['x'] for p in pins] or [0]; ys = [p['y'] for p in pins] or [0]
    wide = (max(xs) - min(xs)) > 0.1; tall = (max(ys) - min(ys)) > 0.1
    if len(pins) > 2 or (wide and tall):
        rp = (x + min(xs) + 2.54, y - max(ys) - 1.27, 'left'); vp = (x + min(xs) + 2.54, y - min(ys) + 2.54, 'left')
    elif tall or not pins:
        rp = (x + 2.54, y - 1.27, 'left'); vp = (x + 2.54, y + 1.27, 'left')
    else:
        rp = (x, y - 3.3, None); vp = (x, y + 3.6, None)
    hidden = prefix.startswith('#')
    in_bom = 'no' if (prefix in ('TP', 'H', 'JP') or hidden) else 'yes'
    su = uid(); padnets = {}
    s = [f'(symbol (lib_id {q(lib_id)}) (at {x:.2f} {y:.2f} 0) (unit 1) (body_style 1) (exclude_from_sim no) (in_bom {in_bom}) (on_board yes) (in_pos_files yes) (dnp no) (uuid {q(su)})',
         prop('Reference', ref, rp[0], rp[1], hidden, rp[2]), prop('Value', value, vp[0], vp[1], False, vp[2]),
         prop('Footprint', fp, x, y, True), prop('Datasheet', P.get('Datasheet', ''), x, y, True), prop('Description', P.get('Description', ''), x, y, True)]
    hit = lcsc_parts.lookup(value, fp or '') if not hidden and prefix not in ('TP', 'H', 'JP') else None
    if hit: fields = {**fields, 'LCSC': hit[0], 'MPN': fields.get('MPN') or hit[1]}
    for k, v in fields.items(): s.append(prop(k, v, x, y, True))
    seen = set()
    for p in pins:
        if p['num'] not in seen:
            s.append(f'(pin {q(p["num"])} (uuid {q(uid())}))'); seen.add(p['num'])
        key = p['num'] if p['num'] in nets else p['name']
        if key not in nets: raise SystemExit(f'{ref} {lib_id}: no net for pin {p["num"]} {p["name"]}')
        net = nets[key]
        pos = (round(x + p['x'], 2), round(y - p['y'], 2))
        padnets[p['num']] = ('/' + net) if net is not None else f'unconnected-({ref}-{p["name"]}-Pad{p["num"]})'
        if p['type'] == 'no_connect': continue
        if net is None:
            NC_PINS.append(pos); continue
        if pos in labels and labels[pos][0] != net: raise SystemExit(f'{ref}: label clash at {pos}: {labels[pos][0]} vs {net}')
        labels[pos] = (net, p['a'])
    s.append(f'(instances (project {q(NAME)} (path {q("/" + ROOT)} (reference {q(ref)}) (unit 1)))))')
    items.append(' '.join(s))
    if not hidden: PCB[ref] = dict(uuid=su, footprint=fp, value=value, pads=padnets, fields=fields, datasheet=P.get('Datasheet', ''), description=P.get('Description', ''))
    if in_bom == 'yes' and not hidden: bom.append((ref, value, fp, fields.get('MPN', ''), fields.get('LCSC', '')))
    return ref
def text(t, x, y, size=2.5):
    items.append(f'(text {q(t)} (exclude_from_sim no) (at {x} {y} 0) (effects (font (size {size} {size}) (bold yes)) (justify left bottom)) (uuid {q(uid())}))')

G = 2.54
R0402, C0402, C0603, C0805, C1206 = 'Resistor_SMD:R_0402_1005Metric', 'Capacitor_SMD:C_0402_1005Metric', 'Capacitor_SMD:C_0603_1608Metric', 'Capacitor_SMD:C_0805_2012Metric', 'Capacitor_SMD:C_1206_3216Metric'
def Rs(v, x, y, a, b, **f): return part('Device:R', v, x, y, {'1': a, '2': b}, R0402, **f)
def Cs(v, x, y, a, b, fp=C0402, **f): return part('Device:C', v, x, y, {'1': a, '2': b}, fp, **f)
def flag(x, y, net): part('power:PWR_FLAG', 'PWR_FLAG', x, y, {'1': net})
def tp(x, y, net): return part('Connector:TestPoint', net, x, y, {'1': net}, 'TestPoint:TestPoint_Pad_D1.5mm')

# =================== PARTS ===================
# ---- Power input ----
X, Y = 30 * G, 25 * G
text('POWER INPUT: 12 to 24 V DC. USB powers the logic only.', X - 10, Y - 28)
part('Connector_Generic:Conn_01x02', 'PWR 12-24V', X, Y, {'1': 'VIN_RAW', '2': 'GND'}, 'TerminalBlock_Phoenix:TerminalBlock_Phoenix_MPT-0,5-2-2.54_1x02_P2.54mm_Horizontal', MPN='MPT 0,5/2-2,54 (1725656) or KF120-2.54-2P')
part('Device:Polyfuse', '1.1A 33V', X + 10 * G, Y, {'1': 'VIN_RAW', '2': 'VIN_F'}, 'Fuse:Fuse_1812_4532Metric', MPN='1812L110/33')
part('Diode:SS34', 'SS34', X + 26 * G, Y, {'1': 'VM', '2': 'VIN_F'}, MPN='SS34', LCSC='C8678')
part('Diode:SMAJ24A', 'SMAJ24A', X + 44 * G, Y, {'1': 'VM', '2': 'GND'}, MPN='SMAJ24A')
part('Device:C_Polarized', '100u 35V', X + 56 * G, Y, {'1': 'VM', '2': 'GND'}, 'Capacitor_SMD:CP_Elec_6.3x7.7')
Cs('10u 50V', X + 62 * G, Y, 'VM', 'GND', C1206)
Cs('100n 50V', X + 68 * G, Y, 'VM', 'GND', C0603)
flag(X + 74 * G, Y, 'VM'); flag(X + 78 * G, Y, 'VIN_RAW'); flag(X + 82 * G, Y, 'GND'); flag(X + 86 * G, Y, 'VIN_F')
# ---- 3.3 V buck ----
X, Y = 30 * G, 48 * G
text('3.3 V BUCK: LMR16006X (4 to 60 V in, 0.6 A). Fed from VM or USB through diodes.', X - 10, Y - 28)
part('Device:D_Schottky', 'B5819W', X, Y, {'1': 'VBUCK', '2': 'VM'}, 'Diode_SMD:D_SOD-123', MPN='B5819W')
part('Device:D_Schottky', 'B5819W', X + 18 * G, Y, {'1': 'VBUCK', '2': 'VBUS'}, 'Diode_SMD:D_SOD-123', MPN='B5819W')
Cs('4.7u 50V', X + 30 * G, Y, 'VBUCK', 'GND', C1206); Cs('100n 50V', X + 36 * G, Y, 'VBUCK', 'GND', C0603)
part('Regulator_Switching:LMR16006YQ', 'LMR16006XDDCR', X + 50 * G, Y, {'VIN': 'VBUCK', '~{SHDN}': None, 'GND': 'GND', 'SW': 'BUCK_SW', 'CB': 'BUCK_CB', 'FB': 'BUCK_FB'}, 'Package_TO_SOT_SMD:TSOT-23-6', MPN='LMR16006XDDCR')
Cs('100n 50V', X + 64 * G, Y, 'BUCK_CB', 'BUCK_SW', C0603)
part('Device:D_Schottky', 'SS16', X + 76 * G, Y, {'1': 'BUCK_SW', '2': 'GND'}, 'Diode_SMD:D_SMA', MPN='SS16')
part('Device:L', '22uH 1A', X + 88 * G, Y, {'1': 'BUCK_SW', '2': '+3V3'}, 'Inductor_SMD:L_APV_ANR4030')
Rs('33k 1%', X + 94 * G, Y, '+3V3', 'BUCK_FB'); Rs('10k 1%', X + 100 * G, Y, 'BUCK_FB', 'GND')
Cs('22u 25V', X + 106 * G, Y, '+3V3', 'GND', C0805); Cs('22u 25V', X + 112 * G, Y, '+3V3', 'GND', C0805)
flag(X + 118 * G, Y, '+3V3'); flag(X + 122 * G, Y, 'VBUCK')
Rs('2.2k', X + 30 * G, Y + 14 * G, '+3V3', 'LED_PWR')
part('Device:LED', 'PWR green', X + 42 * G, Y + 14 * G, {'1': 'GND', '2': 'LED_PWR'}, 'LED_SMD:LED_0603_1608Metric')
# ---- MCU ----
X, Y = 45 * G, 84 * G
text('MCU: ESP32-C3-WROOM-02. USB serial/JTAG on IO18/IO19.', 20 * G, Y - 62)
mcu = {'3V3': '+3V3', 'EN': 'MCU_EN', 'GND': 'GND', 'IO0': 'I2C_SDA', 'IO1': 'I2C_SCL', 'IO2': 'IO2', 'IO3': 'VM_SENSE', 'IO4': 'PWM_A', 'IO5': 'PWM_B',
       'IO6': 'PWM_C', 'IO7': 'DRV_EN', 'IO8': 'LED_STAT', 'IO9': 'BOOT', 'IO10': 'DRV_NFAULT', 'IO18': 'USB_DN', 'IO19': 'USB_DP', 'IO20/RXD': 'UART_RX', 'IO21/TXD': 'UART_TX'}
part('RF_Module:ESP32-C3-WROOM-02', 'ESP32-C3-WROOM-02-N4', X, Y, mcu, MPN='ESP32-C3-WROOM-02-N4')
x = X + 24 * G
Cs('10u 25V', x, Y - 12 * G, '+3V3', 'GND', C0805); Cs('100n', x + 6 * G, Y - 12 * G, '+3V3', 'GND')
Rs('10k', x + 12 * G, Y - 12 * G, '+3V3', 'MCU_EN'); Cs('1u', x + 18 * G, Y - 12 * G, 'MCU_EN', 'GND')
Rs('10k', x + 24 * G, Y - 12 * G, '+3V3', 'BOOT'); Rs('10k', x + 30 * G, Y - 12 * G, '+3V3', 'LED_STAT'); Rs('10k', x + 36 * G, Y - 12 * G, '+3V3', 'IO2')
Rs('1k', x + 42 * G, Y - 12 * G, '+3V3', 'LED_STAT_A')
part('Device:LED', 'STAT blue', x + 6 * G, Y + 4 * G, {'1': 'LED_STAT', '2': 'LED_STAT_A'}, 'LED_SMD:LED_0603_1608Metric')
part('Switch:SW_Push', 'RESET', x + 26 * G, Y + 4 * G, {'1': 'MCU_EN', '2': 'GND'}, 'Button_Switch_SMD:SW_SPST_EVQP7A', MPN='EVQ-P7A01P')
part('Switch:SW_Push', 'BOOT', x + 46 * G, Y + 4 * G, {'1': 'BOOT', '2': 'GND'}, 'Button_Switch_SMD:SW_SPST_EVQP7A', MPN='EVQ-P7A01P')
Rs('100k', x, Y + 16 * G, 'VM', 'VM_SENSE'); Rs('10k', x + 6 * G, Y + 16 * G, 'VM_SENSE', 'GND'); Cs('100n', x + 12 * G, Y + 16 * G, 'VM_SENSE', 'GND')
text('VM sense: 24 V reads as 2.18 V', x + 16 * G, Y + 16 * G, 1.5)
# ---- Motor driver ----
X, Y = 165 * G, 30 * G
text('MOTOR DRIVER: DRV8313, 3PWM. EN pulled low so the motor is off at boot.', X - 40, Y - 42)
drv = {'IN1': 'PWM_A', 'IN2': 'PWM_B', 'IN3': 'PWM_C', 'EN1': 'DRV_EN', 'EN2': 'DRV_EN', 'EN3': 'DRV_EN', '~{RESET}': 'DRV_NRST', '~{SLEEP}': 'DRV_NSLP',
       'COMPP': 'GND', 'COMPN': 'GND', 'OUT1': 'MOT_U', 'OUT2': 'MOT_V', 'OUT3': 'MOT_W', '~{FAULT}': 'DRV_NFAULT', '~{COMPO}': None, 'V3P3OUT': 'DRV_V3P3',
       'CP1': 'DRV_CP1', 'CP2': 'DRV_CP2', 'VCP': 'DRV_VCP', 'NC': None, 'VM': 'VM', 'GND': 'GND', 'EP': 'GND', 'PGND1': 'GND', 'PGND2': 'GND', 'PGND3': 'GND'}
part(NAME + ':DRV8313PWP', 'DRV8313PWPR', X, Y, drv, MPN='DRV8313PWPR', LCSC='C92482')
x = X + 22 * G
Cs('100n 50V', x, Y - 6 * G, 'VM', 'GND', C0603); Cs('100n 50V', x + 6 * G, Y - 6 * G, 'VM', 'GND', C0603)
Cs('10n 50V', x + 12 * G, Y - 6 * G, 'DRV_CP1', 'DRV_CP2'); Cs('100n 16V', x + 18 * G, Y - 6 * G, 'DRV_VCP', 'VM')
Cs('470n', x + 24 * G, Y - 6 * G, 'DRV_V3P3', 'GND')
Rs('10k', x, Y + 10 * G, '+3V3', 'DRV_NRST'); Rs('10k', x + 6 * G, Y + 10 * G, '+3V3', 'DRV_NSLP')
Rs('10k', x + 12 * G, Y + 10 * G, '+3V3', 'DRV_NFAULT'); Rs('10k', x + 18 * G, Y + 10 * G, 'DRV_EN', 'GND')
Rs('1k', x + 24 * G, Y + 10 * G, '+3V3', 'LED_FLT_A')
part('Device:LED', 'FAULT red', x + 30 * G, Y + 24 * G, {'1': 'DRV_NFAULT', '2': 'LED_FLT_A'}, 'LED_SMD:LED_0603_1608Metric')
part('Connector_Generic:Conn_01x03', 'MOTOR U V W', x + 40 * G, Y + 10 * G, {'1': 'MOT_U', '2': 'MOT_V', '3': 'MOT_W'}, 'Connector_Molex:Molex_PicoBlade_53261-0371_1x03-1MP_P1.25mm_Horizontal', MPN='53261-0371')
# ---- Encoder ----
X, Y = 165 * G, 72 * G
text('ENCODER: AS5600 on the motor axis. Cut JP1 and JP2 to use an external encoder on the 4-pin header instead.', X - 80, Y - 42)
part(NAME + ':AS5600', 'AS5600-ASOM', X, Y, {'VDD5V': '+3V3', 'VDD3V3': '+3V3', 'SDA': 'ENC_SDA', 'SCL': 'ENC_SCL', 'DIR': 'ENC_DIR', 'OUT': 'ENC_OUT', 'PGO': 'ENC_PGO', 'GND': 'GND'}, MPN='AS5600-ASOM')
x = X + 22 * G
Cs('100n', x, Y, '+3V3', 'GND'); Cs('1u', x + 6 * G, Y, '+3V3', 'GND')
Rs('10k', x + 12 * G, Y, '+3V3', 'ENC_DIR'); Rs('10k', x + 18 * G, Y, 'ENC_PGO', 'GND')
Rs('4.7k', x + 24 * G, Y, '+3V3', 'I2C_SDA'); Rs('4.7k', x + 30 * G, Y, '+3V3', 'I2C_SCL')
part('Jumper:SolderJumper_2_Bridged', 'SDA', X - 30 * G, Y + 16 * G, {'1': 'I2C_SDA', '2': 'ENC_SDA'}, 'Jumper:SolderJumper-2_P1.3mm_Bridged_Pad1.0x1.5mm')
part('Jumper:SolderJumper_2_Bridged', 'SCL', X - 10 * G, Y + 16 * G, {'1': 'I2C_SCL', '2': 'ENC_SCL'}, 'Jumper:SolderJumper-2_P1.3mm_Bridged_Pad1.0x1.5mm')
part('Connector_Generic:Conn_01x04', 'EXT ENCODER', X + 16 * G, Y + 16 * G, {'1': '+3V3', '2': 'GND', '3': 'I2C_SCL', '4': 'I2C_SDA'}, 'Connector_Molex:Molex_PicoBlade_53261-0471_1x04-1MP_P1.25mm_Horizontal', MPN='53261-0471')
# ---- USB ----
X, Y = 165 * G, 118 * G
text('USB-C: firmware upload and JTAG debug', X - 40, Y - 62)
usb = {'VBUS': 'VBUS', 'GND': 'GND', 'CC1': 'USB_CC1', 'CC2': 'USB_CC2', 'D+': 'USB_DP', 'D-': 'USB_DN', 'SBU1': None, 'SBU2': None, 'SHIELD': 'GND'}
part('Connector:USB_C_Receptacle_USB2.0_16P', 'USB-C', X, Y, usb, 'Connector_USB:USB_C_Receptacle_HRO_TYPE-C-31-M-12', MPN='TYPE-C-31-M-12', LCSC='C165948')
x = X + 24 * G
Rs('5.1k', x, Y - 6 * G, 'USB_CC1', 'GND'); Rs('5.1k', x + 6 * G, Y - 6 * G, 'USB_CC2', 'GND')
part('Power_Protection:USBLC6-2SC6', 'USBLC6-2SC6', x + 22 * G, Y - 6 * G, {'1': 'USB_DN', '6': 'USB_DN', '3': 'USB_DP', '4': 'USB_DP', '5': 'VBUS', '2': 'GND'}, MPN='USBLC6-2SC6', LCSC='C7519')
flag(x + 36 * G, Y - 6 * G, 'VBUS')
# ---- Test points and mechanical ----
X, Y = 20 * G, 142 * G
text('TEST POINTS', X - 10, Y - 24)
for i, n in enumerate(['VIN_RAW', 'VM', 'VBUS', '+3V3', 'GND', 'GND', 'PWM_A', 'PWM_B', 'PWM_C', 'DRV_EN', 'DRV_NFAULT', 'DRV_NRST', 'DRV_NSLP',
                       'I2C_SDA', 'I2C_SCL', 'ENC_OUT', 'MOT_U', 'MOT_V', 'MOT_W', 'UART_TX', 'UART_RX', 'IO2', 'VM_SENSE', 'MCU_EN', 'BOOT']):
    tp(X + i * 6 * G, Y, n)
Y += 14 * G
text('MOUNTING: H1 and H2 motor slots (copied from the kit board), H3 to H5 case (M3)', X - 10, Y - 10)
for i in range(2): part('Mechanical:MountingHole', 'Motor slot M2.5', X + i * 16 * G, Y, {}, NAME + ':MotorSlot_3.1x4.7mm')
for i in range(3): part('Mechanical:MountingHole', 'M3 case', X + (2 + i) * 16 * G, Y, {}, 'MountingHole:MountingHole_3.2mm_M3')
# =================== OUTPUT ===================
out = []
for pos, (net, a) in sorted(labels.items()):
    la, j = LAB[a]
    out.append(f'(label {q(net)} (at {pos[0]} {pos[1]} {la}) (effects (font (size 1.27 1.27)) (justify {j})) (uuid {q(uid())}))')
for pos in NC_PINS: out.append(f'(no_connect (at {pos[0]} {pos[1]}) (uuid {q(uid())}))')
libsyms = '\n'.join(sx.dump(s) for s in used.values())
sch = (f'(kicad_sch (version 20260306) (generator "eeschema") (generator_version "10.0") (uuid {q(ROOT)}) (paper "A2")\n'
       f'(title_block (title "HapticKnob controller") (rev "0.1") (comment 1 "Generated by hardware/tools/gen_schematic.py"))\n'
       f'(lib_symbols\n{libsyms}\n)\n' + '\n'.join(items) + '\n' + '\n'.join(out) +
       '\n(sheet_instances (path "/" (page "1")))\n(embedded_fonts no)\n)\n')
os.makedirs(OUT + '/reports', exist_ok=True)
open(f'{OUT}/{NAME}.kicad_sch', 'w', encoding='utf-8', newline='\n').write(sx.dump(sx.parse(sch)[0]) + '\n')
open(f'{OUT}/{NAME}.kicad_sym', 'w', encoding='utf-8', newline='\n').write(sx.dump(sx.parse(custom_lib)[0]) + '\n')
open(f'{OUT}/sym-lib-table', 'w', encoding='utf-8', newline='\n').write(
    f'(sym_lib_table\n\t(version 7)\n\t(lib (name "{NAME}") (type "KiCad") (uri "${{KIPRJMOD}}/{NAME}.kicad_sym") (options "") (descr "HapticKnob project symbols"))\n)\n')
if not os.path.exists(f'{OUT}/{NAME}.kicad_pro'):
    pro = json.load(open(f'{KSHARE}/template/kicad.kicad_pro', encoding='utf-8'))
    pro.setdefault('meta', {})['filename'] = f'{NAME}.kicad_pro'
    json.dump(pro, open(f'{OUT}/{NAME}.kicad_pro', 'w', encoding='utf-8', newline='\n'), indent=2)
w = csv.writer(open(f'{OUT}/reports/parts_list.csv', 'w', encoding='utf-8', newline=''))
w.writerow(['Reference', 'Value', 'Footprint', 'MPN', 'LCSC'])
for r in bom: w.writerow(r)
json.dump(PCB, open(f'{OUT}/reports/parts.json', 'w', encoding='utf-8'), indent=1)
nets = {}
for net, _ in labels.values(): nets.setdefault(net, []).append(1)
print('parts', len(bom), 'nets', len(nets), 'labels', len(labels), 'no-connects', len(NC_PINS), 'single-pin nets:', sorted(n for n, c in nets.items() if len(c) == 1))
