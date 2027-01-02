# Hotspot setup for Windows PowerShell 5.1. Adapted from @pflonk's MIT port in #9.
# Start on your usual network with the setup link or its setup=... fragment.
# Keep the script on a local drive while connected to the fan.
[CmdletBinding()]
param(
    [Parameter(Mandatory, Position=0)][string]$SetupLink,
    [string]$Name,
    [ipaddress]$FanHost = '192.168.12.101',
    [string]$Mac,
    [switch]$NoOpen
)
$ErrorActionPreference = 'Stop'
$ascii = [Text.Encoding]::ASCII
$utf8 = [Text.Encoding]::UTF8

function Get-Setup($link) {
    if ($link -cnotmatch '(?:^|#)setup=([A-Za-z0-9_-]{1,4096})\z') {
        throw 'the setup link has no #setup= part'
    }
    $encoded = $Matches[1].Replace('-', '+').Replace('_', '/')
    while ($encoded.Length % 4) { $encoded += '=' }
    try {
        $value = $utf8.GetString([Convert]::FromBase64String($encoded)) | ConvertFrom-Json
    } catch { throw 'invalid setup link' }

    # Keep these checks in step with validateBundle in bootstrap.mjs.
    if ($value.v -isnot [int] -and $value.v -isnot [long] -or $value.v -ne 1) {
        throw 'this setup link does not match your Coway Local version'
    }
    if ($value.certToken -isnot [string] -or $value.certToken -cnotmatch '^[A-Za-z0-9_-]{32}\z' -or
        ($value.expiresAt -isnot [long] -and $value.expiresAt -isnot [int])) {
        throw 'invalid setup link'
    }
    $server = '([0-9]{1,3}(?:\.[0-9]{1,3}){3}):([0-9]{1,5})'
    if ($value.caUrl -isnot [string] -or $value.caUrl -cnotmatch ("^http://$server/ca\.pem\z")) {
        throw 'invalid local server address'
    }
    $address = $Matches[1]
    $caPort = [int]$Matches[2]
    if ($value.certSvrUrl -isnot [string] -or $value.certSvrUrl -cnotmatch ("^https://$server/n\z") -or
        $Matches[1] -ne $address -or [uri]::CheckHostName($address) -ne 'IPv4' -or
        $caPort -lt 1024 -or $caPort -gt 65535 -or [int]$Matches[2] -eq $caPort -or
        [int]$Matches[2] -lt 1024 -or [int]$Matches[2] -gt 65535) {
        throw 'invalid local server address'
    }

    # Only open the HA callback, never an arbitrary file or protocol handler.
    $flow = 'flow_id=[a-f0-9]{32}'
    $state = 'state=[A-Za-z0-9_-]{32}'
    $callback = '^https?://[a-zA-Z0-9.\-:\[\]_]+/api/coway_local/provisioning/return\?'
    if ($value.returnUrl -isnot [string] -or
        $value.returnUrl -cnotmatch ($callback + "($flow&$state|$state&$flow)\z") -or
        ![uri]::IsWellFormedUriString($value.returnUrl, 'Absolute')) {
        throw 'invalid Home Assistant return address'
    }
    return $value
}

function Get-SecondsLeft {
    $left = [math]::Floor($setup.expiresAt / 1000) - [DateTimeOffset]::UtcNow.ToUnixTimeSeconds()
    if ($left -le 0) { throw 'this setup link expired. Create a new one in Home Assistant.' }
    return $left
}

function Connect-Server([string]$address, [int]$port, [int]$seconds) {
    $deadline = [DateTime]::UtcNow.AddSeconds($seconds)
    do {
        $client = [Net.Sockets.TcpClient]::new()
        try {
            if ($client.ConnectAsync($address, $port).Wait(2500)) {
                $client.NoDelay = $true
                $client.SendTimeout = 15000
                $client.ReceiveTimeout = 15000
                return $client
            }
        } catch {
            # The interface can be down while the user switches networks.
        }
        $client.Close()
        Start-Sleep -Seconds 2
    } while ([DateTime]::UtcNow -lt $deadline)
    throw "no answer from $address`:$port. Check which Wi-Fi network you joined."
}

