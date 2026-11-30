$ErrorActionPreference = "Stop"

$projectRoot = $PSScriptRoot
$buildRoot = Join-Path $projectRoot "build"
$venvRoot = Join-Path $buildRoot "venv"
$venvPython = Join-Path $venvRoot "Scripts\python.exe"
$installerScript = Join-Path $projectRoot "installer\OtimizadorPro.iss"

if ($env:OS -ne "Windows_NT") {
    throw "Este instalador precisa ser compilado no Windows."
}

$innoCompiler = (Get-Command ISCC.exe -ErrorAction SilentlyContinue).Source
if (-not $innoCompiler) {
    $innoCandidates = @(
        (Join-Path ${env:ProgramFiles(x86)} "Inno Setup 6\ISCC.exe"),
        (Join-Path $env:ProgramFiles "Inno Setup 6\ISCC.exe"),
        (Join-Path $env:USERPROFILE "AppData\Local\Programs\Inno Setup 6\ISCC.exe")
    )
    $innoCompiler = $innoCandidates | Where-Object { Test-Path -LiteralPath $_ } | Select-Object -First 1
}
if (-not $innoCompiler) {
    throw "Inno Setup 6 não foi encontrado. Instale o Inno Setup 6 e execute este arquivo novamente."
}

New-Item -ItemType Directory -Force -Path $buildRoot | Out-Null
New-Item -ItemType Directory -Force -Path (Join-Path $buildRoot "installer") | Out-Null

if (-not (Test-Path -LiteralPath $venvPython)) {
    $pythonLauncher = Get-Command py.exe -ErrorAction SilentlyContinue
    $pythonPath = $null
    if ($pythonLauncher -and $pythonLauncher.Source -notlike "*\WindowsApps\*") {
        $pythonPath = $pythonLauncher.Source
    }

    if (-not $pythonPath) {
        $pythonRoots = @(
            (Join-Path $env:USERPROFILE "AppData\Local\Python"),
            (Join-Path $env:USERPROFILE "AppData\Local\Programs\Python")
        )
        $pythonPath = $pythonRoots |
            Where-Object { Test-Path -LiteralPath $_ } |
            ForEach-Object { Get-ChildItem -LiteralPath $_ -Directory -ErrorAction SilentlyContinue } |
            ForEach-Object { Join-Path $_.FullName "python.exe" } |
            Where-Object { Test-Path -LiteralPath $_ } |
            Select-Object -First 1
    }

    if ($pythonPath) {
        & $pythonPath -m venv $venvRoot
    } else {
        $pythonCommand = Get-Command python.exe -ErrorAction SilentlyContinue
        if (-not $pythonCommand -or $pythonCommand.Source -like "*\WindowsApps\*") {
            throw "Python 3 não foi encontrado. Instale Python 3 para Windows e execute novamente."
        }
        & $pythonCommand.Source -m venv $venvRoot
    }
    if ($LASTEXITCODE -ne 0) {
        throw "Não foi possível criar o ambiente local de compilação do Python."
    }
}

& $venvPython -m pip install --upgrade pip
if ($LASTEXITCODE -ne 0) {
    throw "Não foi possível preparar o pip. Verifique sua conexão e tente novamente."
}

& $venvPython -m pip install -r (Join-Path $projectRoot "requirements-build.txt")
if ($LASTEXITCODE -ne 0) {
    throw "Não foi possível instalar as dependências de compilação."
}

$memorySource = Join-Path $projectRoot "core\MemoryCleaner.cs"
$memoryDll = Join-Path $buildRoot "MemoryCleaner.dll"
& "$env:WINDIR\Microsoft.NET\Framework\v4.0.30319\csc.exe" /nologo /target:library "/out:$memoryDll" $memorySource
if ($LASTEXITCODE -ne 0) { throw "Falha ao compilar o Memory Cleaner." }

$pyinstallerArgs = @(
    "--add-data", "${memoryDll};core",
    "--noconfirm",
    "--clean",
    "--windowed",
    "--onedir",
    "--name", "OtimizadorPro",
    "--specpath", (Join-Path $buildRoot "spec"),
    "--distpath", (Join-Path $buildRoot "dist"),
    "--workpath", (Join-Path $buildRoot "work"),
    (Join-Path $projectRoot "main.py")
)

& $venvPython -m PyInstaller @pyinstallerArgs
if ($LASTEXITCODE -ne 0) {
    throw "O empacotamento do aplicativo falhou."
}

$frontendSource = Join-Path $projectRoot "frontend"
$frontendDestination = Join-Path (Join-Path $buildRoot "dist\OtimizadorPro") "frontend"
Copy-Item -LiteralPath $frontendSource -Destination $frontendDestination -Recurse -Force

& $innoCompiler $installerScript
if ($LASTEXITCODE -ne 0) {
    throw "A criação do instalador falhou."
}

$outputInstaller = Join-Path $buildRoot "installer\CommandCenterBoost-Setup.exe"
Write-Host "Instalador criado: $outputInstaller" -ForegroundColor Green
