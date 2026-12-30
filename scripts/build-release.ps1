param([Parameter(Mandatory)][uri]$ApiUrl)
$ErrorActionPreference = 'Stop'
if (-not $ApiUrl.IsAbsoluteUri -or $ApiUrl.Scheme -ne 'https' -or
    $ApiUrl.UserInfo -or $ApiUrl.Query -or $ApiUrl.Fragment -or
    $ApiUrl.AbsolutePath -notmatch '/api/v1$') {
    throw 'Provide an HTTPS endpoint ending in /api/v1 without credentials or query parameters.'
}
foreach ($name in 'NANYAR_KEYSTORE','NANYAR_STORE_PASSWORD','NANYAR_KEY_ALIAS','NANYAR_KEY_PASSWORD') {
    if ([string]::IsNullOrWhiteSpace([Environment]::GetEnvironmentVariable($name))) {
        throw "Missing $name in the release environment."
    }
}
if (-not [IO.Path]::IsPathRooted($env:NANYAR_KEYSTORE) -or
    -not (Test-Path -LiteralPath $env:NANYAR_KEYSTORE -PathType Leaf)) {
    throw 'Use an absolute keystore path outside source control.'
}
$signer = (Get-Command apksigner.bat -ErrorAction Stop).Source
Push-Location (Join-Path $PSScriptRoot '..\mobile')
try {
    flutter build apk --release "--dart-define=API_URL=$($ApiUrl.AbsoluteUri)"
    if ($LASTEXITCODE) { throw 'APK build failed.' }
    $apk = 'build\app\outputs\flutter-apk\app-release.apk'
    & $signer verify --verbose --print-certs $apk
    if ($LASTEXITCODE) { throw 'APK signature verification failed.' }
    Get-FileHash -LiteralPath $apk -Algorithm SHA256
} finally {
    Pop-Location
}
