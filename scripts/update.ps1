<#
.SYNOPSIS
    Bring a techwright install up to date and check that it works: the code, the Python packages, the techwright
    command, Docker and the tool image.

.DESCRIPTION
    Run it after every pull, or whenever techwright misbehaves after a change. Each step says what it does,
    and the script stops at the first step that fails, with what to do about it.

      1. Code         git pull --ff-only (skipped with -NoPull, or when this is not a Git checkout). When
                      the pull changes this script, the new version runs instead, with the same options
      2. Python       the project's own virtual environment, .venv in this folder, made from a Python 3.10
                      or later when it is missing or broken (-System or -Python: another Python instead)
      3. Packages     pip install -e .[web] into it (.[dev], with the test tools, when -Dev), then pip check, which
                      sees only techwright's own packages because the environment is techwright's alone
      4. Command      techwright runs, and the techwright on the PATH is this one: its folder is put first on your
                      user PATH when it is not already (-NoPath leaves the PATH alone)
      5. VS Code      when VS Code is there, techwright's extension is installed into it, and installed again
                      when it changed (install-vscode-extension.ps1, which needs Node.js). A failure here
                      is reported but does not stop the update. -NoVSCode skips it
      6. Wave         when Wave Terminal is installed, techwright's preview widget is added to its sidebar, and
                      updated when it changed (install-wave-widget.ps1); your other widgets are kept. A
                      failure here is reported but does not stop the update. -NoWave skips it
      7. Docker       the container engine answers (techwright setup installs it when it does not)
      8. Tool image   built when its definition changed (every layer again with -Rebuild),
                      and the images of earlier versions removed unless -KeepOldImages
      9. Doctor       techwright doctor: the container runs the tools
     10. Tests        with -Test: the test suite and the documentation lint

.PARAMETER NoPull
    Do not pull: use the code as it is.

.PARAMETER Dev
    Also install the test and lint tools (pip install -e ".[dev]"). -Test implies it.

.PARAMETER Rebuild
    Build every layer of the tool image again, even when it is up to date.

.PARAMETER KeepOldImages
    Keep the tool images of earlier versions (each is several GB).

.PARAMETER Test
    Also run the test suite and lint the documentation.

.PARAMETER Python
    Install into this Python instead of .venv, such as C:\venvs\techwright\Scripts\python.exe.

.PARAMETER System
    Install into the Python on the PATH (python, else py -3) instead of .venv. Its other packages can then
    conflict with techwright's, which pip check reports.

.PARAMETER RecreateVenv
    Delete .venv and make it again, such as after a Python upgrade.

.PARAMETER NoPath
    Leave your user PATH alone. By default the folder of this techwright is put first on it, when it is not
    already, so techwright in a new terminal is this one.

.PARAMETER AddToPath
    No longer needed: the PATH is updated by default. Kept so older instructions still work.

.PARAMETER NoVSCode
    Do not install or update techwright's VS Code extension.

.PARAMETER Code
    VS Code's command line, when it is not on the PATH or in its usual place, such as
    "C:\Program Files\Microsoft VS Code\bin\code.cmd".

.PARAMETER NoWave
    Do not add or update techwright's preview widget in Wave Terminal.

.PARAMETER CaFile
    An extra certificate for image builds behind a TLS-inspecting proxy (passed to techwright tools build).

.EXAMPLE
    .\scripts\update.ps1
.EXAMPLE
    .\scripts\update.ps1 -Dev -Test
.EXAMPLE
    .\scripts\update.ps1 -NoPull -Rebuild -RecreateVenv
.EXAMPLE
    .\scripts\update.ps1 -NoVSCode -NoWave
#>
[CmdletBinding()]
param(
    [switch]$NoPull,
    [switch]$Dev,
    [switch]$Rebuild,
    [switch]$KeepOldImages,
    [switch]$Test,
    [string]$Python,
    [switch]$System,
    [switch]$RecreateVenv,
    [switch]$NoPath,
    [switch]$AddToPath,
    [switch]$NoVSCode,
    [string]$Code,
    [switch]$NoWave,
    [string]$CaFile
)

Set-StrictMode -Version Latest
# Programs report failure through their exit status, which every step checks. 'Stop' would also turn any
# line a program writes to stderr into an error in Windows PowerShell 5.1, so it is not used.
$ErrorActionPreference = 'Continue'
$Root = Split-Path -Parent $PSScriptRoot
# PowerShell reads a script once, when it starts: a pull that changes this file needs the new copy started.
$script:SelfHash = (Get-FileHash -Algorithm SHA256 -LiteralPath $PSCommandPath).Hash
$script:Step = 0
$script:Started = Get-Date

