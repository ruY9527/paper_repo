# Offline lifecycle tests: mock process/network commands; never stop a real process.
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$launcher = Join-Path $root "scripts\start_ui.ps1"
$tokens = $null
$parseErrors = $null
$ast = [System.Management.Automation.Language.Parser]::ParseFile($launcher, [ref]$tokens, [ref]$parseErrors)
if ($parseErrors.Count) { throw ($parseErrors | Out-String) }
# Execute the real lifecycle code, skipping only the Python/config preflight.
$source = [IO.File]::ReadAllText($launcher)
$start = $ast.Find({ param($node) $node -is [System.Management.Automation.Language.FunctionDefinitionAst] -and $node.Name -eq "Get-ListenerIds" }, $true).Extent.StartOffset
$body = [scriptblock]::Create($source.Substring($start))

function Assert-True($Condition, [string]$Message) {
    if (-not $Condition) { throw "ASSERT FAILED: $Message" }
}
function New-Record([int]$Id, [string]$Command, [int]$ParentId = 0) {
    [pscustomobject]@{
        ProcessId = $Id; Name = "python.exe"; CommandLine = $Command
        ExecutablePath = $pythonCmd; CreationDate = $script:created
        ParentProcessId = $ParentId
    }
}
function Get-NetTCPConnection {
    [CmdletBinding()]param([string]$State)
    foreach ($key in $script:ports.Keys) {
        if ($script:records.ContainsKey($script:ports[$key])) {
            [pscustomobject]@{ LocalPort = [int]$key; OwningProcess = $script:ports[$key] }
        }
    }
}
function Get-CimInstance {
    [CmdletBinding()]param([string]$ClassName, [string]$Filter)
    if ($Filter -match '^ParentProcessId = (\d+)$') {
        $parent = [int]$Matches[1]
        return @($script:records.Values | Where-Object { $_.ParentProcessId -eq $parent })
    }
    if ($Filter -match '^ProcessId = (\d+)$') {
        $idValue = [int]$Matches[1]
        $record = $script:records[$idValue]
        if ($script:mode -eq "pid-reused" -and $idValue -eq 101) {
            $script:pidReads++
            if ($script:pidReads -gt 1) {
                $record = $record.PSObject.Copy()
                $record.CreationDate = $script:created.AddMinutes(1)
            }
        }
        return $record
    }
    throw "Unexpected CIM filter: $Filter"
}
function Stop-Process {
    [CmdletBinding()]param([int]$Id, [switch]$Force)
    $script:stopped.Add($Id)
    $script:records.Remove($Id)
    if ($Id -eq 303) { $script:server.HasExited = $true }
}
function Wait-Process {
    [CmdletBinding()]param([int]$Id, [int]$Timeout)
}
function Start-Process {
    [CmdletBinding()]param(
        [string]$FilePath, [string]$ArgumentList, [string]$WorkingDirectory,
        [string]$WindowStyle, [string]$RedirectStandardOutput,
        [string]$RedirectStandardError, [switch]$PassThru
    )
    if ($FilePath -like "http*") { $script:opened.Add($FilePath); return }
    $script:starts++
    Assert-True ($WindowStyle -eq "Hidden") "server must start hidden"
    Assert-True ($ArgumentList -match '--app-dir "') "source path must be explicit and quoted"
    Assert-True ($script:records.Count -eq 0) "old listeners must be stopped before starting"
    $script:server = [pscustomobject]@{ Id = 303; HasExited = $false; ExitCode = 0; StartTime = $script:created }
    $script:server | Add-Member ScriptMethod Refresh { }
    $script:server | Add-Member ScriptMethod WaitForExit {
        param($timeout)
        if (-not $this.HasExited -and $script:mode -in @("interrupt", "replacement")) { throw "simulated-interrupt" }
        $this.HasExited = $true
        return $true
    }
    return $script:server
}
function Invoke-RestMethod {
    [CmdletBinding()]param([string]$Uri, [string]$Method, [int]$TimeoutSec, [switch]$UseBasicParsing)
    $script:requests.Add("$Method $Uri")
    if ($Uri -like "*/api/system/version") {
        $script:versionReads++
        $idValue = if ($script:mode -eq "replacement" -and $script:versionReads -gt 1) { 999 } else { 303 }
        return @{ pid = $idValue }
    }
    if ($Uri -like "*/preview/start") {
        $script:records[404] = New-Record 404 "-m mkdocs serve -a 127.0.0.1:8001" 303
        if ($script:mode -eq "preview-failure") { throw "simulated-preview-failure" }
        return @{ ok = ($script:mode -ne "slow-preview") }
    }
    if ($Uri -like "*/preview/status") { return @{ running = $true } }
    if ($Uri -like "*/preview/stop") {
        $script:records.Remove(404)
        return @{ ok = $true }
    }
    if ($Uri -eq "http://127.0.0.1:8001/paper_repo/") { return "<html>blog</html>" }
    throw "Unexpected HTTP request: $Uri"
}

