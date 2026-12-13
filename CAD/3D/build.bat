@echo off
rem  Villa 55 - rebuild the 3D model and renders.
rem    build.bat                 rebuild architecture.blend + furnishing (fast, ~5 s)
rem    build.bat exterior        + exterior stills       (draft quality)
rem    build.bat interiors       + interior stills
rem    build.bat tour            + 360 panoramas and the walkthrough page
rem    build.bat all final       everything at final quality (slow: leave it running)
setlocal
cd /d "%~dp0"
set BLENDER="C:\Program Files\Blender Foundation\Blender 5.3\blender.exe"
set PY="C:\Program Files\Blender Foundation\Blender 5.3\5.3\python\bin\python.exe"
set WHAT=%1
set QUALITY=%2
if "%QUALITY%"=="" set QUALITY=draft

echo == Rebuilding architecture.blend from source\house.json + source\design.json
%BLENDER% -b -P tools\blender\build_architecture.py || goto :fail
if not exist interior.blend (
  echo == Creating interior.blend
  %BLENDER% -b -P tools\blender\setup_interior.py || goto :fail
)
echo == Furnishing interior.blend from source\furniture.json
%BLENDER% -b interior.blend -P tools\blender\furnish.py || goto :fail
if "%WHAT%"=="" goto :done
echo == Rendering %WHAT% (%QUALITY%)
%BLENDER% -b interior.blend -P tools\blender\render.py -- %WHAT% %QUALITY% || goto :fail
if /i "%WHAT%"=="tour" %PY% tools\make_tour.py
if /i "%WHAT%"=="all"  %PY% tools\make_tour.py
:done
echo == Done.
exit /b 0
:fail
echo == FAILED - see the messages above.
exit /b 1
