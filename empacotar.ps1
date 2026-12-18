$ErrorActionPreference = "Continue"
$aqui = Split-Path -Parent $MyInvocation.MyCommand.Path
$py = "C:\Users\cesal\AppData\Local\Python\pythoncore-3.14-64\python.exe"
if (-not (Test-Path $py)) { $py = (Get-Command python).Source }

& $py -I -m PyInstaller `
    --name "TV no PC" `
    --onefile `
    --windowed `
    --add-data "$aqui\ferramentas;ferramentas" `
    --add-data "$aqui\cap.jar;." `
    --add-data "$aqui\libfast.so;." `
    --add-data "$aqui\agenda.sh;." `
    --hidden-import PIL._tkinter_finder `
    --distpath "$aqui\dist" `
    --workpath "$aqui\build_pyinstaller" `
    --specpath "$aqui\build_pyinstaller" `
    --noconfirm `
    "$aqui\tvview.py"

if ($LASTEXITCODE -ne 0) { throw "PyInstaller falhou" }
"TV no PC.exe pronto em dist\"
