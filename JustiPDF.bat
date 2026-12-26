@echo off
rem Sem trocar de pasta, para o arquivo passado como parametro continuar valendo
python -c "import PySide6, pypdfium2, importlib.util as u, sys; sys.exit(not u.find_spec('pyhanko'))" 2>nul || python -m pip install -r "%~dp0requirements.txt"
if errorlevel 1 (
  echo Nao consegui preparar o JustiPDF. Confira se o Python esta instalado.
  pause
  exit /b 1
)
start "" pythonw "%~dp0justipdf.py" %*
