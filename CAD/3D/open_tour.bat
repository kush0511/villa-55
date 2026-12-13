@echo off
rem Opens the 360 walkthrough in your browser (it needs a tiny local web server to load the panoramas).
cd /d "%~dp0tour"
start "" http://localhost:8931/index.html
"C:\Program Files\Blender Foundation\Blender 5.3\5.3\python\bin\python.exe" -m http.server 8931 --bind 127.0.0.1
