$ErrorActionPreference = 'Stop'
$studioUrl = 'http://127.0.0.1:8786/'
$studioReady = $false
try { $studioHealth = Invoke-RestMethod ($studioUrl + 'health') -TimeoutSec 2; $studioReady = $studioHealth.service -eq 'WB01 Cinematic Studio' } catch {}
if (-not $studioReady) {
    $studioScript = Join-Path $PSScriptRoot 'server.py'
    $studioLinuxPath = (& wsl.exe -d Ubuntu-24.04 -- wslpath -a $studioScript).Trim()
    if (-not $studioLinuxPath) { throw 'Could not locate the studio in Ubuntu-24.04.' }
    Start-Process -FilePath 'wsl.exe' -ArgumentList @('-d','Ubuntu-24.04','--exec','python3',('"' + $studioLinuxPath + '"')) -WindowStyle Hidden
    for ($studioAttempt=0; $studioAttempt -lt 40; $studioAttempt++) {
        Start-Sleep -Milliseconds 500
        try { $studioHealth = Invoke-RestMethod ($studioUrl + 'health') -TimeoutSec 2; if ($studioHealth.service -eq 'WB01 Cinematic Studio') { $studioReady=$true; break } } catch {}
    }
}
if (-not $studioReady) { throw 'Studio did not start. Check that Ubuntu-24.04 and the retained WB01 native viewer data are available.' }
Start-Process $studioUrl
