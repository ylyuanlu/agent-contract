@echo off
REM Installer - Windows thin shell. There is NO logic here; all logic lives in
REM installer.py next to this file. POSIX uses install.sh (sh thin shell).
REM
REM Usage:
REM   install.cmd                         install from the current directory
REM   install.cmd --from-git <url>        install from a remote repo (default branch HEAD)
REM   install.cmd --from-git <url> --ref v2.8.0
REM                                        install a historical version (tag / branch / commit)
REM   install.cmd --version <ver>         set the version directory name
REM   install.cmd --force                 overwrite an existing version directory
REM   install.cmd --prefix <dir>          custom install root (default ~/.agent-contract)
REM   install.cmd --no-path               install files only, do not touch PATH
REM
REM Idempotent: running it twice does not add a duplicate PATH entry.
REM
REM NOTE: keep this file ASCII-only. cmd.exe reads it in the console codepage,
REM so non-ASCII bytes turn into garbage commands.

setlocal

if defined AGENTC_PYTHON goto :run_agentc_python

REM Find python: prefer the `py -3` launcher, fall back to `python`.
py -3 -c "import sys" >nul 2>&1
if not errorlevel 1 goto :run_py3

python -c "import sys" >nul 2>&1
if not errorlevel 1 goto :run_python

echo ERROR: neither python nor py -3 found 1>&2
exit /b 1

:run_py3
py -3 "%~dp0installer.py" %*
goto :done

:run_python
python "%~dp0installer.py" %*
goto :done

:run_agentc_python
"%AGENTC_PYTHON%" "%~dp0installer.py" %*

:done
exit /b %errorlevel%
