# Run in Windows PowerShell on the machine with the downloaded CSVs.
[CmdletBinding()]
param(
    [string]$DemographicsFile,
    [string]$ServiceFile,
    [switch]$IncludeCongress,
    [string[]]$CongressFiles,
    [switch]$CongressOnly
)
$ErrorActionPreference = 'Stop'
$project = '/home/samuel/projects/scotus-atlas'
$downloads = Join-Path $env:USERPROFILE 'Downloads'
$folders = @($downloads, [Environment]::GetFolderPath('Desktop'))
$registryPath = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders'
if (Test-Path $registryPath) {
    $registered = (Get-ItemProperty -LiteralPath $registryPath).'{374DE290-123F-4565-9164-39C4925E467B}'
    if ($registered) {
        $downloads = [Environment]::ExpandEnvironmentVariables($registered)
        $folders += $downloads
    }
}
foreach ($root in @($env:OneDrive, (Join-Path $env:USERPROFILE 'OneDrive'))) {
    if ($root) { $folders += (Join-Path $root 'Desktop'), (Join-Path $root 'Downloads') }
}
$folders = @($folders | Where-Object { $_ -and (Test-Path -LiteralPath $_ -PathType Container) } |
    Select-Object -Unique)

function Select-Export([string]$Title, [bool]$Multiple) {
    Add-Type -AssemblyName System.Windows.Forms
    $dialog = New-Object System.Windows.Forms.OpenFileDialog
    try {
        $dialog.Title = $Title
        $dialog.Multiselect = $Multiple
        $dialog.Filter = 'CSV files (*.csv)|*.csv|All files (*.*)|*.*'
        if (Test-Path -LiteralPath $downloads -PathType Container) { $dialog.InitialDirectory = $downloads }
        if ($dialog.ShowDialog() -eq [System.Windows.Forms.DialogResult]::OK) { $dialog.FileNames }
    } finally { $dialog.Dispose() }
}

function Get-ExportFile([string]$Path, [string]$Name) {
    $file = Get-Item -LiteralPath $Path
    if ($file.PSIsContainer) { throw "Select the CSV inside $Path." }
    [PSCustomObject]@{
        Name = $Name
        Path = $file.FullName
        Hash = (Get-FileHash -LiteralPath $file.FullName -Algorithm SHA256).Hash.ToLowerInvariant()
    }
}

function Find-FjcFile([string]$Name, [string]$Path) {
    if (-not $Path) {
        $stem = [regex]::Escape([IO.Path]::GetFileNameWithoutExtension($Name))
        $search = @($folders)
        foreach ($root in $folders) {
            # Windows sometimes extracts files into similarly named folders, e.g. demographics.csv_.
            $search += Get-ChildItem -LiteralPath $root -Directory -ErrorAction SilentlyContinue |
                Where-Object { $_.Name -match "^$stem([ ._(\d-]|$)" } | ForEach-Object { $_.FullName }
        }
        $found = $search | ForEach-Object { Get-ChildItem -LiteralPath $_ -File -ErrorAction SilentlyContinue } |
            Where-Object { $_.Name -match "^$stem( \(\d+\))?\.csv_?$" } |
            Sort-Object LastWriteTimeUtc -Descending | Select-Object -First 1
        if ($found) { $Path = $found.FullName }
        else { $Path = Select-Export "Select the Federal Judicial Center file: $Name" $false }
    }
    if (-not $Path) { throw "No file selected for $Name. The two FJC files must be imported together." }
    Write-Host "Using $Path for $Name"
    Get-ExportFile $Path $Name
}

function Send-Export($File, [string]$Folder) {
    # Remote paths come from SHA-256 hashes and safe basenames. Use a private staging name for each run.
    $part = "$Folder/.$([Guid]::NewGuid().ToString('N')).part"
    ssh scotus-atlas "mkdir -p -- '$Folder'"
    if ($LASTEXITCODE -ne 0) { throw 'Could not create the VM archive directory.' }
    try {
        Write-Host "Uploading $($File.Name) to scotus-atlas..."
        scp $File.Path "scotus-atlas:$part"
        if ($LASTEXITCODE -ne 0) { throw "Transfer failed for $($File.Name)." }
        Write-Host "Upload command finished. Checking SHA-256 on the VM..."
        ssh scotus-atlas "echo '$($File.Hash)  $part' | sha256sum -c - --status && mv -f -- '$part' '$Folder/$($File.Name)'"
        if ($LASTEXITCODE -ne 0) { throw "VM checksum or archive failed for $($File.Name)." }
    } finally {
        ssh scotus-atlas "rm -f -- '$part'"
    }
}

$failures = @()
if (-not $CongressOnly) {
    try {
        $people = Find-FjcFile 'demographics.csv' $DemographicsFile
        $service = Find-FjcFile 'federal-judicial-service.csv' $ServiceFile
        $folder = "$project/data/raw/fjc/$($people.Hash)-$($service.Hash)"
        Send-Export $people $folder
        Send-Export $service $folder
        ssh scotus-atlas "python3 '$project/scripts/import_fjc.py' --dir '$folder'"
        if ($LASTEXITCODE -ne 0) { throw 'FJC import failed on the VM.' }
    } catch {
        $failures += "FJC: $_"
        Write-Warning $failures[-1]
    }
}

if ($IncludeCongress -or $CongressOnly -or $CongressFiles) {
    try {
        if (-not $CongressFiles) {
            $CongressFiles = @(Select-Export 'Select your Constitution Annotated CSV tables (Ctrl+click to select more than one)' $true)
        }
        if (-not $CongressFiles) { throw 'No Congress tables selected.' }
        $archived = @()
        foreach ($path in $CongressFiles) {
            # Keep the display name while excluding shell metacharacters from the remote command.
            $name = [IO.Path]::GetFileName($path) -replace '[^A-Za-z0-9() ._-]', '_'
            $file = Get-ExportFile $path $name
            $folder = "$project/data/raw/constitution/$($file.Hash)"
            Send-Export $file $folder
            $archived += "'$folder/$name'"
        }
        Write-Host "Archived the selected CSVs. Starting the Congress import on the VM..."
        ssh scotus-atlas "python3 -u '$project/scripts/import_constitution.py' -- $($archived -join ' ')"
        if ($LASTEXITCODE -ne 0) { throw 'Congress import failed on the VM.' }
    } catch {
        $failures += "Congress: $_"
        Write-Warning $failures[-1]
    }
}
if ($failures.Count) { throw ($failures -join [Environment]::NewLine) }
