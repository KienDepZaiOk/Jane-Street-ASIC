param(
    [Parameter(Mandatory)][string]$QuartusBin,
    [Parameter(Mandatory)][string]$Cable
)

$ErrorActionPreference = 'Stop'
$bin = Resolve-Path -LiteralPath $QuartusBin
$sof = Resolve-Path -LiteralPath (Join-Path $PSScriptRoot 'output_files/de10_spi.sof')

$chain = & (Join-Path $bin 'jtagconfig.exe')
if ($LASTEXITCODE -ne 0) { throw 'JTAG enumeration failed' }
$chain | Write-Output
# Select a known Cyclone V FPGA behind the HPS TAP, never the HPS or flash.
$header = '^\d+\)\s+' + [regex]::Escape($Cable) + '\s*$'
$sections = ($chain -join "`n") -split '(?m)(?=^\d+\)\s+)'
$selected = @($sections | Where-Object { ($_ -split "`n")[0] -match $header })
if ($selected.Count -ne 1) { throw 'The requested cable is not unique' }
$devices = @($selected[0] -split "`n" | Where-Object { $_ -match '^\s+[0-9A-Fa-f]{8}\s+' })
if ($devices.Count -ne 2 -or $devices[0] -notmatch '^\s+4BA00477\s+' -or
    $devices[1] -notmatch '^\s+02D020DD\s+') {
    throw 'Unexpected JTAG chain for this DE10-Standard'
}
$hash = (Get-FileHash -LiteralPath $sof).Hash.ToLowerInvariant()
Write-Output "SOF SHA-256 $hash"
& (Join-Path $bin 'quartus_pgm.exe') -c $Cable -m JTAG -o "p;$sof@2"
if ($LASTEXITCODE -ne 0) { throw "Volatile FPGA configuration failed ($LASTEXITCODE)" }