function Get-Networks($stream) {
    $query = $ascii.GetBytes("AT*ICT*SCAN`r")
    $stream.ReadTimeout = 25000
    $stream.Write($query, 0, $query.Length)
    $scan = [byte[]]::new(65536)
    $count = 0
    while ($count -lt $scan.Length) {
        $read = $stream.Read($scan, $count, $scan.Length - $count)
        if (!$read) { break }
        $count += $read
        if ($count -ge 6 -and $ascii.GetString($scan, $count - 6, 6) -ceq "[OK]`r`n") {
            $count -= 6
            break
        }
    }
    if ($count -lt 16 -or $ascii.GetString($scan, 0, 16) -cne '*ICT*SCANRESULT:' -or
        ($count - 16) % 48) { throw 'unexpected Wi-Fi scan response' }

    for ($i = 16; $i -lt $count; $i += 48) {
        $length = [BitConverter]::ToUInt16($scan, $i + 2)
        if ($length -lt 1 -or $length -gt 32 -or $scan[$i + 47] -gt 14) { continue }
        # Display a safe label but send the exact bytes returned by the fan.
        [pscustomobject]@{
            Raw = [byte[]]$scan[($i + 4)..($i + 3 + $length)]
            Ssid = $utf8.GetString($scan, $i + 4, $length) -replace '\p{Cc}', ''
            Bssid = [BitConverter]::ToString($scan, $i + 36, 6).Replace('-', '')
            Rssi = [BitConverter]::ToInt32($scan, $i + 42)
            Secure = $scan[$i + 46]
            Channel = $scan[$i + 47]
        }
    }
}

function Select-Network($networks) {
    if (!$networks.Count) { throw 'the fan found no 2.4 GHz networks' }
    for ($i = 0; $i -lt $networks.Count; $i++) {
        $n = $networks[$i]
        $flag = if (!$n.Secure) { ' (open)' } else { '' }
        Write-Host ('  {0,2}  {1,-32}  ch {2,2}  {3} dBm  {4}{5}' -f
            ($i + 1), $n.Ssid, $n.Channel, $n.Rssi, $n.Bssid, $flag)
    }
    $choice = Read-Host 'Network number [1]'
    if (!$choice) { $choice = '1' }
    if ($choice -notmatch '^[1-9][0-9]{0,3}$' -or [int]$choice -gt $networks.Count) {
        throw 'invalid network number'
    }
    return $networks[[int]$choice - 1]
}

function Get-Varint([int]$number) {
    $bytes = @()
    while ($number -gt 127) {
        $bytes += ($number -band 127) -bor 128
        $number = $number -shr 7
    }
    return ,[byte[]]($bytes + $number)
}

function Get-Field([int]$number, [byte[]]$bytes) {
    return ,[byte[]]((Get-Varint ($number * 8 + 2)) + (Get-Varint $bytes.Length) + $bytes)
}

function Get-Letters([int]$count) {
    $rng = [Security.Cryptography.RandomNumberGenerator]::Create()
    try {
        $one = [byte[]]::new(1)
        $letters = ''
        while ($letters.Length -lt $count) {
            $rng.GetBytes($one)
            if ($one[0] -lt 234) { $letters += [char](97 + $one[0] % 26) }
        }
        return $letters
    } finally { $rng.Dispose() }
}

function Get-WifiConfig($network) {
    $label = [Convert]::ToBase64String($utf8.GetBytes($Name)).Replace('+','-').Replace('/','_').TrimEnd('=')
    $config = [byte[]](8, 2) + (Get-Field 2 $network.Raw)
    if ($network.Secure) {
        $secure = Read-Host "Password for $($network.Ssid)" -AsSecureString
        try {
            $password = $utf8.GetBytes([Net.NetworkCredential]::new('', $secure).Password)
        } finally { $secure.Dispose() }
        if ($password.Length -lt 8 -or $password.Length -gt 63) {
            throw 'the Wi-Fi password must be 8-63 bytes'
        }
        $config += Get-Field 3 $password
    }
    $config += Get-Field 4 $ascii.GetBytes($network.Bssid)
    $config += [byte[]](40, 1)
    $config += Get-Field 10 $ascii.GetBytes($Mac)
    $config += Get-Field 11 $ascii.GetBytes($setup.caUrl)
    $config += Get-Field 12 $ascii.GetBytes($setup.certSvrUrl + '/' + $label)
    $config += Get-Field 13 $ascii.GetBytes($setup.certToken)
    $config += Get-Field 14 $ascii.GetBytes('LOCAL0' + $Mac)
    return ,[byte[]]$config
}

function Get-SettingsPacket([byte[]]$config, $key) {
    $aes = [Security.Cryptography.Aes]::Create()
    try {
        $aes.Mode = 'CBC'
        $aes.Padding = 'PKCS7'
        $aes.Key = $ascii.GetBytes($key + $Mac)
        $aes.IV = $ascii.GetBytes((Get-Letters 16))
        $encryptor = $aes.CreateEncryptor()
        try {
            $cipher = $encryptor.TransformFinalBlock($config, 0, $config.Length)
            return ,$ascii.GetBytes('P002' + [Convert]::ToBase64String([byte[]]($aes.IV + $cipher)))
        } finally { $encryptor.Dispose() }
    } finally { $aes.Dispose() }
}

