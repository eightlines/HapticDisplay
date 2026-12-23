# Press-fit knobs

Knobs that push onto the 2804 motor's rotor (34.53 mm across, 11.06 mm tall) and hold on with 12 spring fingers. Designed for PETG on a Bambu Lab P2S.

![knobs](preview/knobs.png)

The rolling wave and the diamond knurl are the two going forward. The other three are kept as concepts.

| File in `print/` | Grip |
| --- | --- |
| `rolling_wave` | Waves that swing side to side (chosen) |
| `diamond_knurl` | Crossed grooves (chosen) |
| `spiral_wave` | Slanted waves |
| `finger_scallops` | Shallow fingertip hollows |
| `coin_edge` | Fine upright ribs |
| `test_cap_1_loose`, `_2_usual`, `_3_tight` | Quick prints to try the fit: 0.08, 0.15 and 0.22 mm squeeze per side |

Each comes as a 3MF (with walls and infill set) and an STL, both in print orientation. `step/` has editable solids for the two knobs that can be exported that way. The spiral, wave and diamond textures are meshes, so they have no STEP file. `source/` is the design in Partdown (Claude 3D Builds).

## Printing

PETG, 4 walls, 40 % infill, flat top face down, no supports.

## Size and fit

- 43.2 mm across, 13.5 mm tall.
- All five knobs use the tight fit, 0.22 mm per side, chosen from the test caps. Change `bite` in `source/core.part.txt` to adjust it.
- Designed to leave a 1 mm gap above the [snap-fit shell](../shell/README.md). That assumes the motor's top sits 12.5 mm above the shell's top, so measure yours before printing. `grip_h` in `source/core.part.txt` sets the depth.

## Taking one off

Slide a guitar pick or plastic card into the gap and lever up a little on opposite sides in turn. Don't pull the knob straight up, as that may pop the shell open.
