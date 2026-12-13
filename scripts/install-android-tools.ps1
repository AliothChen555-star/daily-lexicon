param(
    [string]$ToolchainRoot,
    [string]$JavaHome,
    [string]$AndroidHome,
    [switch]$CheckOnly
)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'android-tools.ps1')
$tools = Resolve-LexiconAndroidTools $ToolchainRoot $JavaHome $AndroidHome
$manager = Join-Path $tools.Android 'cmdline-tools/latest/bin/sdkmanager.bat'
$cli = Join-Path $tools.Android 'cmdline-tools/latest/bin/android.exe'
if (!(Test-Path -LiteralPath $manager -PathType Leaf) -and !(Test-Path -LiteralPath $cli -PathType Leaf)) {
    throw 'Install Android Command Line Tools under cmdline-tools/latest first. See https://developer.android.com/studio#command-line-tools-only'
}
if ($CheckOnly) { Write-Output 'Android SDK manager preflight passed.'; return }
Invoke-LexiconAndroidCommand $tools {
    # Install only the requested packages. Never pipe answers into a license prompt.
    if (Test-Path -LiteralPath $cli -PathType Leaf) {
        & $cli --no-metrics "--sdk=$($tools.Android)" sdk install 'platforms/android-36' 'build-tools/36.0.0'
    } else {
        # A Windows .bat can split package IDs at semicolons in command-line arguments.
        $cache = Split-Path -Parent $tools.Gradle
        New-Item -ItemType Directory -Path $cache -Force | Out-Null
        $packages = Join-Path $cache 'sdk-packages.txt'
        @('platforms;android-36', 'build-tools;36.0.0') | Set-Content -LiteralPath $packages -Encoding ascii
        & $manager "--sdk_root=$($tools.Android)" "--package_file=$packages"
    }
    if ($LASTEXITCODE -ne 0) { throw 'Android SDK installation failed.' }
    if (!(Test-Path -LiteralPath (Join-Path $tools.Android 'platforms/android-36/android.jar') -PathType Leaf) -or
        !(Test-Path -LiteralPath (Join-Path $tools.Android 'build-tools/36.0.0/apksigner.bat') -PathType Leaf)) {
        throw 'Android SDK packages are incomplete. Review the sdkmanager output and license prompts.'
    }
}