function Read-Varint($stream) {
    $value = 0
    for ($shift = 0; $shift -lt 35; $shift += 7) {
        $byte = $stream.ReadByte()
        if ($byte -lt 0) { throw 'the fan closed the connection' }
        $value = $value -bor (($byte -band 127) -shl $shift)
        if (!($byte -band 128)) { return $value }
    }
    throw 'malformed reply from the fan'
}

function Send-Packet($client, [byte[]]$packet, $command, $description) {
    $stream = $client.GetStream()
    $stream.Write($packet, 0, $packet.Length)
    # Unframed protobuf. Only cmd and ok are required. Successful P001 codes vary.
    $fields = @{}
    while (!$fields.ContainsKey(8) -or !$fields.ContainsKey(16)) {
        $tag = $stream.ReadByte()
        if ($tag -notin 8, 16, 24 -or $fields.ContainsKey($tag)) { throw 'unexpected reply from the fan' }
        $fields[$tag] = Read-Varint $stream
    }
    if (!$fields.ContainsKey(24)) {
        $fields[24] = 0
        if ($client.Client.Poll(1000000, 'SelectRead') -and $stream.ReadByte() -eq 24) {
            $fields[24] = Read-Varint $stream
        }
    }
    Write-Host ("{0}: cmd {1}, ok {2}, code {3}" -f $description, $fields[8], $fields[16], $fields[24])
    if ($fields[8] -ne $command -or $fields[16] -ne 1) { throw "the fan rejected $description" }
}

function Complete-Setup {
    Write-Host 'The fan has its settings. Rejoin your usual Wi-Fi network.'
    if (!$NoOpen) {
        Write-Host 'Waiting for Home Assistant...'
        $target = [uri]$setup.returnUrl
        try {
            $connection = Connect-Server $target.DnsSafeHost $target.Port 180
            $connection.Close()
            Start-Process -FilePath $target.AbsoluteUri
            return
        } catch {
            # A browser may not be registered. Leave the link available to copy.
        }
    }
    Write-Host "Open this link to finish in Home Assistant:`n$($setup.returnUrl)"
}

try {
    $setup = Get-Setup $SetupLink
    Write-Host ('Home Assistant: {0}. The setup link expires in {1} minutes.' -f
        ([uri]$setup.caUrl).Host, [math]::Ceiling((Get-SecondsLeft) / 60))
    Write-Host 'Turn on the fan and enter Wi-Fi setup mode. Hold Filter Reset and Wi-Fi'
    Write-Host 'for 3 seconds until the Wi-Fi light blinks (250S), or more than 3 seconds'
    Write-Host 'until the fan chimes (EU Mighty-S 02FMF).'
    [void](Read-Host "Join this computer to the fan's hotspot and press Enter")
    Write-Host "Asking the fan at $FanHost for nearby networks..."
    $client = Connect-Server $FanHost 5001 60
    try {
        $networks = @(Get-Networks $client.GetStream() | Sort-Object Rssi -Descending)
    } finally { $client.Close() }

    # The scan put the fan in the Windows ARP cache.
    if (!$Mac) {
        $entry = Get-NetNeighbor -IPAddress $FanHost.ToString() -AddressFamily IPv4 -ErrorAction SilentlyContinue |
            Where-Object { $_.State -notin 'Unreachable', 'Incomplete' } | Select-Object -First 1
        $Mac = $entry.LinkLayerAddress
    }
    $Mac = ($Mac -replace '[-:]', '').ToUpperInvariant()
    if ($Mac -notmatch '^[0-9A-F]{12}$' -or $Mac -eq '000000000000') {
        throw "cannot find the fan's MAC. Pass it with -Mac."
    }
    if (!$Name) { $Name = 'Coway ' + $Mac.Substring(6) }
    $Name = $Name.Trim()
    if (!$Name -or $Name.Length -gt 80 -or $Name -match '\p{Cc}') {
        throw 'the name must be 1-80 characters without control characters'
    }
    Write-Host "Fan MAC $Mac, named $Name"
    $network = Select-Network $networks
    $config = Get-WifiConfig $network
    $key = Get-Letters 20
    $encodedKey = $ascii.GetBytes([Convert]::ToBase64String($ascii.GetBytes($key)))
    $first = $ascii.GetBytes('P001') + [byte[]](8, 1) + (Get-Field 2 $encodedKey)
    $second = Get-SettingsPacket $config $key
    [void](Get-SecondsLeft)
    $client = Connect-Server $FanHost 5040 15
    try {
        Send-Packet $client $first 1 'Setup key'
        [void](Get-SecondsLeft)
        Send-Packet $client $second 2 'Settings'
    } finally { $client.Close() }
    Complete-Setup
} catch {
    [Console]::Error.WriteLine("coway-softap: $($_.Exception.Message)")
    exit 1
}
