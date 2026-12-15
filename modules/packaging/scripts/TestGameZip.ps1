<#
Read every ZIP payload with an explicitly supplied game SharpZipLib assembly.
Does not extract entries, change the archive, or validate Unity assets.
ReportPath is a new private report; existing files are never overwritten.
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory=$true)][string]$ArchivePath,
    [Parameter(Mandatory=$true)][string]$ReaderAssembly,
    [Parameter(Mandatory=$true)][string]$ReportPath
)
$ErrorActionPreference = 'Stop'
$archiveFile = Get-Item -LiteralPath $ArchivePath
$readerFile = Get-Item -LiteralPath $ReaderAssembly
if ($archiveFile.PSIsContainer -or $readerFile.PSIsContainer) { throw 'Expected two files.' }
$reportFile = [IO.Path]::GetFullPath($ReportPath)
if (Test-Path -LiteralPath $reportFile) { throw 'Report already exists.' }
if (-not (Test-Path -LiteralPath ([IO.Path]::GetDirectoryName($reportFile)) -PathType Container)) {
    throw 'Create the report parent directory first.'
}
$loaded = [Reflection.Assembly]::LoadFrom($readerFile.FullName)
if (-not [string]::Equals($loaded.Location,$readerFile.FullName,[StringComparison]::OrdinalIgnoreCase)) {
    throw 'A different reader assembly is already loaded; use a fresh PowerShell process.'
}
$archiveHash = (Get-FileHash -LiteralPath $archiveFile.FullName -Algorithm SHA256).Hash.ToLowerInvariant()
$rows = New-Object 'System.Collections.Generic.List[object]'
$names = New-Object 'System.Collections.Generic.HashSet[string]' ([StringComparer]::OrdinalIgnoreCase)
$archive = New-Object ICSharpCode.SharpZipLib.Zip.ZipFile($archiveFile.FullName)
try {
    if (-not $archive.TestArchive($true)) { throw 'Reader TestArchive failed.' }
    foreach ($entry in $archive) {
        $name = $entry.Name
        if ([string]::IsNullOrEmpty($name) -or $name.StartsWith('/') -or
            $name.Contains('\') -or $name.Contains(':') -or $name.Contains([char]0) -or
            ($name.Split('/') -contains '..') -or ($name.Split('/') -contains '.') -or
            $name.Contains('//')) { throw 'Unsafe archive entry path.' }
        if (-not $names.Add($name.TrimEnd('/'))) { throw 'Duplicate archive entry name.' }
        if ($entry.IsDirectory) { continue }
        $stream = $archive.GetInputStream($entry)
        $hasher = [Security.Cryptography.SHA256]::Create()
        try {
            $buffer = New-Object byte[] 65536
            [long]$length = 0
            while (($count = $stream.Read($buffer,0,$buffer.Length)) -gt 0) {
                [void]$hasher.TransformBlock($buffer,0,$count,$buffer,0)
                $length += $count
            }
            [void]$hasher.TransformFinalBlock([byte[]]@(),0,0)
            if ($length -ne $entry.Size) { throw 'Entry length mismatch.' }
            $hash = [BitConverter]::ToString($hasher.Hash).Replace('-','').ToLowerInvariant()
            $rows.Add([ordered]@{name=$name;bytes=$length;sha256=$hash})
        } finally { $hasher.Dispose(); $stream.Dispose() }
    }
} finally { $archive.Close() }
if ((Get-FileHash -LiteralPath $archiveFile.FullName -Algorithm SHA256).Hash.ToLowerInvariant() -ne $archiveHash) {
    throw 'Archive changed during verification.'
}
$report = [ordered]@{
    archive=$archiveFile.FullName; archive_sha256=$archiveHash
    reader=$readerFile.FullName
    reader_sha256=(Get-FileHash -LiteralPath $readerFile.FullName -Algorithm SHA256).Hash.ToLowerInvariant()
    test_archive=$true; entries=$rows
    scope='Game ZIP reader only; no Bundle or in-game loading validation.'
}
$bytes = [Text.UTF8Encoding]::new($false).GetBytes(($report | ConvertTo-Json -Depth 6))
$output = [IO.File]::Open($reportFile,[IO.FileMode]::CreateNew,[IO.FileAccess]::Write)
try { $output.Write($bytes,0,$bytes.Length) } finally { $output.Dispose() }
Write-Output ('GAME_ZIP_PASS entries='+$rows.Count)
