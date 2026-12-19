# NEXUS DECK - fenêtre « Parcourir » de Windows (ouverte sur le PC, à la demande du panneau PC).
# Renvoie le chemin choisi, ou rien si l'utilisateur annule.
param([ValidateSet('file','folder','app')][string]$Kind = 'file', [Parameter(Mandatory=$true)][string]$OutputFile)
Add-Type -AssemblyName System.Windows.Forms
[System.Windows.Forms.Application]::EnableVisualStyles()
$owner = New-Object System.Windows.Forms.Form -Property @{ TopMost = $true; ShowInTaskbar = $false; Width = 1; Height = 1; StartPosition = 'CenterScreen' }
$owner.Show(); $owner.Hide()
$result = $null
if ($Kind -eq 'folder') {
  $dlg = New-Object System.Windows.Forms.FolderBrowserDialog
  $dlg.Description = 'NEXUS DECK - choisis un dossier'
  if ($dlg.ShowDialog($owner) -eq 'OK') { $result = $dlg.SelectedPath }
} else {
  $dlg = New-Object System.Windows.Forms.OpenFileDialog
  if ($Kind -eq 'app') {
    $dlg.Title = 'NEXUS DECK - choisis un programme ou un raccourci'
    $dlg.Filter = 'Programmes et raccourcis (*.exe;*.lnk;*.url)|*.exe;*.lnk;*.url'
  } else {
    $dlg.Title = 'NEXUS DECK - choisis un fichier'
    $dlg.Filter = 'Tous les fichiers (*.*)|*.*'
  }
  $dlg.DereferenceLinks = $false
  if ($dlg.ShowDialog($owner) -eq 'OK') { $result = $dlg.FileName }
}
$owner.Dispose()
if ($result) { [IO.File]::WriteAllText($OutputFile, $result, (New-Object System.Text.UTF8Encoding $false)) }
