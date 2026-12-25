# Monta a CLI (autonfe.exe) dentro do build do app. Chamado por build_installer.ps1
param([string]$BuildDir = "$PSScriptRoot\..\..\build\windows")
$ErrorActionPreference = "Stop"

$root = Resolve-Path "$PSScriptRoot\..\.."
$cli = Join-Path $BuildDir "cli"
$app = Join-Path $cli "app"
if (Test-Path $cli) { Remove-Item -Recurse -Force $cli }

# Só o que a CLI usa do código do app, sem a interface
foreach ($folder in "cli", "config", "utils") {
    New-Item -ItemType Directory -Force (Join-Path $app $folder) | Out-Null
    Get-ChildItem (Join-Path $root "src\$folder") -File |
        Where-Object { $_.Extension -in ".py", ".md" } |
        Copy-Item -Destination (Join-Path $app $folder)
}
Copy-Item (Join-Path $root "src\autonfe.py") $app

$pyproject = Get-Content (Join-Path $root "pyproject.toml") -Raw
if ($pyproject -notmatch 'version\s*=\s*"([^"]+)"') { throw "Versão não encontrada no pyproject.toml" }
[IO.File]::WriteAllText((Join-Path $app "cli\versao.txt"), $Matches[1])

# O compilador C# do .NET Framework vem com o Windows
$csc = "$env:WINDIR\Microsoft.NET\Framework64\v4.0.30319\csc.exe"
& $csc /nologo /target:exe /platform:x64 /optimize+ `
    "/win32icon:$(Join-Path $root 'src\assets\icon_windows.ico')" `
    "/out:$(Join-Path $cli 'autonfe.exe')" (Join-Path $PSScriptRoot "launcher.cs")
if ($LASTEXITCODE -ne 0) { throw "Erro ao compilar autonfe.exe" }

# Prova que o programa abre com o Python do app
$answer = & (Join-Path $cli "autonfe.exe") --version | Out-String
if ($LASTEXITCODE -ne 0 -or $answer -notmatch [regex]::Escape($Matches[1])) { throw "autonfe.exe não respondeu: $answer" }
Write-Host "CLI pronta: $(Join-Path $cli 'autonfe.exe')" -ForegroundColor Green
