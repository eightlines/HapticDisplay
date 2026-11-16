@echo off
rem Runs KiCad checks and writes the reports next to this file, in reports\
set "KCLI=%LOCALAPPDATA%\Programs\KiCad\10.0\bin\kicad-cli.exe"
set "D=%~dp0"
if not exist "%D%reports" mkdir "%D%reports"
rem Restore the net classes and design rules if KiCad overwrote the project file
fc /b "%D%HapticKnob.kicad_pro" "%D%tools\project_settings.json" >nul 2>&1 || copy /y "%D%tools\project_settings.json" "%D%HapticKnob.kicad_pro" >nul
"%KCLI%" sch erc --severity-all --output "%D%reports\erc.rpt" "%D%HapticKnob.kicad_sch" > "%D%reports\console.txt" 2>&1
"%KCLI%" sch export pdf --output "%D%reports\schematic.pdf" "%D%HapticKnob.kicad_sch" >> "%D%reports\console.txt" 2>&1
if exist "%D%HapticKnob.kicad_pcb" "%KCLI%" pcb drc --severity-all --schematic-parity --refill-zones --output "%D%reports\drc.rpt" "%D%HapticKnob.kicad_pcb" >> "%D%reports\console.txt" 2>&1
if exist "%D%HapticKnob.kicad_pcb" "%KCLI%" pcb export pdf --layers F.Cu,F.SilkS,F.Fab,Edge.Cuts,Cmts.User --output "%D%reports\board_top.pdf" "%D%HapticKnob.kicad_pcb" >> "%D%reports\console.txt" 2>&1
if exist "%D%HapticKnob.kicad_pcb" "%KCLI%" pcb export svg --layers F.Cu,F.Fab,F.CrtYd,Edge.Cuts,Cmts.User --mode-single --page-size-mode 2 --output "%D%reports\board_top.svg" "%D%HapticKnob.kicad_pcb" >> "%D%reports\console.txt" 2>&1
type "%D%reports\console.txt"
echo.
echo Done. Reports are in hardware\reports
pause
