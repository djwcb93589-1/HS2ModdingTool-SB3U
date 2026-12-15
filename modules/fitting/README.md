# 贴合

规则读 [AGENTS](AGENTS.md)，顺序读 [WORKFLOW](WORKFLOW.md)，问题读 [KNOWLEDGE](KNOWLEDGE.md)。细节按需进入 docs。

先按[部件类型](../../docs/part_types.md)选贴合方式：`python scripts/hs2tool.py route "布料" --stage fitting`；保形甲片、机械装配与悬空裙片不套同一次表面投射。

| 能力 | 脚本/专题 |
| --- | --- |
| 连续变形、控制点、共享位移 | `scripts/fit_mesh_field.py`、`deformation_fields.py` |
| 硬件保形、原形恢复与柔性连接 | `scripts/rigid_regions.py`、[分区原则](docs/rigid_and_flexible_regions.md) |
| 通用经验、失败模式与工具组合 | [贴合复盘](docs/fitting_lessons.md) |
| 裙摆原曲率与静态骨链 | [静态检查](../rigging/docs/static_chain_alignment.md) |
| UV 分缝闭合与平滑边界位移 | `scripts/seam_deformation.py`、[鞋与接缝](docs/shoe_and_seam_fitting.md) |
| 局部细分、有限表面修正 | `scripts/subdivide_fit_region.py`、`local_surface_fit.py`、[接口](docs/local_surface_fit.md) |
| Rest 与全部形态键 | `scripts/bake_pose_to_rest_with_shape_keys.py`、[网格接口](docs/mesh_fitting_tools.md) |
| 场景、骨架、鞋底、接触、预览 | `scripts/inspect_blend.py`、`analyze_*.py`、`render_fit_overlay.py` |
| 头发、面罩、法线 | [头发饰品](docs/hair_accessory_fitting.md)、[视口材质](docs/viewport_materials.md) |
| 烘焙和交付 | [材质烘焙](docs/material_baking.md)、[验证](docs/validation.md) |

这些几何工具不会自动理解硬件、衣层、冻结区域或正确松量。任务脚本必须显式选择对象、区域、坐标系、位移限额和输出；由 AI 根据只读检查编写到任务 `_fitting/`，再由统一执行器调用。

单独使用贴合时也通过启动器固定任务根并隔离临时文件：

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File scripts/run_blender.ps1 -Module fitting -BlendFile ../tasks/example/model.blend -PythonScript ../tasks/example/_fitting/fit_task.py
```

启动器与组合执行器设置公共模块搜索路径、固定任务根和模块工作目录。读取候选 Blend 时，启动器另传原件的 `-SourceBlendFile`；JSON 任务填写 `source_blend`。

## 合成场景自检

完成[环境配置](../../docs/environment.md)后，可在仓库根的 PowerShell 中运行以下命令。测试用五个贴合脚本和两个绑定脚本创建合成场景，覆盖几何变形、局部贴合、接缝、姿态烘焙、路径处理、链形检查和带参考体的 FBX 分组导出与重开。临时用户配置和测试输出留在 Git 忽略的 `.local/validation-…` 新目录中。

```powershell
powershell.exe -NoProfile -Command {
    $ErrorActionPreference = 'Stop'
    $cfg = Get-Content -LiteralPath .local/config.json -Encoding UTF8 -Raw | ConvertFrom-Json
    $run = New-Item -ItemType Directory -Path (Join-Path .local ('validation-' + [guid]::NewGuid().ToString('N')))
    $env:BLENDER_USER_RESOURCES = Join-Path $run.FullName 'blender-user'
    foreach ($key in 'CONFIG','SCRIPTS','EXTENSIONS','DATAFILES') {
        Set-Item -Path "Env:BLENDER_USER_$key" -Value (Join-Path $env:BLENDER_USER_RESOURCES $key.ToLowerInvariant())
    }
    $env:TEMP = $env:TMP = $env:TMPDIR = $run.FullName
    $tests = Get-ChildItem -File -Path modules/fitting/tests,modules/rigging/tests -Filter 'blender_*_smoke.py'
    foreach ($test in $tests) {
        & $cfg.blender --factory-startup --disable-autoexec --background --python-exit-code 1 --python $test.FullName -- $run.FullName
        if ($LASTEXITCODE -ne 0) { throw $test.Name }
    }
    Write-Output $run.FullName
}
```

应看到七条包含 `PASS` 的结果和输出目录。失败时按提示检查相应脚本和 Blender 版本。通过仅说明这些测试用例可用，实际模型仍要另行验收。
