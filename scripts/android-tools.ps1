# Shared Windows preflight. Keep the developer's local.properties and session intact.
function Resolve-LexiconAndroidTools {
    param([string]$ToolchainRoot, [string]$JavaHome, [string]$AndroidHome)
    $project = Split-Path -Parent $PSScriptRoot
    if (!$ToolchainRoot) { $ToolchainRoot = Join-Path $project '.toolchain' }
    $ToolchainRoot = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($ToolchainRoot)
    $config = Join-Path $ToolchainRoot 'paths.json'
    if (Test-Path -LiteralPath $config -PathType Leaf) {
        $paths = Get-Content -LiteralPath $config -Encoding UTF8 -Raw | ConvertFrom-Json
    }
    if (!$JavaHome) { $JavaHome = $paths.java }
    if (!$JavaHome) { $JavaHome = $env:JAVA_HOME }
    if (!$JavaHome -or !(Test-Path -LiteralPath (Join-Path $JavaHome 'bin/javac.exe') -PathType Leaf) -or
        !(Test-Path -LiteralPath (Join-Path $JavaHome 'bin/java.exe') -PathType Leaf) -or
        !(Test-Path -LiteralPath (Join-Path $JavaHome 'release') -PathType Leaf) -or
        !(Select-String -LiteralPath (Join-Path $JavaHome 'release') -Pattern '^JAVA_VERSION="21[."]' -Quiet)) {
        throw 'Provide JDK 21 using -JavaHome, paths.json or JAVA_HOME.'
    }
    $local = Join-Path $project 'android/local.properties'
    if (Test-Path -LiteralPath $local -PathType Leaf) {
        $properties = Get-Content -LiteralPath $local -Raw -Encoding UTF8
        if ($properties -match '(?m)^\s*sdk\.dir\s*[=:]\s*([^\r\n]+)') {
            $sdk = [regex]::Unescape($Matches[1].Trim())
            if (![IO.Path]::IsPathRooted($sdk)) { $sdk = Join-Path (Split-Path -Parent $local) $sdk }
            if ($AndroidHome -and (Resolve-Path -LiteralPath $sdk).Path -ne (Resolve-Path -LiteralPath $AndroidHome).Path) {
                throw 'The existing sdk.dir conflicts with -AndroidHome. Resolve the SDK paths before building.'
            }
            $AndroidHome = $sdk
        }
    }
    if (!$AndroidHome) { $AndroidHome = $paths.android }
    if (!$AndroidHome) { $AndroidHome = $env:ANDROID_HOME }
    if (!$AndroidHome) { $AndroidHome = $env:ANDROID_SDK_ROOT }
    if (!$AndroidHome -or !(Test-Path -LiteralPath $AndroidHome -PathType Container)) {
        throw 'Provide an Android SDK using -AndroidHome, local.properties, paths.json or ANDROID_HOME.'
    }
    [PSCustomObject]@{
        Project = $project
        Java = (Resolve-Path -LiteralPath $JavaHome).Path
        Android = (Resolve-Path -LiteralPath $AndroidHome).Path
        Gradle = Join-Path $ToolchainRoot 'gradle-cache'
    }
}

function Invoke-LexiconAndroidCommand {
    param($Tools, [scriptblock]$Command)
    $settings = @{
        JAVA_HOME = $Tools.Java
        ANDROID_HOME = $Tools.Android
        ANDROID_SDK_ROOT = $Tools.Android
        GRADLE_USER_HOME = $Tools.Gradle
        Path = "$(Join-Path $Tools.Java 'bin');$env:Path"
    }
    $previous = @{}
    try {
        foreach ($name in $settings.Keys) {
            $previous[$name] = [Environment]::GetEnvironmentVariable($name, 'Process')
            [Environment]::SetEnvironmentVariable($name, $settings[$name], 'Process')
        }
        & $Command
    } finally {
        foreach ($name in $previous.Keys) {
            [Environment]::SetEnvironmentVariable($name, $previous[$name], 'Process')
        }
    }
}
