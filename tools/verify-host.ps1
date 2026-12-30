# Use file streams, including on Windows PowerShell 5, to preserve zero bytes.
$ErrorActionPreference = "Stop"
Set-Location -LiteralPath $PSScriptRoot
if ((Get-Content -LiteralPath target -Raw).Trim() -ne "windows-x86_64" -or $env:PROCESSOR_ARCHITECTURE -ne "AMD64") { throw "Use an x86-64 Windows host." }
foreach ($line in (Get-Content -LiteralPath SHA256SUMS)) {
    if ($line -notmatch '^([0-9a-f]{64})  ([A-Za-z0-9._-]+)$') { throw "Invalid digest entry." }
    if ((Get-FileHash -LiteralPath $Matches[2]).Hash -ne $Matches[1]) { throw "Digest mismatch." }
}
Get-CimInstance Win32_ComputerSystem | Select-Object Manufacturer,Model
Get-CimInstance Win32_Processor | Select-Object Name
[Environment]::OSVersion.VersionString
"Page size $([Environment]::SystemPageSize)"
$work = New-Item -ItemType Directory -Path (Join-Path $PSScriptRoot ([guid]::NewGuid().ToString()))
function Assert-SameBytes($Left,$Right) {
    if ((Get-FileHash -LiteralPath $Left).Hash -ne (Get-FileHash -LiteralPath $Right).Hash) { throw "Output mismatch for $Right" }
}
function Invoke-CheckedBinary($File,$Source,$Destination,$Code) {
    $start = New-Object System.Diagnostics.ProcessStartInfo
    $start.FileName = (Resolve-Path -LiteralPath $File).Path
    $start.UseShellExecute = $false
    $start.RedirectStandardInput = $true
    $start.RedirectStandardOutput = $true
    $start.RedirectStandardError = $true
    $process = [System.Diagnostics.Process]::Start($start)
    $src = [IO.File]::OpenRead((Resolve-Path -LiteralPath $Source).Path)
    $out = [IO.File]::Create($Destination)
    $err = [IO.File]::Create("$work\stderr")
    try {
        $stdout = $process.StandardOutput.BaseStream.CopyToAsync($out)
        $stderr = $process.StandardError.BaseStream.CopyToAsync($err)
        $src.CopyTo($process.StandardInput.BaseStream)
        $process.StandardInput.Close()
        if (!$process.WaitForExit(300000)) { $process.Kill(); throw "Test timed out." }
        $stdout.Wait()
        $stderr.Wait()
        if ($process.ExitCode -ne $Code) { throw "Unexpected exit from $File." }
        if (($Code -eq 0 -and $err.Length -ne 0) -or ($Code -ne 0 -and $out.Length -ne 0)) { throw "Unexpected output." }
    } finally { $src.Close(); $out.Close(); $err.Close(); $process.Dispose() }
}
try {
    foreach ($mode in @('dev','production')) {
        Invoke-CheckedBinary ".\smoke-$mode.exe" stdin "$work\out" 0
        Assert-SameBytes expected "$work\out"
        Invoke-CheckedBinary ".\bounds-$mode.exe" stdin "$work\out" 1
        Assert-SameBytes error "$work\stderr"
    }
    Invoke-CheckedBinary '.\seed.exe' compiler.input "$work\stage2.exe" 0
    Invoke-CheckedBinary "$work\stage2.exe" compiler.input "$work\stage3.exe" 0
    Assert-SameBytes '.\seed.exe' "$work\stage2.exe"
    Assert-SameBytes "$work\stage2.exe" "$work\stage3.exe"
    Invoke-CheckedBinary "$work\stage3.exe" sample.input "$work\app.exe" 0
    Assert-SameBytes '.\smoke-production.exe' "$work\app.exe"
    Get-FileHash -LiteralPath '.\seed.exe',"$work\stage2.exe","$work\stage3.exe","$work\app.exe"
    "All checks passed on this host."
} finally { Remove-Item -Recurse -LiteralPath $work.FullName -Force }
