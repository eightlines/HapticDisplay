"""Turning drawing for the wooden dial, printed at 1:1 on A4 landscape (check the 50 mm scale bar).
Run from hardware/case:  python3 dial_drawing.py  ->  dial_turning_drawing.pdf
"""
import os, sys
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import Polygon, Rectangle
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gen_case as gc

R = gc.R_OUT
H = gc.Z_DIAL_TOP - gc.Z_DIAL_BOT                 # 18.4
B1R, B1D = gc.DIAL_BORE_R, gc.DIAL_BORE_TOP - gc.Z_DIAL_BOT   # rotor clearance bore
B2R, B2D = gc.HUB_BORE_R, gc.Z_HUB_TOP - gc.Z_DIAL_BOT        # hub bore (glue)
CH = 1.0

W_MM, H_MM = 297, 210
fig = plt.figure(figsize=(W_MM / 25.4, H_MM / 25.4))
ax = fig.add_axes([0, 0, 1, 1]); ax.set_xlim(0, W_MM); ax.set_ylim(0, H_MM); ax.set_aspect('equal'); ax.axis('off')

# ---- section view (full width, top of dial up), origin at the axis / dial underside
ox, oy = 100, 95
def P(x, y): return (ox + x, oy + y)
for s in (-1, 1):
    prof = [(s * B1R, 0), (s * R, 0), (s * R, H - CH), (s * (R - CH), H), (0, H), (0, B2D), (s * B2R, B2D), (s * B2R, B1D), (s * B1R, B1D)]
    ax.add_patch(Polygon([P(*p) for p in prof], closed=True, facecolor='#e8d3b4', edgecolor='black', lw=1.0, hatch='///'))
ax.plot([ox, ox], [oy - 8, oy + H + 8], color='black', lw=0.5, ls=(0, (8, 3, 2, 3)))

def dim_h(x0, x1, y, text, off=0):
    ax.annotate('', P(x0, y), P(x1, y), arrowprops=dict(arrowstyle='<->', lw=0.6))
    ax.text(ox + (x0 + x1) / 2, oy + y + 1.2 + off, text, ha='center', va='bottom', fontsize=8)
def dim_v(x, y0, y1, text, side=1):
    ax.annotate('', P(x, y0), P(x, y1), arrowprops=dict(arrowstyle='<->', lw=0.6))
    ax.text(ox + x + side * 1.5, oy + (y0 + y1) / 2, text, ha='left' if side > 0 else 'right', va='center', fontsize=8)
def ext(x, y0, y1): ax.plot([ox + x, ox + x], [oy + y0, oy + y1], color='black', lw=0.35)
def exth(y, x0, x1): ax.plot([ox + x0, ox + x1], [oy + y, oy + y], color='black', lw=0.35)

ext(-R, H, H + 14); ext(R, H, H + 14); dim_h(-R, R, H + 12, f'Ø{2 * R:.1f}  outside')
ext(-B2R, B2D, -22); ext(B2R, B2D, -22); dim_h(-B2R, B2R, -21, f'Ø{2 * B2R:.1f} +0.1/−0  hub bore (glue)')
ext(-B1R, 0, -8); ext(B1R, 0, -8); dim_h(-B1R, B1R, -7, f'Ø{2 * B1R:.1f}  rotor clearance bore', off=-0.4)
exth(H, R, R + 12); exth(0, R, R + 12); dim_v(R + 10, 0, H, f'{H:.1f}  overall')
exth(B1D, -B1R, -R - 10); exth(B2D, -B2R, -R - 22); exth(0, -B1R, -R - 22)
dim_v(-R - 8, 0, B1D, f'{B1D:.1f}', side=-1); dim_v(-R - 20, 0, B2D, f'{B2D:.1f}', side=-1)
ax.text(ox + R - 2, oy + H + 2.0, f'{CH:.0f} × 45° chamfer', fontsize=7, ha='right')
exth(B2D, B2R, R + 24); dim_v(R + 22, B2D, H, f'{H - B2D:.1f}  top')

# ---- notes
notes = [
    'HapticKnob dial: wood, turned. Scale 1:1 on A4; the bar below must measure 50 mm.',
    '',
    f'1. Face the underside flat first; it runs {gc.GAP} mm above the printed base, so keep it true.',
    f'2. Bore Ø{2 * B1R:.1f} to {B1D:.1f} deep (clears the motor rotor, Ø34.5, by 1 mm all round).',
    f'3. Bore Ø{2 * B2R:.1f} to {B2D:.1f} deep with a flat floor. The printed hub (Ø{2 * gc.HUB_R:.0f} × {gc.HUB_T:.0f})',
    '    must slide in with a light push; the hub top seats on this floor.',
    '4. Keep both bores concentric with the outside; any runout shows as wobble.',
    '5. Reverse and finish the top. Shape the top and the outside edge as you like,',
    f'    but keep at least 3 mm of wood over the hub and the outside at Ø{2 * R:.0f} near the base.',
    '6. Glue: screw the hub to the motor first, then epoxy the dial onto it with the motor',
    '    mounted, so the dial sets square to the rotor. Grooves in the hub hold the epoxy.',
    '7. Weight: about 35 to 45 g in hardwood. A heavier dial adds inertia',
    '    and softens light detents.',
]
for i, t in enumerate(notes):
    ax.text(165, 190 - i * 5.2, t, fontsize=7.6, va='top', family='DejaVu Sans')

# scale bar and title block
ax.add_patch(Rectangle((20, 15), 50, 2.5, facecolor='black'))
ax.text(20, 19.5, '0', fontsize=7); ax.text(70, 19.5, '50 mm', fontsize=7, ha='right')
ax.text(20, 195, 'HapticKnob — wooden dial, section through the axis', fontsize=12, weight='bold')
ax.text(20, 188, f'Dimensions in mm. Generated from hardware/case/gen_case.py (dial Ø{2 * R:.0f}).', fontsize=8)
ax.add_patch(Rectangle((5, 5), W_MM - 10, H_MM - 10, fill=False, lw=0.6))
out = sys.argv[1] if len(sys.argv) > 1 else 'dial_turning_drawing.pdf'
fig.savefig(out)
fig.savefig(out.replace('.pdf', '.png'), dpi=110)
print('wrote', out)
