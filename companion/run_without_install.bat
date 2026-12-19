@echo off
REM Lance le compagnon NEXUS DECK depuis le code source, sans installation (mode portable).
REM Prérequis : Python 3.10+ installé.
cd /d "%~dp0"
python -m pip install -r requirements.txt
python nexus_companion.py
