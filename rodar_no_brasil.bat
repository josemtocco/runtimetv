@echo off
setlocal
pushd "%~dp0"
if exist "C:\ffmpeg\bin\ffmpeg.exe" set "PATH=C:\ffmpeg\bin;%PATH%"
set "PY="
py -3 -c "import sys; assert sys.version_info >= (3,10)" >nul 2>nul
if not errorlevel 1 set "PY=py -3"
if not defined PY (
  python -c "import sys; assert sys.version_info >= (3,10)" >nul 2>nul
  if not errorlevel 1 set "PY=python"
)
if not defined PY (
  echo Python 3.10 ou superior nao encontrado. Instale pelo python.org.
  echo Se o comando abre a Microsoft Store, desative o alias python do Windows.
  goto fim
)
where ffmpeg >nul 2>nul
if errorlevel 1 (
  echo [AVISO] FFmpeg nao encontrado. Os testes nao confirmarao video.
  echo Instale a versao portatil em C:\ffmpeg\bin e execute novamente.
)
%PY% -m unittest -v test_gerar_m3u
if errorlevel 1 goto fim
%PY% gerar_m3u.py --pais BR --workers 6
if errorlevel 1 (
  echo Geracao inconclusiva ou erro. Lista anterior preservada; veja relatorio.json.
) else (
  echo Lista atualizada. Arquivos: lista.m3u, estado_canais.json e relatorio.json.
)
:fim
popd
pause
endlocal
