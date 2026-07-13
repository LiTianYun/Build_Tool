<#
.SYNOPSIS
    编译 Soft/*.py → .pyc 字节码, 输出发布版到 out/Build_Tool/
#>

$Root   = $PSScriptRoot
$OutDir = Join-Path (Join-Path $Root "out") "Build_Tool"
$Soft   = Join-Path $Root "Soft"

$py = (Get-Command python -ErrorAction SilentlyContinue).Source
if (-not $py) { Write-Error "Python not found"; exit 1 }

# 清理 + 重建
if (Test-Path $OutDir) { Remove-Item $OutDir -Recurse -Force }
$outSoft = Join-Path $OutDir "Soft"
New-Item $outSoft -ItemType Directory -Force | Out-Null

# 1. 复制 .py + .pyw 到 out/
Copy-Item (Join-Path $Soft "*.py") $outSoft -Force
Copy-Item (Join-Path $Soft "*.pyw") $outSoft -Force -ErrorAction SilentlyContinue
# .pyw 改名 .py 以便 compileall 处理
Get-ChildItem $outSoft -Filter "*.pyw" | ForEach-Object {
    Rename-Item $_.FullName -NewName ($_.BaseName + ".py")
}

# 2. 编译 → .pyc
Write-Host "Compiling to .pyc..." -ForegroundColor Cyan
Push-Location $outSoft
& $py -m compileall -b -q .
Pop-Location

# 3. 删除 .py 源码, 保留 .pyc
Get-ChildItem $outSoft -Filter "*.py" | Remove-Item -Force

# 4. 入口文件 (保留源码, 体积小)
$pyw_content = @'
#!/usr/bin/env python3
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "Soft"))
if len(sys.argv) > 1:
    from build import main as cli_main; cli_main()
else:
    from ra_build_tool import main as gui_main; gui_main()
'@
$pyw_content | Set-Content -Path (Join-Path $OutDir "build_tool.pyw") -Encoding UTF8

Write-Host "Done → $OutDir" -ForegroundColor Green
Get-ChildItem $OutDir -Recurse -File | ForEach-Object {
    $rel = $_.FullName.Replace($OutDir + "\", "")
    Write-Host "  $rel" -ForegroundColor Gray
}
