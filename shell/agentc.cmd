@echo off
REM agentc - Windows thin shell. There is NO logic here; all logic lives in
REM agentc.py next to this file. POSIX uses the sibling `agentc` (sh thin shell).
REM
REM Why a thin shell: Windows has no /bin/sh, so logic written in shell means
REM Windows users cannot install it at all. This shell only finds python and
REM forwards the arguments.
REM
REM NOTE: keep this file ASCII-only. cmd.exe reads it in the console codepage,
REM so non-ASCII bytes turn into garbage commands.

setlocal
set "HERE=%~dp0"

if defined AGENTC_PYTHON goto :run_agentc_python

REM Find python: prefer the `py -3` launcher, fall back to `python`.
py -3 -c "import sys" >nul 2>&1
if not errorlevel 1 goto :run_py3

python -c "import sys" >nul 2>&1
if not errorlevel 1 goto :run_python

echo ERROR: neither python nor py -3 found 1>&2
exit /b 1

:run_py3
py -3 "%HERE%agentc.py" %*
goto :done

:run_python
python "%HERE%agentc.py" %*
goto :done

:run_agentc_python
"%AGENTC_PYTHON%" "%HERE%agentc.py" %*

:done
exit /b %errorlevel%
