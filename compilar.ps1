$ErrorActionPreference = "Continue"
$aqui = Split-Path -Parent $MyInvocation.MyCommand.Path

function Achar-Javac {
    if ($env:JAVA_HOME -and (Test-Path "$env:JAVA_HOME\bin\javac.exe")) { return "$env:JAVA_HOME\bin\javac.exe" }
    $c = Get-Command javac -ErrorAction SilentlyContinue
    if ($c) { return $c.Source }
    $j = Get-ChildItem "C:\Program Files\Java", "C:\Program Files\Eclipse Adoptium", "C:\Program Files\Microsoft" -Directory -Filter "jdk*" -ErrorAction SilentlyContinue |
        Sort-Object Name -Descending | Select-Object -First 1
    if ($j) { return "$($j.FullName)\bin\javac.exe" }
    throw "Não encontrei o JDK (javac). Instala um JDK ou define JAVA_HOME."
}

$sdk = $env:ANDROID_HOME
if (-not $sdk) { $sdk = $env:ANDROID_SDK_ROOT }
if (-not $sdk) { $sdk = "$env:LOCALAPPDATA\Android\Sdk" }
if (-not (Test-Path $sdk)) { throw "Não encontrei o Android SDK em $sdk. Define ANDROID_HOME." }

$javac = Achar-Javac
$bt = Get-ChildItem "$sdk\build-tools" -Directory | Sort-Object { [version]($_.Name -replace '[^\d\.]', '') } -Descending | Select-Object -First 1
$d8 = "$($bt.FullName)\d8.bat"
$plat = Get-ChildItem "$sdk\platforms" -Directory | Where-Object { $_.Name -match '^android-\d+$' } |
    Sort-Object { [int]($_.Name -replace '\D', '') } -Descending | Select-Object -First 1
$jar = "$($plat.FullName)\android.jar"

$tmp = Join-Path $env:TEMP ("tvcls_" + [guid]::NewGuid().ToString("N"))
New-Item -ItemType Directory $tmp | Out-Null
$saida = & $javac --release 11 -nowarn -cp $jar -d $tmp "$aqui\src\Cap.java" "$aqui\src\Som.java" 2>&1
if ($LASTEXITCODE -ne 0) { $saida; throw "javac falhou" }
if (Test-Path "$aqui\cap.jar") { Remove-Item "$aqui\cap.jar" }
& $d8 --min-api 21 --output "$aqui\cap.jar" (Get-ChildItem $tmp -Filter *.class -Recurse).FullName 2>&1 | Out-Null
if (-not (Test-Path "$aqui\cap.jar")) { throw "d8 falhou" }
Remove-Item $tmp -Recurse -Force
"cap.jar pronto"

$ndk = Get-ChildItem "$sdk\ndk" -Directory -ErrorAction SilentlyContinue | Sort-Object Name -Descending | Select-Object -First 1
if ($ndk) {
    $clang = "$($ndk.FullName)\toolchains\llvm\prebuilt\windows-x86_64\bin\armv7a-linux-androideabi30-clang.cmd"
    & $clang -O2 -shared -fPIC -o "$aqui\libfast.so" "$aqui\src\fast.c" -landroid 2>&1 | Out-Null
    if ($LASTEXITCODE -ne 0) { throw "clang falhou" }
    $strip = "$($ndk.FullName)\toolchains\llvm\prebuilt\windows-x86_64\bin\llvm-strip.exe"
    if (Test-Path $strip) { & $strip "$aqui\libfast.so" }
    "libfast.so pronto"
} else {
    "NDK não encontrado: o libfast.so não foi recompilado (a captura fica mais lenta sem ele)."
}
