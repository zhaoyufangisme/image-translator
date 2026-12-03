# 打包「译图」：PyInstaller 生成程序文件夹 → Inno Setup 生成安装包 dist\译图_安装包_x.y.z.exe
# 用法（在项目根目录）：powershell -ExecutionPolicy Bypass -File build.ps1
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

python -m pip install --quiet -r requirements.txt pyinstaller
python assets\make_icon.py

python -m PyInstaller --noconfirm --clean --windowed --name YiTu `
  --icon assets\icon.ico `
  --add-data "assets;assets" `
  --collect-all rapidocr_onnxruntime `
  --collect-all tkinterdnd2 `
  --exclude-module matplotlib --exclude-module pandas --exclude-module scipy `
  yitu.py

$iscc = @("$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe", "C:\Program Files (x86)\Inno Setup 6\ISCC.exe") |
  Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $iscc) { throw "未找到 Inno Setup 6（winget install JRSoftware.InnoSetup）" }
& $iscc installer\yitu.iss
Get-ChildItem dist\*.exe | Select-Object Name, @{n = 'MB'; e = { [math]::Round($_.Length / 1MB, 1) } }
