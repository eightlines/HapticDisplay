@echo off
rem Exports the assembled board as STEP for Fusion 360, into 3d\HapticKnob_pcb.step
rem Origin at the board centre (drill/aux origin), board bottom at Z = 0, top at Z = 1.6.
rem Import 3d\HapticKnob_motor_spacers.step at the same origin for the motor, spacers, USB-C and fuse.
set "KCLI=%LOCALAPPDATA%\Programs\KiCad\10.0\bin\kicad-cli.exe"
set "D=%~dp0"
if not exist "%D%3d" mkdir "%D%3d"
"%KCLI%" pcb export step --drill-origin --subst-models -f -o "%D%3d\HapticKnob_pcb.step" "%D%HapticKnob.kicad_pcb" > "%D%3d\console.txt" 2>&1
type "%D%3d\console.txt"
echo.
echo Done. Files are in hardware\3d
pause
