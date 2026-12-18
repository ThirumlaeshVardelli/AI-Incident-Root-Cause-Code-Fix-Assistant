$ErrorActionPreference = 'Stop'
$root = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$runner = Get-ScheduledTask -TaskName 'Tracepoint-Final1'
if ($runner.Actions.WorkingDirectory -ne $root -or $runner.Actions.Arguments -notmatch 'evaluation\.compare --follow') {
    throw 'Check Tracepoint-Final1 working directory and action'
}
$name = 'Tracepoint-Final1-Supervisor'
$action = New-ScheduledTaskAction -Execute "$env:SystemRoot\System32\WindowsPowerShell\v1.0\powershell.exe" -WorkingDirectory $root -Argument '-NoProfile -NonInteractive -WindowStyle Hidden -Command "& .\.venv\Scripts\python.exe -m evaluation.supervise; exit $LASTEXITCODE"'
$trigger = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(5) -RepetitionInterval (New-TimeSpan -Minutes 5)
$user = [Security.Principal.WindowsIdentity]::GetCurrent().Name
$principal = New-ScheduledTaskPrincipal -UserId $user -LogonType Interactive -RunLevel Limited
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -ExecutionTimeLimit (New-TimeSpan -Minutes 30) -MultipleInstances IgnoreNew -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
Register-ScheduledTask -TaskName $name -Action $action -Principal $principal -Settings $settings -Trigger $trigger | Out-Null
Start-ScheduledTask -TaskName $name
Get-ScheduledTask -TaskName $name | Select-Object TaskName, State
