@echo off
setlocal
echo ======================================================
echo  WinAjan - Tek EXE Derleme Araci (Yonetici Yetkili)
echo ======================================================

python -m pip install --upgrade pip
pip install pyinstaller

pyinstaller --noconfirm --clean --onefile --noconsole --uac-admin ^
  --name "win_ajan" ^
  win_ajan_gui.py

echo.
echo Derleme tamamlandi! Cikti: dist\win_ajan.exe
echo Ek paket gerektirmez; USB flash bellege kopyalayip her Windows 10/11 PC'de calistirabilirsiniz.
echo Loglar ve yedekler normalde exe yaninda, USB yazma korumaliysa %%TEMP%%\WinAjan icinde tutulur.
pause
