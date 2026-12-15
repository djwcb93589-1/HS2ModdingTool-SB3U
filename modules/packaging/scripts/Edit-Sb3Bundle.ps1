[CmdletBinding()]
param(
    [Parameter(Mandatory=$true)][string]$Sb3Directory,
    [Parameter(Mandatory=$true)][string]$JobPath
)
$ErrorActionPreference='Stop'
if ([IntPtr]::Size -ne 4) {
    $x86=Join-Path $env:SystemRoot 'SysWOW64\WindowsPowerShell\v1.0\powershell.exe'
    & $x86 -NoProfile -NonInteractive -ExecutionPolicy Bypass -File $PSCommandPath -Sb3Directory $Sb3Directory -JobPath $JobPath
    exit $LASTEXITCODE
}

function Resolve-JobInput([string]$Path) {
    if ([string]::IsNullOrWhiteSpace($Path)) { throw 'Missing input path.' }
    if (![IO.Path]::IsPathRooted($Path)) { $Path=Join-Path $jobDir $Path }
    if (!(Test-Path -LiteralPath $Path -PathType Leaf)) { throw "Missing file: $Path" }
    return (Get-Item -LiteralPath $Path).FullName
}

function Read-PathId($Value) {
    if ($Value -isnot [string] -or $Value -cnotmatch '^-?[1-9][0-9]*$') { throw 'Use a signed decimal string for each nonzero PathID.' }
    return [long]$Value
}

function Get-Layout($Cabinet) {
    # SB3U may reorder components. Keep every PathID and every public asset mapping.
    $rows=foreach ($asset in $Cabinet.Components) { "$($asset.pathID):$($asset.classID2)" }
    $keys=foreach ($item in $Cabinet.Bundle.m_Container) { "$($item.Key):$($item.Value.asset.m_FileID):$($item.Value.asset.m_PathID)" }
    return (@(@($rows) + @($keys) | Sort-Object) -join '|')
}

function Get-BytesHash([byte[]]$Data) {
    if (!$Data.Length) { throw 'Empty image or mesh buffer.' }
    $alg=[Security.Cryptography.SHA256]::Create()
    try { return [BitConverter]::ToString($alg.ComputeHash($Data)) }
    finally { $alg.Dispose() }
}

function Get-TextureState($Texture) {
    if ($Texture.m_Width -le 0 -or $Texture.m_Height -le 0) { throw 'Invalid image dimensions.' }
    return @($Texture.m_Name,$Texture.m_Width,$Texture.m_Height,$Texture.m_TextureFormat,
             $Texture.m_ColorSpace,$Texture.m_MipCount,(Get-BytesHash $Texture.image_data)) -join '|'
}

function Convert-MatrixBytes($Matrix) {
    $values=$Matrix.ToArray()
    $buffer=New-Object byte[] 64
    [Buffer]::BlockCopy($values,0,$buffer,0,$buffer.Length)
    return ,$buffer
}

function Get-MeshState($Renderer) {
    $m=$Renderer.m_Mesh.instance
    $bones=foreach ($bone in $Renderer.m_Bones) { $bone.m_PathID }
    $materials=foreach ($slot in $Renderer.m_Materials) { "$($slot.m_FileID):$($slot.m_PathID)" }
    $poses=foreach ($pose in $m.m_BindPose) { [Convert]::ToBase64String((Convert-MatrixBytes $pose)) }
    return @($Renderer.m_GameObject.m_PathID,$m.pathID,$m.m_Name,$m.m_VertexData.m_VertexCount,
        $m.m_SubMeshes.Count,($bones -join ','),($materials -join ','),$Renderer.m_RootBone.m_PathID,
        $Renderer.m_Quality,$Renderer.m_Enabled,$Renderer.m_RenderingLayerMask,($poses -join ','),
        ($m.m_BoneNameHashes -join ','),$m.m_RootBoneNameHash,(Get-BytesHash $m.m_VertexData.m_DataSize),(Get-BytesHash $m.m_IndexBuffer)) -join '|'
}

