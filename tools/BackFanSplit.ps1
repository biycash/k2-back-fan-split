# BackFanSplit.ps1 - install / check / remove back_fan_split on a Creality K2 Pro (Klipper extras module; K2 / K2 Plus not tested)
# Start it with Install-BackFanSplit.cmd, Check-BackFanSplit.cmd or Uninstall-BackFanSplit.cmd.
#   -PrinterIp 192.168.x.x   skip the IP question
#   -UnfilteredPin PB1|PB3   the pin of the UNFILTERED rear fan (default PB3, checked on a K2 Pro)
#   -Check                   only show the state
#   -PinTest                 only run the pin test
#   -Uninstall               remove everything (stock: both fans together)
param(
    [string]$PrinterIp,
    [ValidateSet('PB1', 'PB3')][string]$UnfilteredPin = 'PB3',
    [switch]$Check,
    [switch]$PinTest,
    [switch]$Uninstall
)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
$py = Join-Path $root 'extras\back_fan_split.py'
$cfgDir = '/mnt/UDISK/printer_data/config'
$extra = '/usr/share/klipper/klippy/extras/back_fan_split.py'
$incName = 'back_fan_split.cfg'
$state = '/mnt/UDISK/printer_data/back_fan_split_state.json'
$multiPins = @('chassis_fan', 'filter_fan')

function Say($tr, $en, $color = 'Gray') { Write-Host $tr -ForegroundColor $color; Write-Host "   $en" -ForegroundColor DarkGray }
function Fail($tr, $en) { throw "$tr`n   $en" }
function Ask-YesNo($tr, $en) { $a = Read-Host "$tr / $en (E/H, Y/N)"; return ($a -match '^(e|E|y|Y)') }

Say '=== K2 Pro back fan split: filtreli / filtresiz arka fan ===' '=== K2 Pro back fan split: filtered / unfiltered rear fan ===' 'Cyan'

