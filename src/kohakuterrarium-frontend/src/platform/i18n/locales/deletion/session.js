/** What is said when a session is deleted, in every supported locale. */
export default {
  en: {
    "sessionDelete.files": "Also delete its pictures, videos and other files ({n}, {size})",
    "sessionDelete.filesAway":
      "Also delete the pictures, videos and other files it may have on {machine}",
    "sessionDelete.filesAndDesks":
      "Also delete its pictures, videos and other files ({n}, {size}) and its creatures' desktops ({desks})",
    "sessionDelete.desks": "Also delete its creatures' desktops ({n})",
    "sessionDelete.desksLeft":
      "Session deleted; a desktop could not be deleted and stays in the settings",
    "sessionDelete.filesStay": "Otherwise they stay on the disk.",
    "sessionDelete.several": ({ n }) =>
      n === 1 ? "Delete this session?" : `Delete these ${n} sessions?`,
    "sessionDelete.severalRun": "Still running, and stopped first: {n}",
    "sessionDelete.severalFiles": "Also delete their pictures, videos and other files",
    "sessionDelete.severalDone": "Sessions deleted: {n}",
    "sessionDelete.severalLeft": "Not deleted: {n}. {message}",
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
    "sessionDelete.files": "一併刪除它的圖片、影片與其他檔案（{n} 個，{size}）",
    "sessionDelete.filesAway": "一併刪除它在 {machine} 上可能有的圖片、影片與其他檔案",
    "sessionDelete.filesAndDesks":
      "一併刪除它的圖片、影片與其他檔案（{n} 個，{size}），以及其中生物的桌面（{desks} 個）",
    "sessionDelete.desks": "一併刪除其中生物的桌面（{n} 個）",
    "sessionDelete.desksLeft": "工作階段已刪除，但有桌面沒刪掉，仍列在設定裡",
    "sessionDelete.filesStay": "不勾選的話，它們會留在磁碟上。",
    "sessionDelete.several": "要刪除這 {n} 個工作階段嗎？",
    "sessionDelete.severalRun": "仍在執行、會先停止的：{n} 個",
    "sessionDelete.severalFiles": "一併刪除它們的圖片、影片與其他檔案",
    "sessionDelete.severalDone": "已刪除 {n} 個工作階段",
    "sessionDelete.severalLeft": "有 {n} 個沒有刪除。{message}",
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
    "sessionDelete.files": "同时删除它的图片、视频和其他文件（{n} 个，{size}）",
    "sessionDelete.filesAway": "同时删除它在 {machine} 上可能有的图片、视频和其他文件",
    "sessionDelete.filesAndDesks":
      "同时删除它的图片、视频和其他文件（{n} 个，{size}），以及其中生物的桌面（{desks} 个）",
    "sessionDelete.desks": "同时删除其中生物的桌面（{n} 个）",
    "sessionDelete.desksLeft": "会话已删除，但有桌面没删掉，仍列在设置里",
    "sessionDelete.filesStay": "不勾选的话，它们会留在磁盘上。",
    "sessionDelete.several": "要删除这 {n} 个会话吗？",
    "sessionDelete.severalRun": "仍在运行、会先停止的：{n} 个",
    "sessionDelete.severalFiles": "一并删除它们的图片、视频与其他文件",
    "sessionDelete.severalDone": "已删除 {n} 个会话",
    "sessionDelete.severalLeft": "有 {n} 个没有删除。{message}",
    "sessionDelete.shared": "其他会话可能还会显示它的图片和视频，因此这些文件会留在磁盘上。",
    "sessionDelete.pearls": "它的 {n} 颗珍珠会跟着会话一起删除。分支出去的会话保有自己的珍珠。",
    "sessionDelete.unsaved": "你在 {titles} 写的内容还没保存，也会一并删除。",
    "sessionDelete.machine": "{machine} 上的副本也会删除。",
    "sessionDelete.machineNow": "{machines} 上的部分现在就会删除。",
    "sessionDelete.machineAway": "{machine} 不在线：那里的副本会在它回来后删除。",
    "sessionDelete.machineWaits": "{machine} 上的副本会在它下次连接时删除",
    "sessionDelete.deletedKept": "会话已删除，它的文件留在磁盘上",
  },
  ja: {
    "sessionDelete.files": "画像、動画、その他のファイルも削除する（{n} 件、{size}）",
    "sessionDelete.filesAway": "{machine} にあるかもしれない画像、動画、その他のファイルも削除する",
    "sessionDelete.filesAndDesks":
      "画像、動画、その他のファイルも削除する（{n} 件、{size}）、クリーチャーのデスクトップ（{desks} 件）も",
    "sessionDelete.desks": "クリーチャーのデスクトップも削除する（{n} 件）",
    "sessionDelete.desksLeft":
      "セッションを削除しました。削除できなかったデスクトップは設定に残っています",
    "sessionDelete.filesStay": "選ばない場合、ディスクに残ります。",
    "sessionDelete.several": "この {n} 件のセッションを削除しますか？",
    "sessionDelete.severalRun": "実行中のため先に停止: {n} 件",
    "sessionDelete.severalFiles": "画像、動画などのファイルも削除する",
    "sessionDelete.severalDone": "{n} 件のセッションを削除しました",
    "sessionDelete.severalLeft": "{n} 件は削除できませんでした。{message}",
    "sessionDelete.shared":
      "ほかのセッションが画像や動画を表示する可能性があるため、これらのファイルはディスクに残ります。",
    "sessionDelete.pearls":
      "パール {n} 個はセッションと一緒に削除されます。分岐したセッションは自分のパールを保ちます。",
    "sessionDelete.unsaved": "{titles} に書いた内容はまだ保存されておらず、一緒に削除されます。",
    "sessionDelete.machine": "{machine} にあるコピーも削除されます。",
    "sessionDelete.machineNow": "{machines} にある分は今すぐ削除されます。",
    "sessionDelete.machineAway":
      "{machine} は接続されていません。そこにあるコピーは、再び接続したときに削除されます。",
    "sessionDelete.machineWaits": "{machine} にあるコピーは、次に接続したときに削除されます",
    "sessionDelete.deletedKept": "セッションを削除しました。ファイルはディスクに残っています",
  },
  ko: {
    "sessionDelete.files": "이미지, 동영상 및 기타 파일도 삭제 ({n}개, {size})",
    "sessionDelete.filesAway": "{machine}에 있을 수 있는 이미지, 동영상 및 기타 파일도 삭제",
    "sessionDelete.filesAndDesks":
      "이미지, 동영상 및 기타 파일도 삭제 ({n}개, {size}), 크리처의 데스크톱({desks}개) 포함",
    "sessionDelete.desks": "크리처의 데스크톱도 삭제 ({n}개)",
    "sessionDelete.desksLeft":
      "세션이 삭제되었습니다. 삭제하지 못한 데스크톱은 설정에 남아 있습니다",
    "sessionDelete.filesStay": "선택하지 않으면 디스크에 남습니다.",
    "sessionDelete.several": "이 세션 {n}개를 삭제할까요?",
    "sessionDelete.severalRun": "실행 중이라 먼저 멈추는 세션: {n}개",
    "sessionDelete.severalFiles": "그림, 동영상 등 파일도 삭제",
    "sessionDelete.severalDone": "세션 {n}개를 삭제했습니다",
    "sessionDelete.severalLeft": "{n}개는 삭제하지 못했습니다. {message}",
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
    "sessionDelete.files": "Auch Bilder, Videos und andere Dateien löschen ({n}, {size})",
    "sessionDelete.filesAway":
      "Auch Bilder, Videos und andere Dateien löschen, die sie vielleicht auf {machine} hat",
    "sessionDelete.filesAndDesks":
      "Auch Bilder, Videos und andere Dateien löschen ({n}, {size}) sowie die Desktops der Kreaturen ({desks})",
    "sessionDelete.desks": "Auch die Desktops der Kreaturen löschen ({n})",
    "sessionDelete.desksLeft":
      "Sitzung gelöscht; ein Desktop konnte nicht gelöscht werden und steht noch in den Einstellungen",
    "sessionDelete.filesStay": "Sonst bleiben sie auf der Festplatte.",
    "sessionDelete.several": ({ n }) =>
      n === 1 ? "Diese Sitzung löschen?" : `Diese ${n} Sitzungen löschen?`,
    "sessionDelete.severalRun": "Laufen noch und werden zuerst beendet: {n}",
    "sessionDelete.severalFiles": "Auch ihre Bilder, Videos und anderen Dateien löschen",
    "sessionDelete.severalDone": "Gelöschte Sitzungen: {n}",
    "sessionDelete.severalLeft": "Nicht gelöscht: {n}. {message}",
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
