[Console]::OutputEncoding = $OutputEncoding = [Text.UTF8Encoding]::new()
New-Item -ItemType Directory -Force de | Out-Null

foreach ($note in Get-ChildItem notes/*.md) {
  if (Test-Path "de/$($note.Name)") { continue }
  $text = kt run @kt-biome/creatures/general --no-session `
    --task "Translate this into German. Answer with the translation only." `
    --task-file $note.FullName
  if ($LASTEXITCODE -eq 0) { $text | Set-Content -Encoding utf8 "de/$($note.Name)" }
}
