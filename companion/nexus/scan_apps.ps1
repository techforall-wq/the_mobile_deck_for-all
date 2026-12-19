# NEXUS DECK - lecture des applications, raccourcis et logos HD.
# Appelé par le compagnon (apps.py / icons.py). Lecture seule : ce script ne lance et ne modifie rien.
param(
  [Parameter(Mandatory=$true)][string]$InputJson,
  [Parameter(Mandatory=$true)][string]$OutputJson
)
$ErrorActionPreference = 'SilentlyContinue'
Add-Type -AssemblyName System.Drawing

# ---------------------------------------------------------------------------
# Logos HD (jusqu'à 256 px) via l'interface Windows IShellItemImageFactory :
# c'est la même icône que celle affichée par l'Explorateur et le menu Démarrer.
# ---------------------------------------------------------------------------
$shellIconOk = $false
try {
  Add-Type -ReferencedAssemblies System.Drawing -TypeDefinition @"
using System;
using System.Drawing;
using System.Drawing.Imaging;
using System.Runtime.InteropServices;
public static class NexusShellIcon {
  [ComImport, Guid("bcc18b79-ba16-442f-80c4-8a59c30c463b"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
  interface IShellItemImageFactory { [PreserveSig] int GetImage(SIZE size, int flags, out IntPtr phbm); }
  [StructLayout(LayoutKind.Sequential)] struct SIZE { public int cx; public int cy; }
  [DllImport("shell32.dll", CharSet = CharSet.Unicode)]
  static extern int SHCreateItemFromParsingName(string path, IntPtr pbc, ref Guid riid, [MarshalAs(UnmanagedType.Interface)] out IShellItemImageFactory ppv);
  [DllImport("gdi32.dll")] static extern bool DeleteObject(IntPtr h);
  public static string Get(string parsingName, int size) {
    Guid iid = new Guid("bcc18b79-ba16-442f-80c4-8a59c30c463b");
    IShellItemImageFactory f;
    if (SHCreateItemFromParsingName(parsingName, IntPtr.Zero, ref iid, out f) != 0 || f == null) return null;
    SIZE sz; sz.cx = size; sz.cy = size;
    IntPtr hbm;
    // 0x1 = BIGGERSIZEOK, 0x4 = ICONONLY (pas de miniature de contenu)
    if (f.GetImage(sz, 0x1 | 0x4, out hbm) != 0 || hbm == IntPtr.Zero) return null;
    try {
      using (Bitmap src = Image.FromHbitmap(hbm)) {
        Bitmap outBmp;
        if (Image.GetPixelFormatSize(src.PixelFormat) < 32) {
          outBmp = new Bitmap(src);
        } else {
          // FromHbitmap perd la transparence : on relit les octets bruts en ARGB
          Rectangle r = new Rectangle(0, 0, src.Width, src.Height);
          BitmapData d = src.LockBits(r, ImageLockMode.ReadOnly, src.PixelFormat);
          try {
            using (Bitmap argb = new Bitmap(d.Width, d.Height, d.Stride, PixelFormat.Format32bppArgb, d.Scan0)) {
              outBmp = new Bitmap(argb);
            }
          } finally { src.UnlockBits(d); }
        }
        using (var ms = new System.IO.MemoryStream()) {
          outBmp.Save(ms, ImageFormat.Png);
          outBmp.Dispose();
          return Convert.ToBase64String(ms.ToArray());
        }
      }
    } finally { DeleteObject(hbm); }
  }
}
"@
  $shellIconOk = $true
} catch { $shellIconOk = $false }

function Get-OldIcon([string]$path) {
  try {
    if (-not $path -or -not (Test-Path -LiteralPath $path)) { return $null }
    $ico = [System.Drawing.Icon]::ExtractAssociatedIcon($path)
    if ($null -eq $ico) { return $null }
    $bmp = $ico.ToBitmap(); $ms = New-Object System.IO.MemoryStream
    $bmp.Save($ms, [System.Drawing.Imaging.ImageFormat]::Png)
    $b64 = [Convert]::ToBase64String($ms.ToArray())
    $ms.Dispose(); $bmp.Dispose(); $ico.Dispose()
    return $b64
  } catch { return $null }
}

function Get-Logo([string]$name, [int]$size) {
  if (-not $name) { return $null }
  if ($shellIconOk) {
    try { $b = [NexusShellIcon]::Get($name, $size); if ($b) { return $b } } catch { }
  }
  if ($name -notlike 'shell:*') { return (Get-OldIcon $name) }
  return $null
}

$inp = Get-Content -LiteralPath $InputJson -Raw -Encoding UTF8 | ConvertFrom-Json
$size = 256
if ($inp.size) { $size = [int]$inp.size }
$shell = New-Object -ComObject WScript.Shell

# 1) Raccourcis .lnk : cible + arguments
$lnks = New-Object System.Collections.ArrayList
foreach ($p in @($inp.shortcuts)) {
  if (-not $p) { continue }
  $target = $null; $largs = $null
  try { $s = $shell.CreateShortcut($p); $target = $s.TargetPath; $largs = $s.Arguments } catch { }
  [void]$lnks.Add([pscustomobject]@{ path = $p; target = $target; args = $largs })
}

# 2) Informations des exécutables (description)
$exes = New-Object System.Collections.ArrayList
foreach ($p in @($inp.exes)) {
  if (-not $p) { continue }
  $desc = $null; $product = $null
  try { $vi = (Get-Item -LiteralPath $p).VersionInfo; if ($vi) { $desc = $vi.FileDescription; $product = $vi.ProductName } } catch { }
  [void]$exes.Add([pscustomobject]@{ path = $p; desc = $desc; product = $product })
}

# 3) Logos demandés (chemins de fichiers/dossiers ou shell:AppsFolder\ID)
$icons = New-Object System.Collections.ArrayList
foreach ($n in @($inp.icons)) {
  if (-not $n) { continue }
  [void]$icons.Add([pscustomobject]@{ name = $n; icon = (Get-Logo $n $size) })
}

# 4) Toutes les applications du menu Démarrer (= liste « Toutes les applications » de Windows)
$startApps = New-Object System.Collections.ArrayList
if ($inp.startApps) {
  try { foreach ($a in @(Get-StartApps)) { if ($a.AppID -and $a.Name) { [void]$startApps.Add([pscustomobject]@{ name = $a.Name; appid = $a.AppID }) } } } catch { }
}

# 5) Applications actuellement ouvertes (avec une fenêtre)
$running = New-Object System.Collections.ArrayList
if ($inp.running) {
  try {
    foreach ($pr in @(Get-Process | Where-Object { $_.MainWindowHandle -ne 0 -and $_.Path })) {
      $d = $null; try { $d = $pr.MainModule.FileVersionInfo.FileDescription } catch { }
      [void]$running.Add([pscustomobject]@{ path = $pr.Path; desc = $d; title = $pr.MainWindowTitle })
    }
  } catch { }
}

$out = [pscustomobject]@{ lnks = @($lnks); exes = @($exes); icons = @($icons); startApps = @($startApps); running = @($running); shellIcon = $shellIconOk }
$json = ConvertTo-Json -InputObject $out -Depth 4 -Compress
[IO.File]::WriteAllText($OutputJson, $json, (New-Object System.Text.UTF8Encoding $false))