function Write-Step([string]$Text) {
    $script:Step++
    Write-Host ""
    Write-Host "[$script:Step] $Text" -ForegroundColor Cyan
}

function Write-Ok([string]$Text) { Write-Host "    ok    $Text" -ForegroundColor Green }
function Write-Note([string]$Text) { Write-Host "    note  $Text" -ForegroundColor Yellow }

function Stop-Update([string]$Text, [string]$Advice) {
    Write-Host "    FAIL  $Text" -ForegroundColor Red
    if ($Advice) { Write-Host "          $Advice" -ForegroundColor Red }
    exit 1
}

# Runs a program, shows its output, and stops the update when it fails.
function Invoke-Checked([string]$What, [string]$Advice, [string]$Exe, [string[]]$Arguments) {
    & $Exe @Arguments
    if ($LASTEXITCODE -ne 0) { Stop-Update "$What failed (exit status $LASTEXITCODE)" $Advice }
}

# Runs techwright through the chosen Python, so it is always this install that runs.
function Invoke-Techwright([string[]]$Arguments) {
    & $script:PythonExe @script:PythonArgs -m techwright @Arguments
}

Push-Location $Root
try {
    Write-Host "techwright update in $Root"

    # 1. Code ------------------------------------------------------------------------------------
    Write-Step "Code"
    $git = Get-Command git -ErrorAction SilentlyContinue
    if ($NoPull) {
        Write-Note "not pulled (-NoPull)"
    } elseif (-not $git -or -not (Test-Path (Join-Path $Root '.git'))) {
        Write-Note "not a Git checkout, so nothing to pull"
    } else {
        $branch = (& git rev-parse --abbrev-ref HEAD).Trim()
        $dirty = & git status --porcelain --untracked-files=no
        if ($dirty) { Write-Note "local changes to tracked files are kept; a pull that would touch them stops here" }
        if ($branch -ne 'main') { Write-Note "on branch $branch, not main" }
        Invoke-Checked "git pull" "Pull or merge by hand (the pull only fast-forwards), or run with -NoPull" git @('pull', '--ff-only')
        Write-Ok "$branch at $((& git log -1 --format='%h %s').Trim())"
        if ((Get-FileHash -Algorithm SHA256 -LiteralPath $PSCommandPath).Hash -ne $script:SelfHash) {
            Write-Note "the pull changed this script, so the new version runs now, with the same options"
            $again = @{}
            foreach ($key in $PSBoundParameters.Keys) { $again[$key] = $PSBoundParameters[$key] }
            $again['NoPull'] = $true
            & $PSCommandPath @again
            exit $LASTEXITCODE
        }
    }

    # 2. Python ----------------------------------------------------------------------------------
    Write-Step "Python"
    $script:PythonArgs = @()
    $venv = Join-Path $Root '.venv'
    $venvPython = Join-Path $venv 'Scripts\python.exe'
    if (-not (Test-Path $venvPython)) { $venvPython = Join-Path $venv 'bin/python' }  # PowerShell on Linux

    # A Python 3.10 or later on the PATH: the base of the virtual environment, or the target with -System
    function Find-BasePython {
        foreach ($candidate in @(@('python'), @('py', '-3'), @('python3'))) {
            if (-not (Get-Command $candidate[0] -ErrorAction SilentlyContinue)) { continue }
            $extra = @($candidate | Select-Object -Skip 1)
            $ok = & $candidate[0] @extra -c "import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)" 2>$null
            if ($LASTEXITCODE -eq 0) { return , $candidate }
        }
        Stop-Update "no Python 3.10 or later found" "Install Python 3.10 or later from python.org, or name one with -Python"
    }

    if ($Python) {
        $script:PythonExe = $Python
        $where = "the Python -Python names"
    } elseif ($System) {
        $base = Find-BasePython
        $script:PythonExe = $base[0]
        $script:PythonArgs = @($base | Select-Object -Skip 1)
        $where = "the Python on the PATH (-System)"
    } else {
        $healthy = $false
        if ((Test-Path $venvPython) -and -not $RecreateVenv) {
            & $venvPython -c "import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)" 2>$null
            $healthy = ($LASTEXITCODE -eq 0)
            if (-not $healthy) { Write-Note ".venv is broken or too old (was its Python removed or upgraded?), so it is made again" }
        }
        if (-not $healthy) {
            if (Test-Path $venv) { Remove-Item -Recurse -Force $venv }
            $base = Find-BasePython
            $baseArgs = @($base | Select-Object -Skip 1)
            Write-Host "    making .venv with $($base -join ' ')"
            Invoke-Checked "making the virtual environment" "Check that this Python can make one (python -m venv)" $base[0] ($baseArgs + @('-m', 'venv', $venv))
            $venvPython = Join-Path $venv 'Scripts\python.exe'
            if (-not (Test-Path $venvPython)) { $venvPython = Join-Path $venv 'bin/python' }
        }
        $script:PythonExe = $venvPython
        $where = "techwright's own virtual environment, .venv"
    }
    $version = & $script:PythonExe @script:PythonArgs -c "import sys; print('%d.%d.%d' % sys.version_info[:3]); print(sys.executable)"
    if ($LASTEXITCODE -ne 0 -or -not $version) { Stop-Update "$script:PythonExe does not run" "Run again with -RecreateVenv, or name a working Python with -Python" }
    $parts = $version[0].Split('.')
    if ([int]$parts[0] -lt 3 -or ([int]$parts[0] -eq 3 -and [int]$parts[1] -lt 10)) {
        Stop-Update "Python $($version[0]) is too old" "techwright needs Python 3.10 or later"
    }
    Write-Ok "Python $($version[0]) in $where"

    # 3. Packages --------------------------------------------------------------------------------
    Write-Step "Packages"
    # The web extra too, so techwright web runs without another step; .[dev] has the web packages
    $target = if ($Dev -or $Test) { '.[dev]' } else { '.[web]' }
    Invoke-Checked "pip install" "Read pip's message above; a proxy may need PIP_INDEX_URL or a certificate" $script:PythonExe ($script:PythonArgs + @('-m', 'pip', 'install', '--disable-pip-version-check', '--quiet', '--upgrade', 'pip'))
    # techwright's package was called py-doc: removed, so the two do not both own the commands
    $uninstall = $script:PythonArgs + @('-m', 'pip', 'uninstall', '--disable-pip-version-check', '--quiet', '--yes', 'py-doc')
    & $script:PythonExe @uninstall 2>$null | Out-Null
    Invoke-Checked "pip install" "Read pip's message above; a proxy may need PIP_INDEX_URL or a certificate" $script:PythonExe ($script:PythonArgs + @('-m', 'pip', 'install', '--disable-pip-version-check', '--quiet', '--editable', $target))
    $shared = if ($Python -or $System) { " This Python is shared with other programs: the default, .venv, keeps techwright's packages apart." } else { "" }
    Invoke-Checked "pip check" "A package above conflicts with another.$shared Run again with -RecreateVenv to start clean" $script:PythonExe ($script:PythonArgs + @('-m', 'pip', 'check', '--disable-pip-version-check'))
    Write-Ok "techwright and its dependencies installed ($target)"

    # 4. Command ---------------------------------------------------------------------------------
    Write-Step "Command"
    $techwrightVersion = Invoke-Techwright @('--version')
    if ($LASTEXITCODE -ne 0) { Stop-Update "techwright does not start" "Its error is above. Run again with -RecreateVenv" }
    Write-Ok "$techwrightVersion"
    $find = "import os, sysconfig; dirs = [sysconfig.get_path('scripts'), sysconfig.get_path('scripts', os.name + '_user')]; " +
            "print(next((d for d in dirs if os.path.isfile(os.path.join(d, 'techwright.exe')) or os.path.isfile(os.path.join(d, 'techwright'))), dirs[0]))"
    $scripts = (& $script:PythonExe @script:PythonArgs -c $find | Select-Object -First 1).Trim()
    $userPath = [Environment]::GetEnvironmentVariable('Path', 'User')
    $userEntries = @("$userPath" -split ';' | Where-Object { $_ })
    $isFirst = $userEntries.Count -gt 0 -and $userEntries[0].TrimEnd('\') -eq $scripts.TrimEnd('\')
    if ($NoPath) {
        Write-Note "PATH left alone (-NoPath)"
    } elseif (-not $isFirst) {
        $others = @($userEntries | Where-Object { $_.TrimEnd('\') -ne $scripts.TrimEnd('\') })
        [Environment]::SetEnvironmentVariable('Path', (@($scripts) + $others) -join ';', 'User')
        $env:Path = "$scripts;$env:Path"
        Write-Ok "$scripts is now first on your user PATH. Open a new terminal to use it there"
    }
    $command = Get-Command techwright -ErrorAction SilentlyContinue
    $mine = $command -and ((Split-Path -Parent $command.Source).TrimEnd('\') -eq $scripts.TrimEnd('\'))
    if ($mine) {
        Write-Ok "techwright on the PATH is this install ($($command.Source))"
    } else {
        if ($command) {
            Write-Note "the techwright on the PATH is another install: $($command.Source)"
            if ($command.Source -match 'WindowsApps|Python3\d+\\Scripts|LocalCache') {
                Write-Note "remove it with: python -m pip uninstall techwright   (in the Python it came from)"
            }
        } else {
            Write-Note "techwright is not on the PATH"
        }
        Write-Note "run without -NoPath to put $scripts first, or use $scripts\techwright.exe"
    }

    # 5. VS Code ---------------------------------------------------------------------------------
    Write-Step "VS Code extension"
    if ($NoVSCode) {
        Write-Note "not installed or updated (-NoVSCode)"
    } else {
        $extensionArgs = @{}
        if ($Code) { $extensionArgs['Code'] = $Code }
        & (Join-Path $PSScriptRoot 'install-vscode-extension.ps1') @extensionArgs
        if ($LASTEXITCODE -ne 0) {
            Write-Note "the extension is left as it was, and the update goes on. Run scripts\install-vscode-extension.ps1 after fixing it"
        }
    }

    # 6. Wave Terminal -------------------------------------------------------------------------
    Write-Step "Wave Terminal"
    if ($NoWave) {
        Write-Note "not set up or updated (-NoWave)"
    } else {
        & (Join-Path $PSScriptRoot 'install-wave-widget.ps1') -Python $script:PythonExe
        if ($LASTEXITCODE -ne 0) {
            Write-Note "Wave's widgets are left as they were, and the update goes on. Run scripts\install-wave-widget.ps1 after fixing it"
        }
    }

    # 7. Docker ----------------------------------------------------------------------------------
    Write-Step "Docker"
    $status = Invoke-Techwright @('tools', 'status') 2>&1 | ForEach-Object { "$_" }
    $exit = $LASTEXITCODE
    $imageLine = $status | Where-Object { $_ -match '^image\s' } | Select-Object -First 1
    if ($exit -ne 0 -or -not $imageLine) {
        $status | ForEach-Object { Write-Host "    $_" }
        Stop-Update "the container engine does not answer" "Start Docker, or run techwright setup to install Docker Engine (in WSL 2 on Windows)"
    }
    Write-Ok "the container engine answers"

    # 8. Tool image ------------------------------------------------------------------------------
    Write-Step "Tool image"
    $tag = ($imageLine -split '\s+')[1]
    $built = $imageLine -notmatch 'not built'
    if ($built -and -not $Rebuild) {
        Write-Ok "$tag is up to date"
    } else {
        $why = if ($Rebuild) { "every layer again (-Rebuild)" } else { "its definition changed" }
        Write-Host "    building $tag, $why. The first build of a version takes 5 to 30 minutes."
        $buildArgs = @('tools', 'build')
        if ($Rebuild) { $buildArgs += '--no-cache' }
        if ($CaFile) { $buildArgs += @('--ca-file', $CaFile) }
        Invoke-Techwright $buildArgs
        if ($LASTEXITCODE -ne 0) { Stop-Update "the image build failed" "The build log is above. Behind a TLS-inspecting proxy, pass the proxy's certificate with -CaFile" }
        Write-Ok "$tag built"
    }
    if ($KeepOldImages) {
        Write-Note "images of earlier versions kept (-KeepOldImages)"
    } else {
        $removed = Invoke-Techwright @('tools', 'prune', '-q')
        if ($LASTEXITCODE -ne 0) { Write-Note "could not remove older images: $removed" } else { Write-Ok "$removed" }
    }

    # 9. Doctor ----------------------------------------------------------------------------------
    Write-Step "Doctor"
    Invoke-Checked "techwright doctor" "Each failing check above says what to do" $script:PythonExe ($script:PythonArgs + @('-m', 'techwright', 'doctor'))
    Write-Ok "the tools run in the container"

    # 10. Tests ----------------------------------------------------------------------------------
    if ($Test) {
        Write-Step "Tests"
        Invoke-Checked "the test suite" "A failing test above names what broke" $script:PythonExe ($script:PythonArgs + @('-m', 'pytest', '-q', '-p', 'no:cacheprovider'))
        Invoke-Checked "the documentation lint" "The issues are listed above" $script:PythonExe ($script:PythonArgs + @('-m', 'techwright', 'lint', 'docs', '--strict', '-q'))
        Write-Ok "tests and documentation lint pass"
    }

    $minutes = [math]::Round(((Get-Date) - $script:Started).TotalMinutes, 1)
    Write-Host ""
    Write-Host "techwright is up to date and working ($minutes min)." -ForegroundColor Green
    exit 0
} finally {
    Pop-Location
}
