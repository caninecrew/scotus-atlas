# Run in Windows PowerShell on the machine that downloaded the two FJC exports.
param([string]$DemographicsFile, [string]$ServiceFile)
$ErrorActionPreference = 'Stop'

$folders = @(
    (Join-Path $env:USERPROFILE 'Downloads')
    [Environment]::GetFolderPath('Desktop')
)
if ($env:OneDrive) { $folders += Join-Path $env:OneDrive 'Desktop' }
$folders += Join-Path $env:USERPROFILE 'OneDrive\Desktop'
$folders = @($folders | Where-Object { $_ -and (Test-Path -LiteralPath $_ -PathType Container) } |
    Select-Object -Unique)

function Find-Export([string]$Name, [string]$Path) {
    if ($Path) {
        $file = Get-Item -LiteralPath $Path
        if ($file.PSIsContainer) { throw "Expected a CSV file at $Path" }
    } else {
        $stem = [regex]::Escape([IO.Path]::GetFileNameWithoutExtension($Name))
        $file = $folders | ForEach-Object { Get-ChildItem -LiteralPath $_ -File -Filter '*.csv' } |
            Where-Object { $_.Name -match "^$stem( \(\d+\))?\.csv$" } |
            Sort-Object LastWriteTimeUtc -Descending | Select-Object -First 1
        if (-not $file) {
            throw "Could not find $Name. Rerun with -DemographicsFile and -ServiceFile followed by their full paths."
        }
    }
    Write-Host "Using $($file.FullName)"
    [PSCustomObject]@{ Name=$Name; Path=$file.FullName; Hash=(Get-FileHash -LiteralPath $file.FullName -Algorithm SHA256).Hash.ToLowerInvariant() }
}

$people = Find-Export 'demographics.csv' $DemographicsFile
$service = Find-Export 'federal-judicial-service.csv' $ServiceFile
$project = '/home/samuel/projects/scotus-atlas'
$folder = "$project/data/raw/fjc/$($people.Hash)-$($service.Hash)"
$token = [Guid]::NewGuid().ToString('N')
ssh scotus-atlas "mkdir -p '$folder'"
if ($LASTEXITCODE -ne 0) { throw 'Could not create the archive directory on scotus-atlas.' }

$verify = @()
$publish = @()
try {
    foreach ($file in @($people, $service)) {
        $part = ".$($file.Name).$token.part"
        scp $file.Path "scotus-atlas:$folder/$part"
        if ($LASTEXITCODE -ne 0) { throw "Transfer failed for $($file.Name)." }
        $verify += "echo '$($file.Hash)  $part' | sha256sum -c -"
        $publish += "mv -f -- '$part' '$($file.Name)'"
    }
    $commands = @("cd '$folder'") + $verify + $publish + @("python3 '$project/scripts/import_fjc.py' --dir '$folder'")
    ssh scotus-atlas ($commands -join ' && ')
    if ($LASTEXITCODE -ne 0) { throw 'VM verification or database import failed. See the message above.' }
} finally {
    ssh scotus-atlas "cd '$folder' && rm -f -- '.demographics.csv.$token.part' '.federal-judicial-service.csv.$token.part'"
}