function Set-SkinnedMesh($Editor,$Source,[string]$Name) {
    $frames=@($Editor.Frames | Where-Object { $_.m_GameObject.instance.m_Name -ceq $Name })
    $targets=@($Editor.Meshes | Where-Object { $_.m_GameObject.instance.m_Name -ceq $Name })
    if ($frames.Count -ne 1 -or $targets.Count -ne 1 -or
        $targets[0] -isnot [UnityPlugin.SkinnedMeshRenderer]) { throw "Need one unique skinned renderer: $Name" }
    $frame=$Editor.Frames.IndexOf($frames[0])
    $old=$targets[0]
    $mesh=$old.m_Mesh.instance
    if (!$mesh -or $old.m_Mesh.m_FileID -ne 0 -or $mesh.m_StreamData.size -or $mesh.m_Shapes.channels.Count) {
        throw "Expected an embedded local mesh without blend shapes: $Name"
    }
    if ($meshUsers[$mesh.pathID] -ne 1) { throw "Shared mesh detected: $Name" }
    $slots=$old.m_Materials.ToArray()
    if (!$slots.Count -or $slots.Count -ne $Source.SubmeshList.Count -or $slots.Count -ne $mesh.m_SubMeshes.Count) {
        throw "Material/submesh count mismatch: $Name"
    }

    # Only bind against the original renderer's own bone set. Convert by bone identity, never by position.
    $bindings=@{}
    if (!$Source.BoneList.Count -or $old.m_Bones.Count -ne $mesh.m_BindPose.Count -or
        $old.m_Bones.Count -ne $mesh.m_BoneNameHashes.Count) { throw "Invalid skinning data: $Name" }
    for ($i=0;$i -lt $old.m_Bones.Count;$i++) {
        $bone=$old.m_Bones[$i]
        $key=$bone.instance.m_GameObject.instance.m_Name
        if (!$key -or $bindings.ContainsKey($key)) { throw "Missing or ambiguous template bone: $key" }
        $bindings[$key]=@{id=$bone.m_PathID; pose=$mesh.m_BindPose[$i]; hash=$mesh.m_BoneNameHashes[$i]}
    }
    $expected=@{}
    foreach ($bone in $Source.BoneList) {
        $key=$bone.Name
        if ($expected.ContainsKey($key) -or $key -cnotin $bindings.Keys) { throw "Missing or duplicate bone: $key" }
        $expected[$key]=$bindings[$key]
    }

    # ReplaceMeshRenderer initializes some flags with new defaults. Keep the template settings.
    $settings=@{}
    foreach ($key in @('m_RootBone','m_Quality','m_UpdateWhenOffScreen','m_SkinnedMotionVectors',
        'm_Enabled','m_CastShadows','m_ReceiveShadows','m_DynamicOccludee','m_MotionVectors',
        'm_LightProbeUsage','m_ReflectionProbeUsage','m_RenderingLayerMask','m_RendererPriority',
        'm_LightmapIndex','m_LightmapTilingOffset','m_LightmapTilingOffsetDynamic','m_StaticBatchRoot',
        'm_ProbeAnchor','m_LightProbeVolumeOverride','m_SortingLayerID','m_SortingLayer','m_SortingOrder')) {
        $settings[$key]=$old.$key
    }
    $rootHash=$mesh.m_RootBoneNameHash
    $rendererId=$old.pathID
    $meshId=$mesh.pathID
    $idx=$Editor.ReplaceMeshRenderer([SB3Utility.WorkspaceMesh]::new($Source),$frame,$false,'Replace','Replace',$false)
    if ($idx -lt 0) { throw "Replacement failed: $Name" }
    $dst=$Editor.Meshes[$idx]
    $m=$dst.m_Mesh.instance
    if ($dst.pathID -ne $rendererId -or $m.pathID -ne $meshId -or
        $dst.m_Materials.Count -ne $slots.Count -or $m.m_SubMeshes.Count -ne $slots.Count -or
        $dst.m_Bones.Count -ne $expected.Count -or $m.m_BindPose.Count -ne $expected.Count -or
        !$m.m_VertexData.m_VertexCount) { throw "Renderer structure changed unexpectedly: $Name" }
    for ($i=0;$i -lt $slots.Count;$i++) { $dst.m_Materials[$i]=$slots[$i] }
    foreach ($key in $settings.Keys) { $dst.$key=$settings[$key] }
    $m.m_RootBoneNameHash=$rootHash
    for ($i=0;$i -lt $dst.m_Bones.Count;$i++) {
        $bone=$dst.m_Bones[$i]
        $key=$bone.instance.m_GameObject.instance.m_Name
        if (!$key -or $bone.m_PathID -ne $expected[$key].id) { throw "Incorrect resolved bone: $key" }
        $m.m_BindPose[$i]=$expected[$key].pose
        $m.m_BoneNameHashes[$i]=$expected[$key].hash
        $expected.Remove($key)
    }
    if ($expected.Count) { throw "Missing bones after replacement: $Name" }
    $meshStates[$rendererId]=Get-MeshState $dst
}

