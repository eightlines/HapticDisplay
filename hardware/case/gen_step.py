"""Write simple STEP solids (boxes and Z-axis cylinders/tubes) for parts KiCad has no 3D model for:
the 2804 motor, the two 6.8 mm spacers, and stand-ins for the USB-C receptacle (J4) and fuse (F1).

Coordinates match `kicad-cli pcb export step --drill-origin`: origin at the board centre, +Y north,
board bottom at Z = 0 and board top at Z = 1.6. Import both STEP files into Fusion 360 at the origin.

Run from hardware/case:  python3 gen_step.py [out.step]
"""
import sys, math, datetime

PCB_T = 1.6                       # board top in the KiCad STEP
Z_FACE = PCB_T + 6.8              # motor stator face, on the spacers
R_M = 34.5 / 2
R_BORE = 6.5 / 2                  # hollow shaft

class Step:
    def __init__(s): s.ents = []
    def add(s, txt): s.ents.append(txt); return f'#{len(s.ents)}'
    def pt(s, p): return s.add(f"CARTESIAN_POINT('',({p[0]:.6f},{p[1]:.6f},{p[2]:.6f}))")
    def dir(s, d): return s.add(f"DIRECTION('',({d[0]:.6f},{d[1]:.6f},{d[2]:.6f}))")
    def ax(s, o, z=(0, 0, 1), x=(1, 0, 0)): return s.add(f"AXIS2_PLACEMENT_3D('',{s.pt(o)},{s.dir(z)},{s.dir(x)})")
    def vtx(s, p): return s.add(f"VERTEX_POINT('',{s.pt(p)})")
    def line_edge(s, va, pa, vb, pb):
        d = [b - a for a, b in zip(pa, pb)]; L = math.sqrt(sum(c * c for c in d)); d = [c / L for c in d]
        ln = s.add(f"LINE('',{s.pt(pa)},{s.add(f'VECTOR({chr(39)}{chr(39)},{s.dir(d)},{L:.6f})')})")
        return s.add(f"EDGE_CURVE('',{va},{vb},{ln},.T.)")
    def circle_edge(s, c, r, v):
        circ = s.add(f"CIRCLE('',{s.ax(c)},{r:.6f})")
        return s.add(f"EDGE_CURVE('',{v},{v},{circ},.T.)")
    def oe(s, e, fwd): return s.add(f"ORIENTED_EDGE('',*,*,{e},{'.T.' if fwd else '.F.'})")
    def loop(s, oes): return s.add(f"EDGE_LOOP('',({','.join(oes)}))")
    def face(s, bounds, surf, same):
        bs = [s.add(f"{'FACE_OUTER_BOUND' if i == 0 else 'FACE_BOUND'}('',{lp},{'.T.' if o else '.F.'})") for i, (lp, o) in enumerate(bounds)]
        return s.add(f"ADVANCED_FACE('',({','.join(bs)}),{surf},{'.T.' if same else '.F.'})")
    def plane(s, o): return s.add(f"PLANE('',{s.ax(o)})")
    def solid(s, name, faces):
        sh = s.add(f"CLOSED_SHELL('',({','.join(faces)}))")
        return s.add(f"MANIFOLD_SOLID_BREP('{name}',{sh})")

    # ---- primitives
    def box(s, name, x0, x1, y0, y1, z0, z1):
        P = {(i, j, k): (x, y, z) for i, x in enumerate((x0, x1)) for j, y in enumerate((y0, y1)) for k, z in enumerate((z0, z1))}
        V = {k: s.vtx(p) for k, p in P.items()}; E = {}
        def edge(a, b):
            if (b, a) in E: return s.oe(E[(b, a)], False)
            if (a, b) not in E: E[(a, b)] = s.line_edge(V[a], P[a], V[b], P[b])
            return s.oe(E[(a, b)], True)
        # each face: corner keys counter-clockwise seen from outside, and the outward normal
        F = [([(0, 0, 0), (0, 1, 0), (1, 1, 0), (1, 0, 0)], (0, 0, -1)), ([(0, 0, 1), (1, 0, 1), (1, 1, 1), (0, 1, 1)], (0, 0, 1)),
             ([(0, 0, 0), (1, 0, 0), (1, 0, 1), (0, 0, 1)], (0, -1, 0)), ([(0, 1, 0), (0, 1, 1), (1, 1, 1), (1, 1, 0)], (0, 1, 0)),
             ([(0, 0, 0), (0, 0, 1), (0, 1, 1), (0, 1, 0)], (-1, 0, 0)), ([(1, 0, 0), (1, 1, 0), (1, 1, 1), (1, 0, 1)], (1, 0, 0))]
        faces = []
        for ks, n in F:
            lp = s.loop([edge(ks[i], ks[(i + 1) % 4]) for i in range(4)])
            o = P[ks[0]]; xd = [b - a for a, b in zip(P[ks[0]], P[ks[1]])]; L = math.sqrt(sum(c * c for c in xd)); xd = [c / L for c in xd]
            pl = s.add(f"PLANE('',{s.ax(o, n, xd)})")
            faces.append(s.face([(lp, True)], pl, True))
        return s.solid(name, faces)

    def tube(s, name, cx, cy, z0, z1, R, r=0.0):
        """Cylinder along Z (R outer), optionally with a through bore of radius r."""
        def ring(rad):
            vb, vt = s.vtx((cx + rad, cy, z0)), s.vtx((cx + rad, cy, z1))
            cb, ct = s.circle_edge((cx, cy, z0), rad, vb), s.circle_edge((cx, cy, z1), rad, vt)
            seam = s.line_edge(vb, (cx + rad, cy, z0), vt, (cx + rad, cy, z1))
            surf = s.add(f"CYLINDRICAL_SURFACE('',{s.ax((cx, cy, z0))},{rad:.6f})")
            side = s.loop([s.oe(cb, True), s.oe(seam, True), s.oe(ct, False), s.oe(seam, False)])
            return cb, ct, side, surf
        cbo, cto, sideo, surfo = ring(R)
        faces = [s.face([(sideo, True)], surfo, True)]
        top_b = [(s.loop([s.oe(cto, True)]), True)]; bot_b = [(s.loop([s.oe(cbo, True)]), False)]
        if r > 0:
            cbi, cti, sidei, surfi = ring(r)
            faces.append(s.face([(sidei, False)], surfi, False))
            top_b.append((s.loop([s.oe(cti, True)]), False)); bot_b.append((s.loop([s.oe(cbi, True)]), True))
        faces.append(s.face(top_b, s.plane((cx, cy, z1)), True))
        faces.append(s.face(bot_b, s.plane((cx, cy, z0)), False))
        return s.solid(name, faces)

    def write(s, path, solids, product='HapticKnob_motor_and_spacers'):
        mm = s.add("( LENGTH_UNIT() NAMED_UNIT(*) SI_UNIT(.MILLI.,.METRE.) )")
        rad = s.add("( NAMED_UNIT(*) PLANE_ANGLE_UNIT() SI_UNIT($,.RADIAN.) )")
        sr = s.add("( NAMED_UNIT(*) SI_UNIT($,.STERADIAN.) SOLID_ANGLE_UNIT() )")
        unc = s.add(f"UNCERTAINTY_MEASURE_WITH_UNIT(LENGTH_MEASURE(1.E-06),{mm},'distance_accuracy_value','confusion accuracy')")
        ctx = s.add(f"( GEOMETRIC_REPRESENTATION_CONTEXT(3) GLOBAL_UNCERTAINTY_ASSIGNED_CONTEXT(({unc})) GLOBAL_UNIT_ASSIGNED_CONTEXT(({mm},{rad},{sr})) REPRESENTATION_CONTEXT('',''))")
        rep = s.add(f"ADVANCED_BREP_SHAPE_REPRESENTATION('{product}',({','.join([s.ax((0, 0, 0))] + solids)}),{ctx})")
        app = s.add("APPLICATION_CONTEXT('core data for automotive mechanical design processes')")
        s.add(f"APPLICATION_PROTOCOL_DEFINITION('international standard','automotive_design',2000,{app})")
        pc = s.add(f"PRODUCT_CONTEXT('',{app},'mechanical')")
        prod = s.add(f"PRODUCT('{product}','{product}','',({pc}))")
        pdf = s.add(f"PRODUCT_DEFINITION_FORMATION('','',{prod})")
        pdc = s.add(f"PRODUCT_DEFINITION_CONTEXT('part definition',{app},'design')")
        pd = s.add(f"PRODUCT_DEFINITION('design','',{pdf},{pdc})")
        pds = s.add(f"PRODUCT_DEFINITION_SHAPE('','',{pd})")
        s.add(f"SHAPE_DEFINITION_REPRESENTATION({pds},{rep})")
        now = datetime.datetime.now().strftime('%Y-%m-%dT%H:%M:%S')
        with open(path, 'w', newline='\r\n') as f:
            f.write("ISO-10303-21;\nHEADER;\nFILE_DESCRIPTION(('HapticKnob motor, spacers and stand-in parts'),'2;1');\n")
            f.write(f"FILE_NAME('{path.split('/')[-1]}','{now}',(''),(''),'gen_step.py','','');\n")
            f.write("FILE_SCHEMA(('AUTOMOTIVE_DESIGN { 1 0 10303 214 1 1 1 1 }'));\nENDSEC;\nDATA;\n")
            for i, e in enumerate(s.ents, 1): f.write(f"#{i}={e};\n")
            f.write("ENDSEC;\nEND-ISO-10303-21;\n")

if __name__ == '__main__':
    out = sys.argv[1] if len(sys.argv) > 1 else 'HapticKnob_motor_spacers.step'
    s = Step(); S = []
    S.append(s.tube('spacer_west', -9.5, 0, PCB_T, Z_FACE, 5.5 / 2, 2.8 / 2))
    S.append(s.tube('spacer_east', 9.5, 0, PCB_T, Z_FACE, 5.5 / 2, 2.8 / 2))
    S.append(s.tube('motor_encoder_boss', 0, 0, Z_FACE - 4.5, Z_FACE, 6.0, R_BORE))
    S.append(s.tube('motor_stator', 0, 0, Z_FACE, Z_FACE + 4.0, R_M, R_BORE))
    S.append(s.tube('motor_rotor', 0, 0, Z_FACE + 4.0, Z_FACE + 15.0, R_M, R_BORE))
    S.append(s.box('J4_usb_c_standin', -4.47, 4.47, -32.0, -24.65, PCB_T, PCB_T + 3.26))
    S.append(s.box('F1_fuse_standin', -22.1, -18.9, -10.25, -5.75, PCB_T, PCB_T + 1.0))
    s.write(out, S)
    print('wrote', out, len(s.ents), 'entities')
