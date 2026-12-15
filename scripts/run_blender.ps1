[CmdletBinding()]
param(
    [Parameter(Mandatory=$true)][string]$BlendFile,
    [Parameter(Mandatory=$true)][string]$PythonScript,
    [string[]]$ScriptArgs=@(),
    [ValidateSet('fitting','rigging','packaging')][string]$Module='fitting',
    [string]$SourceBlendFile,
    [string]$WorkingDirectory,
    [string]$BlenderExe,
    [string]$ConfigPath
)
$ErrorActionPreference='Stop'
$taskToolRoot=Split-Path -Parent $PSScriptRoot
if (-not $ConfigPath) { $ConfigPath=Join-Path $taskToolRoot '.local/config.json' }
if (-not $BlenderExe) {
    $taskConfig=Get-Content -LiteralPath $ConfigPath -Raw -Encoding UTF8 | ConvertFrom-Json
    $BlenderExe=$taskConfig.blender
    if ($BlenderExe -and -not [IO.Path]::IsPathRooted($BlenderExe)) { $BlenderExe=Join-Path $taskToolRoot $BlenderExe }
}
if (-not $BlenderExe -or -not (Test-Path -LiteralPath $BlenderExe -PathType Leaf)) { throw 'Configure an existing Blender executable.' }
$taskBlend=(Resolve-Path -LiteralPath $BlendFile).Path
$taskScript=(Resolve-Path -LiteralPath $PythonScript).Path
$taskSource=$taskBlend
if ($SourceBlendFile) { $taskSource=(Resolve-Path -LiteralPath $SourceBlendFile).Path }
$taskProject=Split-Path -Parent $taskSource
if (-not $SourceBlendFile -and (Split-Path -Leaf $taskProject) -in @('_fitting','_rigging','_packaging')) { throw 'When opening an intermediate Blend, specify SourceBlendFile as the original user project.' }
$taskInputPrefix=$taskProject.TrimEnd('\','/')+[IO.Path]::DirectorySeparatorChar
if (-not $taskBlend.StartsWith($taskInputPrefix,[StringComparison]::OrdinalIgnoreCase)) { throw 'BlendFile must remain within the original project directory.' }
$taskModuleRoot=Join-Path $taskProject ('_'+$Module)
if (-not $WorkingDirectory) { $WorkingDirectory=Join-Path $taskModuleRoot ('runs/'+[Guid]::NewGuid().ToString('N')) }
$taskWork=[IO.Path]::GetFullPath($ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($WorkingDirectory))
$taskPrefix=$taskModuleRoot.TrimEnd('\','/')+[IO.Path]::DirectorySeparatorChar
if (-not $taskWork.StartsWith($taskPrefix,[StringComparison]::OrdinalIgnoreCase)) { throw 'WorkingDirectory must remain below the original project module directory.' }
$taskProbe=$taskWork
while ($taskProbe -and $taskProbe -ne $taskProject) {
    if (Test-Path -LiteralPath $taskProbe) {
        if ((Get-Item -LiteralPath $taskProbe -Force).Attributes -band [IO.FileAttributes]::ReparsePoint) { throw 'WorkingDirectory must not pass through a reparse point.' }
    }
    $taskProbe=Split-Path -Parent $taskProbe
}
New-Item -ItemType Directory -Path $taskWork -Force | Out-Null
$taskOldTemp=$env:TEMP
$taskOldTmp=$env:TMP
$taskUserVars=@('BLENDER_USER_RESOURCES','BLENDER_USER_CONFIG','BLENDER_USER_SCRIPTS','BLENDER_USER_EXTENSIONS','BLENDER_USER_DATAFILES','HS2MOD_TASK_ROOT','HS2MOD_WORK_ROOT','HS2MOD_RUN_ROOT','HS2MOD_MODULE','TMPDIR','PYTHONPATH','PYTHONDONTWRITEBYTECODE','PYTHONNOUSERSITE')
$taskOldUserVars=@{}
foreach ($taskKey in $taskUserVars) { $taskOldUserVars[$taskKey]=[Environment]::GetEnvironmentVariable($taskKey,'Process') }
try {
    $env:TEMP=$taskWork
    $env:TMP=$taskWork
    $env:TMPDIR=$taskWork
    $env:HS2MOD_TASK_ROOT=$taskProject
    $env:HS2MOD_WORK_ROOT=$taskModuleRoot
    $env:HS2MOD_RUN_ROOT=$taskWork
    $env:HS2MOD_MODULE=$Module
    $env:PYTHONDONTWRITEBYTECODE='1'
    $env:PYTHONNOUSERSITE='1'
    $env:PYTHONPATH=(Join-Path $taskToolRoot 'modules/fitting/scripts')+';'+(Join-Path $taskToolRoot 'modules/rigging/scripts')
    $env:BLENDER_USER_RESOURCES=Join-Path $taskWork 'blender-user'
    $env:BLENDER_USER_CONFIG=Join-Path $env:BLENDER_USER_RESOURCES 'config'
    $env:BLENDER_USER_SCRIPTS=Join-Path $env:BLENDER_USER_RESOURCES 'scripts'
    $env:BLENDER_USER_EXTENSIONS=Join-Path $env:BLENDER_USER_RESOURCES 'extensions'
    $env:BLENDER_USER_DATAFILES=Join-Path $env:BLENDER_USER_RESOURCES 'datafiles'
    Push-Location -LiteralPath $taskWork
    try {
        # Windows PowerShell treats native stderr as ErrorRecord. Preserve the
        # complete traceback and use Blender's exit code instead of aborting early.
        $ErrorActionPreference='Continue'
        & $BlenderExe --factory-startup --disable-autoexec --python-use-system-env --background $taskBlend --python-exit-code 1 --python $taskScript -- @ScriptArgs 2>&1 | Tee-Object -FilePath (Join-Path $taskWork 'process.log')
        $taskExitCode=$LASTEXITCODE
    } finally { $ErrorActionPreference='Stop'; Pop-Location }
} finally {
    $env:TEMP=$taskOldTemp
    $env:TMP=$taskOldTmp
    foreach ($taskKey in $taskUserVars) { [Environment]::SetEnvironmentVariable($taskKey,$taskOldUserVars[$taskKey],'Process') }
}
exit $taskExitCode