# --- Posh-SSH ------------------------------------------------------------------------------------
if (-not (Get-Module -ListAvailable Posh-SSH)) {
    Say 'SSH icin gereken Posh-SSH modulu yuklu degil.' 'The Posh-SSH module needed for SSH is not installed.' 'Yellow'
    if (-not (Ask-YesNo 'Simdi yuklensin mi?' 'Install it now?')) { Say 'Iptal edildi.' 'Cancelled.' 'Red'; return }
    [Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12
    if (-not (Get-PackageProvider -ListAvailable -Name NuGet -ErrorAction SilentlyContinue)) { Install-PackageProvider -Name NuGet -Scope CurrentUser -Force | Out-Null }
    Install-Module Posh-SSH -Scope CurrentUser -Force -AllowClobber
}
Import-Module Posh-SSH

if (-not $PrinterIp) { $PrinterIp = (Read-Host 'Yazicinin IP adresi (ekranda Ayarlar > Ag) / Printer IP address (Settings > Network)').Trim() }
if (-not $PrinterIp) { Say 'IP adresi girilmedi.' 'No IP address given.' 'Red'; return }
$moon = "http://${PrinterIp}:7125"

function Gcode([string]$g) { Invoke-RestMethod -Method Post -Uri "$moon/printer/gcode/script?script=$([uri]::EscapeDataString($g))" -TimeoutSec 30 | Out-Null }
function Get-PrintState {
    try { (Invoke-RestMethod -Uri "$moon/printer/objects/query?print_stats=state" -TimeoutSec 10).result.status.print_stats.state }
    catch { Fail "Moonraker'a ($moon) baglanilamadi. IP dogru mu, yazici acik mi?" "Cannot reach Moonraker ($moon). Is the IP right and the printer on?" }
}
function Assert-Idle {
    $ps = Get-PrintState
    if ($ps -in 'printing', 'paused') { Fail "Yazici mesgul ($ps). Baski bitince tekrar calistirin." "Printer is busy ($ps). Run again after the print." }
}
function Get-BfsStatus {
    try { $st = (Invoke-RestMethod -Uri "$moon/printer/objects/query?back_fan_split" -TimeoutSec 10).result.status.back_fan_split } catch { return $null }
    if ($st -and $st.PSObject.Properties.Count) { return $st } else { return $null }
}
function Restart-Klipper {
    Say 'Klipper yeniden baslatiliyor (FIRMWARE_RESTART)...' 'Restarting Klipper (FIRMWARE_RESTART)...'
    Invoke-RestMethod -Method Post -Uri "$moon/printer/firmware_restart" -TimeoutSec 15 | Out-Null
    $t0 = Get-Date
    do { Start-Sleep 3; try { $st = (Invoke-RestMethod -Uri "$moon/printer/info" -TimeoutSec 5).result.state } catch { $st = 'err' } }
    until ($st -in 'ready', 'error', 'shutdown' -or ((Get-Date) - $t0).TotalSeconds -gt 150)
    if ($st -ne 'ready') { Fail "Klipper hazir olmadi ($st). Fluidd/ekrandaki hataya bakin; gerekirse -Uninstall ile geri alin." "Klipper did not become ready ($st). Check the error in Fluidd or on the screen; run Uninstall to undo if needed." }
    Start-Sleep 3
}
function Show-Status {
    $out = Run ("test -f $extra && echo ""module: OK md5 `$(md5sum $extra | cut -d' ' -f1)"" || echo 'module: MISSING'; " +
                "grep -q '^\[include $incName\]' $cfgDir/printer.cfg && echo 'printer.cfg include: OK' || echo 'printer.cfg include: MISSING'; " +
                "test -f $cfgDir/$incName && grep -v '^#' $cfgDir/$incName | grep . || echo '${incName}: MISSING'")
    $out | ForEach-Object { Write-Host "   $_" }
    $st = Get-BfsStatus
    if ($st) {
        Write-Host "   Klipper: patched=$($st.patched) print_start_hook=$($st.print_start_hook) mode=$($st.mode) unfiltered_pin=$($st.unfiltered_pin)"
        Write-Host "   reason: $($st.reason)"
        return $st
    }
    Write-Host '   Klipper: back_fan_split not loaded'
    return $null
}
function Invoke-PinTest {
    Assert-Idle
    if (-not (Get-BfsStatus)) { Fail 'back_fan_split yuklu degil, once kurun.' 'back_fan_split is not loaded; install it first.' }
    Say '--- Pin testi ---' '--- Pin test ---' 'Cyan'
    Say 'Mod FILTERED yapiliyor ve arka fan %100 calistiriliyor.' 'Setting mode FILTERED and running the back fan at 100%.'
    Gcode 'BACK_FAN_MODE MODE=FILTERED'
    Gcode 'SET_PIN PIN=fan1 VALUE=255'
    try {
        Say 'Yazicinin arkasina bakin: hava SADECE filtreli cikistan mi geliyor?' 'Look at the back of the printer: does air come ONLY out of the filtered outlet?' 'Yellow'
        $ok = Ask-YesNo 'Sadece filtreli cikis mi calisiyor?' 'Is only the filtered outlet running?'
    }
    finally {
        Gcode 'SET_PIN PIN=fan1 VALUE=0'
        Gcode 'BACK_FAN_MODE MODE=BOTH'
    }
    if ($ok) { Say 'Pin esleme dogru. Fan kapatildi, mod BOTH.' 'Pin mapping is right. Fan off, mode BOTH.' 'Green' }
    else {
        $other = if ($UnfilteredPin -eq 'PB3') { 'PB1' } else { 'PB3' }
        Say "Pin esleme ters. Yeniden kurun: Install-BackFanSplit.cmd -UnfilteredPin $other" "Pin mapping is reversed. Install again with: Install-BackFanSplit.cmd -UnfilteredPin $other" 'Yellow'
    }
}

$s = $null
try {
    $null = Get-PrintState
    $pw = Read-Host 'Root parolasi (ekranda Ayarlar > Root account information) / Root password (Settings > Root account information)' -AsSecureString
    $cred = New-Object System.Management.Automation.PSCredential('root', $pw)
    try { $s = New-SSHSession -ComputerName $PrinterIp -Credential $cred -AcceptKey -Force -ConnectionTimeout 15 -WarningAction SilentlyContinue }
    catch { Fail 'SSH baglantisi kurulamadi (IP / root parolasi / root erisimi acik mi?).' 'SSH connection failed (IP / root password / is root access on?).' }
    function Run([string]$c) {
        $r = Invoke-SSHCommand -SSHSession $s -Command $c -TimeOut 60
        if ($r.ExitStatus -ne 0) { throw "SSH ($($r.ExitStatus)): $c`n$($r.Error)" }
        $r.Output
    }

    if ($Check) { $null = Show-Status; return }
    if ($PinTest) { Invoke-PinTest; return }

    Assert-Idle
    $stamp = Get-Date -Format 'yyyyMMdd_HHmmss'

    if ($Uninstall) {
        Run ("cp -p $cfgDir/printer.cfg $cfgDir/printer.cfg.bak_${stamp}_bfsplit_uninstall && " +
             "sed -i '/^\[include $incName\]/d' $cfgDir/printer.cfg && rm -f $cfgDir/$incName $extra $state") | Out-Null
        Restart-Klipper
        $null = Show-Status
        Say 'Kaldirildi. Iki fan yine birlikte calisir (stok).' 'Removed. Both fans run together again (stock).' 'Green'
        return
    }

    # 0) is this printer config the one this was made for?
    foreach ($mp in $multiPins) {
        $pins = (Run "sed -n '/^\[multi_pin $mp\]/,/^\[/p' $cfgDir/printer.cfg | grep -i '^ *pins *[:=]' | head -n1 || true") -join ''
        $names = @(($pins -replace '^[^:=]*[:=]', '') -split ',' | ForEach-Object { $_.Trim().TrimStart('!', '^', '~').Trim() } | Where-Object { $_ })
        if ($names.Count -lt 2 -or $names -notcontains $UnfilteredPin) {
            Fail "printer.cfg icinde [multi_pin $mp] beklenen gibi degil (pins: '$pins'). Bu yazici/firmware desteklenmiyor, hicbir sey degistirilmedi." "[multi_pin $mp] in printer.cfg is not as expected (pins: '$pins'). This printer/firmware is not supported; nothing was changed."
        }
    }
    $hook = [int]((Run "grep -c 'def note_start' /usr/share/klipper/klippy/extras/print_stats.py || true") | Select-Object -First 1)
    if ($hook -eq 0) { Say 'UYARI: print_stats.note_start bulunamadi; otomatik mod calismayabilir.' 'WARNING: print_stats.note_start not found; automatic mode may not work.' 'Yellow' }

    # 1) module file
    Say '1/3 Eklenti dosyasi kopyalaniyor...' '1/3 Copying the module...'
    Set-SCPItem -ComputerName $PrinterIp -Credential $cred -AcceptKey -Path $py -Destination /tmp -WarningAction SilentlyContinue
    $local = (Get-FileHash $py -Algorithm MD5).Hash.ToLower()
    $remote = ((Run "md5sum /tmp/back_fan_split.py | cut -d' ' -f1") -join '').Trim()
    if ($local -ne $remote) { Fail "Dosya bozuk aktarildi (md5 $local / $remote)." "File transfer corrupted (md5 $local / $remote)." }
    Run "cp /tmp/back_fan_split.py $extra && chmod 644 $extra && rm -f /tmp/back_fan_split.py" | Out-Null

    # 2) config file (rewritten on every install)
    Say "2/3 $incName yaziliyor (unfiltered_pin: $UnfilteredPin)..." "2/3 Writing $incName (unfiltered_pin: $UnfilteredPin)..."
    $cfgText = "# back_fan_split: rear exhaust fan split, filtered / unfiltered outlet\n" +
               "# https://github.com/biycash/k2-back-fan-split\n" +
               "# Remove the [include $incName] line in printer.cfg to disable.\n" +
               "[back_fan_split]\nunfiltered_pin: $UnfilteredPin\nmulti_pins: $($multiPins -join ', ')\ndefault_mode: both\n"
    Run "printf '$cfgText' > $cfgDir/$incName" | Out-Null

    # 3) include line in printer.cfg
    $has = [int]((Run "grep -c '^\[include $incName\]' $cfgDir/printer.cfg || true") | Select-Object -First 1)
    if ($has -eq 0) {
        Say "3/3 printer.cfg icine [include $incName] ekleniyor (yedek: printer.cfg.bak_${stamp}_bfsplit)..." "3/3 Adding [include $incName] to printer.cfg (backup: printer.cfg.bak_${stamp}_bfsplit)..."
        Run "cp -p $cfgDir/printer.cfg $cfgDir/printer.cfg.bak_${stamp}_bfsplit" | Out-Null
        $anchor = [int]((Run "grep -c '^\[include motor_control.cfg\]' $cfgDir/printer.cfg || true") | Select-Object -First 1)
        $saveCfg = [int]((Run "grep -c '^#\*# <.*SAVE_CONFIG' $cfgDir/printer.cfg || true") | Select-Object -First 1)
        if ($anchor -eq 1) { Run "sed -i '/^\[include motor_control.cfg\]/a [include $incName]' $cfgDir/printer.cfg" | Out-Null }
        elseif ($saveCfg -eq 1) { Run "sed -i '/^#\*# <.*SAVE_CONFIG/i [include $incName]' $cfgDir/printer.cfg" | Out-Null }
        else { Run "printf '\n[include $incName]\n' >> $cfgDir/printer.cfg" | Out-Null }
    }
    else { Say "3/3 printer.cfg include satiri zaten var." "3/3 printer.cfg include line already there." }

    Restart-Klipper
    $st = Show-Status
    if ($st -and $st.patched -and $st.print_start_hook) {
        Say 'Kurulum tamam.' 'Installed.' 'Green'
        if (Ask-YesNo 'Simdi pin testi yapilsin mi? (ilk kurulumda onerilir)' 'Run the pin test now? (recommended on first install)') { Invoke-PinTest }
    }
    else { Say 'Eklenti yuklendi ama tam baglanamadi (patched/print_start_hook False). klippy.log icinde back_fan_split satirlarina bakin.' 'The module loaded but could not hook in fully (patched/print_start_hook False). Look for back_fan_split lines in klippy.log.' 'Yellow' }
}
catch { Write-Host "HATA / ERROR: $($_.Exception.Message)" -ForegroundColor Red }
finally { if ($s) { Remove-SSHSession -SSHSession $s | Out-Null } }
