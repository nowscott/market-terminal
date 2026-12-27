[CmdletBinding()]
param(
    [Parameter(ValueFromRemainingArguments = $true)]
    [string[]]$Rest
)

$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
$env:PYTHONUTF8 = '1'
$env:PYTHONIOENCODING = 'utf-8'
try { [Console]::OutputEncoding = [System.Text.Encoding]::UTF8 } catch { }

$python = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $python)) {
    Write-Host '[行情研判终端] 正在创建隔离的 Python 虚拟环境…' -ForegroundColor Yellow
    $base = Get-Command python -ErrorAction SilentlyContinue
    if (-not $base) {
        Write-Host '[行情研判终端] 未找到 Python。请先安装 Python 3.11 或更高版本，并勾选 Add to PATH。' -ForegroundColor Red
        exit 1
    }
    & python -m venv .venv
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
}

Write-Host '[行情研判终端] 检查运行依赖（首次安装可能需要数分钟）…' -ForegroundColor DarkGray
& $python -m pip install --disable-pip-version-check --quiet -r requirements.lock
if ($LASTEXITCODE -ne 0) {
    Write-Host '[行情研判终端] 依赖安装失败，请检查网络或 pip 配置。' -ForegroundColor Red
    exit $LASTEXITCODE
}

$launcher = Join-Path $PSScriptRoot 'launcher.py'
if ($Rest -and $Rest.Count -gt 0) {
    & $python $launcher @Rest
} else {
    & $python $launcher
}
exit $LASTEXITCODE
