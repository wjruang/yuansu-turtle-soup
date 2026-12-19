# 本地启动脚本：双击或在 PowerShell 中运行  .\start.ps1
param([int]$Port = 8000)

$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

$py = $null
$candidates = @(
  (Join-Path $PSScriptRoot ".venv\Scripts\python.exe"),
  "C:\Users\Administrator\.dsh\dsh-runtimes\dsh-primary-runtime\dependencies\python\python.exe"
)
foreach ($c in $candidates) { if (Test-Path $c) { $py = $c; break } }
if (-not $py) {
  $cmd = Get-Command python -ErrorAction SilentlyContinue
  if ($cmd) { $py = $cmd.Source }
}
if (-not $py) {
  Write-Host "未找到 Python，请先安装 Python 3.11+ 并执行：pip install -r requirements.txt"
  Read-Host "按回车退出"
  exit 1
}

& $py -c "import fastapi, uvicorn" 2>$null
if ($LASTEXITCODE -ne 0) {
  Write-Host "正在安装依赖..."
  & $py -m pip install -r requirements.txt
}

Write-Host "启动服务： http://127.0.0.1:$Port"
Write-Host "管理后台： http://127.0.0.1:$Port/admin （令牌见 .env 中的 ADMIN_TOKEN）"
Write-Host "按 Ctrl+C 停止"
& $py -m uvicorn app.main:app --host 127.0.0.1 --port $Port
