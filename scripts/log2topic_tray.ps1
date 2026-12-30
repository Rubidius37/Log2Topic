[CmdletBinding()]
param(
    [switch]$ValidateOnly
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing

$vaultRoot = [IO.Path]::GetFullPath((Split-Path -Parent $PSScriptRoot))
$runtimeDir = Join-Path $PSScriptRoot ".runtime"
$configPath = Join-Path $runtimeDir "tray_settings.json"
$configurationScript = Join-Path $PSScriptRoot "configure_automation.ps1"
$iconPath = Join-Path $vaultRoot "assets\log2topic.ico"
$requiredLaunchers = @(
    "run_local.bat",
    "run_classification_review_dashboard.bat",
    "run_notion_daily_sync.bat",
    "run_notion_sync.bat",
    "run_local_rebuild.bat"
)
$dayDefinitions = @(
    [PSCustomObject]@{ Value = "Monday"; Label = "월" },
    [PSCustomObject]@{ Value = "Tuesday"; Label = "화" },
    [PSCustomObject]@{ Value = "Wednesday"; Label = "수" },
    [PSCustomObject]@{ Value = "Thursday"; Label = "목" },
    [PSCustomObject]@{ Value = "Friday"; Label = "금" },
    [PSCustomObject]@{ Value = "Saturday"; Label = "토" },
    [PSCustomObject]@{ Value = "Sunday"; Label = "일" }
)

trap {
    try {
        New-Item -ItemType Directory -Path $runtimeDir -Force | Out-Null
        $errorPath = Join-Path $runtimeDir "tray_error.log"
        $errorText = ($_ | Out-String) + [Environment]::NewLine
        [IO.File]::WriteAllText($errorPath, $errorText, (New-Object Text.UTF8Encoding($false)))
        [Windows.Forms.MessageBox]::Show(
            "Log2Topic 트레이를 실행하지 못했습니다.`n`n$errorPath",
            "Log2Topic 실행 오류",
            [Windows.Forms.MessageBoxButtons]::OK,
            [Windows.Forms.MessageBoxIcon]::Error
        ) | Out-Null
    }
    catch {
    }
    exit 1
}

foreach ($launcher in $requiredLaunchers) {
    $launcherPath = Join-Path $PSScriptRoot $launcher
    if (-not (Test-Path -LiteralPath $launcherPath -PathType Leaf)) {
        throw "Required launcher was not found: $launcherPath"
    }
}
if (-not (Test-Path -LiteralPath $configurationScript -PathType Leaf)) {
    throw "Automation configuration script was not found: $configurationScript"
}
if ($ValidateOnly) {
    Write-Host "Log2Topic tray files are valid."
    return
}

function Get-DefaultSettings {
    return [PSCustomObject]@{
        version = 2
        start_at_logon = $false
        schedule_mode = "Off"
        external_service = "Notion"
        schedule_time = "02:30"
        schedule_days = @("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
        run_missed = $true
        ui_language = "Auto"
        prune_backups = $false
        backup_retention_count = 100
        workspace_path = ""
    }
}

function Get-TraySettings {
    $defaults = Get-DefaultSettings
    if (-not (Test-Path -LiteralPath $configPath -PathType Leaf)) {
        return $defaults
    }

    try {
        $saved = Get-Content -LiteralPath $configPath -Raw -Encoding UTF8 | ConvertFrom-Json
        foreach ($propertyName in @("start_at_logon", "schedule_mode", "external_service", "schedule_time", "schedule_days", "run_missed", "ui_language", "prune_backups", "backup_retention_count", "workspace_path")) {
            if ($null -ne $saved.PSObject.Properties[$propertyName]) {
                $defaults.$propertyName = $saved.$propertyName
            }
        }
        if ($defaults.schedule_mode -eq "Notion") {
            $defaults.schedule_mode = "External"
            $defaults.external_service = "Notion"
        }
        return $defaults
    }
    catch {
        [Windows.Forms.MessageBox]::Show(
            "자동 실행 설정 파일을 읽을 수 없습니다. 기본값으로 열겠습니다.`n`n$($_.Exception.Message)",
            "Log2Topic 설정 경고",
            [Windows.Forms.MessageBoxButtons]::OK,
            [Windows.Forms.MessageBoxIcon]::Warning
        ) | Out-Null
        return $defaults
    }
}

function Get-WorkspaceRoot {
    $selected = $env:LOG2TOPIC_WORKSPACE
    if ([string]::IsNullOrWhiteSpace($selected)) {
        $selected = [string](Get-TraySettings).workspace_path
    }
    if (-not [string]::IsNullOrWhiteSpace($selected)) {
        $selected = $selected.Trim()
        if ($selected -eq "~") {
            $selected = [Environment]::GetFolderPath("UserProfile")
        }
        elseif ($selected.StartsWith("~/") -or $selected.StartsWith("~\")) {
            $selected = Join-Path ([Environment]::GetFolderPath("UserProfile")) $selected.Substring(2)
        }
        return [IO.Path]::GetFullPath($selected)
    }
    $bundled = Join-Path $vaultRoot "Workspace"
    if (Test-Path -LiteralPath (Join-Path $bundled "Classification_Rules.md") -PathType Leaf) {
        return $bundled
    }
    return $vaultRoot
}

function Get-WorkspaceStateDirectory {
    $workspace = [IO.Path]::GetFullPath((Get-WorkspaceRoot)).TrimEnd('\', '/')
    $bundled = [IO.Path]::GetFullPath((Join-Path $vaultRoot "Workspace")).TrimEnd('\', '/')
    $application = [IO.Path]::GetFullPath($vaultRoot).TrimEnd('\', '/')
    if ([string]::Equals($workspace, $bundled, [StringComparison]::OrdinalIgnoreCase)) {
        return $PSScriptRoot
    }
    if ([string]::Equals($workspace, $application, [StringComparison]::OrdinalIgnoreCase)) {
        if (Test-Path -LiteralPath (Join-Path $bundled "Classification_Rules.md") -PathType Leaf) {
            return (Join-Path $PSScriptRoot "root-workspace")
        }
        return $PSScriptRoot
    }
    return (Join-Path $workspace "scripts")
}

function Test-UseKoreanUi {
    $requested = $env:LOG2TOPIC_LANGUAGE
    if ([string]::IsNullOrWhiteSpace($requested)) {
        $requested = "Auto"
    }
    if ($requested -ieq "Auto" -and (Test-Path -LiteralPath $configPath -PathType Leaf)) {
        try {
            $saved = Get-Content -LiteralPath $configPath -Raw | ConvertFrom-Json
            if ($null -ne $saved.PSObject.Properties["ui_language"] -and $saved.ui_language) {
                $requested = [string]$saved.ui_language
            }
        }
        catch {
        }
    }
    if ($requested -ieq "ko") { return $true }
    if ($requested -ieq "en") { return $false }
    return ([Globalization.CultureInfo]::CurrentUICulture.TwoLetterISOLanguageName -ieq "ko")
}

$script:useKoreanUi = Test-UseKoreanUi
function Get-UiText {
    param([string]$English, [string]$Korean)
    if ($script:useKoreanUi) { return $Korean }
    return $English
}

function Show-Notification {
    param(
        [string]$Title,
        [string]$Message,
        [Windows.Forms.ToolTipIcon]$Icon = [Windows.Forms.ToolTipIcon]::Info
    )

    $script:notifyIcon.BalloonTipTitle = $Title
    $script:notifyIcon.BalloonTipText = $Message
    $script:notifyIcon.BalloonTipIcon = $Icon
    $script:notifyIcon.ShowBalloonTip(3500)
}

$script:classificationJobs = New-Object Collections.ArrayList

function Update-ClassificationJobs {
    foreach ($job in $script:classificationJobs.ToArray()) {
        if (-not $job.Process.HasExited) { continue }
        $script:classificationJobs.Remove($job)
        try {
            if ($job.Process.ExitCode -eq 0) { continue }
            $message = if ($job.Review) {
                Get-UiText "Could not open classification review. Check classification_review_dashboard.log." "분류 검토 대시보드를 열 수 없습니다. classification_review_dashboard.log를 확인하세요."
            } else {
                Get-UiText "Local update failed. Check run logs." "로컬 문서 갱신에 실패했습니다. 실행 로그를 확인하세요."
            }
            try {
                if ([IO.File]::Exists($job.Result)) {
                    $detail = [IO.File]::ReadAllText($job.Result)
                    if ($detail.StartsWith("Classification_Rules.md")) { $message = $detail }
                }
            } catch { }
            Show-Notification -Title "Log2Topic" -Message $message -Icon Error
        } finally {
            $job.Process.Dispose()
            try { [IO.File]::Delete($job.Result) } catch { }
        }
    }
    if ($script:classificationJobs.Count -eq 0) { $script:classificationTimer.Stop() }
}

function Start-InternalBatch {
    param(
        [Parameter(Mandatory = $true)][string]$Filename,
        [string]$Arguments = "",
        [switch]$Hidden
    )

    $batchPath = Join-Path $PSScriptRoot $Filename
    $commandLine = if ([string]::IsNullOrWhiteSpace($Arguments)) {
        "`"`"$batchPath`"`""
    }
    else {
        "`"`"$batchPath`" $Arguments`""
    }
    if ($Filename -in @("run_local.bat", "run_classification_review_dashboard.bat")) {
        $request = (Get-UiText "en-" "ko-") + [Guid]::NewGuid().ToString("N")
        $info = New-Object Diagnostics.ProcessStartInfo
        $info.FileName = $env:ComSpec
        $info.Arguments = "/d /c $commandLine"
        $info.WorkingDirectory = $vaultRoot
        $info.UseShellExecute = $false
        $info.CreateNoWindow = [bool]$Hidden
        $info.EnvironmentVariables["LOG2TOPIC_TRAY_REQUEST"] = $request
        $info.EnvironmentVariables["TEMP"] = [IO.Path]::GetTempPath()
        try {
            $process = [Diagnostics.Process]::Start($info)
        } catch {
            Show-Notification -Title "Log2Topic" -Message (Get-UiText "Could not start classification." "분류 작업을 시작할 수 없습니다.") -Icon Error
            return
        }
        [void]$script:classificationJobs.Add([PSCustomObject]@{
            Process = $process
            Review = $Filename -eq "run_classification_review_dashboard.bat"
            Result = Join-Path ([IO.Path]::GetTempPath()) "Log2Topic-$request.txt"
        })
        $script:classificationTimer.Start()
    }
    elseif ($Hidden) {
        Start-Process -FilePath $env:ComSpec -ArgumentList "/d /c $commandLine" -WorkingDirectory $vaultRoot -WindowStyle Hidden | Out-Null
    }
    else {
        Start-Process -FilePath $env:ComSpec -ArgumentList "/d /c $commandLine" -WorkingDirectory $vaultRoot | Out-Null
    }
}

function Open-PathInExplorer {
    param([Parameter(Mandatory = $true)][string]$Path)

    if (-not (Test-Path -LiteralPath $Path)) {
        New-Item -ItemType Directory -Path $Path -Force | Out-Null
    }
    Start-Process -FilePath "explorer.exe" -ArgumentList "`"$Path`"" | Out-Null
}

function Get-ScheduleSummary {
    param($Settings)

    switch ($Settings.schedule_mode) {
        "Local" {
            return (Get-UiText "Automatic update: local $($Settings.schedule_time)" "자동 동기화: 로컬 갱신 $($Settings.schedule_time)")
        }
        "External" {
            return (Get-UiText "Automatic update: external service ($($Settings.external_service)) $($Settings.schedule_time)" "자동 동기화: 외부 서비스 ($($Settings.external_service)) $($Settings.schedule_time)")
        }
        "ExternalOriginals" {
            return (Get-UiText "Automatic update: original logs only ($($Settings.external_service)) $($Settings.schedule_time)" "자동 동기화: 원본 일지만 ($($Settings.external_service)) $($Settings.schedule_time)")
        }
        default {
            return (Get-UiText "Automatic update: off" "자동 동기화: 사용 안 함")
        }
    }
}

function Show-SettingsDialog {
    $settings = Get-TraySettings
    $form = New-Object Windows.Forms.Form
    $form.Text = "Log2Topic 설정"
    $form.StartPosition = "CenterScreen"
    $form.FormBorderStyle = "FixedDialog"
    $form.MaximizeBox = $false
    $form.MinimizeBox = $false
    $form.ClientSize = New-Object Drawing.Size(420, 405)
    $form.Font = New-Object Drawing.Font("Segoe UI", 9)

    $intro = New-Object Windows.Forms.Label
    $intro.Location = New-Object Drawing.Point(20, 18)
    $intro.Size = New-Object Drawing.Size(380, 42)
    $intro.Text = "트레이 자동 실행과 정기 갱신 시간을 설정합니다.`n외부 서비스는 해당 서비스의 연동 설정이 완료된 경우에만 선택하세요."
    $form.Controls.Add($intro)

    $startupCheck = New-Object Windows.Forms.CheckBox
    $startupCheck.Location = New-Object Drawing.Point(20, 70)
    $startupCheck.Size = New-Object Drawing.Size(330, 24)
    $startupCheck.Text = "Windows 로그인 시 Log2Topic 트레이 자동 실행"
    $startupCheck.Checked = [bool]$settings.start_at_logon
    $form.Controls.Add($startupCheck)

    $modeLabel = New-Object Windows.Forms.Label
    $modeLabel.Location = New-Object Drawing.Point(20, 112)
    $modeLabel.Size = New-Object Drawing.Size(110, 22)
    $modeLabel.Text = "자동 작업"
    $form.Controls.Add($modeLabel)

    $modeCombo = New-Object Windows.Forms.ComboBox
    $modeCombo.Location = New-Object Drawing.Point(135, 108)
    $modeCombo.Size = New-Object Drawing.Size(245, 24)
    $modeCombo.DropDownStyle = "DropDownList"
    [void]$modeCombo.Items.Add("사용 안 함")
    [void]$modeCombo.Items.Add("로컬 문서 갱신")
    [void]$modeCombo.Items.Add("로컬 갱신 후 외부 서비스 동기화")
    [void]$modeCombo.Items.Add("원본 일지만 외부 서비스 동기화")
    $modeCombo.SelectedIndex = switch ($settings.schedule_mode) {
        "Local" { 1 }
        "External" { 2 }
        "Notion" { 2 }
        "ExternalOriginals" { 3 }
        default { 0 }
    }
    $form.Controls.Add($modeCombo)

    $timeLabel = New-Object Windows.Forms.Label
    $serviceLabel = New-Object Windows.Forms.Label
    $serviceLabel.Location = New-Object Drawing.Point(20, 153)
    $serviceLabel.Size = New-Object Drawing.Size(110, 22)
    $serviceLabel.Text = "외부 서비스"
    $form.Controls.Add($serviceLabel)

    $serviceCombo = New-Object Windows.Forms.ComboBox
    $serviceCombo.Location = New-Object Drawing.Point(135, 149)
    $serviceCombo.Size = New-Object Drawing.Size(245, 24)
    $serviceCombo.DropDownStyle = "DropDownList"
    [void]$serviceCombo.Items.Add("Notion")
    $serviceCombo.SelectedIndex = 0
    $form.Controls.Add($serviceCombo)

    $timeLabel.Location = New-Object Drawing.Point(20, 194)
    $timeLabel.Size = New-Object Drawing.Size(110, 22)
    $timeLabel.Text = "실행 시간"
    $form.Controls.Add($timeLabel)

    $timePicker = New-Object Windows.Forms.DateTimePicker
    $timePicker.Location = New-Object Drawing.Point(135, 190)
    $timePicker.Size = New-Object Drawing.Size(100, 24)
    $timePicker.Format = "Custom"
    $timePicker.CustomFormat = "HH:mm"
    $timePicker.ShowUpDown = $true
    try {
        $parsedTime = [DateTime]::ParseExact([string]$settings.schedule_time, "HH:mm", [Globalization.CultureInfo]::InvariantCulture)
        $timePicker.Value = Get-Date -Hour $parsedTime.Hour -Minute $parsedTime.Minute -Second 0
    }
    catch {
        $timePicker.Value = Get-Date -Hour 2 -Minute 30 -Second 0
    }
    $form.Controls.Add($timePicker)

    $daysLabel = New-Object Windows.Forms.Label
    $daysLabel.Location = New-Object Drawing.Point(20, 235)
    $daysLabel.Size = New-Object Drawing.Size(110, 22)
    $daysLabel.Text = "실행 요일"
    $form.Controls.Add($daysLabel)

    $daysList = New-Object Windows.Forms.CheckedListBox
    $daysList.Location = New-Object Drawing.Point(135, 231)
    $daysList.Size = New-Object Drawing.Size(245, 60)
    $daysList.MultiColumn = $true
    $daysList.ColumnWidth = 48
    $daysList.CheckOnClick = $true
    $selectedDays = @($settings.schedule_days)
    for ($index = 0; $index -lt $dayDefinitions.Count; $index++) {
        [void]$daysList.Items.Add($dayDefinitions[$index].Label)
        $daysList.SetItemChecked($index, $dayDefinitions[$index].Value -in $selectedDays)
    }
    $form.Controls.Add($daysList)

    $missedCheck = New-Object Windows.Forms.CheckBox
    $missedCheck.Location = New-Object Drawing.Point(20, 311)
    $missedCheck.Size = New-Object Drawing.Size(360, 24)
    $missedCheck.Text = "예약 시간에 PC가 꺼져 있었다면 다음 기회에 실행"
    $missedCheck.Checked = [bool]$settings.run_missed
    $form.Controls.Add($missedCheck)

    $saveButton = New-Object Windows.Forms.Button
    $saveButton.Location = New-Object Drawing.Point(224, 358)
    $saveButton.Size = New-Object Drawing.Size(76, 30)
    $saveButton.Text = "저장"
    $saveButton.DialogResult = [Windows.Forms.DialogResult]::None
    $form.Controls.Add($saveButton)

    $cancelButton = New-Object Windows.Forms.Button
    $cancelButton.Location = New-Object Drawing.Point(308, 358)
    $cancelButton.Size = New-Object Drawing.Size(76, 30)
    $cancelButton.Text = "취소"
    $cancelButton.DialogResult = [Windows.Forms.DialogResult]::Cancel
    $form.CancelButton = $cancelButton
    $form.Controls.Add($cancelButton)

    $updateEnabledState = {
        $enabled = $modeCombo.SelectedIndex -ne 0
        $serviceCombo.Enabled = ($modeCombo.SelectedIndex -eq 2 -or $modeCombo.SelectedIndex -eq 3)
        $timePicker.Enabled = $enabled
        $daysList.Enabled = $enabled
        $missedCheck.Enabled = $enabled
    }
    $modeCombo.Add_SelectedIndexChanged($updateEnabledState)
    & $updateEnabledState

    $saveButton.Add_Click({
        $mode = switch ($modeCombo.SelectedIndex) {
            1 { "Local" }
            2 { "External" }
            3 { "ExternalOriginals" }
            default { "Off" }
        }
        $chosenDays = @()
        for ($index = 0; $index -lt $dayDefinitions.Count; $index++) {
            if ($daysList.GetItemChecked($index)) {
                $chosenDays += $dayDefinitions[$index].Value
            }
        }
        if ($mode -ne "Off" -and $chosenDays.Count -eq 0) {
            [Windows.Forms.MessageBox]::Show(
                "자동 작업을 사용할 때는 실행 요일을 하나 이상 선택하세요.",
                "Log2Topic 설정",
                [Windows.Forms.MessageBoxButtons]::OK,
                [Windows.Forms.MessageBoxIcon]::Information
            ) | Out-Null
            return
        }
        if ($chosenDays.Count -eq 0) {
            $chosenDays = @($dayDefinitions | ForEach-Object { $_.Value })
        }

        try {
            & $configurationScript `
                -Mode $mode `
                -Service "Notion" `
                -Time $timePicker.Value.ToString("HH:mm") `
                -Days $chosenDays `
                -EnableStartup:$startupCheck.Checked `
                -RunMissed:$missedCheck.Checked
            $form.DialogResult = [Windows.Forms.DialogResult]::OK
            $form.Close()
        }
        catch {
            [Windows.Forms.MessageBox]::Show(
                "설정을 저장하지 못했습니다.`n`n$($_.Exception.Message)",
                "Log2Topic 설정 오류",
                [Windows.Forms.MessageBoxButtons]::OK,
                [Windows.Forms.MessageBoxIcon]::Error
            ) | Out-Null
        }
    })

    $result = $form.ShowDialog()
    $form.Dispose()
    if ($result -eq [Windows.Forms.DialogResult]::OK) {
        $script:currentSettings = Get-TraySettings
        $script:scheduleMenuItem.Text = Get-ScheduleSummary -Settings $script:currentSettings
        Show-Notification -Title "Log2Topic" -Message "자동 실행 설정을 저장했습니다."
    }
}

$hashProvider = [Security.Cryptography.SHA256]::Create()
try {
    $rootBytes = [Text.Encoding]::UTF8.GetBytes($vaultRoot.ToLowerInvariant())
    $rootHash = ([BitConverter]::ToString($hashProvider.ComputeHash($rootBytes))).Replace("-", "").Substring(0, 16)
}
finally {
    $hashProvider.Dispose()
}
$createdNew = $false
$mutex = New-Object Threading.Mutex($true, "Local\Log2TopicTray_$rootHash", [ref]$createdNew)
if (-not $createdNew) {
    $mutex.Dispose()
    return
}

$firstRun = -not (Test-Path -LiteralPath $configPath -PathType Leaf)
$script:currentSettings = Get-TraySettings
$script:notifyIcon = New-Object Windows.Forms.NotifyIcon
$script:customIcon = $null
if (Test-Path -LiteralPath $iconPath -PathType Leaf) {
    $script:customIcon = New-Object Drawing.Icon($iconPath)
    $script:notifyIcon.Icon = $script:customIcon
}
else {
    $script:notifyIcon.Icon = [Drawing.SystemIcons]::Application
}
$script:notifyIcon.Text = "Log2Topic"
$script:notifyIcon.Visible = $true

$contextMenu = New-Object Windows.Forms.ContextMenuStrip
$localItem = $contextMenu.Items.Add((Get-UiText "Update local documents" "로컬 문서 갱신"))
$reviewItem = $contextMenu.Items.Add((Get-UiText "Open classification review" "분류 검토 대시보드 열기"))
[void]$contextMenu.Items.Add((New-Object Windows.Forms.ToolStripSeparator))
$externalServicesItem = $contextMenu.Items.Add("외부 서비스")
$externalServicesItem.Text = Get-UiText "External services" "외부 서비스"
$notionItem = $externalServicesItem.DropDownItems.Add("Notion")
$dailyNotionItem = $notionItem.DropDownItems.Add((Get-UiText "Sync recent logs" "최근 일지 동기화"))
$allDailyNotionItem = $notionItem.DropDownItems.Add((Get-UiText "Sync original logs only" "원본 일지만 동기화"))
$fullNotionItem = $notionItem.DropDownItems.Add((Get-UiText "Full sync" "전체 동기화"))
[void]$contextMenu.Items.Add((New-Object Windows.Forms.ToolStripSeparator))
$openWorkspaceItem = $contextMenu.Items.Add((Get-UiText "Open workspace" "작업 폴더 열기"))
$openLogsItem = $contextMenu.Items.Add((Get-UiText "Open run logs" "실행 로그 열기"))
[void]$contextMenu.Items.Add((New-Object Windows.Forms.ToolStripSeparator))
$script:scheduleMenuItem = $contextMenu.Items.Add((Get-ScheduleSummary -Settings $script:currentSettings))
$settingsItem = $contextMenu.Items.Add((Get-UiText "Automation and sync settings..." "자동 실행 및 동기화 설정..."))
[void]$contextMenu.Items.Add((New-Object Windows.Forms.ToolStripSeparator))
$exitItem = $contextMenu.Items.Add((Get-UiText "Exit" "종료"))

$script:classificationTimer = New-Object Windows.Forms.Timer
$script:classificationTimer.Interval = 500
$script:classificationTimer.Add_Tick({ Update-ClassificationJobs })
$localItem.Add_Click({
    Show-Notification -Title "Log2Topic" -Message (Get-UiText "Updating local documents." "로컬 문서 갱신을 시작했습니다.")
    Start-InternalBatch -Filename "run_local.bat" -Arguments "--nopause"
})
$reviewItem.Add_Click({
    Show-Notification -Title "Log2Topic" -Message (Get-UiText "Opening classification review." "분류 검토 대시보드를 여는 중입니다.")
    Start-InternalBatch -Filename "run_classification_review_dashboard.bat" -Arguments "--nopause" -Hidden
})
$dailyNotionItem.Add_Click({
    Start-InternalBatch -Filename "run_notion_daily_sync.bat"
    Show-Notification -Title "Log2Topic" -Message (Get-UiText "Syncing recent logs to Notion." "최근 일지 Notion 동기화를 시작했습니다.")
})
$allDailyNotionItem.Add_Click({
    Start-InternalBatch -Filename "run_notion_daily_sync.bat" -Arguments "--all-daily"
    Show-Notification -Title "Log2Topic" -Message (Get-UiText "Syncing all original logs to Notion." "원본 일지 전체 Notion 동기화를 시작했습니다.")
})
$fullNotionItem.Add_Click({
    Start-InternalBatch -Filename "run_notion_sync.bat"
    Show-Notification -Title "Log2Topic" -Message (Get-UiText "Starting full Notion sync." "전체 Notion 동기화를 시작했습니다.")
})
$openWorkspaceItem.Add_Click({ Open-PathInExplorer -Path (Get-WorkspaceRoot) })
$openLogsItem.Add_Click({ Open-PathInExplorer -Path (Join-Path (Get-WorkspaceStateDirectory) "reports") })
$script:scheduleMenuItem.Enabled = $false
$settingsItem.Add_Click({ Show-SettingsDialog })
$script:notifyIcon.Add_DoubleClick({ Open-PathInExplorer -Path (Get-WorkspaceRoot) })
$exitItem.Add_Click({ [Windows.Forms.Application]::ExitThread() })
$script:notifyIcon.ContextMenuStrip = $contextMenu

try {
    Show-Notification -Title "Log2Topic" -Message (Get-UiText "Log2Topic is available from the system tray." "트레이에서 실행 기능과 자동 동기화 설정을 사용할 수 있습니다.")
    $firstRunTimer = $null
    if ($firstRun) {
        $firstRunTimer = New-Object Windows.Forms.Timer
        $firstRunTimer.Interval = 500
        $firstRunTimer.Add_Tick({
            $firstRunTimer.Stop()
            Show-SettingsDialog
        })
        $firstRunTimer.Start()
    }
    [Windows.Forms.Application]::Run()
}
finally {
    if ($null -ne $firstRunTimer) {
        $firstRunTimer.Dispose()
    }
    $script:classificationTimer.Dispose()
    foreach ($job in $script:classificationJobs) { $job.Process.Dispose() }
    $script:notifyIcon.Visible = $false
    $contextMenu.Dispose()
    $script:notifyIcon.Dispose()
    if ($null -ne $script:customIcon) {
        $script:customIcon.Dispose()
    }
    if ($createdNew) {
        $mutex.ReleaseMutex()
    }
    $mutex.Dispose()
}
