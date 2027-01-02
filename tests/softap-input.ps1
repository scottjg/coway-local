# Supply answers to the real script's interactive prompts during the Node tests.
$ErrorActionPreference = 'Stop'
function Read-Host([string]$Prompt, [switch]$AsSecureString) {
    $answer = [Console]::ReadLine()
    if ($null -eq $answer) { throw "Unexpected prompt for $Prompt" }
    if ($AsSecureString) { return [Net.NetworkCredential]::new('', $answer).SecurePassword }
    return $answer
}
& "$PSScriptRoot/../web/v1/softap.ps1" @args
if (!$?) { exit 1 }
