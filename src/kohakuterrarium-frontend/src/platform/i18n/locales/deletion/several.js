/** What is said when several sessions are deleted in one go, in every supported locale. */
export default {
  en: {
    "sessionDelete.several.ask": "Delete these {n} sessions?",
    "sessionDelete.several.more": "and {n} more",
    "sessionDelete.several.running": ({ n }) =>
      n === 1
        ? "One of them is running and is stopped first."
        : `${n} of them are running and are stopped first.`,
    "sessionDelete.several.joined": "The sessions that were joined into them go too ({n}).",
    "sessionDelete.several.files":
      "Also delete their pictures, videos and other files ({n}, {size})",
    "sessionDelete.several.filesAway":
      "Also delete the pictures, videos and other files they may have on {machine}",
    "sessionDelete.several.filesAndDesks":
      "Also delete their pictures, videos and other files ({n}, {size}) and their creatures' desktops ({desks})",
    "sessionDelete.several.desks": "Also delete their creatures' desktops ({n})",
    "sessionDelete.several.shared":
      "Sessions that stay may show pictures and videos of some of these. Those files stay on the disk.",
    "sessionDelete.several.pearls": "The pearls in them go too ({n}). A fork keeps its own.",
    "sessionDelete.several.machine": "The copies on {machine} are deleted too.",
    "sessionDelete.several.machineAway":
      "{machine} is away: the copies there are deleted once it is back.",
    "sessionDelete.several.machineWaits":
      "The copies on {machine} are deleted the next time it connects",
    "sessionDelete.several.deleted": "Sessions deleted: {n}",
    "sessionDelete.several.kept": "files stay on the disk",
    "sessionDelete.several.desksLeft": "a desktop could not be deleted and stays in the settings",
    "sessionDelete.several.failed": "Not deleted: {names}. {message}",
  },
  "zh-TW": {
    "sessionDelete.several.ask": "要刪除這 {n} 個工作階段嗎？",
    "sessionDelete.several.more": "還有 {n} 個",
    "sessionDelete.several.running": "其中 {n} 個正在執行，會先停下來。",
    "sessionDelete.several.joined": "併入它們的 {n} 個工作階段也會一起刪除。",
    "sessionDelete.several.files": "一併刪除它們的圖片、影片與其他檔案（{n} 個，{size}）",
    "sessionDelete.several.filesAway": "一併刪除它們在 {machine} 上可能有的圖片、影片與其他檔案",
    "sessionDelete.several.filesAndDesks":
      "一併刪除它們的圖片、影片與其他檔案（{n} 個，{size}），以及其中生物的桌面（{desks} 個）",
    "sessionDelete.several.desks": "一併刪除其中生物的桌面（{n} 個）",
    "sessionDelete.several.shared":
      "留下來的工作階段可能還會顯示其中一些圖片與影片，那些檔案會留在磁碟上。",
    "sessionDelete.several.pearls":
      "裡面的 {n} 顆珍珠會一起刪除。分支出去的工作階段保有自己的珍珠。",
    "sessionDelete.several.machine": "{machine} 上的副本也會刪除。",
    "sessionDelete.several.machineAway": "{machine} 不在線：那裡的副本會在它回來後刪除。",
    "sessionDelete.several.machineWaits": "{machine} 上的副本會在它下次連線時刪除",
    "sessionDelete.several.deleted": "已刪除 {n} 個工作階段",
    "sessionDelete.several.kept": "檔案留在磁碟上",
    "sessionDelete.several.desksLeft": "有桌面沒刪掉，仍列在設定裡",
    "sessionDelete.several.failed": "沒有刪除：{names}。{message}",
  },
  "zh-CN": {
    "sessionDelete.several.ask": "要删除这 {n} 个会话吗？",
    "sessionDelete.several.more": "还有 {n} 个",
    "sessionDelete.several.running": "其中 {n} 个正在运行，会先停下来。",
    "sessionDelete.several.joined": "并入它们的 {n} 个会话也会一起删除。",
    "sessionDelete.several.files": "同时删除它们的图片、视频和其他文件（{n} 个，{size}）",
    "sessionDelete.several.filesAway": "同时删除它们在 {machine} 上可能有的图片、视频和其他文件",
    "sessionDelete.several.filesAndDesks":
      "同时删除它们的图片、视频和其他文件（{n} 个，{size}），以及其中生物的桌面（{desks} 个）",
    "sessionDelete.several.desks": "同时删除其中生物的桌面（{n} 个）",
    "sessionDelete.several.shared":
      "留下来的会话可能还会显示其中一些图片和视频，那些文件会留在磁盘上。",
    "sessionDelete.several.pearls": "里面的 {n} 颗珍珠会一起删除。分支出去的会话保有自己的珍珠。",
    "sessionDelete.several.machine": "{machine} 上的副本也会删除。",
    "sessionDelete.several.machineAway": "{machine} 不在线：那里的副本会在它回来后删除。",
    "sessionDelete.several.machineWaits": "{machine} 上的副本会在它下次连接时删除",
    "sessionDelete.several.deleted": "已删除 {n} 个会话",
    "sessionDelete.several.kept": "文件留在磁盘上",
    "sessionDelete.several.desksLeft": "有桌面没删掉，仍列在设置里",
    "sessionDelete.several.failed": "没有删除：{names}。{message}",
  },
  ja: {
    "sessionDelete.several.ask": "この {n} 件のセッションを削除しますか？",
    "sessionDelete.several.more": "ほか {n} 件",
    "sessionDelete.several.running": "そのうち {n} 件は実行中のため、先に停止します。",
    "sessionDelete.several.joined": "これらにまとめたセッション {n} 件も一緒に削除されます。",
    "sessionDelete.several.files": "画像、動画、その他のファイルも削除する（{n} 件、{size}）",
    "sessionDelete.several.filesAway":
      "{machine} にあるかもしれない画像、動画、その他のファイルも削除する",
    "sessionDelete.several.filesAndDesks":
      "画像、動画、その他のファイル（{n} 件、{size}）と、クリーチャーのデスクトップ（{desks} 件）も削除する",
    "sessionDelete.several.desks": "クリーチャーのデスクトップも削除する（{n} 件）",
    "sessionDelete.several.shared":
      "残るセッションが一部の画像や動画を表示する可能性があるため、それらのファイルはディスクに残ります。",
    "sessionDelete.several.pearls":
      "中にあるパール {n} 個も一緒に削除されます。分岐したセッションのパールは残ります。",
    "sessionDelete.several.machine": "{machine} にあるコピーも削除されます。",
    "sessionDelete.several.machineAway":
      "{machine} は接続されていません。そこにあるコピーは、再び接続したときに削除されます。",
    "sessionDelete.several.machineWaits":
      "{machine} にあるコピーは、次に接続したときに削除されます",
    "sessionDelete.several.deleted": "{n} 件のセッションを削除しました",
    "sessionDelete.several.kept": "ファイルはディスクに残っています",
    "sessionDelete.several.desksLeft": "削除できなかったデスクトップは設定に残っています",
    "sessionDelete.several.failed": "削除できませんでした：{names}。{message}",
  },
  ko: {
    "sessionDelete.several.ask": "이 세션 {n}개를 삭제할까요?",
    "sessionDelete.several.more": "외 {n}개",
    "sessionDelete.several.running": "그중 {n}개는 실행 중이므로 먼저 중지합니다.",
    "sessionDelete.several.joined": "이 세션들에 합친 세션 {n}개도 함께 삭제됩니다.",
    "sessionDelete.several.files": "이미지, 동영상 및 기타 파일도 삭제 ({n}개, {size})",
    "sessionDelete.several.filesAway":
      "{machine}에 있을 수 있는 이미지, 동영상 및 기타 파일도 삭제",
    "sessionDelete.several.filesAndDesks":
      "이미지, 동영상 및 기타 파일도 삭제 ({n}개, {size}), 크리처의 데스크톱({desks}개) 포함",
    "sessionDelete.several.desks": "크리처의 데스크톱도 삭제 ({n}개)",
    "sessionDelete.several.shared":
      "남는 세션이 일부 이미지와 동영상을 표시할 수 있으므로 해당 파일은 디스크에 남습니다.",
    "sessionDelete.several.pearls":
      "안에 있는 진주 {n}개도 함께 삭제됩니다. 분기한 세션은 자신의 진주를 유지합니다.",
    "sessionDelete.several.machine": "{machine}에 있는 사본도 삭제됩니다.",
    "sessionDelete.several.machineAway":
      "{machine}이(가) 연결되어 있지 않습니다. 그곳의 사본은 다시 연결되면 삭제됩니다.",
    "sessionDelete.several.machineWaits": "{machine}에 있는 사본은 다음에 연결될 때 삭제됩니다",
    "sessionDelete.several.deleted": "세션 {n}개를 삭제했습니다",
    "sessionDelete.several.kept": "파일은 디스크에 남아 있습니다",
    "sessionDelete.several.desksLeft": "삭제하지 못한 데스크톱은 설정에 남아 있습니다",
    "sessionDelete.several.failed": "삭제하지 못함: {names}. {message}",
  },
  de: {
    "sessionDelete.several.ask": "Diese {n} Sitzungen löschen?",
    "sessionDelete.several.more": "und {n} weitere",
    "sessionDelete.several.running": ({ n }) =>
      n === 1
        ? "Eine davon läuft und wird zuerst beendet."
        : `${n} davon laufen und werden zuerst beendet.`,
    "sessionDelete.several.joined":
      "Die Sitzungen, die in ihnen aufgegangen sind, werden mit gelöscht ({n}).",
    "sessionDelete.several.files":
      "Auch ihre Bilder, Videos und anderen Dateien löschen ({n}, {size})",
    "sessionDelete.several.filesAway":
      "Auch Bilder, Videos und andere Dateien löschen, die sie vielleicht auf {machine} haben",
    "sessionDelete.several.filesAndDesks":
      "Auch ihre Bilder, Videos und anderen Dateien löschen ({n}, {size}) sowie die Desktops der Kreaturen ({desks})",
    "sessionDelete.several.desks": "Auch die Desktops der Kreaturen löschen ({n})",
    "sessionDelete.several.shared":
      "Sitzungen, die bleiben, zeigen vielleicht einige der Bilder und Videos. Diese Dateien bleiben auf der Festplatte.",
    "sessionDelete.several.pearls":
      "Die Perlen darin werden mit gelöscht ({n}). Eine abgezweigte Sitzung behält ihre eigenen.",
    "sessionDelete.several.machine": "Die Kopien auf {machine} werden auch gelöscht.",
    "sessionDelete.several.machineAway":
      "{machine} ist nicht verbunden: Die Kopien dort werden gelöscht, sobald die Maschine zurück ist.",
    "sessionDelete.several.machineWaits":
      "Die Kopien auf {machine} werden bei der nächsten Verbindung gelöscht",
    "sessionDelete.several.deleted": "Sitzungen gelöscht: {n}",
    "sessionDelete.several.kept": "Dateien bleiben auf der Festplatte",
    "sessionDelete.several.desksLeft":
      "ein Desktop konnte nicht gelöscht werden und steht noch in den Einstellungen",
    "sessionDelete.several.failed": "Nicht gelöscht: {names}. {message}",
  },
}
