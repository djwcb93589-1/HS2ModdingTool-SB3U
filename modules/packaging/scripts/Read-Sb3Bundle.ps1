# Read one trusted HS2 template or the bytes selected from the finished archive.
[CmdletBinding()]
param(
    [Parameter(Mandatory=$true)][string]$Sb3Directory,
    [string]$BundlePath,
    [Parameter(Mandatory=$true)][string]$ReportPath,
    [switch]$Probe
)
$ErrorActionPreference = 'Stop'
if ([IntPtr]::Size -ne 4) { throw 'Use x86 Windows PowerShell.' }
$sb3 = (Resolve-Path -LiteralPath $Sb3Directory).Path
$env:PATH = $sb3 + ';' + (Join-Path $sb3 'plugins') + ';' + $env:PATH
foreach ($name in 'LZ4.dll','WeifenLuo.WinFormsUI.Docking.dll','SlimDX.dll','SB3Utility.dll','plugins/UnityBase.dll','plugins/UnityPlugin.dll','plugins/SB3UtilityFBX.dll') {
    [void][Reflection.Assembly]::LoadFrom((Join-Path $sb3 $name))
}
$result = [ordered]@{reader='SB3Utility'; bits=32}
if ($Probe) {
    $result['types'] = @([UnityPlugin.UnityParser].FullName, [UnityPlugin.AnimatorEditor].FullName, [SB3Utility.Fbx+Importer].FullName)
} elseif ([IO.Path]::GetExtension($BundlePath) -eq '.fbx') {
    $fbx = [SB3Utility.Fbx+Importer]::new((Resolve-Path -LiteralPath $BundlePath).Path, $false, $false, $false)
    $result['meshes'] = @(foreach ($mesh in $fbx.MeshList) {
        [ordered]@{
            name = [string]$mesh.Name
            bones = @($mesh.BoneList | ForEach-Object { $_.Name })
            submeshes = @(foreach ($part in $mesh.SubmeshList) {
                [ordered]@{material=$part.Material; vertices=$part.VertexList.Count; faces=$part.FaceList.Count}
            })
        }
    })
    if (!$result['meshes'].Count) { throw 'No FBX meshes found.' }
    $result['morphs'] = $fbx.MorphList.Count
} else {
    $parser = [UnityPlugin.UnityParser]::new((Resolve-Path -LiteralPath $BundlePath).Path)
    try {
        $editor = [UnityPlugin.Unity3dEditor]::new($parser, $false)
        $cab = $parser.Cabinet
        if ($null -eq $cab.Bundle -or $cab.Components.Count -eq 0) { throw 'Missing AssetBundle or empty cabinet.' }
        if (@($parser.FileInfos | Where-Object { $null -ne $_.Cabinet }).Count -gt 1) {
            throw 'Multiple serialized cabinets require separate verification.'
        }
        $result['cabinet'] = $parser.GetCabinetName($cab)
        $result['bundle_name'] = $cab.Bundle.m_AssetBundleName
        $names = $editor.GetAssetNames($false)
        if ($names.Count -ne $cab.Components.Count) { throw 'SB3U name index is incomplete.' }
        $assets = [Collections.Generic.List[object]]::new()
        $index = @{}
        $cab.BeginLoadingSkippedComponents()
        try {
            for ($i=0; $i -lt $cab.Components.Count; $i++) {
                $c = $cab.Components[$i]
                $id = [string]$c.pathID
                $kind = $c.classID2.ToString()
                if ($index.ContainsKey($id)) { throw "Duplicate PathID $id" }
                $item = [ordered]@{path_id=$id; type=$kind; name=[string]$names[$i]}
                if ($kind -in 'Material','Mesh','Texture2D','SkinnedMeshRenderer','MeshRenderer') {
                    $obj = $cab.LoadComponent($c.pathID)
                    if (!$obj -or $obj -is [UnityPlugin.NotLoaded]) { throw "Unreadable $kind $id" }
                    if ($kind -eq 'Texture2D') {
                        $item['mips'] = $obj.m_MipCount
                        $item['color_space'] = [string]$obj.m_ColorSpace
                        $item['width'] = $obj.m_Width
                        $item['height'] = $obj.m_Height
                        $item['format'] = [string]$obj.m_TextureFormat
                        if ($obj.m_Width -le 0 -or $obj.m_Height -le 0) { throw "Empty texture $id" }
                    } elseif ($kind -eq 'Material') {
                        $item['shader'] = [ordered]@{file_id=$obj.m_Shader.m_FileID; path_id=[string]$obj.m_Shader.m_PathID}
                        $item['textures'] = @(foreach ($slot in $obj.m_SavedProperties.m_TexEnvs) {
                            $ptr = $slot.Value.m_Texture
                            [ordered]@{property=$slot.Key.name; file_id=$ptr.m_FileID; path_id=[string]$ptr.m_PathID}
                        })
                    } elseif ($kind -eq 'Mesh') {
                        $center = $obj.m_LocalAABB.m_Center
                        $extent = $obj.m_LocalAABB.m_Extent
                        $item['bounds_center'] = @($center.X, $center.Y, $center.Z)
                        $item['bounds_extent'] = @($extent.X, $extent.Y, $extent.Z)
                        $item['index_counts'] = @($obj.m_SubMeshes | ForEach-Object { $_.indexCount })
                        $item['vertices'] = $obj.m_VertexData.m_VertexCount
                        $item['submeshes'] = $obj.m_SubMeshes.Count
                        $item['bindposes'] = $obj.m_BindPose.Count
                    } else {
                        $item['game_object'] = [string]$obj.m_GameObject.m_PathID
                        $item['materials'] = @($obj.m_Materials | ForEach-Object { [string]$_.m_PathID })
                        if ($kind -eq 'SkinnedMeshRenderer') {
                            $item['mesh'] = [string]$obj.m_Mesh.m_PathID
                            $item['bones'] = $obj.m_Bones.Count
                            $item['bone_transforms'] = @($obj.m_Bones | ForEach-Object { [string]$_.m_PathID })
                        }
                    }
                }
                $index[$id] = $item
                $assets.Add($item)
            }
        } finally { $cab.EndLoadingSkippedComponents() }
        $result['assets'] = $assets.ToArray()
        $result['container'] = @(foreach ($pair in $cab.Bundle.m_Container) {
            $ptr = $pair.Value.asset
            $id = [string]$ptr.m_PathID
            if ($ptr.m_FileID -eq 0 -and $id -ne '0' -and !$index.ContainsKey($id)) {
                throw "Unresolved container PathID $id"
            }
            [ordered]@{key=[string]$pair.Key; file_id=$ptr.m_FileID; path_id=$id}
        })
    } finally { $parser.Dispose() }
}
$stream = [IO.File]::Open($ReportPath, [IO.FileMode]::CreateNew, [IO.FileAccess]::Write)
try {
    $bytes = [Text.Encoding]::UTF8.GetBytes(($result | ConvertTo-Json -Depth 8))
    $stream.Write($bytes, 0, $bytes.Length)
} finally { $stream.Dispose() }
