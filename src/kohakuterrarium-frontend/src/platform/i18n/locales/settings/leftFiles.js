// Texts about files on the disk the user may delete: of deleted sessions, old ones, and of KT itself.
export default {
  en: {
    "settings.space.title": "Disk space used",
    "settings.space.hint":
      "A session of an older KT gets a new file when you continue it, and any session gets a search index when you search in it. Nothing else is converted.",
    "settings.people.title": "Disk space by person",
    "settings.people.row": "Everybody's sessions, Gems and files in KT",
    "settings.people.hint":
      "What they saved in folders of their own is not counted. Of a deleted account the folder stays; delete it there if nobody needs it.",
    "settings.people.gone": "Deleted account, {folder}",
    "settings.people.free": "{size} free on this disk",
    "settings.stored.title": "Left on the disk",
    "settings.left.row": "Files of deleted sessions",
    "settings.left.hint":
      "Pictures, videos and other files that stayed on the computer KT runs on when their session was deleted. They stay until you delete them, and cannot be brought back after that. What is left on your other machines is not listed.",
    "settings.left.ask": "Delete all of it ({what})? It cannot be brought back.",
    "settings.left.none": "There are none",
    "settings.left.files": ({ n, size }) => `${n} ${n === 1 ? "file" : "files"}, ${size}`,
    "settings.left.sessions": ({ n }) => `from ${n} ${n === 1 ? "session" : "sessions"}`,
    "settings.stored.show": "Show list",
    "settings.stored.hide": "Hide list",
    "settings.stored.all": "Delete all",
    "settings.stored.gone": "Deleted",
    "settings.stored.deleteOf": "Delete the files of {name}",
    "settings.left.before": "Older copies from before its upgrade; the session does not need them.",
    "settings.left.maybe": "Another session may still show some of them.",
    "settings.left.kept": "Some files could not be deleted. A program may be using them.",
    "settings.old.row": "Old files of upgraded sessions",
    "settings.old.hint":
      "A session you continue in KT 3 goes on in a new file, and its old file stays beside it. KT 2.x can open only the old file, and KT repairs a damaged session with it. Once you delete it, neither works any more; the session itself stays.",
    "settings.old.ask":
      "Delete the old files of all sessions in this list? KT 2.x can then no longer open these sessions. The sessions themselves stay.",
    "settings.old.sessions": ({ n, size }) => `${n} ${n === 1 ? "session" : "sessions"}, ${size}`,
    "settings.old.file": "Old file, {size}",
    "settings.old.used": "session last used {age}",
    "settings.old.kept.in_use": ({ n }) =>
      `${n === 1 ? "One old file" : `${n} old files`} stayed: a program is using ${n === 1 ? "it" : "them"}.`,
    "settings.old.kept.changed": ({ n }) =>
      `${n === 1 ? "One old file" : `${n} old files`} stayed: an older KT has written to ${n === 1 ? "it" : "them"} since the upgrade.`,
    "settings.old.kept.damaged": ({ n }) =>
      `${n === 1 ? "One old file" : `${n} old files`} stayed: the new file is damaged. Open the session, and KT repairs it from the old file.`,
    "settings.copies.row": "Older versions of KT",
    "settings.copies.keptHint":
      "After an update KT keeps the version before, so that you can go back to it. Once deleted, it can only be downloaded again.",
    "settings.copies.kept": "KohakuTerrarium {version}, kept to go back to",
    "settings.copies.hint":
      "KT was updated by your system or came with a newer Python, and nothing uses these any more. Your sessions, settings and packages stay.",
    "settings.copies.release": "KohakuTerrarium {version}",
    "settings.copies.libraries": "Libraries for Python {version}",
  },
  "zh-TW": {
    "settings.space.title": "使用的磁碟空間",
    "settings.space.hint":
      "舊版 KT 的工作階段，在你繼續它時才會有新檔案；任何工作階段，在你搜尋它時才會有搜尋索引。其他的都不會轉換。",
    "settings.people.title": "每個人用的磁碟空間",
    "settings.people.row": "每個人在 KT 裡的工作階段、Gems 和檔案",
    "settings.people.hint":
      "存在自己其他資料夾裡的不算。帳號刪除後資料夾會留下；沒有人需要的話，可以到那裡刪掉。",
    "settings.people.gone": "已刪除的帳號，{folder}",
    "settings.people.free": "這個磁碟還有 {size} 可用",
    "settings.stored.title": "磁碟上的殘留檔案",
    "settings.left.row": "已刪除工作階段的檔案",
    "settings.left.hint":
      "刪除工作階段時，留在執行 KT 的這台電腦上的圖片、影片與其他檔案，不包含你的其他機器。你不刪除，它們就會一直留著；刪除後無法復原。",
    "settings.left.ask": "要全部刪除（{what}）嗎？刪除後無法復原。",
    "settings.left.none": "沒有",
    "settings.left.files": "{n} 個檔案，{size}",
    "settings.left.sessions": "來自 {n} 個工作階段",
    "settings.stored.show": "顯示清單",
    "settings.stored.hide": "收起清單",
    "settings.stored.all": "全部刪除",
    "settings.stored.gone": "已刪除",
    "settings.stored.deleteOf": "刪除 {name} 的檔案",
    "settings.left.before": "升級前的舊副本，工作階段不需要它們。",
    "settings.left.maybe": "其他工作階段可能還會顯示其中一些。",
    "settings.left.kept": "有些檔案沒刪掉，可能有程式正在使用。",
    "settings.old.row": "已升級工作階段的舊檔案",
    "settings.old.hint":
      "在 KT 3 繼續的工作階段會改用新檔案，舊檔案留在旁邊。KT 2.x 只能開啟舊檔案，工作階段損壞時 KT 也靠它修復。刪除後這兩件事都做不到了；工作階段本身不受影響。",
    "settings.old.ask":
      "要刪除清單中所有工作階段的舊檔案嗎？之後 KT 2.x 就無法再開啟這些工作階段。工作階段本身會保留。",
    "settings.old.sessions": "{n} 個工作階段，{size}",
    "settings.old.file": "舊檔案，{size}",
    "settings.old.used": "工作階段上次使用：{age}",
    "settings.old.kept.in_use": "有 {n} 個沒刪除：有程式正在使用。",
    "settings.old.kept.changed": "有 {n} 個沒刪除：升級之後，舊版 KT 又寫入過。",
    "settings.old.kept.damaged":
      "有 {n} 個沒刪除：新檔案已損壞。開啟該工作階段，KT 會用舊檔案修復。",
    "settings.copies.row": "KT 的舊版本",
    "settings.copies.keptHint":
      "更新之後，KT 會保留前一個版本，讓你可以回去。刪除之後，只能重新下載。",
    "settings.copies.kept": "KohakuTerrarium {version}，保留給你回復用",
    "settings.copies.hint":
      "KT 改由系統更新，或換了新的 Python 之後，這些就不再使用了。工作階段、設定與套件都不受影響。",
    "settings.copies.release": "KohakuTerrarium {version}",
    "settings.copies.libraries": "給 Python {version} 用的函式庫",
  },
  "zh-CN": {
    "settings.space.title": "使用的磁盘空间",
    "settings.space.hint":
      "旧版 KT 的聊天记录，要等你继续聊时才会生成新文件；搜索索引要等你在里面搜索时才会建立。其他的不会转换。",
    "settings.people.title": "每个人用的磁盘空间",
    "settings.people.row": "每个人在 KT 里的聊天、Gems 和文件",
    "settings.people.hint":
      "存在自己其他文件夹里的不算。账号删除后文件夹会留下；没有人需要的话，可以到那里删掉。",
    "settings.people.gone": "已删除的账号，{folder}",
    "settings.people.free": "这个磁盘还有 {size} 可用",
    "settings.stored.title": "磁盘上的残留文件",
    "settings.left.row": "已删除聊天的文件",
    "settings.left.hint":
      "删除聊天时留在运行 KT 的这台电脑上的图片、视频和其他文件，不包括你其他机器上的。你不删，它们就一直留着；删掉后无法恢复。",
    "settings.left.ask": "要全部删除（{what}）吗？删除后无法恢复。",
    "settings.left.none": "没有",
    "settings.left.files": "{n} 个文件，{size}",
    "settings.left.sessions": ({ n }) => `来自 ${n} 个聊天`,
    "settings.stored.show": "显示列表",
    "settings.stored.hide": "收起列表",
    "settings.stored.all": "全部删除",
    "settings.stored.gone": "已删除",
    "settings.stored.deleteOf": "删除 {name} 的文件",
    "settings.left.before": "升级前的旧副本，聊天不需要它们。",
    "settings.left.maybe": "其他聊天可能还会显示其中一些。",
    "settings.left.kept": "有些文件没删掉，可能有程序正在使用。",
    "settings.old.row": "升级过的聊天的旧文件",
    "settings.old.hint":
      "在 KT 3 里继续聊的聊天会改用新文件，旧文件留在旁边。KT 2.x 只能打开旧文件，聊天记录损坏时 KT 也靠它修复。删掉后这两件事都做不到了；聊天本身不受影响。",
    "settings.old.ask":
      "要删除列表里所有聊天的旧文件吗？之后 KT 2.x 就打不开这些聊天了。聊天本身会保留。",
    "settings.old.sessions": ({ n, size }) => `${n} 个聊天，${size}`,
    "settings.old.file": "旧文件，{size}",
    "settings.old.used": "聊天上次使用：{age}",
    "settings.old.kept.in_use": "有 {n} 个没删除：有程序正在使用。",
    "settings.old.kept.changed": "有 {n} 个没删除：升级之后，旧版 KT 又写入过。",
    "settings.old.kept.damaged": ({ n }) =>
      `有 ${n} 个没删除：新文件已损坏。打开这个聊天，KT 会用旧文件修复。`,
    "settings.copies.row": "KT 的旧版本",
    "settings.copies.keptHint":
      "更新之后，KT 会保留前一个版本，让你可以回去。删除之后，只能重新下载。",
    "settings.copies.kept": "KohakuTerrarium {version}，保留给你回滚用",
    "settings.copies.hint":
      "KT 改由系统更新，或换了更新的 Python 之后，这些就不再用了。聊天、设置和包都不受影响。",
    "settings.copies.release": "KohakuTerrarium {version}",
    "settings.copies.libraries": "给 Python {version} 用的库",
  },
  ja: {
    "settings.space.title": "ディスク使用量",
    "settings.space.hint":
      "以前の KT のセッションは、続きを始めたときに新しいファイルができます。検索インデックスは、そのセッション内を検索したときにできます。それ以外は変換されません。",
    "settings.people.title": "人ごとのディスク使用量",
    "settings.people.row": "それぞれの KT のセッション、Gems、ファイル",
    "settings.people.hint":
      "自分の別のフォルダーに保存したものは含みません。アカウントを削除してもフォルダーは残ります。誰も必要としなければ、そこで削除してください。",
    "settings.people.gone": "削除されたアカウント、{folder}",
    "settings.people.free": "このディスクの空き {size}",
    "settings.stored.title": "ディスクに残っているもの",
    "settings.left.row": "削除したセッションのファイル",
    "settings.left.hint":
      "セッションを削除したときに、KT を実行しているコンピューターに残った画像、動画、その他のファイルです。ほかのマシンに残ったものは含みません。削除するまで残り、削除すると元に戻せません。",
    "settings.left.ask": "すべて削除しますか（{what}）？元に戻せません。",
    "settings.left.none": "ありません",
    "settings.left.files": "{n} 件のファイル、{size}",
    "settings.left.sessions": "{n} 件のセッションから",
    "settings.stored.show": "一覧を表示",
    "settings.stored.hide": "一覧を隠す",
    "settings.stored.all": "すべて削除",
    "settings.stored.gone": "削除しました",
    "settings.stored.deleteOf": "{name} のファイルを削除",
    "settings.left.before": "アップグレード前の古いコピーです。セッションには必要ありません。",
    "settings.left.maybe": "ほかのセッションが一部をまだ表示する可能性があります。",
    "settings.left.kept":
      "削除できなかったファイルがあります。ほかのプログラムが使用中かもしれません。",
    "settings.old.row": "アップグレードしたセッションの古いファイル",
    "settings.old.hint":
      "KT 3 で続けたセッションは新しいファイルに移り、古いファイルは隣に残ります。KT 2.x が開けるのは古いファイルだけで、セッションが壊れたときの修復にも使います。削除するとどちらもできなくなりますが、セッション自体は残ります。",
    "settings.old.ask":
      "一覧にあるすべてのセッションの古いファイルを削除しますか？KT 2.x ではこれらのセッションを開けなくなります。セッション自体は残ります。",
    "settings.old.sessions": "{n} 件のセッション、{size}",
    "settings.old.file": "古いファイル、{size}",
    "settings.old.used": "セッションの最終使用：{age}",
    "settings.old.kept.in_use": "{n} 件は残りました。プログラムが使用中です。",
    "settings.old.kept.changed":
      "{n} 件は残りました。アップグレード後に古い KT が書き込んでいます。",
    "settings.old.kept.damaged":
      "{n} 件は残りました。新しいファイルが壊れています。セッションを開くと、KT が古いファイルから修復します。",
    "settings.copies.row": "KT の古いバージョン",
    "settings.copies.keptHint":
      "更新のあとで元に戻せるように、KT は一つ前のバージョンを残します。削除すると、もう一度ダウンロードするしかありません。",
    "settings.copies.kept": "KohakuTerrarium {version}（元に戻すために保存）",
    "settings.copies.hint":
      "KT がシステムと一緒に更新されるようになったか、新しい Python に変わったため、もう使われていません。セッション、設定、パッケージはそのまま残ります。",
    "settings.copies.release": "KohakuTerrarium {version}",
    "settings.copies.libraries": "Python {version} 用のライブラリ",
  },
  ko: {
    "settings.space.title": "디스크 사용량",
    "settings.space.hint":
      "이전 KT의 세션은 이어서 할 때 새 파일이 생기고, 검색 색인은 그 세션 안에서 검색할 때 생깁니다. 그 밖의 것은 변환되지 않습니다.",
    "settings.people.title": "사람별 디스크 사용량",
    "settings.people.row": "각자의 KT 세션, Gems, 파일",
    "settings.people.hint":
      "각자 KT 밖의 다른 폴더에 저장한 것은 포함하지 않습니다. 계정을 삭제해도 폴더는 남으니, 아무도 필요로 하지 않으면 그곳에서 지우세요.",
    "settings.people.gone": "삭제된 계정, {folder}",
    "settings.people.free": "이 디스크에 {size} 남음",
    "settings.stored.title": "디스크에 남은 것",
    "settings.left.row": "삭제한 세션의 파일",
    "settings.left.hint":
      "세션을 삭제할 때 KT가 실행 중인 컴퓨터에 남은 이미지, 동영상 및 기타 파일입니다. 다른 컴퓨터에 남은 것은 포함하지 않습니다. 직접 삭제할 때까지 남아 있으며, 삭제하면 되돌릴 수 없습니다.",
    "settings.left.ask": "모두 삭제할까요({what})? 되돌릴 수 없습니다.",
    "settings.left.none": "없음",
    "settings.left.files": "파일 {n}개, {size}",
    "settings.left.sessions": "세션 {n}개에서 남음",
    "settings.stored.show": "목록 보기",
    "settings.stored.hide": "목록 숨기기",
    "settings.stored.all": "모두 삭제",
    "settings.stored.gone": "삭제됨",
    "settings.stored.deleteOf": "{name}의 파일 삭제",
    "settings.left.before": "업그레이드 전의 옛 사본입니다. 세션에는 필요하지 않습니다.",
    "settings.left.maybe": "다른 세션이 일부를 아직 보여 줄 수 있습니다.",
    "settings.left.kept": "삭제하지 못한 파일이 있습니다. 다른 프로그램이 사용 중일 수 있습니다.",
    "settings.old.row": "업그레이드한 세션의 옛 파일",
    "settings.old.hint":
      "KT 3에서 이어 간 세션은 새 파일로 옮겨 가고, 옛 파일은 그 옆에 남습니다. KT 2.x는 옛 파일만 열 수 있고, 세션이 손상되면 KT가 옛 파일로 복구합니다. 삭제하면 둘 다 할 수 없지만 세션 자체는 그대로 남습니다.",
    "settings.old.ask":
      "목록에 있는 모든 세션의 옛 파일을 삭제할까요? 그러면 KT 2.x에서 이 세션들을 더 이상 열 수 없습니다. 세션 자체는 그대로 남습니다.",
    "settings.old.sessions": "세션 {n}개, {size}",
    "settings.old.file": "옛 파일, {size}",
    "settings.old.used": "세션 마지막 사용: {age}",
    "settings.old.kept.in_use": "{n}개는 남았습니다. 프로그램이 사용 중입니다.",
    "settings.old.kept.changed": "{n}개는 남았습니다. 업그레이드 후에 옛 KT가 내용을 썼습니다.",
    "settings.old.kept.damaged":
      "{n}개는 남았습니다. 새 파일이 손상되었습니다. 세션을 열면 KT가 옛 파일로 복구합니다.",
    "settings.copies.row": "KT의 이전 버전",
    "settings.copies.keptHint":
      "업데이트한 뒤 되돌릴 수 있도록 KT는 바로 전 버전을 남겨 둡니다. 삭제하면 다시 다운로드해야 합니다.",
    "settings.copies.kept": "KohakuTerrarium {version}, 되돌리기용으로 보관",
    "settings.copies.hint":
      "KT가 시스템과 함께 업데이트되거나 새 Python으로 바뀌어 더 이상 쓰지 않는 것입니다. 세션, 설정, 패키지는 그대로 남습니다.",
    "settings.copies.release": "KohakuTerrarium {version}",
    "settings.copies.libraries": "Python {version}용 라이브러리",
  },
  de: {
    "settings.space.title": "Belegter Speicherplatz",
    "settings.space.hint":
      "Eine Sitzung eines älteren KT bekommt eine neue Datei, wenn du sie fortsetzt, und jede Sitzung einen Suchindex, wenn du in ihr suchst. Sonst wird nichts umgewandelt.",
    "settings.people.title": "Speicherplatz pro Person",
    "settings.people.row": "Sitzungen, Gems und Dateien aller in KT",
    "settings.people.hint":
      "Was sie in eigenen Ordnern gespeichert haben, zählt nicht mit. Von einem gelöschten Konto bleibt der Ordner; lösche ihn dort, wenn ihn niemand braucht.",
    "settings.people.gone": "Gelöschtes Konto, {folder}",
    "settings.people.free": "{size} frei auf dieser Festplatte",
    "settings.stored.title": "Noch auf der Festplatte",
    "settings.left.row": "Dateien gelöschter Sitzungen",
    "settings.left.hint":
      "Bilder, Videos und andere Dateien, die beim Löschen ihrer Sitzung auf dem Computer geblieben sind, auf dem KT läuft. Sie bleiben, bis du sie löschst, und lassen sich danach nicht zurückholen. Was auf deinen anderen Maschinen liegt, steht nicht hier.",
    "settings.left.ask": "Alles löschen ({what})? Es lässt sich nicht zurückholen.",
    "settings.left.none": "Keine vorhanden",
    "settings.left.files": ({ n, size }) => `${n} ${n === 1 ? "Datei" : "Dateien"}, ${size}`,
    "settings.left.sessions": ({ n }) => `von ${n} ${n === 1 ? "Sitzung" : "Sitzungen"}`,
    "settings.stored.show": "Liste zeigen",
    "settings.stored.hide": "Liste ausblenden",
    "settings.stored.all": "Alle löschen",
    "settings.stored.gone": "Gelöscht",
    "settings.stored.deleteOf": "Dateien von {name} löschen",
    "settings.left.before": "Ältere Kopien von vor dem Upgrade; die Sitzung braucht sie nicht.",
    "settings.left.maybe": "Eine andere Sitzung zeigt manche davon vielleicht noch.",
    "settings.left.kept":
      "Manche Dateien konnten nicht gelöscht werden. Vielleicht benutzt sie gerade ein Programm.",
    "settings.old.row": "Alte Dateien aktualisierter Sitzungen",
    "settings.old.hint":
      "Eine Sitzung, die du in KT 3 fortsetzt, läuft in einer neuen Datei weiter; ihre alte Datei bleibt daneben. KT 2.x kann nur die alte öffnen, und KT repariert damit eine beschädigte Sitzung. Nach dem Löschen geht beides nicht mehr; die Sitzung selbst bleibt.",
    "settings.old.ask":
      "Die alten Dateien aller Sitzungen in dieser Liste löschen? KT 2.x kann diese Sitzungen dann nicht mehr öffnen. Die Sitzungen selbst bleiben.",
    "settings.old.sessions": ({ n, size }) => `${n} ${n === 1 ? "Sitzung" : "Sitzungen"}, ${size}`,
    "settings.old.file": "Alte Datei, {size}",
    "settings.old.used": "Sitzung zuletzt benutzt {age}",
    "settings.old.kept.in_use": ({ n }) =>
      `${n === 1 ? "Eine alte Datei ist" : `${n} alte Dateien sind`} geblieben: Ein Programm benutzt sie gerade.`,
    "settings.old.kept.changed": ({ n }) =>
      `${n === 1 ? "Eine alte Datei ist" : `${n} alte Dateien sind`} geblieben: Ein älteres KT hat seit dem Upgrade hineingeschrieben.`,
    "settings.old.kept.damaged": ({ n }) =>
      `${n === 1 ? "Eine alte Datei ist" : `${n} alte Dateien sind`} geblieben: Die neue Datei ist beschädigt. Öffne die Sitzung, dann repariert KT sie mit der alten.`,
    "settings.copies.row": "Ältere Versionen von KT",
    "settings.copies.keptHint":
      "Nach einem Update behält KT die Version davor, damit du zu ihr zurückkannst. Nach dem Löschen lässt sie sich nur neu herunterladen.",
    "settings.copies.kept": "KohakuTerrarium {version}, zum Zurückkehren behalten",
    "settings.copies.hint":
      "KT wird jetzt von deinem System aktualisiert oder bringt ein neueres Python mit, und nichts benutzt sie mehr. Deine Sitzungen, Einstellungen und Pakete bleiben.",
    "settings.copies.release": "KohakuTerrarium {version}",
    "settings.copies.libraries": "Bibliotheken für Python {version}",
  },
}
