# Desktop shortcut "TriFab EFEM Configurator" -> the exe in $env:TF_DIR (overwrites an older shortcut)
$d = $env:TF_DIR
if (-not $d.EndsWith('\')) { $d = $d + '\' }
$desk = [Environment]::GetFolderPath('Desktop')
$s = (New-Object -ComObject WScript.Shell).CreateShortcut($desk + '\TriFab EFEM Configurator.lnk')
$s.TargetPath = $d + 'TriFab_EFEM_Configurator.exe'
$s.WorkingDirectory = $d
$s.IconLocation = $d + 'assets\app\trifab.ico'
$s.Save()
Write-Host ('Desktop shortcut -> ' + $d + 'TriFab_EFEM_Configurator.exe')
