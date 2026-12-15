# Windows 漏跑兜底

在 GitHub Actions 开启后，于当前用户的 PowerShell 运行 `./Install-Fallback.ps1`。
安装位置为 `%LOCALAPPDATA%\ZoteroArxivDaily`，任务名为 `ZoteroArxivDaily-Fallback`。

电脑登录两分钟后检查，在线且已登录时每小时检查一次（北京时间每小时 17 分）。
北京时间 08:00 至次日 08:00 为同一个日报窗口，给主定时器 17 分钟启动时间。
有 SMTP 接受凭证、当天成功任务或排队/运行中的日报时跳过；缺少时才触发仓库 `main.yml`。
响应丢失时至少等待 90 分钟，每个日报窗口最多由本机触发三次；断网、休眠后恢复时重新检查。

计算和发信都在 GitHub。检查器复用当前用户的 GitHub CLI 登录，不复制 API Key、SMTP 授权码或 GitHub Token；无需保存 Windows 密码，也不需要 Codex 一直运行。
`status.json` 保存最近检查结果，`fallback.log` 保存检查记录，超过 1 MiB 时保留上一份日志。
手动只读检查：`& "$env:LOCALAPPDATA\ZoteroArxivDaily\Check-Daily.ps1" -DryRun`。
验证决策逻辑：`./Test-Fallback.ps1`。

本机无法绕过 GitHub 对 fork 的停用。若结果为 `actions_disabled`，打开仓库 Actions 页面重新启用，下一次检查会继续。
电脑关机、未登录或断网时，本机无法兜底；GitHub 的三个云端计划仍会独立运行。
暂停或卸载：在任务计划程序中禁用或删除上述任务；安装目录可随后删除。