foreach ($case in @("fresh", "restart", "foreign", "other-project", "pid-reused", "preview-failure", "interrupt", "replacement", "slow-preview", "browser")) {
    $script:mode = $case
    $script:created = Get-Date
    $script:records = @{}
    $script:ports = @{}
    $script:stopped = [Collections.Generic.List[int]]::new()
    $script:requests = [Collections.Generic.List[string]]::new()
    $script:opened = [Collections.Generic.List[string]]::new()
    $script:starts = 0
    $script:pidReads = 0
    $script:versionReads = 0
    $ProjectRoot = $root
    $pythonCmd = "C:\test\python.exe"
    $env:PYTHONPATH = Join-Path $root "src"
    $previewPort = 8001
    $Port = 8000
    $BindHost = "127.0.0.1"
    $consoleUrl = "http://127.0.0.1:8000"
    $blogUrl = "http://127.0.0.1:8001/paper_repo/"
    $StartupTimeoutSeconds = 5
    $NoBrowser = $case -ne "browser"
    if ($case -in @("restart", "foreign", "other-project", "pid-reused")) {
        $script:records[101] = New-Record 101 "-m paperflow ui --port 8000"
        $script:records[202] = New-Record 202 "-m mkdocs serve -a 127.0.0.1:8001"
        $script:ports[8000] = 101
        $script:ports[8001] = 202
    }
    if ($case -eq "foreign") { $script:records[101].CommandLine = "-m http.server 8000" }
    if ($case -eq "other-project") { $script:records[101].CommandLine = '-m uvicorn paperflow.web.app:app --app-dir "C:\other\src" --port 8000' }
    $failure = $null
    try { & $body } catch { $failure = $_ }
    if ($case -in @("foreign", "other-project")) {
        Assert-True ($null -ne $failure) "$case must reject unrelated listener"
        Assert-True ($script:starts -eq 0 -and $script:stopped.Count -eq 0) "$case must leave both old services untouched"
    } elseif ($case -eq "pid-reused") {
        Assert-True ($null -ne $failure) "reused PID must abort"
        Assert-True (-not $script:stopped.Contains(101)) "must not stop reused PID"
        Assert-True ($script:starts -eq 0) "must not start after PID reuse"
    } else {
        Assert-True ($script:starts -eq 1) "$case must start one console"
        Assert-True ($script:requests.Contains("Post http://127.0.0.1:8000/api/blog/preview/start")) "$case must start managed preview"
        Assert-True (-not $script:records.ContainsKey(404)) "$case must leave no preview child"
        if ($case -eq "restart") {
            Assert-True ($script:stopped[0] -eq 202 -and $script:stopped[1] -eq 101) "stop preview before console"
        }
        if ($case -in @("interrupt", "preview-failure", "replacement")) {
            Assert-True ($null -ne $failure -and $script:stopped.Contains(303)) "$case must clean console on failure"
        } else { Assert-True ($null -eq $failure) "$case unexpected failure: $failure" }
        if ($case -eq "replacement") {
            Assert-True (-not $script:requests.Contains("Post http://127.0.0.1:8000/api/blog/preview/stop")) "must not stop replacement via API"
        }
        if ($case -eq "interrupt") {
            Assert-True ($script:requests.Contains("Post http://127.0.0.1:8000/api/blog/preview/stop")) "interrupt must stop managed preview"
        }
        Assert-True ($script:opened.Count -eq $(if ($case -eq "browser") { 2 } else { 0 })) "browser flag must be honored"
    }
    Write-Output "PASS $case"
}
Write-Output "All 10 launcher lifecycle scenarios passed."
