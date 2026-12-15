[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [string]$BaseBundle,

    [Parameter(Mandatory = $true)]
    [string]$CandidateBundle,

    [Parameter(Mandatory = $true)]
    [string]$Sb3Directory,

    [string]$ReportPath,

    [switch]$AllowDifferences
)

$ErrorActionPreference = 'Stop'

if ([IntPtr]::Size -ne 4) {
    $powerShell32 = Join-Path $env:SystemRoot 'SysWOW64\WindowsPowerShell\v1.0\powershell.exe'
    if (-not (Test-Path -LiteralPath $powerShell32 -PathType Leaf)) {
        throw '32-bit Windows PowerShell is required by the bundled SB3Utility dependencies.'
    }

    $relay = @(
        '-NoProfile',
        '-ExecutionPolicy', 'Bypass',
        '-File', $PSCommandPath,
        '-BaseBundle', $BaseBundle,
        '-CandidateBundle', $CandidateBundle
    )
    if (-not [string]::IsNullOrWhiteSpace($Sb3Directory)) {
        $relay += @('-Sb3Directory', $Sb3Directory)
    }
    if (-not [string]::IsNullOrWhiteSpace($ReportPath)) {
        $relay += @('-ReportPath', $ReportPath)
    }
    if ($AllowDifferences) {
        $relay += '-AllowDifferences'
    }

    & $powerShell32 @relay
    exit $LASTEXITCODE
}

$BaseBundle = (Resolve-Path -LiteralPath $BaseBundle).Path
$CandidateBundle = (Resolve-Path -LiteralPath $CandidateBundle).Path
$Sb3Directory = (Resolve-Path -LiteralPath $Sb3Directory).Path

$requiredFiles = @(
    (Join-Path $Sb3Directory 'SB3Utility.dll'),
    (Join-Path $Sb3Directory 'plugins\UnityBase.dll'),
    (Join-Path $Sb3Directory 'plugins\UnityPlugin.dll')
)
foreach ($requiredFile in $requiredFiles) {
    if (-not (Test-Path -LiteralPath $requiredFile -PathType Leaf)) {
        throw "Required SB3Utility file is missing: $requiredFile"
    }
}

Get-ChildItem -LiteralPath $Sb3Directory -Filter '*.dll' |
    ForEach-Object { try { [Reflection.Assembly]::LoadFrom($_.FullName) | Out-Null } catch { } }
Get-ChildItem -LiteralPath (Join-Path $Sb3Directory 'plugins') -Filter '*.dll' |
    ForEach-Object { try { [Reflection.Assembly]::LoadFrom($_.FullName) | Out-Null } catch { } }

$parserType = [AppDomain]::CurrentDomain.GetAssemblies() |
    ForEach-Object { $_.GetType('UnityPlugin.UnityParser', $false) } |
    Where-Object { $_ } |
    Select-Object -First 1
$notLoadedType = [AppDomain]::CurrentDomain.GetAssemblies() |
    ForEach-Object { $_.GetType('UnityPlugin.NotLoaded', $false) } |
    Where-Object { $_ } |
    Select-Object -First 1
if ($null -eq $parserType -or $null -eq $notLoadedType) {
    throw 'UnityParser or NotLoaded could not be loaded from SB3Utility.'
}

$targetClasses = @('Material', 'Shader', 'Texture2D', 'Cubemap', 'Mesh')

function Get-RawAssetMap([string]$Path) {
    $parser = [Activator]::CreateInstance($parserType, @($Path))
    $cabinet = $parser.Cabinet
    $map = @{}
    $cabinet.BeginLoadingSkippedComponents()
    try {
        $stream = $parser.SourceStream
        foreach ($component in $cabinet.Components) {
            $className = $component.classID2.ToString()
            if ($className -notin $targetClasses) {
                continue
            }

            $key = "$className/$($component.pathID)"
            if (-not $notLoadedType.IsInstanceOfType($component)) {
                throw "Target component was unexpectedly loaded before hashing: $key"
            }

            $stream.Position = [int64]$component.offset
            $bytes = New-Object byte[] ([int]$component.size)
            $total = 0
            while ($total -lt $bytes.Length) {
                $read = $stream.Read($bytes, $total, $bytes.Length - $total)
                if ($read -le 0) {
                    throw "Unexpected end of file while reading $key"
                }
                $total += $read
            }

            $sha256 = [Security.Cryptography.SHA256]::Create()
            try {
                $hash = [BitConverter]::ToString($sha256.ComputeHash($bytes)).Replace('-', '')
            }
            finally {
                $sha256.Dispose()
            }
            $map[$key] = "$($component.size):$hash"
        }
    }
    finally {
        $cabinet.EndLoadingSkippedComponents()
        $parser.Dispose()
    }
    return $map
}

$base = Get-RawAssetMap $BaseBundle
$candidate = Get-RawAssetMap $CandidateBundle
$removed = @($base.Keys | Where-Object { -not $candidate.ContainsKey($_) } | Sort-Object)
$added = @($candidate.Keys | Where-Object { -not $base.ContainsKey($_) } | Sort-Object)
$changed = @(
    $candidate.Keys |
        Where-Object { $base.ContainsKey($_) -and $base[$_] -ne $candidate[$_] } |
        Sort-Object
)

$report = [Collections.Generic.List[string]]::new()
$report.Add("BaseBundle=$BaseBundle")
$report.Add("CandidateBundle=$CandidateBundle")
$report.Add("TargetClasses=$($targetClasses -join ',')")
$report.Add("BaseRawTargets=$($base.Count)")
$report.Add("CandidateRawTargets=$($candidate.Count)")
$report.Add("RemovedRawTargets=$($removed.Count)")
foreach ($key in $removed) {
    $report.Add("REMOVED`t$key`t$($base[$key])")
}
$report.Add("AddedRawTargets=$($added.Count)")
foreach ($key in $added) {
    $report.Add("ADDED`t$key`t$($candidate[$key])")
}
$report.Add("ChangedRawTargets=$($changed.Count)")
foreach ($key in $changed) {
    $report.Add("CHANGED`t$key`tBASE=$($base[$key])`tCANDIDATE=$($candidate[$key])")
}
$differenceCount = $removed.Count + $added.Count + $changed.Count
$report.Add("DifferenceCount=$differenceCount")

if (-not [string]::IsNullOrWhiteSpace($ReportPath)) {
    $fullReportPath = [IO.Path]::GetFullPath($ReportPath)
    $reportDirectory = Split-Path -Parent $fullReportPath
    if (-not [string]::IsNullOrWhiteSpace($reportDirectory)) {
        [IO.Directory]::CreateDirectory($reportDirectory) | Out-Null
    }
    [IO.File]::WriteAllLines($fullReportPath, $report, [Text.UTF8Encoding]::new($false))
}

$report
if ($differenceCount -ne 0 -and -not $AllowDifferences) {
    exit 1
}
