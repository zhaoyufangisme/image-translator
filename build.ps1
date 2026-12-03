# 打包「译图」：PyInstaller 生成程序文件夹 → Inno Setup 生成安装包 dist\译图_安装包_x.y.z.exe
# 用法（在项目根目录）：powershell -ExecutionPolicy Bypass -File build.ps1
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

python -m pip install --quiet -r requirements.txt pyinstaller
python assets\make_icon.py

# 本机离线翻译模型（opus-mt 的 CTranslate2 版本，每个约 150MB，不放进 git，打包前自动下载）
foreach ($name in "opus-mt-zh-en", "opus-mt-en-zh") {
  $model = "models\$name"
  if (-not (Test-Path "$model\model.bin")) {
    New-Item -ItemType Directory -Force $model | Out-Null
    $ProgressPreference = "SilentlyContinue"
    foreach ($f in "config.json", "model.bin", "shared_vocabulary.json", "source.spm", "target.spm") {
      Invoke-WebRequest "https://huggingface.co/gaudi/$name-ctranslate2/resolve/main/$f" -OutFile "$model\$f" -UseBasicParsing
    }
  }
}
Remove-Item models\*\README.md -ErrorAction SilentlyContinue

# wordninja 是单文件模块，词表在旁边的 wordninja\ 文件夹里，要单独带上
$wn = python -c "import wordninja, os; print(os.path.join(os.path.dirname(wordninja.__file__), 'wordninja'))"

python -m PyInstaller --noconfirm --clean --windowed --name YiTu `
  --add-data "$wn;wordninja" --hidden-import wordninja `
  --icon assets\icon.ico `
  --add-data "assets;assets" `
  --add-data "models;models" `
  --collect-all rapidocr_onnxruntime `
  --collect-all tkinterdnd2 `
  --collect-all ctranslate2 `
  --collect-all sentencepiece `
  --exclude-module matplotlib --exclude-module pandas --exclude-module scipy `
  yitu.py

$iscc = @("$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe", "C:\Program Files (x86)\Inno Setup 6\ISCC.exe") |
  Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $iscc) { throw "未找到 Inno Setup 6（winget install JRSoftware.InnoSetup）" }
& $iscc installer\yitu.iss
Get-ChildItem dist\*.exe | Select-Object Name, @{n = 'MB'; e = { [math]::Round($_.Length / 1MB, 1) } }
