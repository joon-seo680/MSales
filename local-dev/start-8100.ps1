# M.SALES(8100)를 이 PC 에서 켠다 (윈도우 로그인 때 작업 스케줄러 "M.SALES 8100"이 자동으로 실행).
# 사내망의 다른 PC 도 http://<이 PC 의 IP>:8100 으로 볼 수 있다 (윈도우 방화벽에서 8100 을 열었을 때만).
#
# 기록: logs\msales-8100.log (지난번 것은 .prev.log)   끄기: local-dev\stop-8100.ps1

$root = Split-Path $PSScriptRoot -Parent
$logs = Join-Path $root "logs"
New-Item -ItemType Directory -Force $logs | Out-Null

# 이미 켜져 있으면 아무것도 하지 않는다
if (Get-NetTCPConnection -LocalPort 8100 -State Listen -ErrorAction SilentlyContinue) { exit 0 }

$log = Join-Path $logs "msales-8100.log"
if (Test-Path $log) { Move-Item $log (Join-Path $logs "msales-8100.prev.log") -Force }

Set-Location (Join-Path $root "backend")
cmd /c ".venv\Scripts\python.exe -X utf8 -m uvicorn app.main:app --host 0.0.0.0 --port 8100 > ""$log"" 2>&1"
exit $LASTEXITCODE