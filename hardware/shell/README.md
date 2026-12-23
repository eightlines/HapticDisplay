# Snap-fit shell

A two-part shell for the rev 0.1 board. It clicks together with no screws. Designed for PETG on a Bambu Lab P2S.

![shell](preview/shell.png)

| File | What it is |
| --- | --- |
| `print/shell.3mf` | Both parts laid out for printing, with walls and infill set |
| `print/shell_top.stl`, `print/shell_base.stl` | The same parts, one per file, already in print orientation |
| `step/` | Editable solids for other CAD programs |
| `source/` | The design itself, in Partdown (Claude 3D Builds). `board.part.txt` imports the board model `../../HapticKnob.step` under the name `knob_pcb.step` |

## Printing

PETG, 4 walls, 25 % infill, no supports. PLA is not advised: the spring arms may crack.

## Size and fit

- 74 mm across, 1.6 mm walls.
- USB-C opening 14 x 8 mm. Two 2.2 mm pinholes for reset and boot.
- The 12 V opening is on the west side, for 90 degree header pins on top of the board.
- The motor comes through the top with a 0.6 mm gap all round.
- Marks under the base: `R` reset, `B` boot, `+` and `-` for the 12 V pins.

## Opening it

Unplug the 12 V and USB cables and take the knob off. Two pry notches sit in the seam, at about 7 o'clock and 1 o'clock seen from above with USB towards you. Twist a thin flat screwdriver gently in one, then the other, and lift the top straight up. The estimated opening force is about 27 N, from simulation and not from a printed part. If it is too tight, lower `catch_out` in `source/base.part.txt` and reprint the base.
