param([switch]$Instalar, [string]$Serial)
$ErrorActionPreference = "Continue"
$aqui = Split-Path -Parent $MyInvocation.MyCommand.Path

function Achar-Jdk {
    if ($env:JAVA_HOME -and (Test-Path "$env:JAVA_HOME\bin\javac.exe")) { return $env:JAVA_HOME }
    $j = Get-ChildItem "C:\Program Files\Java", "C:\Program Files\Eclipse Adoptium", "C:\Program Files\Microsoft" -Directory -Filter "jdk*" -ErrorAction SilentlyContinue |
        Where-Object { Test-Path "$($_.FullName)\bin\javac.exe" } | Sort-Object Name -Descending | Select-Object -First 1
    if ($j) { return $j.FullName }
    $c = Get-Command javac -ErrorAction SilentlyContinue
    if ($c -and (Test-Path "$(Split-Path -Parent (Split-Path -Parent $c.Source))\bin\javac.exe")) { return (Split-Path -Parent (Split-Path -Parent $c.Source)) }
    throw "Não encontrei o JDK. Instala um JDK ou define JAVA_HOME."
}

$sdk = $env:ANDROID_HOME
if (-not $sdk) { $sdk = $env:ANDROID_SDK_ROOT }
if (-not $sdk) { $sdk = "$env:LOCALAPPDATA\Android\Sdk" }
if (-not (Test-Path $sdk)) { throw "Não encontrei o Android SDK em $sdk. Define ANDROID_HOME." }

$jdk = Achar-Jdk
$bt = Get-ChildItem "$sdk\build-tools" -Directory | Sort-Object { [version]($_.Name -replace '[^\d\.]', '') } -Descending | Select-Object -First 1
$plat = Get-ChildItem "$sdk\platforms" -Directory | Where-Object { $_.Name -match '^android-\d+$' } |
    Sort-Object { [int]($_.Name -replace '\D', '') } -Descending | Select-Object -First 1
$jar = "$($plat.FullName)\android.jar"
$aapt2 = "$($bt.FullName)\aapt2.exe"
$d8 = "$($bt.FullName)\d8.bat"
$zipalign = "$($bt.FullName)\zipalign.exe"
$apksigner = "$($bt.FullName)\apksigner.bat"

$obra = Join-Path $aqui "build"
if (Test-Path $obra) { Remove-Item $obra -Recurse -Force }
New-Item -ItemType Directory "$obra\classes" | Out-Null

& $aapt2 link -o "$obra\base.apk" --manifest "$aqui\AndroidManifest.xml" -I $jar --min-sdk-version 21 --target-sdk-version 34 2>&1 | Out-Null
if (-not (Test-Path "$obra\base.apk")) { throw "aapt2 falhou" }

$fontes = (Get-ChildItem "$aqui\src" -Filter *.java -Recurse).FullName
$saida = & "$jdk\bin\javac.exe" --release 11 -nowarn -cp $jar -d "$obra\classes" $fontes 2>&1
if ($LASTEXITCODE -ne 0) { $saida; throw "javac falhou" }

& $d8 --min-api 21 --lib $jar --output $obra (Get-ChildItem "$obra\classes" -Filter *.class -Recurse).FullName 2>&1 | Out-Null
if (-not (Test-Path "$obra\classes.dex")) { throw "d8 falhou" }

Add-Type -AssemblyName System.IO.Compression.FileSystem
$zip = [System.IO.Compression.ZipFile]::Open("$obra\base.apk", "Update")
[void][System.IO.Compression.ZipFileExtensions]::CreateEntryFromFile($zip, "$obra\classes.dex", "classes.dex")
$zip.Dispose()

& $zipalign -f 4 "$obra\base.apk" "$obra\alinhado.apk" 2>&1 | Out-Null
$ks = "$aqui\depuracao.keystore"
if (-not (Test-Path $ks)) {
    & "$jdk\bin\keytool.exe" -genkeypair -keystore $ks -alias depuracao -keyalg RSA -keysize 2048 -validity 10000 `
        -storepass depuracao123 -keypass depuracao123 -dname "CN=Depuracao" 2>&1 | Out-Null
}
$apk = "$aqui\depuracao.apk"
& $apksigner sign --ks $ks --ks-pass pass:depuracao123 --key-pass pass:depuracao123 --out $apk "$obra\alinhado.apk" 2>&1 | Out-Null
if (-not (Test-Path $apk)) { throw "apksigner falhou" }
"depuracao.apk pronto ($([math]::Round((Get-Item $apk).Length / 1KB)) KB)"

if ($Instalar) {
    $adb = (Get-Command adb -ErrorAction SilentlyContinue).Source
    if (-not $adb) { $adb = "C:\scrcpy\adb.exe" }
    if (-not $adb -or -not (Test-Path $adb)) { $adb = "$sdk\platform-tools\adb.exe" }
    $alvo = @()
    if ($Serial) { $alvo = @("-s", $Serial) }
    & $adb @alvo install -r $apk
    & $adb @alvo shell pm grant casa.depuracao android.permission.WRITE_SECURE_SETTINGS
    & $adb @alvo shell am start -n casa.depuracao/.Abrir
}
