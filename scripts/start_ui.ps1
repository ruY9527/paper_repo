# PaperFlow Studio — 一键重启控制台与博客预览（Windows PowerShell 5.1 / PowerShell 7）
param(
    [string]$ProjectRoot = (Split-Path -Parent $PSScriptRoot),
    [ValidateRange(1, 65535)][int]$Port = 8000,
    [string]$BindHost = "127.0.0.1",
    [switch]$NoBrowser,
    [ValidateRange(5, 300)][int]$StartupTimeoutSeconds = 60
)

$ErrorActionPreference = "Stop"
$ProjectRoot = (Resolve-Path -LiteralPath $ProjectRoot).Path
Set-Location -LiteralPath $ProjectRoot

# 先验证环境，再关闭旧服务，避免依赖缺失时把可用服务关掉。
$venvPy = Join-Path $ProjectRoot ".venv\Scripts\python.exe"
$pythonCmd = if (Test-Path -LiteralPath $venvPy) { $venvPy } else { (Get-Command python -ErrorAction Stop).Source }
$env:PYTHONPATH = Join-Path $ProjectRoot "src"
$env:PYTHONUTF8 = "1"

$settingsJson = @'
import importlib.util, json, sys
from urllib.parse import urlsplit
from paperflow.config import load_config
for module in ("uvicorn", "mkdocs", "material", "pymdownx"):
    if importlib.util.find_spec(module) is None:
        raise SystemExit("Missing dependency: " + module + "; run: python -m pip install -e .[docs]")
cfg = load_config()
config_file = cfg.paper_repo_path / "mkdocs.yml"
if not config_file.is_file():
    raise SystemExit("Missing MkDocs config: " + str(config_file))
import yaml
# BaseLoader reads strings only, including MkDocs' !!python/name extension tags.
blog_config = yaml.load(config_file.read_text(encoding="utf-8"), Loader=yaml.BaseLoader) or {}
path = urlsplit(blog_config.get("site_url", "")).path.strip("/")
print(json.dumps({"python": sys.executable, "preview_port": cfg.publish.preview_port,
                  "blog_path": "/" + path + "/" if path else "/"}))
'@ | & $pythonCmd -
if ($LASTEXITCODE -ne 0) { throw "启动前检查失败，请先修复上面的环境或配置问题。" }
$settings = ($settingsJson -join [Environment]::NewLine) | ConvertFrom-Json
$pythonCmd = $settings.python
$previewPort = [int]$settings.preview_port
if ($Port -eq $previewPort) { throw "控制台端口和博客端口不能相同：$Port。请修改 -Port 或 config/config.yaml 中的 publish.preview_port。" }
$requestHost = if ($BindHost -in @("0.0.0.0", "::")) { "127.0.0.1" } else { $BindHost }
if ($requestHost.Contains(":")) { $requestHost = "[$requestHost]" }
$consoleUrl = "http://$($requestHost):$Port"
$blogUrl = "http://127.0.0.1:$previewPort$($settings.blog_path)"

function Get-ListenerIds([int]$ListenPort) {
    # 枚举全部监听项，避免“指定端口不存在”和 CIM 访问失败被一并静默忽略。
    @(Get-NetTCPConnection -State Listen -ErrorAction Stop |
        Where-Object { $_.LocalPort -eq $ListenPort } |
        Select-Object -ExpandProperty OwningProcess -Unique)
}