$jobFile=(Get-Item -LiteralPath $JobPath).FullName
$jobDir=Split-Path -Parent $jobFile
$job=Get-Content -LiteralPath $jobFile -Encoding UTF8 -Raw | ConvertFrom-Json
$template=Resolve-JobInput $job.template
$relative=([string]$job.output).Replace('\','/')
if ($relative -cnotmatch '^stage/abdata/(?:[^/:]+/)*[^/:]+\.unity3d$' -or
    $relative -match '[<>"|?*\x00-\x1f]|[ .]/') { throw 'Use stage/abdata/.../name.unity3d as output.' }
$bundleName=$relative.Substring('stage/abdata/'.Length)
$outputPath=Join-Path $jobDir $relative
$scratchRoot=Join-Path $jobDir 'sb3-work'
if ((Test-Path -LiteralPath $scratchRoot) -and ((Get-Item -LiteralPath $scratchRoot -Force).Attributes -band [IO.FileAttributes]::ReparsePoint)) {
    throw 'Private scratch space cannot be a reparse point.'
}
$parent=$jobDir
foreach ($part in $relative.Split('/')) {
    $parent=Join-Path $parent $part
    if ((Test-Path -LiteralPath $parent) -and ((Get-Item -LiteralPath $parent -Force).Attributes -band [IO.FileAttributes]::ReparsePoint)) {
        throw 'Output cannot pass through a reparse point.'
    }
}
if (Test-Path -LiteralPath $outputPath) { throw 'Output already exists. Choose a fresh stage path.' }
if (!$job.meshes.Count -and !$job.textures.Count) { throw 'No mesh or texture mappings.' }

$sb3=(Get-Item -LiteralPath $Sb3Directory).FullName
$env:Path=$sb3+';'+(Join-Path $sb3 'plugins')+';'+$env:Path
foreach ($lib in 'LZ4.dll','SlimDX.dll','WeifenLuo.WinFormsUI.Docking.dll','SB3Utility.dll',
                     'plugins/UnityBase.dll','plugins/UnityPlugin.dll') {
    [void][Reflection.Assembly]::LoadFrom((Join-Path $sb3 $lib))
}
if ($job.meshes.Count) {
    [void][Reflection.Assembly]::LoadFrom((Join-Path $sb3 'plugins/SB3UtilityFBX.dll'))
    $fbx=[SB3Utility.Fbx+Importer]::new((Resolve-JobInput $job.fbx),$false,$false,$false)
    if ($fbx.MorphList.Count -or $fbx.MeshList.Count -ne $job.meshes.Count) {
        throw "Map every FBX mesh exactly once, without morphs. Imported: $($fbx.MeshList.Name -join ', ')"
    }
}

# Save a private copy in-place in the layout SB3U expects. Only verified output reaches stage/.
$run=[guid]::NewGuid().ToString('N')
$cabName='CAB-'+$run
$scratch=Join-Path $jobDir "sb3-work/$run/abdata/$bundleName"
[void][IO.Directory]::CreateDirectory([IO.Path]::GetDirectoryName($scratch))
[IO.File]::Copy($template,$scratch,$false)
[IO.File]::SetAttributes($scratch,[IO.FileAttributes]::Normal)
$meshStates=@{}
$textureStates=@{}
$archive=[UnityPlugin.Unity3dEditor]::new([UnityPlugin.UnityParser]::new($scratch),$false)
try {
    $cab=$archive.Parser.Cabinet
    if (!$cab.Bundle -or $archive.Parser.FileInfos.Count -ne 1) { throw 'Expected a self-contained single-CAB AssetBundle.' }
    $layout=Get-Layout $cab
    if ($job.meshes.Count) {
        $rootId=Read-PathId $job.prefab_path_id
        $roots=@($cab.Components | Where-Object { $_.pathID -eq $rootId -and $_.classID2.ToString() -eq 'GameObject' })
        if ($roots.Count -ne 1 -or $rootId -notin $cab.Bundle.m_Container.Value.asset.m_PathID) { throw 'Expected a public prefab root GameObject PathID.' }
        $animator=$archive.OpenVirtualAnimator($cab.Components.IndexOf($roots[0]))
        $editor=[UnityPlugin.AnimatorEditor]::new($animator)
        # Check for shared meshes outside this prefab as well.
        $meshUsers=@{}
        $owners=@($cab.Components | Where-Object { $_.classID2.ToString() -in 'SkinnedMeshRenderer','MeshFilter' })
        foreach ($owner in $owners) {
            $ref=$cab.LoadComponent($owner.pathID).m_Mesh
            if ($null -eq $ref) { throw 'Could not read a renderer or mesh filter.' }
            if (!$ref.m_FileID) { $meshUsers[$ref.m_PathID]++ }
        }
        $seenSources=@{}
        $seenTargets=@{}
        foreach ($mapping in $job.meshes) {
            $sources=@($fbx.MeshList | Where-Object { $_.Name -ceq $mapping.source })
            if ($sources.Count -ne 1 -or !$mapping.renderer -or $seenSources[$mapping.source] -or $seenTargets[$mapping.renderer]) {
                throw "Missing or duplicate mapping. Imported: $($fbx.MeshList.Name -join ', ')"
            }
            $seenSources[$mapping.source]=$true
            $seenTargets[$mapping.renderer]=$true
            Set-SkinnedMesh $editor $sources[0] $mapping.renderer
        }
    }
    foreach ($mapping in $job.textures) {
        $id=Read-PathId $mapping.path_id
        $tex=$cab.LoadComponent($id)
        if ($textureStates.ContainsKey($id) -or $tex.classID2.ToString() -ne 'Texture2D' -or $tex.m_StreamData.size) {
            throw "Need one embedded Texture2D per unique PathID: $id"
        }
        $src=[SB3Utility.ImportedTexture]::new((Resolve-JobInput $mapping.file))
        $name=$tex.m_Name
        $space=$tex.m_ColorSpace
        [UnityPlugin.Operations]::ReplaceTexture($tex,$src,$false,$false)
        $tex.m_Name=$name
        $tex.m_ColorSpace=$space
        $textureStates[$id]=Get-TextureState $tex
    }
    $archive.RenameCabinet(0,$cabName)
    $cab.Bundle.m_AssetBundleName=$bundleName
    $cab.Bundle.m_Name=$bundleName
    [void]$archive.SaveUnity3d($false,'.bak',$false,$false,1)
}
finally { $archive.Dispose() }

$parser=[UnityPlugin.UnityParser]::new($scratch)
try {
    $cab=$parser.Cabinet
    if ($parser.FileInfos[0].Name -cne $cabName -or $cab.Bundle.m_AssetBundleName -cne $bundleName -or
        (Get-Layout $cab) -cne $layout) { throw 'Saved CAB, asset names or PathIDs differ.' }
    foreach ($id in $meshStates.Keys) {
        if ((Get-MeshState $cab.LoadComponent($id)) -cne $meshStates[$id]) { throw "Mesh verification failed: $id" }
    }
    foreach ($id in $textureStates.Keys) {
        if ((Get-TextureState $cab.LoadComponent($id)) -cne $textureStates[$id]) { throw "Texture verification failed: $id" }
    }
}
finally { $parser.Dispose() }

[void][IO.Directory]::CreateDirectory([IO.Path]::GetDirectoryName($outputPath))
[IO.File]::Copy($scratch,$outputPath,$false)
[ordered]@{output=$relative; cabinet=$cabName; renderers=$meshStates.Count;
          textures=$textureStates.Count; reopened=$true} | ConvertTo-Json
