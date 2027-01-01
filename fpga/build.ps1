param([Parameter(Mandatory)][string]$QuartusBin)

$ErrorActionPreference = 'Stop'
$shell = Join-Path (Resolve-Path -LiteralPath $QuartusBin) 'quartus_sh.exe'
Push-Location $PSScriptRoot
try {
    New-Item -ItemType Directory generated -Force | Out-Null
    # Quartus Standard requires explicit generate blocks and separate genvars.
    # Only this generated FPGA input is adapted. The ASIC input is read-only.
    $store = (Get-Content -LiteralPath ../src/program_store.v -Raw).Replace("`r`n", "`n")
    $decode = 'for (genvar word = 0; word < 16; word = word + 1) begin : read_decode'
    $bank = 'for (genvar bank = 0; bank < 8; bank = bank + 1) begin : bank_store'
    $word = 'for (genvar word = 0; word < 16; word = word + 1) begin : word_store'
    foreach ($anchor in $decode, $bank, $word, '    always @* begin') {
        if (!$store.Contains($anchor)) { throw "Unexpected frozen program store structure" }
    }
    $store = $store.Replace($decode, "genvar read_index, bank, write_index;`n    generate`n    for (read_index = 0; read_index < 16; read_index = read_index + 1) begin : read_decode")
    $store = $store.Replace('assign select_word[word] = read_address[3:0] == word;', 'assign select_word[read_index] = read_address[3:0] == read_index;')
    $store = $store.Replace($bank, $bank.Replace('genvar ', ''))
    $store = $store.Replace($word, 'for (write_index = 0; write_index < 16; write_index = write_index + 1) begin : word_store')
    $store = $store.Replace('ADDRESS = bank * 16 + word;', 'ADDRESS = bank * 16 + write_index;')
    $store = $store.Replace('assign words[word] = contents;', 'assign words[write_index] = contents;')
    $store = $store.Replace("        always @* begin`n            selected_word", "        always @* begin : read_mux`n            integer mux_index;`n            selected_word")
    $store = $store.Replace('for (integer word = 0; word < 16; word = word + 1)', 'for (mux_index = 0; mux_index < 16; mux_index = mux_index + 1)')
    $store = $store.Replace('words[word] & {24{select_word[word]}}', 'words[mux_index] & {24{select_word[mux_index]}}')
    $store = $store.Replace("    always @* begin`n        selected_data", "    endgenerate`n`n    always @* begin`n        selected_data")
    if (!$store.Contains('endgenerate')) { throw 'Could not end the explicit generate region' }
    Set-Content -LiteralPath generated/program_store.sv -Encoding ascii -Value $store
    & $shell --flow compile de10_spi
    if ($LASTEXITCODE -ne 0) { throw "Quartus compilation failed ($LASTEXITCODE)" }
} finally {
    Pop-Location
}