function Get-ServiceProcess([int]$ProcessId, [string]$Service) {
    $info = Get-CimInstance Win32_Process -Filter "ProcessId = $ProcessId" -ErrorAction Stop
    if ($null -eq $info) { return $null }
    $command = [string]$info.CommandLine
    $isPython = $info.Name -match '^python(?:w|\d+(?:\.\d+)?)?\.exe$'
    $isConsole = $command -match '(?i)(?:-m\s+paperflow\s+ui\b|paperflow[\\/]__main__\.py.*\bui\b|-m\s+uvicorn\s+paperflow\.web\.app:app\b)'
    $isPreview = $command -match '(?i)-m\s+mkdocs\s+serve\b'
    $expectedService = if ($Service -eq "console") { $isConsole } else { $isPreview }
    if (-not $isPython -or -not $expectedService -or
        -not [string]::Equals($info.ExecutablePath, $pythonCmd, [System.StringComparison]::OrdinalIgnoreCase)) {
        throw "端口被其他程序占用（PID $ProcessId，$($info.Name)），未自动关闭。请确认程序归属后手动处理。"
    }
    # 新版启动命令显式携带源码目录；若指向别的项目，拒绝关闭。
    if ($Service -eq "console" -and $command -match '(?i)--app-dir\s+(?:"([^"]+)"|(\S+))') {
        $appDir = if ($Matches[1]) { $Matches[1] } else { $Matches[2] }
        if (-not [string]::Equals([IO.Path]::GetFullPath($appDir), $env:PYTHONPATH, [System.StringComparison]::OrdinalIgnoreCase)) {
            throw "PID $ProcessId 指向其他项目的源码目录，未自动关闭。"
        }
    }
    return $info
}

function Stop-VerifiedProcess($Info) {
    # 再核对创建时间，防止旧进程退出后 PID 被另一个进程复用。
    $current = Get-CimInstance Win32_Process -Filter "ProcessId = $($Info.ProcessId)" -ErrorAction Stop
    if ($null -eq $current) { return }
    if ($current.CreationDate -ne $Info.CreationDate) { throw "PID $($Info.ProcessId) 已被复用，取消关闭。" }
    Stop-Process -Id $Info.ProcessId -Force -ErrorAction Stop
    Wait-Process -Id $Info.ProcessId -Timeout 10 -ErrorAction SilentlyContinue
}

function Wait-HttpReady([string]$Url, $ServerProcess, [switch]$CheckConsolePid) {
    $deadline = [DateTime]::UtcNow.AddSeconds($StartupTimeoutSeconds)
    while ([DateTime]::UtcNow -lt $deadline) {
        $ServerProcess.Refresh()
        if ($ServerProcess.HasExited) { throw "控制台进程提前退出，退出码 $($ServerProcess.ExitCode)。" }
        try {
            $reply = Invoke-RestMethod -Uri $Url -TimeoutSec 2 -UseBasicParsing -ErrorAction Stop
            if (-not $CheckConsolePid -or [int]$reply.pid -eq $ServerProcess.Id) { return }
        } catch {
            # 进程已创建但端口/页面可能尚未就绪，继续短间隔探测。
        }
        Start-Sleep -Milliseconds 300
    }
    throw "等待服务就绪超时（$($StartupTimeoutSeconds)s）：$Url"
}

# 先检查两个端口的全部进程；任何一个归属不符时都不关闭已有服务。
$oldServices = @()
foreach ($entry in @(@{ Port = $previewPort; Kind = "preview" }, @{ Port = $Port; Kind = "console" })) {
    foreach ($listenerId in @(Get-ListenerIds $entry.Port)) {
        $info = Get-ServiceProcess $listenerId $entry.Kind
        if ($null -ne $info) { $oldServices += $info }
    }
}
# 先停博客，再停控制台，兼容旧控制台未托管的 mkdocs serve。
foreach ($info in $oldServices) {
    Write-Host "关闭旧服务：$($info.Name)（PID $($info.ProcessId)）" -ForegroundColor Yellow
    Stop-VerifiedProcess $info
}
foreach ($listenPort in @($Port, $previewPort)) {
    if (@(Get-ListenerIds $listenPort).Count -gt 0) { throw "端口 $listenPort 尚未释放，取消启动。" }
}

