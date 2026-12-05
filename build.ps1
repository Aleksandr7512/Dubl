# Сборка и упаковка Дубль AI
cd $PSScriptRoot
pyinstaller --noconfirm --clean "Дубль.spec"
if ($LASTEXITCODE -ne 0) { Write-Host "СБОРКА ОШИБКА" -ForegroundColor Red; exit 1 }
Compress-Archive -Path ".\dist\Дубль.exe" -DestinationPath ".\dist\DublAI.zip" -Force
Write-Host "ГОТОВО: dist\DublAI.zip" -ForegroundColor Green
