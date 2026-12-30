@echo off
setlocal EnableExtensions DisableDelayedExpansion
set "RANDOM="
set "ERRORLEVEL="
cd /d "%~dp0" || exit /b 1
if /i not "%PROCESSOR_ARCHITECTURE%"=="AMD64" exit /b 1
if defined PROCESSOR_ARCHITEW6432 exit /b 1
set "sys=%SystemRoot%\System32"
set "work=kit-%RANDOM%-%RANDOM%-%RANDOM%-%RANDOM%"
mkdir "%work%" || exit /b 1

rem Verify the checker before running it. Use only fixed names for input.
copy /b SHA256SUMS+target "%work%\checks" >nul || goto fail
for %%F in (bounds-dev.exe bounds-production.exe bounds.ty compiler.input error expected sample.input seed.exe smoke-dev.exe smoke-production.exe smoke.ty stdin target verify-host.cmd verify-host.exe) do (
    "%sys%\certutil.exe" -hashfile "%%F" SHA256 >"%work%\digest" || goto fail
    "%sys%\findstr.exe" /i /r /x "[0-9a-f][0-9a-f]*" "%work%\digest" >>"%work%\checks" || goto fail
)
set "hash="
for /f "usebackq skip=1" %%H in ("%work%\digest") do if not defined hash set "hash=%%H"
if not defined hash goto fail
"%sys%\findstr.exe" /i /x /l /c:"%hash%  verify-host.exe" SHA256SUMS >nul || goto fail
.\verify-host.exe <"%work%\checks" || goto fail

ver
"%sys%\reg.exe" query "HKLM\HARDWARE\DESCRIPTION\System\BIOS" /v SystemManufacturer || goto fail
"%sys%\reg.exe" query "HKLM\HARDWARE\DESCRIPTION\System\BIOS" /v SystemProductName || goto fail
"%sys%\reg.exe" query "HKLM\HARDWARE\DESCRIPTION\System\CentralProcessor\0" /v ProcessorNameString || goto fail
for %%M in (dev production) do (
    call :run smoke-%%M.exe stdin out 0 || goto fail
    "%sys%\fc.exe" /b expected "%work%\out" >nul || goto fail
    call :run bounds-%%M.exe stdin out 1 || goto fail
    "%sys%\fc.exe" /b error "%work%\err" >nul || goto fail
)
call :run seed.exe compiler.input stage2.exe 0 || goto fail
"%sys%\fc.exe" /b seed.exe "%work%\stage2.exe" >nul || goto fail
call :run %work%\stage2.exe compiler.input stage3.exe 0 || goto fail
"%sys%\fc.exe" /b "%work%\stage2.exe" "%work%\stage3.exe" >nul || goto fail
call :run %work%\stage3.exe sample.input app.exe 0 || goto fail
"%sys%\fc.exe" /b smoke-production.exe "%work%\app.exe" >nul || goto fail
for %%F in (seed.exe %work%\stage2.exe %work%\stage3.exe %work%\app.exe) do (
    "%sys%\certutil.exe" -hashfile "%%F" SHA256 || goto fail
)
rmdir /s /q "%work%" || exit /b 1
echo All checks passed on this host.
exit /b 0

:run
rem Isolate each child under a fresh name. Redirect files as bytes and publish
rem the exit status only after the program has closed both output handles.
set "child=%work%-%RANDOM%.exe"
copy /b "%~1" "%work%\%child%" >nul || exit /b 1
"%sys%\fc.exe" /b "%~1" "%work%\%child%" >nul || exit /b 1
start "" /b "%sys%\cmd.exe" /d /s /v:on /c ".\%work%\%child% < %~2 > %work%\%~3 2> %work%\err & > %work%\status.tmp echo !errorlevel!& move /y %work%\status.tmp %work%\status >nul" || exit /b 1
for /l %%I in (1,1,300) do (
    if exist "%work%\status" goto finished
    "%sys%\ping.exe" -n 2 127.0.0.1 >nul || goto expired
)
if exist "%work%\status" goto finished
:expired
rem Scope termination to a PID that still has this run's private image name.
"%sys%\tasklist.exe" /fi "IMAGENAME eq %child%" /fo csv /nh >"%work%\jobs"
for /f "usebackq tokens=1,2 delims=," %%P in ("%work%\jobs") do if /i "%%~P"=="%child%" "%sys%\taskkill.exe" /pid %%~Q /fi "IMAGENAME eq %child%" /f
echo Child failed to finish within five minutes.
exit /b 1

:finished
"%sys%\findstr.exe" /x /l /c:"%~4" "%work%\status" >nul || exit /b 1
del "%work%\status" || exit /b 1
if "%~4"=="0" for %%F in ("%work%\err") do if not "%%~zF"=="0" exit /b 1
if "%~4"=="1" for %%F in ("%work%\%~3") do if not "%%~zF"=="0" exit /b 1
exit /b 0

:fail
rmdir /s /q "%work%"
echo Windows kit verification failed.
exit /b 1
