# Run in Windows PowerShell 5.1 or later.
[CmdletBinding()]
param(
    [string]$Downloads,
    [string]$NominationsFile,
    [string]$WebCitationsFile,
    [string]$DecisionsFile
)
$ErrorActionPreference = 'Stop'
if (-not $Downloads) {
    $Downloads = Join-Path $env:USERPROFILE 'OneDrive\Downloads'
    if (-not (Test-Path -LiteralPath $Downloads -PathType Container)) {
        $Downloads = Join-Path $env:USERPROFILE 'Downloads'
    }
}

function Select-LocalFile([string]$Label, [string]$Filter) {
    Add-Type -AssemblyName System.Windows.Forms
    $dialog = New-Object System.Windows.Forms.OpenFileDialog
    try {
        $dialog.Title = "Select $Label"
        $dialog.InitialDirectory = $Downloads
        $dialog.Filter = $Filter
        if ($dialog.ShowDialog() -ne [System.Windows.Forms.DialogResult]::OK) { throw "No file selected for $Label." }
        return $dialog.FileName
    } finally { $dialog.Dispose() }
}

function Find-DataFile([string]$Kind, [string]$ExplicitPath) {
    if ($ExplicitPath) { return (Get-Item -LiteralPath $ExplicitPath -ErrorAction Stop).FullName }
    $files = @(Get-ChildItem -LiteralPath $Downloads -File | Sort-Object LastWriteTimeUtc -Descending)
    if ($Kind -eq 'flite') {
        # Prefer the smaller original ZIP when Windows also extracted the text file.
        $found = $files | Where-Object { $_.Name -match '^SCD-1937( \(\d+\))?\.zip$' } | Select-Object -First 1
        if (-not $found) {
            $texts = @($files | Where-Object { $_.Name -match '^SCD-1937( \(\d+\))?(\.txt)?$' })
            $dirs = Get-ChildItem -LiteralPath $Downloads -Directory |
                Where-Object { $_.Name -match '^SCD-1937([ ._(\d-]|$)' }
            foreach ($dir in $dirs) {
                $texts += @(Get-ChildItem -LiteralPath $dir.FullName -File -Recurse -Filter 'SCD-1937.txt')
            }
            $found = $texts | Sort-Object LastWriteTimeUtc -Descending | Select-Object -First 1
        }
        if ($found) { return $found.FullName }
        return Select-LocalFile 'GovInfo SCD-1937.zip or SCD-1937.txt' 'GovInfo files|*.zip;*.txt|All files|*.*'
    }
    $firstFields = if ($Kind -eq 'nominations') { 'id,nominee,nominee_sort,president,' }
                   else { 'Scraped Citation,Validated Citation,Citation Validation Date,' }
    foreach ($file in $files) {
        if ($file.Extension -ne '.csv' -and $file.Name -notmatch '^csv( \(\d+\))?$') { continue }
        # Only use a local file if its header identifies the selected public export.
        $header = Get-Content -LiteralPath $file.FullName -Encoding UTF8 -TotalCount 1
        if ($header -and ($header -replace '"','').StartsWith($firstFields, [StringComparison]::OrdinalIgnoreCase)) {
            return $file.FullName
        }
    }
    return Select-LocalFile "$Kind CSV" 'CSV files|*.csv|All files|*.*'
}

function Import-OnVm([string]$Kind, [string]$Path) {
    $file = Get-Item -LiteralPath $Path
    if ($file.PSIsContainer) { throw "Select the file inside $Path." }
    Write-Host "Using $($file.FullName) ($([math]::Round($file.Length / 1MB, 2)) MiB)"
    $hash = (Get-FileHash -LiteralPath $file.FullName -Algorithm SHA256).Hash.ToLowerInvariant()
    $name = [Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes($file.Name))
    $info = New-Object System.Diagnostics.ProcessStartInfo
    $info.FileName = (Get-Command ssh -CommandType Application | Select-Object -First 1).Source
    $info.Arguments = "-T -o BatchMode=yes -o ConnectTimeout=15 -o ServerAliveInterval=15 -o ServerAliveCountMax=3 scotus-atlas python3 -u projects/scotus-atlas/scripts/import_public.py $Kind --receive $hash $name"
    $info.UseShellExecute = $false
    $info.RedirectStandardInput = $true
    # Stream original bytes through SSH. Native stdout/stderr remain visible during upload and import.
    $process = [Diagnostics.Process]::Start($info)
    try {
        $inputFile = [IO.File]::OpenRead($file.FullName)
        try {
            $stream = $process.StandardInput.BaseStream
            try { $inputFile.CopyTo($stream) } finally { $stream.Close() }
        } finally { $inputFile.Dispose() }
        $process.WaitForExit()
        if ($process.ExitCode -ne 0) { throw "VM import for $Kind exited with code $($process.ExitCode)." }
    } finally { $process.Dispose() }
}

$inputsByKind = [ordered]@{nominations=$NominationsFile; webcites=$WebCitationsFile; flite=$DecisionsFile}
$problems = @()
foreach ($kind in $inputsByKind.Keys) {
    try {
        $path = Find-DataFile $kind $inputsByKind[$kind]
        Import-OnVm $kind $path
    } catch {
        $problems += "$kind - $_"
        Write-Warning $problems[-1]
    }
}
if ($problems.Count) { throw ($problems -join [Environment]::NewLine) }
Write-Host 'All three source imports verified on scotus-atlas.'
