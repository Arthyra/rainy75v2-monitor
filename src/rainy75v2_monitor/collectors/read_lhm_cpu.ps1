# Local CPU sensor bridge: requires your explicit permission to load LHM's
# hardware-access library. Never starts an HTTP server or writes keyboard reports.
param(
  [Parameter(Mandatory=$true)][string]$LibraryPath,
  [string]$OutputPath = (Join-Path $env:LOCALAPPDATA 'Rainy75V2Monitor\cpu-sensors.json'),
  [int]$DurationSec = 0,
  [ValidateRange(1, 8)][int]$IntervalSec = 5
)
$ErrorActionPreference = 'Stop'
$LibraryPath = (Resolve-Path -LiteralPath $LibraryPath).Path
if ([IO.Path]::GetFileName($LibraryPath) -ne 'LibreHardwareMonitorLib.dll') {
    throw 'Select the official LibreHardwareMonitorLib.dll from the unpacked release.'
}
$OutputPath = [IO.Path]::GetFullPath($OutputPath)
[void] [IO.Directory]::CreateDirectory([IO.Path]::GetDirectoryName($OutputPath))
[void] [Reflection.Assembly]::LoadFrom($LibraryPath)
$computer = New-Object LibreHardwareMonitor.Hardware.Computer
$computer.IsCpuEnabled = $true
$opened = $false
$tmp = $OutputPath + '.' + $PID + '.tmp'
function Get-CpuValue($Sensors, $Type, $Names) {
    foreach ($name in $Names) {
        foreach ($s in $Sensors) {
            if ($s.SensorType.ToString() -eq $Type -and $s.Name -eq $name -and $null -ne $s.Value) {
                return [double]$s.Value
            }
        }
    }
    return $null
}
try {
    $computer.Open()
    $opened = $true
    Write-Host 'CPU sensor bridge running. Close with Ctrl+C. No web server.'
    $started = [DateTimeOffset]::UtcNow
    while ($DurationSec -le 0 -or ([DateTimeOffset]::UtcNow - $started).TotalSeconds -lt $DurationSec) {
        $temp = $null; $power = $null
        foreach ($cpu in $computer.Hardware) {
            if ($cpu.HardwareType.ToString() -ne 'Cpu') { continue }
            $cpu.Update()
            $temp = Get-CpuValue $cpu.Sensors 'Temperature' @('CPU Package','Core (Tctl/Tdie)','CPU (Tctl/Tdie)','Tctl/Tdie','CPU Tctl','CPU Tdie')
            $power = Get-CpuValue $cpu.Sensors 'Power' @('CPU Package','Package','CPU Package Power')
            if ($null -ne $power -and $power -le 0) { $power = $null }
            # This is a single-CPU dashboard; never combine package metrics from different CPUs.
            break
        }
        $json = @{
            provider='LibreHardwareMonitor'
            unix_time=[DateTimeOffset]::UtcNow.ToUnixTimeSeconds()
            cpu_temp_c=$temp
            cpu_power_w=$power
        } | ConvertTo-Json -Compress
        [IO.File]::WriteAllText($tmp,$json,[Text.UTF8Encoding]::new($false))
        try {
            if ([IO.File]::Exists($OutputPath)) { [IO.File]::Replace($tmp,$OutputPath,($tmp + ".bak"),$true); [IO.File]::Delete($tmp + ".bak") }
            else { [IO.File]::Move($tmp,$OutputPath) }
        } catch [IO.IOException] {
            # Reader or antivirus may briefly hold the file. Retry next sample.
        }
        Start-Sleep -Seconds $IntervalSec
    }
} finally {
    if ($opened) { $computer.Close() }
    if ([IO.File]::Exists($tmp + ".bak")) { [IO.File]::Delete($tmp + ".bak") }
    if ([IO.File]::Exists($tmp)) { [IO.File]::Delete($tmp) }
}
