param(
    [string]$ToolchainRoot,
    [string]$JavaHome,
    [string]$AndroidHome,
    [ValidateSet('Debug', 'Release')][string]$BuildType = 'Debug',
    [switch]$CheckOnly
)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'android-tools.ps1')
$tools = Resolve-LexiconAndroidTools $ToolchainRoot $JavaHome $AndroidHome
$buildTools = Join-Path $tools.Android 'build-tools/36.0.0'
foreach ($file in @('platforms/android-36/android.jar', 'build-tools/36.0.0/aapt2.exe',
                   'build-tools/36.0.0/zipalign.exe', 'build-tools/36.0.0/apksigner.bat')) {
    if (!(Test-Path -LiteralPath (Join-Path $tools.Android $file) -PathType Leaf)) {
        throw "Missing Android SDK component $file. Run scripts/install-android-tools.ps1 first."
    }
}
if ($BuildType -eq 'Release') {
    foreach ($name in @('DAILY_LEXICON_KEYSTORE', 'DAILY_LEXICON_STORE_PASSWORD', 'DAILY_LEXICON_KEY_ALIAS', 'DAILY_LEXICON_KEY_PASSWORD')) {
        if ([string]::IsNullOrWhiteSpace([Environment]::GetEnvironmentVariable($name))) {
            throw "Release signing requires $name."
        }
    }
    if (![IO.Path]::IsPathRooted($env:DAILY_LEXICON_KEYSTORE) -or
        !(Test-Path -LiteralPath $env:DAILY_LEXICON_KEYSTORE -PathType Leaf) -or
        (Split-Path -Leaf $env:DAILY_LEXICON_KEYSTORE) -eq 'debug.keystore' -or
        $env:DAILY_LEXICON_KEY_ALIAS -eq 'AndroidDebugKey') {
        throw 'Provide an absolute path to a non-debug release keystore and a release key alias.'
    }
}
if ($CheckOnly) { Write-Output "Android $BuildType toolchain preflight passed."; return }
Invoke-LexiconAndroidCommand $tools {
    Push-Location (Join-Path $tools.Project 'android')
    try {
        & .\gradlew.bat ":app:assemble$BuildType" --console=plain --no-daemon
        if ($LASTEXITCODE -ne 0) { throw 'Android build failed.' }
        $variant = $BuildType.ToLowerInvariant()
        $apk = "app/build/outputs/apk/$variant/app-$variant.apk"
        $signer = & (Join-Path $buildTools 'apksigner.bat') verify --verbose --print-certs $apk
        if ($LASTEXITCODE -ne 0) { throw 'Android signature verification failed.' }
        if ($BuildType -eq 'Release' -and ($signer -match 'CN=Android Debug')) {
            throw 'Release APK was signed by a debug certificate.'
        }
        $python = if ($env:PYTHON) { $env:PYTHON } else { 'python' }
        & $python -X utf8 (Join-Path $tools.Project 'scripts/create-delivery.py') --check-apk $apk
        if ($LASTEXITCODE -ne 0) { throw 'Android assets do not match the project. Rebuild and sync the app.' }
        Write-Output "Verified Android $BuildType APK"
        Get-FileHash -Algorithm SHA256 -LiteralPath $apk
    } finally { Pop-Location }
}
