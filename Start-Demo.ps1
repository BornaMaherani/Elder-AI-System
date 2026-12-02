param(
    [ValidateRange(1, 65535)]
    [int]$ApiPort = 8000,

    [ValidateRange(1, 65535)]
    [int]$WebPort = 4173
)

$pythonPath = Join-Path $PSScriptRoot 'backend/.venv/Scripts/python.exe'
if (!(Test-Path -LiteralPath $pythonPath)) {
    throw 'Demo dependencies are missing. See docs/kan-31.md for the one-time setup.'
}
& $pythonPath (Join-Path $PSScriptRoot 'scripts/start_demo.py') --api-port $ApiPort --web-port $WebPort --no-browser
