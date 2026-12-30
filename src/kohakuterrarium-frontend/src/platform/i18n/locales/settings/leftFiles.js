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
    "settings.buds.row": "Copies of projects for creatures that became two",
    "settings.buds.hint":
      "In a Git project the second creature works in a copy of its own. The copy goes when the creature leaves for good and nothing would be lost. Copies in open sessions are counted here and not listed.",
    "settings.buds.copies": ({ n, size }) => `${n} ${n === 1 ? "copy" : "copies"}, ${size}`,
    "settings.buds.ask":
      "Delete these copies with their branches? One with changes that are not merged stays.",
    "settings.buds.askSaved":
      "Some belong to saved sessions: when you continue one, its creature gets a new copy of the project as it is then.",
    "settings.buds.newOne": "if you delete it, the creature gets a new copy when you continue",
    "settings.buds.of": "Used in the saved session “{title}”",
    "settings.buds.ofSaved": "Used in a saved session",
    "settings.buds.kept": ({ n }) =>
      `${n === 1 ? "One copy" : `${n} copies`} stayed: ${n === 1 ? "it has" : "they have"} changes that are not merged, or a program is using ${n === 1 ? "it" : "them"}.`,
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
    "settings.space.title": "使用的硬碟空間",
    "settings.space.hint":
      "舊版 KT 的對話紀錄，要等你接著用時才會另寫新檔；任何對話要等你搜尋它時才建搜尋索引。其他的都不轉換。",
    "settings.people.title": "每個人用的硬碟空間",
    "settings.people.row": "每個人在 KT 裡的對話、Gems 和檔案",
    "settings.people.hint":
      "存在自己其他資料夾裡的不算。帳號刪除後資料夾會留下；沒有人需要的話，可以到那裡刪掉。",
    "settings.people.gone": "已刪除的帳號，{folder}",
    "settings.people.free": "這顆硬碟還有 {size} 可用",
    "settings.stored.title": "硬碟上的殘留檔案",
    "settings.left.row": "已刪除對話的檔案",
    "settings.left.hint":
      "刪掉對話時，留在跑 KT 的這台電腦上的圖片、影片和其他檔案（不含你的其他電腦）。你不刪就一直留著；刪掉後救不回來。",
    "settings.left.ask": "要全部刪除（{what}）嗎？刪除後無法復原。",
    "settings.left.none": "沒有",
    "settings.left.files": "{n} 個檔案，{size}",
    "settings.left.sessions": "來自 {n} 段對話",
    "settings.stored.show": "顯示清單",
    "settings.stored.hide": "收起清單",
    "settings.stored.all": "全部刪除",
    "settings.stored.gone": "已刪除",
    "settings.stored.deleteOf": "刪除 {name} 的檔案",
    "settings.left.before": "升級前的舊副本，對話不需要它們。",
    "settings.left.maybe": "其他對話可能還會顯示其中一些。",
    "settings.left.kept": "有些檔案沒刪掉，可能有程式正在使用。",
    "settings.old.row": "已升級對話的舊檔案",
    "settings.old.hint":
      "在 KT 3 裡接著用的對話會改寫到新檔案，舊檔案留在旁邊。KT 2.x 只能打開舊檔案，紀錄壞掉時 KT 也靠它修復。刪掉後兩件事都做不到了；對話本身不受影響。",
    "settings.old.ask":
      "要刪掉清單中所有對話的舊檔案嗎？之後 KT 2.x 就打不開這些對話。對話本身會保留。",
    "settings.old.sessions": "{n} 段對話，{size}",
    "settings.old.file": "舊檔案，{size}",
    "settings.old.used": "對話上次使用：{age}",
    "settings.old.kept.in_use": "有 {n} 個沒刪除：有程式正在使用。",
    "settings.old.kept.changed": "有 {n} 個沒刪除：升級之後，舊版 KT 又寫入過。",
    "settings.old.kept.damaged": "有 {n} 個沒刪除：新檔案已損壞。打開那段對話，KT 會用舊檔案修復。",
    "settings.buds.row": "分化出來的生物用的專案副本",
    "settings.buds.hint":
      "在 Git 專案裡，分化出來的那隻有自己的一份副本。它離開後，不會丟掉東西的副本會一起刪除。開著的對話正在用的副本只算進總數，不列出來。",
    "settings.buds.copies": ({ n, size }) => `${n} 份，${size}`,
    "settings.buds.ask": "連同分支刪除這些副本嗎？有改動還沒合併的會留著。",
    "settings.buds.askSaved":
      "其中有些屬於存著的對話：你接著用時，那隻生物會拿到一份新的，內容是專案當時的樣子。",
    "settings.buds.newOne": "刪掉的話，接著用時會拿到一份新的",
    "settings.buds.of": "存著的對話「{title}」在用",
    "settings.buds.ofSaved": "存著的對話在用",
    "settings.buds.kept": ({ n }) => `有 ${n} 份留著：裡面有改動還沒合併，或有程式正在使用。`,
    "settings.copies.row": "KT 的舊版本",
    "settings.copies.keptHint":
      "更新之後，KT 會保留前一個版本，讓你可以回去。刪除之後，只能重新下載。",
    "settings.copies.kept": "KohakuTerrarium {version}，保留給你回復用",
    "settings.copies.hint":
      "KT 改由系統更新，或換了新的 Python 之後，這些就不再用了。對話紀錄、設定和套件都不受影響。",
    "settings.copies.release": "KohakuTerrarium {version}",
    "settings.copies.libraries": "給 Python {version} 用的函式庫",
  },
  "zh-CN": {
    "settings.space.title": "使用的磁盘空间",
    "settings.space.hint":
      "旧版 KT 的对话，要等你继续时才会生成新文件；搜索索引要等你在里面搜索时才会建立。其他的不会转换。",
    "settings.people.title": "每个人用的磁盘空间",
    "settings.people.row": "每个人在 KT 里的对话、Gems 和文件",
    "settings.people.hint":
      "存在自己其他文件夹里的不算。账号删除后文件夹会留下；没有人需要的话，可以到那里删掉。",
    "settings.people.gone": "已删除的账号，{folder}",
    "settings.people.free": "这个磁盘还有 {size} 可用",
    "settings.stored.title": "磁盘上的残留文件",
    "settings.left.row": "已删除对话的文件",
    "settings.left.hint":
      "删除对话时留在运行 KT 的这台电脑上的图片、视频和其他文件，不包括你其他机器上的。你不删，它们就一直留着；删掉后无法恢复。",
    "settings.left.ask": "要全部删除（{what}）吗？删除后无法恢复。",
    "settings.left.none": "没有",
    "settings.left.files": "{n} 个文件，{size}",
    "settings.left.sessions": ({ n }) => `来自 ${n} 个对话`,
    "settings.stored.show": "显示列表",
    "settings.stored.hide": "收起列表",
    "settings.stored.all": "全部删除",
    "settings.stored.gone": "已删除",
    "settings.stored.deleteOf": "删除 {name} 的文件",
    "settings.left.before": "升级前的旧副本，对话不需要它们。",
    "settings.left.maybe": "其他对话可能还会显示其中一些。",
    "settings.left.kept": "有些文件没删掉，可能有程序正在使用。",
    "settings.old.row": "已升级对话的旧记录文件",
    "settings.old.hint":
      "在 KT 3 里继续过的对话会改用新文件，旧文件留在旁边。KT 2.x 只能打开旧文件，对话记录损坏时 KT 也靠它修复。删掉后这两件事都做不到了；对话本身不受影响。",
    "settings.old.ask":
      "要删除列表里所有对话的旧文件吗？之后 KT 2.x 就打不开这些对话了。对话本身会保留。",
    "settings.old.sessions": ({ n, size }) => `${n} 个对话，${size}`,
    "settings.old.file": "旧文件，{size}",
    "settings.old.used": "对话上次使用：{age}",
    "settings.old.kept.in_use": "有 {n} 个没删除：有程序正在使用。",
    "settings.old.kept.changed": "有 {n} 个没删除：升级之后，旧版 KT 又写入过。",
    "settings.old.kept.damaged": ({ n }) =>
      `有 ${n} 个没删除：新文件已损坏。打开这个对话，KT 会用旧文件修复。`,
    "settings.buds.row": "分化出来的生物用的项目副本",
    "settings.buds.hint":
      "在 Git 项目里，分化出来的那只有自己的一份副本。它离开后，不会丢掉东西的副本会一起删除。打开着的对话正在用的副本只计入总数，不列出来。",
    "settings.buds.copies": ({ n, size }) => `${n} 份，${size}`,
    "settings.buds.ask": "连同分支删除这些副本吗？有改动还没合并的会留着。",
    "settings.buds.askSaved":
      "其中有些属于已保存的对话：你继续时，那只生物会拿到一份新的，内容是项目当时的样子。",
    "settings.buds.newOne": "删掉的话，继续时会拿到一份新的",
    "settings.buds.of": "已保存的对话“{title}”在用",
    "settings.buds.ofSaved": "已保存的对话在用",
    "settings.buds.kept": ({ n }) => `有 ${n} 份留着：里面有改动还没合并，或有程序正在使用。`,
    "settings.copies.row": "KT 的旧版本",
    "settings.copies.keptHint":
      "更新之后，KT 会保留前一个版本，让你可以回去。删除之后，只能重新下载。",
    "settings.copies.kept": "KohakuTerrarium {version}，保留给你回滚用",
    "settings.copies.hint":
      "KT 改由系统更新，或换用新版 Python 后，这些就不再使用了。对话、设置和扩展包都不受影响。",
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
    "settings.buds.row": "分かれたクリーチャーが使うプロジェクトのコピー",
    "settings.buds.hint":
      "Git プロジェクトでは、分かれた方は自分用のコピーで作業します。そのクリーチャーが去り、失われるものがなければ、コピーも削除されます。開いているセッションのコピーは合計に含まれますが、一覧には出ません。",
    "settings.buds.copies": ({ n, size }) => `${n} 個、${size}`,
    "settings.buds.ask":
      "これらのコピーをブランチごと削除しますか？マージされていない変更があるものは残ります。",
    "settings.buds.askSaved":
      "保存済みのセッションのものも含まれます。続きを始めるとき、そのクリーチャーにはその時点のプロジェクトの新しいコピーが用意されます。",
    "settings.buds.newOne": "削除しても、続きを始めるときに新しいコピーが用意されます",
    "settings.buds.of": "保存済みのセッション「{title}」で使用",
    "settings.buds.ofSaved": "保存済みのセッションで使用",
    "settings.buds.kept": ({ n }) =>
      `${n} 個のコピーが残りました。マージされていない変更があるか、プログラムが使用中です。`,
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
    "settings.buds.row": "나뉜 크리처가 쓰는 프로젝트 복사본",
    "settings.buds.hint":
      "Git 프로젝트에서 나뉜 크리처는 자기만의 복사본에서 작업합니다. 그 크리처가 떠나고 잃을 것이 없으면 복사본도 삭제됩니다. 열린 세션의 복사본은 합계에만 들어가고 목록에는 나오지 않습니다.",
    "settings.buds.copies": ({ n, size }) => `${n}개, ${size}`,
    "settings.buds.ask":
      "이 복사본들을 브랜치와 함께 삭제할까요? 병합되지 않은 변경이 있는 것은 남습니다.",
    "settings.buds.askSaved":
      "일부는 저장된 세션의 것입니다. 그 세션을 이어 가면 그 크리처는 그때의 프로젝트로 만든 새 복사본을 받습니다.",
    "settings.buds.newOne": "삭제해도 이어 갈 때 새 복사본을 받습니다",
    "settings.buds.of": "저장된 세션 “{title}”에서 사용",
    "settings.buds.ofSaved": "저장된 세션에서 사용",
    "settings.buds.kept": ({ n }) =>
      `복사본 ${n}개가 남았습니다. 병합되지 않은 변경이 있거나 프로그램이 사용 중입니다.`,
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
    "settings.buds.row": "Projektkopien für Kreaturen, die aus anderen hervorgingen",
    "settings.buds.hint":
      "In einem Git-Projekt arbeitet die zweite Kreatur in einer eigenen Kopie. Die Kopie wird gelöscht, wenn die Kreatur endgültig geht und nichts verloren ginge. Kopien in offenen Sitzungen sind hier mitgezählt, aber nicht aufgeführt.",
    "settings.buds.copies": ({ n, size }) => `${n} ${n === 1 ? "Kopie" : "Kopien"}, ${size}`,
    "settings.buds.ask":
      "Diese Kopien samt ihren Branches löschen? Eine mit Änderungen, die nicht gemergt sind, bleibt.",
    "settings.buds.askSaved":
      "Einige gehören zu gespeicherten Sitzungen: Setzt du eine fort, bekommt die Kreatur eine neue Kopie des Projekts, wie es dann ist.",
    "settings.buds.newOne": "wird sie gelöscht, bekommt die Kreatur beim Fortsetzen eine neue",
    "settings.buds.of": "Verwendet in der gespeicherten Sitzung „{title}“",
    "settings.buds.ofSaved": "Verwendet in einer gespeicherten Sitzung",
    "settings.buds.kept": ({ n }) =>
      `${n === 1 ? "Eine Kopie bleibt" : `${n} Kopien bleiben`}: mit Änderungen, die nicht gemergt sind, oder weil ein Programm sie verwendet.`,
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
