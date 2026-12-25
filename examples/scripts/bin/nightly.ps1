[Console]::OutputEncoding = $OutputEncoding = [Text.UTF8Encoding]::new()
Set-Location "$HOME/project"
New-Item -ItemType Directory -Force reports | Out-Null

$text = kt run @kt-biome/creatures/general --no-session --task-timeout 1800 `
  --task "Write a report: what was committed since yesterday, and what is unfinished." `
  2> reports/nightly.log
if ($LASTEXITCODE) { exit $LASTEXITCODE }
$text | Set-Content -Encoding utf8 "reports/$(Get-Date -Format yyyy-MM-dd).md"
