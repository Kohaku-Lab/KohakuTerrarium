/** What is said when a session is deleted, in every supported locale. */
export default {
  en: {
    "sessionDelete.running": "It is running and is stopped first.",
    "sessionDelete.joined": ({ n }) =>
      n === 1
        ? "The session that was joined into it goes too:"
        : `The ${n} sessions that were joined into it go too:`,
    "sessionDelete.files": "Also delete its pictures, videos and other files ({n}, {size})",
    "sessionDelete.filesAway":
      "Also delete the pictures, videos and other files it may have on {machine}",
    "sessionDelete.filesAndDesks":
      "Also delete its pictures, videos and other files ({n}, {size}) and its creatures' desktops ({desks})",
    "sessionDelete.desks": "Also delete its creatures' desktops ({n})",
    "sessionDelete.desksLeft":
      "Session deleted; a desktop could not be deleted and stays in the settings",
    "sessionDelete.filesStay": "Otherwise they stay on the disk.",
    "sessionDelete.shared":
      "Another session may show its pictures and videos, so these files stay on the disk.",
    "sessionDelete.pearls": ({ n }) =>
      n === 1
        ? "Its pearl goes with the session. A fork keeps its own."
        : `Its ${n} pearls go with the session. A fork keeps its own.`,
    "sessionDelete.unsaved": "What you wrote in {titles} is not saved yet and goes too.",
    "sessionDelete.machine": "The copy on {machine} is deleted too.",
    "sessionDelete.machineNow": "The part on {machines} is deleted now.",
    "sessionDelete.machineAway": "{machine} is away: the copy there is deleted once it is back.",
    "sessionDelete.machineWaits": "The copy on {machine} is deleted the next time it connects",
    "sessionDelete.deletedKept": "Session deleted; its files stay on the disk",
  },
  "zh-TW": {
    "sessionDelete.running": "它正在執行，會先停下來。",
    "sessionDelete.joined": "併入它的 {n} 個工作階段也會一起刪除：",
    "sessionDelete.files": "一併刪除它的圖片、影片與其他檔案（{n} 個，{size}）",
    "sessionDelete.filesAway": "一併刪除它在 {machine} 上可能有的圖片、影片與其他檔案",
    "sessionDelete.filesAndDesks":
      "一併刪除它的圖片、影片與其他檔案（{n} 個，{size}），以及其中生物的桌面（{desks} 個）",
    "sessionDelete.desks": "一併刪除其中生物的桌面（{n} 個）",
    "sessionDelete.desksLeft": "工作階段已刪除，但有桌面沒刪掉，仍列在設定裡",
    "sessionDelete.filesStay": "不勾選的話，它們會留在磁碟上。",
    "sessionDelete.shared": "其他工作階段可能還會顯示它的圖片與影片，因此這些檔案會留在磁碟上。",
    "sessionDelete.pearls":
      "它的 {n} 顆珍珠會跟著工作階段一起刪除。分支出去的工作階段保有自己的珍珠。",
    "sessionDelete.unsaved": "你在 {titles} 寫的內容還沒儲存，也會一併刪除。",
    "sessionDelete.machine": "{machine} 上的副本也會刪除。",
    "sessionDelete.machineNow": "{machines} 上的部分現在就會刪除。",
    "sessionDelete.machineAway": "{machine} 不在線：那裡的副本會在它回來後刪除。",
    "sessionDelete.machineWaits": "{machine} 上的副本會在它下次連線時刪除",
    "sessionDelete.deletedKept": "工作階段已刪除，它的檔案留在磁碟上",
  },
  "zh-CN": {
    "sessionDelete.running": "它正在运行，会先停下来。",
    "sessionDelete.joined": ({ n }) => `并入它的 ${n} 个对话也会一起删除：`,
    "sessionDelete.files": "同时删除它的图片、视频和其他文件（{n} 个，{size}）",
    "sessionDelete.filesAway": "同时删除它在 {machine} 上可能有的图片、视频和其他文件",
    "sessionDelete.filesAndDesks":
      "同时删除它的图片、视频和其他文件（{n} 个，{size}），以及其中生物的桌面（{desks} 个）",
    "sessionDelete.desks": "同时删除其中生物的桌面（{n} 个）",
    "sessionDelete.desksLeft": "对话已删除，但有桌面没删掉，仍列在设置里",
    "sessionDelete.filesStay": "不勾选的话，它们会留在磁盘上。",
    "sessionDelete.shared": "别的对话可能还会显示它的图片和视频，所以这些文件留在磁盘上。",
    "sessionDelete.pearls": ({ n }) => `它的 ${n} 颗珍珠会一起删除。开出去的分支保留自己的珍珠。`,
    "sessionDelete.unsaved": "你在 {titles} 写的内容还没保存，也会一并删除。",
    "sessionDelete.machine": "{machine} 上的副本也会删除。",
    "sessionDelete.machineNow": "{machines} 上的部分现在就会删除。",
    "sessionDelete.machineAway": "{machine} 离线：那边的副本会在它回来后删除。",
    "sessionDelete.machineWaits": "{machine} 上的副本会在它下次连接时删除",
    "sessionDelete.deletedKept": "对话已删除，它的文件留在磁盘上",
  },
  ja: {
    "sessionDelete.running": "実行中のため、先に停止します。",
    "sessionDelete.joined": "ここにまとめたセッション {n} 件も一緒に削除されます：",
    "sessionDelete.files": "画像、動画、その他のファイルも削除する（{n} 件、{size}）",
    "sessionDelete.filesAway": "{machine} にあるかもしれない画像、動画、その他のファイルも削除する",
    "sessionDelete.filesAndDesks":
      "画像、動画、その他のファイル（{n} 件、{size}）と、クリーチャーのデスクトップ（{desks} 件）も削除する",
    "sessionDelete.desks": "クリーチャーのデスクトップも削除する（{n} 件）",
    "sessionDelete.desksLeft":
      "セッションを削除しました。削除できなかったデスクトップは設定に残っています",
    "sessionDelete.filesStay": "選ばない場合、ディスクに残ります。",
    "sessionDelete.shared":
      "ほかのセッションが画像や動画を表示する可能性があるため、これらのファイルはディスクに残ります。",
    "sessionDelete.pearls":
      "パール {n} 個はセッションと一緒に削除されます。分岐したセッションのパールは残ります。",
    "sessionDelete.unsaved": "{titles} に書いた内容はまだ保存されておらず、一緒に削除されます。",
    "sessionDelete.machine": "{machine} にあるコピーも削除されます。",
    "sessionDelete.machineNow": "{machines} にある分は今すぐ削除されます。",
    "sessionDelete.machineAway":
      "{machine} は接続されていません。そこにあるコピーは、再び接続したときに削除されます。",
    "sessionDelete.machineWaits": "{machine} にあるコピーは、次に接続したときに削除されます",
    "sessionDelete.deletedKept": "セッションを削除しました。ファイルはディスクに残っています",
  },
  ko: {
    "sessionDelete.running": "실행 중이므로 먼저 중지합니다.",
    "sessionDelete.joined": "여기에 합친 세션 {n}개도 함께 삭제됩니다:",
    "sessionDelete.files": "이미지, 동영상 및 기타 파일도 삭제 ({n}개, {size})",
    "sessionDelete.filesAway": "{machine}에 있을 수 있는 이미지, 동영상 및 기타 파일도 삭제",
    "sessionDelete.filesAndDesks":
      "이미지, 동영상 및 기타 파일도 삭제 ({n}개, {size}), 크리처의 데스크톱({desks}개) 포함",
    "sessionDelete.desks": "크리처의 데스크톱도 삭제 ({n}개)",
    "sessionDelete.desksLeft":
      "세션이 삭제되었습니다. 삭제하지 못한 데스크톱은 설정에 남아 있습니다",
    "sessionDelete.filesStay": "선택하지 않으면 디스크에 남습니다.",
    "sessionDelete.shared":
      "다른 세션이 이 이미지와 동영상을 표시할 수 있으므로 파일은 디스크에 남습니다.",
    "sessionDelete.pearls":
      "진주 {n}개는 세션과 함께 삭제됩니다. 분기한 세션은 자신의 진주를 유지합니다.",
    "sessionDelete.unsaved": "{titles}에 작성한 내용은 아직 저장되지 않았으며 함께 삭제됩니다.",
    "sessionDelete.machine": "{machine}에 있는 사본도 삭제됩니다.",
    "sessionDelete.machineNow": "{machines}에 있는 부분은 지금 삭제됩니다.",
    "sessionDelete.machineAway":
      "{machine}이(가) 연결되어 있지 않습니다. 그곳의 사본은 다시 연결되면 삭제됩니다.",
    "sessionDelete.machineWaits": "{machine}에 있는 사본은 다음에 연결될 때 삭제됩니다",
    "sessionDelete.deletedKept": "세션이 삭제되었습니다. 파일은 디스크에 남아 있습니다",
  },
  de: {
    "sessionDelete.running": "Sie läuft und wird zuerst beendet.",
    "sessionDelete.joined": ({ n }) =>
      n === 1
        ? "Die Sitzung, die in ihr aufgegangen ist, wird mit gelöscht:"
        : `Die ${n} Sitzungen, die in ihr aufgegangen sind, werden mit gelöscht:`,
    "sessionDelete.files": "Auch Bilder, Videos und andere Dateien löschen ({n}, {size})",
    "sessionDelete.filesAway":
      "Auch Bilder, Videos und andere Dateien löschen, die sie vielleicht auf {machine} hat",
    "sessionDelete.filesAndDesks":
      "Auch Bilder, Videos und andere Dateien löschen ({n}, {size}) sowie die Desktops der Kreaturen ({desks})",
    "sessionDelete.desks": "Auch die Desktops der Kreaturen löschen ({n})",
    "sessionDelete.desksLeft":
      "Sitzung gelöscht; ein Desktop konnte nicht gelöscht werden und steht noch in den Einstellungen",
    "sessionDelete.filesStay": "Sonst bleiben sie auf der Festplatte.",
    "sessionDelete.shared":
      "Eine andere Sitzung zeigt die Bilder und Videos vielleicht noch, daher bleiben diese Dateien auf der Festplatte.",
    "sessionDelete.pearls": ({ n }) =>
      n === 1
        ? "Ihre Perle wird mit der Sitzung gelöscht. Eine abgezweigte Sitzung behält ihre eigene."
        : `Ihre ${n} Perlen werden mit der Sitzung gelöscht. Eine abgezweigte Sitzung behält ihre eigenen.`,
    "sessionDelete.unsaved":
      "Dein Text in {titles} ist noch nicht gespeichert und wird mit gelöscht.",
    "sessionDelete.machine": "Die Kopie auf {machine} wird auch gelöscht.",
    "sessionDelete.machineNow": "Der Teil auf {machines} wird jetzt gelöscht.",
    "sessionDelete.machineAway":
      "{machine} ist nicht verbunden: Die Kopie dort wird gelöscht, sobald sie wieder da ist.",
    "sessionDelete.machineWaits":
      "Die Kopie auf {machine} wird gelöscht, sobald sie sich wieder verbindet",
    "sessionDelete.deletedKept": "Sitzung gelöscht; ihre Dateien bleiben auf der Festplatte",
  },
}