$logDir = Join-Path $ProjectRoot "workspace\logs"
New-Item -ItemType Directory -Path $logDir -Force | Out-Null
$stamp = Get-Date -Format "yyyyMMdd_HHmmss_fff"
$stdoutLog = Join-Path $logDir "studio_$stamp.stdout.log"
$stderrLog = Join-Path $logDir "studio_$stamp.stderr.log"
$consoleProcess = $null
try {
    Write-Host "启动控制台：$consoleUrl" -ForegroundColor Cyan
    # app-dir 同时让下次重启能确认进程归属；不另外弹出后台终端窗口。
    $serverArgs = '-m uvicorn paperflow.web.app:app --app-dir "{0}" --host "{1}" --port {2}' -f $env:PYTHONPATH, $BindHost, $Port
    $launchOptions = @{
        FilePath = $pythonCmd; ArgumentList = $serverArgs; WorkingDirectory = $ProjectRoot
        WindowStyle = "Hidden"; RedirectStandardOutput = $stdoutLog
        RedirectStandardError = $stderrLog; PassThru = $true
    }
    $consoleProcess = Start-Process @launchOptions
    $consoleStartedAt = $consoleProcess.StartTime
    Wait-HttpReady "$consoleUrl/api/system/version" $consoleProcess -CheckConsolePid

    Write-Host "启动博客预览：$blogUrl" -ForegroundColor Cyan
    # 由控制台持有博客子进程，网页中的“停止预览”也能管理它。
    $previewReply = Invoke-RestMethod -Uri "$consoleUrl/api/blog/preview/start" -Method Post -TimeoutSec 20 -UseBasicParsing
    if (-not $previewReply.ok) {
        $previewStatus = Invoke-RestMethod -Uri "$consoleUrl/api/blog/preview/status" -TimeoutSec 3 -UseBasicParsing
        if (-not $previewStatus.running) { throw "博客启动失败：$($previewReply.message)" }
    }
    Wait-HttpReady $blogUrl $consoleProcess

    Write-Host ""
    Write-Host "控制台：$consoleUrl" -ForegroundColor Green
    Write-Host "博客：  $blogUrl" -ForegroundColor Green
    Write-Host "按 Ctrl+C 同时停止控制台与博客。再次运行本脚本会先关闭旧服务。" -ForegroundColor DarkGray
    Write-Host "控制台日志：$stderrLog" -ForegroundColor DarkGray
    if (-not $NoBrowser) {
        Start-Process $consoleUrl
        Start-Process $blogUrl
    }
    while (-not $consoleProcess.WaitForExit(1000)) { }
    if ($consoleProcess.ExitCode -ne 0) { throw "控制台退出，退出码 $($consoleProcess.ExitCode)。" }
} catch {
    Write-Host "启动或运行失败：$_" -ForegroundColor Red
    if (Test-Path -LiteralPath $stderrLog) { Get-Content -LiteralPath $stderrLog -Tail 15 -Encoding UTF8 }
    throw
} finally {
    if ($null -ne $consoleProcess) {
        $cleanupFailed = $false
        try {
            $consoleProcess.Refresh()
            # 只有端口仍属于本次实例时才调用停止接口，避免旧脚本误停新实例。
            if (-not $consoleProcess.HasExited) {
                $currentVersion = Invoke-RestMethod -Uri "$consoleUrl/api/system/version" -TimeoutSec 2 -UseBasicParsing
                if ([int]$currentVersion.pid -eq $consoleProcess.Id) {
                    $null = Invoke-RestMethod -Uri "$consoleUrl/api/blog/preview/stop" -Method Post -TimeoutSec 8 -UseBasicParsing
                }
            }
        } catch { Write-Warning "预览停止接口不可用，将清理本次控制台的博客子进程。" }
        try {
            # 控制台异常退出或启动中断时，清理它尚存的 MkDocs 子进程。
            $children = @(Get-CimInstance Win32_Process -Filter "ParentProcessId = $($consoleProcess.Id)" -ErrorAction Stop |
                Where-Object { $_.CommandLine -match '(?i)-m\s+mkdocs\s+serve\b' -and $_.CreationDate -ge $consoleStartedAt })
            foreach ($child in $children) { Stop-VerifiedProcess $child }
        } catch {
            $cleanupFailed = $true
            Write-Warning "无法清理博客子进程：$_"
        }
        $consoleProcess.Refresh()
        if (-not $consoleProcess.HasExited) {
            try {
                Stop-Process -Id $consoleProcess.Id -Force -ErrorAction Stop
                if (-not $consoleProcess.WaitForExit(10000)) { throw "等待控制台退出超时。" }
            } catch {
                $cleanupFailed = $true
                Write-Warning "无法关闭本次控制台进程：$_"
            }
        }
        if ($cleanupFailed) {
            Write-Warning "部分服务未确认关闭，请根据上方错误检查进程。"
        } else {
            Write-Host "本次控制台与博客服务已停止。" -ForegroundColor DarkGray
        }
    }
}
