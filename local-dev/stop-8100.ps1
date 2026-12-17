# M.SALES(8100)를 끈다. 자료는 지워지지 않는다.
# 다시 켜려면: Start-ScheduledTask -TaskName "M.SALES 8100"

$conns = Get-NetTCPConnection -LocalPort 8100 -State Listen -ErrorAction SilentlyContinue
if (-not $conns) { "M.SALES(8100)가 이미 꺼져 있습니다."; exit 0 }
foreach ($procId in ($conns.OwningProcess | Sort-Object -Unique)) { taskkill /PID $procId /T /F | Out-Null }
"M.SALES(8100)를 껐습니다."