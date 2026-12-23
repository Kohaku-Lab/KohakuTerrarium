/** Words for what an account may do: everything, or its own folder and no commands. */
export default {
  en: {
    "kinds.title": "What the account may do",
    "kinds.trusted": "Trusted",
    "kinds.trustedHint":
      "Everything works: commands, terminal, all folders. In effect the account can read everything on this host.",
    "kinds.limited": "Limited",
    "kinds.limitedHint": "Its own work folder and the folders you name. No commands, no terminal.",
    "kinds.admin": "Administrator",
    "kinds.folders": "Folders the account may use",
    "kinds.foldersHint":
      "One per line. For a folder on a connected machine, put the machine's name and a colon in front. The account can read, change and delete everything in them.",
    "kinds.example": "/srv/team\nlaptop: /home/me/project",
    "kinds.ownFolder": "own work folder",
    "kinds.edit": "Change what {username} may do",
    "kinds.stops": "When you save, the account's running creatures stop. Its sessions stay saved.",
    "kinds.opens": "All folders open at once. Commands work in sessions opened after this.",
    "kinds.saved": "Saved.",
    "kinds.audit": "Who reaches what",
    "kinds.auditTrusted": "Can in effect read everything on this host",
    "kinds.auditLimited": "Limited to folders, no commands",
    "kinds.nobody": "No account.",
  },
  "zh-CN": {
    "kinds.title": "这个账号可以做什么",
    "kinds.trusted": "信任",
    "kinds.trustedHint":
      "什么都能用：命令、终端、所有文件夹。实际上这个账号能读到这台主机上的所有内容。",
    "kinds.limited": "受限",
    "kinds.limitedHint": "只能用自己的工作文件夹和你指定的文件夹，不能运行命令，也没有终端。",
    "kinds.admin": "管理员",
    "kinds.folders": "这个账号可以用的文件夹",
    "kinds.foldersHint":
      "每行一个。若文件夹在已连接的机器上，请在前面加上机器名称和冒号。这个账号可以读取、修改和删除其中的所有内容。",
    "kinds.example": "/srv/team\nlaptop: /home/me/project",
    "kinds.ownFolder": "自己的工作文件夹",
    "kinds.edit": "更改 {username} 可以做什么",
    "kinds.stops": "保存后，这个账号正在运行的智能体会停止。会话仍会保留。",
    "kinds.opens": "所有文件夹立即开放。命令在此之后打开的会话里可以使用。",
    "kinds.saved": "已保存。",
    "kinds.audit": "谁能接触到什么",
    "kinds.auditTrusted": "实际上能读到这台主机上的所有内容",
    "kinds.auditLimited": "只能用指定的文件夹，不能运行命令",
    "kinds.nobody": "没有账号。",
  },
  "zh-TW": {
    "kinds.title": "這個帳號可以做什麼",
    "kinds.trusted": "信任",
    "kinds.trustedHint":
      "什麼都能用：指令、終端機、所有資料夾。實際上這個帳號讀得到這台主機上的所有內容。",
    "kinds.limited": "受限",
    "kinds.limitedHint": "只能用自己的工作資料夾和你指定的資料夾，不能執行指令，也沒有終端機。",
    "kinds.admin": "管理員",
    "kinds.folders": "這個帳號可以用的資料夾",
    "kinds.foldersHint":
      "每行一個。若資料夾在已連線的機器上，請在前面加上機器名稱與冒號。這個帳號可以讀取、修改與刪除其中的所有內容。",
    "kinds.example": "/srv/team\nlaptop: /home/me/project",
    "kinds.ownFolder": "自己的工作資料夾",
    "kinds.edit": "更改 {username} 可以做什麼",
    "kinds.stops": "儲存後，這個帳號正在執行的生物會停止。工作階段仍會保留。",
    "kinds.opens": "所有資料夾立即開放。指令在此之後開啟的工作階段裡可以使用。",
    "kinds.saved": "已儲存。",
    "kinds.audit": "誰碰得到什麼",
    "kinds.auditTrusted": "實際上讀得到這台主機上的所有內容",
    "kinds.auditLimited": "只能用指定的資料夾，不能執行指令",
    "kinds.nobody": "沒有帳號。",
  },
  ja: {
    "kinds.title": "このアカウントにできること",
    "kinds.trusted": "信頼済み",
    "kinds.trustedHint":
      "すべて使えます：コマンド、ターミナル、すべてのフォルダー。実質的に、このホストのすべての内容を読めます。",
    "kinds.limited": "制限付き",
    "kinds.limitedHint":
      "自分の作業フォルダーと、指定したフォルダーだけ。コマンドとターミナルは使えません。",
    "kinds.admin": "管理者",
    "kinds.folders": "このアカウントが使えるフォルダー",
    "kinds.foldersHint":
      "1 行に 1 つ。接続中のマシンのフォルダーは、先頭にマシン名とコロンを付けます。中のすべてを読み取り、変更、削除できます。",
    "kinds.example": "/srv/team\nlaptop: /home/me/project",
    "kinds.ownFolder": "自分の作業フォルダー",
    "kinds.edit": "{username} にできることを変更",
    "kinds.stops":
      "保存すると、このアカウントの実行中のクリーチャーは停止します。セッションは保存されたままです。",
    "kinds.opens":
      "すべてのフォルダーがすぐに使えます。コマンドは、このあとに開いたセッションで使えます。",
    "kinds.saved": "保存しました。",
    "kinds.audit": "誰が何に届くか",
    "kinds.auditTrusted": "実質的に、このホストのすべての内容を読めます",
    "kinds.auditLimited": "指定したフォルダーのみ、コマンドなし",
    "kinds.nobody": "アカウントはありません。",
  },
  ko: {
    "kinds.title": "이 계정이 할 수 있는 일",
    "kinds.trusted": "신뢰",
    "kinds.trustedHint":
      "모든 것을 쓸 수 있습니다: 명령, 터미널, 모든 폴더. 사실상 이 호스트의 모든 내용을 읽을 수 있습니다.",
    "kinds.limited": "제한",
    "kinds.limitedHint":
      "자신의 작업 폴더와 지정한 폴더만 쓸 수 있습니다. 명령과 터미널은 쓸 수 없습니다.",
    "kinds.admin": "관리자",
    "kinds.folders": "이 계정이 쓸 수 있는 폴더",
    "kinds.foldersHint":
      "한 줄에 하나씩 적습니다. 연결된 컴퓨터의 폴더는 앞에 컴퓨터 이름과 콜론을 붙입니다. 이 계정은 그 안의 모든 것을 읽고 바꾸고 지울 수 있습니다.",
    "kinds.example": "/srv/team\nlaptop: /home/me/project",
    "kinds.ownFolder": "자신의 작업 폴더",
    "kinds.edit": "{username} 계정이 할 수 있는 일 바꾸기",
    "kinds.stops": "저장하면 이 계정의 실행 중인 크리처가 멈춥니다. 세션은 그대로 저장됩니다.",
    "kinds.opens": "모든 폴더가 바로 열립니다. 명령은 이후에 여는 세션에서 쓸 수 있습니다.",
    "kinds.saved": "저장했습니다.",
    "kinds.audit": "누가 무엇에 닿는지",
    "kinds.auditTrusted": "사실상 이 호스트의 모든 내용을 읽을 수 있음",
    "kinds.auditLimited": "지정한 폴더만, 명령 없음",
    "kinds.nobody": "계정이 없습니다.",
  },
  de: {
    "kinds.title": "Was das Konto darf",
    "kinds.trusted": "Vertraut",
    "kinds.trustedHint":
      "Alles geht: Befehle, Terminal, alle Ordner. Das Konto kann damit praktisch alles auf diesem Host lesen.",
    "kinds.limited": "Eingeschränkt",
    "kinds.limitedHint":
      "Der eigene Arbeitsordner und die Ordner, die du nennst. Keine Befehle, kein Terminal.",
    "kinds.admin": "Verwaltung",
    "kinds.folders": "Ordner, die das Konto nutzen darf",
    "kinds.foldersHint":
      "Einer pro Zeile. Für einen Ordner auf einem verbundenen Rechner stelle dessen Namen und einen Doppelpunkt voran. Das Konto kann darin alles lesen, ändern und löschen.",
    "kinds.example": "/srv/team\nlaptop: /home/me/project",
    "kinds.ownFolder": "eigener Arbeitsordner",
    "kinds.edit": "Ändern, was {username} darf",
    "kinds.stops":
      "Beim Speichern halten die laufenden Kreaturen des Kontos an. Seine Sitzungen bleiben gespeichert.",
    "kinds.opens":
      "Alle Ordner sind sofort offen. Befehle gehen in Sitzungen, die danach geöffnet werden.",
    "kinds.saved": "Gespeichert.",
    "kinds.audit": "Wer was erreicht",
    "kinds.auditTrusted": "Können praktisch alles auf diesem Host lesen",
    "kinds.auditLimited": "Nur genannte Ordner, keine Befehle",
    "kinds.nobody": "Kein Konto.",
  },
}
