"""LCSC part numbers for the HapticKnob board, keyed by (value, footprint name).
Checked against LCSC / JLCPCB part pages on 2026-11-15. Basic = JLCPCB basic library (no feeder fee).
"""
LCSC = {
 # value, footprint suffix: (LCSC, MPN, basic)
 ('10k', 'R_0402'): ('C25744', '0402WGF1002TCE', True),
 ('10k 1%', 'R_0402'): ('C25744', '0402WGF1002TCE', True),
 ('4.7k', 'R_0402'): ('C25900', '0402WGF4701TCE', True),
 ('5.1k', 'R_0402'): ('C25905', '0402WGF5101TCE', True),
 ('1k', 'R_0402'): ('C11702', '0402WGF1001TCE', True),
 ('100k', 'R_0402'): ('C25741', '0402WGF1003TCE', True),
 ('2.2k', 'R_0402'): ('C25879', '0402WGF2201TCE', True),
 ('33k 1%', 'R_0402'): ('C25779', '0402WGF3302TCE', True),
 ('100n', 'C_0402'): ('C1525', 'CL05B104KO5NNNC', True),
 ('100n 16V', 'C_0402'): ('C1525', 'CL05B104KO5NNNC', True),
 ('1u', 'C_0402'): ('C52923', 'CL05A105KA5NQNC', True),
 ('10n 50V', 'C_0402'): ('C15195', 'CL05B103KB5NNNC', True),
 ('470n', 'C_0402'): ('C47339', 'CL05A474KP5NNNC', False),
 ('100n 50V', 'C_0603'): ('C14663', 'CC0603KRX7R9BB104', True),
 ('10u 25V', 'C_0805'): ('C15850', 'CL21A106KAYNNNE', True),
 ('22u 25V', 'C_0805'): ('C45783', 'CL21A226MAQNNNE', True),
 ('10u 50V', 'C_1206'): ('C13585', 'CL31A106KBHNNNE', False),
 ('4.7u 50V', 'C_1206'): ('C51205', 'CL31B475KBHNNNE', False),
 ('100u 35V', 'CP_Elec_6.3x7.7'): ('C4747966', 'RST100UF35V009', False),  # was C294520 (out of stock 2026-11-16)
 ('SS34', 'D_SMA'): ('C8678', 'SS34', True),
 ('SS16', 'D_SMA'): ('C2923925', 'SS16', False),
 ('SMAJ24A', 'D_SMA'): ('C113962', 'SMAJ24A', False),
 ('B5819W', 'D_SOD-123'): ('C8598', 'B5819W SL', True),
 ('1.1A 33V', 'Fuse_1812'): ('C70119', 'mSMD110-33V', False),
 ('LMR16006XDDCR', 'TSOT-23-6'): ('C87080', 'LMR16006XDDCR', False),
 ('22uH 1A', 'L_APV_ANR4030'): ('C167883', 'FNR4030S220MT', False),
 ('PWR green', 'LED_0603'): ('C12624', 'KT-0603G', True),
 ('STAT blue', 'LED_0603'): ('C2288', 'KT-0603B', False),
 ('FAULT red', 'LED_0603'): ('C2286', 'KT-0603R', True),
 ('ESP32-C3-WROOM-02-N4', 'ESP32-C3-WROOM-02'): ('C2934560', 'ESP32-C3-WROOM-02-N4', False),
 ('DRV8313PWPR', 'HTSSOP-28'): ('C92482', 'DRV8313PWPR', False),
 ('AS5600-ASOM', 'SOIC-8'): ('C79815', 'AS5600-ASOM', False),
 ('RESET', 'SW_SPST_EVQP7A'): ('C79167', 'EVQ-P7A01P', False),
 ('BOOT', 'SW_SPST_EVQP7A'): ('C79167', 'EVQ-P7A01P', False),
 ('MOTOR U V W', '53261-0371'): ('C293630', '532610371', False),
 ('EXT ENCODER', '53261-0471'): ('C696092', '532610471', False),
 ('USB-C', 'TYPE-C-31-M-12'): ('C165948', 'TYPE-C-31-M-12', False),
 ('USBLC6-2SC6', 'SOT-23-6'): ('C7519', 'USBLC6-2SC6', False),
 ('PWR 12-24V', 'MPT-0,5-2-2.54'): ('C3029316', '1725656 (Phoenix MPT 0,5/2-2,54)', False),
}
def lookup(value, footprint):
    for (v, f), r in LCSC.items():
        if v == value and f in footprint: return r
    return None
