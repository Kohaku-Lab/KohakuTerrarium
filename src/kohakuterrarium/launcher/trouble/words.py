"""The sentences of the launcher, in the language of the system.

The English sentence is the key; its translations follow the order of ``TRANSLATED``.
"""

from kohakuterrarium.launcher.trouble.language import TRANSLATED, system_language

NO_RELEASE = (
    "KohakuTerrarium cannot run as it is installed here. Install it again from {site}. "
    "Sessions, settings and packages stay."
)
PACKAGE_BROKEN = (
    "KohakuTerrarium cannot start as it is installed. Repair it with: {command}"
)
NO_DOWNLOAD = (
    "KohakuTerrarium could not be downloaded. Check the internet connection, then try "
    "again."
)
DISK_FULL = (
    "The disk is full. KohakuTerrarium needs more room in {folder}. Free some space, "
    "then try again."
)
NOT_WRITABLE = (
    "KohakuTerrarium may not write to {folder}. Give your account the right to write "
    "there, then try again."
)
BUSY = (
    "KohakuTerrarium is already being started or updated. Wait until that is done, then "
    "try again."
)
ONLY_MANAGER = "KohakuTerrarium was installed by {manager}. Use: {command}"
UNPACKING = "Unpacking {version}, once. This may take a minute or two."
TRYING = "Trying it out"
INSTALLED = "KohakuTerrarium {version} is installed"
FIRST_START = "Starting. The first time takes a little longer."

WORDS: dict[str, tuple[str, ...]] = {
    NO_RELEASE: (
        "這裡安裝的 KohakuTerrarium 無法執行。請從 {site} 重新安裝；"
        "工作階段、設定和套件都會保留。",
        "这里安装的 KohakuTerrarium 无法运行。请从 {site} 重新安装；"
        "会话、设置和包都会保留。",
        "ここに入っている KohakuTerrarium は起動できません。{site} から"
        "入れ直してください。セッション、設定、パッケージは残ります。",
        "여기에 설치된 KohakuTerrarium을 실행할 수 없습니다. {site}에서 다시 "
        "설치하세요. 세션, 설정, 패키지는 그대로 남습니다.",
        "KohakuTerrarium läuft so, wie es hier installiert ist, nicht. Installiere es "
        "neu von {site}. Sitzungen, Einstellungen und Pakete bleiben erhalten.",
    ),
    PACKAGE_BROKEN: (
        "安裝的 KohakuTerrarium 無法啟動。請用這個指令修復：{command}",
        "安装的 KohakuTerrarium 无法启动。请用这个命令修复：{command}",
        "インストールされている KohakuTerrarium を起動できません。次のコマンドで修復して"
        "ください: {command}",
        "설치된 KohakuTerrarium을 시작할 수 없습니다. 다음 명령으로 복구하세요: {command}",
        "KohakuTerrarium startet so, wie es installiert ist, nicht. Repariere es mit: "
        "{command}",
    ),
    NO_DOWNLOAD: (
        "無法下載 KohakuTerrarium。請檢查網路連線，然後再試一次。",
        "无法下载 KohakuTerrarium。请检查网络连接，然后再试一次。",
        "KohakuTerrarium をダウンロードできませんでした。インターネット接続を確認して、"
        "もう一度試してください。",
        "KohakuTerrarium을 다운로드하지 못했습니다. 인터넷 연결을 확인한 뒤 다시 시도하세요.",
        "KohakuTerrarium konnte nicht heruntergeladen werden. Prüfe die "
        "Internetverbindung und versuche es noch einmal.",
    ),
    DISK_FULL: (
        "磁碟已滿。KohakuTerrarium 在 {folder} 需要更多空間；請先清出一些空間，再試一次。",
        "磁盘已满。KohakuTerrarium 在 {folder} 需要更多空间；请先清出一些空间，再试一次。",
        "ディスクがいっぱいです。KohakuTerrarium は {folder} にもっと空きが必要です。"
        "空きを作ってから、もう一度試してください。",
        "디스크가 가득 찼습니다. KohakuTerrarium은 {folder}에 공간이 더 필요합니다. "
        "공간을 비운 뒤 다시 시도하세요.",
        "Die Festplatte ist voll. KohakuTerrarium braucht mehr Platz in {folder}. "
        "Schaffe Platz und versuche es noch einmal.",
    ),
    NOT_WRITABLE: (
        "KohakuTerrarium 無法寫入 {folder}。請讓你的帳號可以寫入這個資料夾，再試一次。",
        "KohakuTerrarium 无法写入 {folder}。请让你的账号可以写入这个文件夹，再试一次。",
        "KohakuTerrarium は {folder} に書き込めません。お使いのアカウントで書き込めるように"
        "してから、もう一度試してください。",
        "KohakuTerrarium이 {folder}에 쓸 수 없습니다. 사용 중인 계정에 쓰기 권한을 준 뒤 "
        "다시 시도하세요.",
        "KohakuTerrarium darf nicht in {folder} schreiben. Gib deinem Konto dort das "
        "Recht zum Schreiben und versuche es noch einmal.",
    ),
    BUSY: (
        "KohakuTerrarium 已經在啟動或更新。請等它完成，再試一次。",
        "KohakuTerrarium 已经在启动或更新。请等它完成，再试一次。",
        "KohakuTerrarium はすでに起動中か更新中です。終わるまで待ってから、もう一度試して"
        "ください。",
        "KohakuTerrarium이 이미 시작 중이거나 업데이트 중입니다. 끝날 때까지 기다린 뒤 "
        "다시 시도하세요.",
        "KohakuTerrarium wird gerade schon gestartet oder aktualisiert. Warte, bis das "
        "fertig ist, und versuche es noch einmal.",
    ),
    ONLY_MANAGER: (
        "KohakuTerrarium 是用 {manager} 安裝的。請使用：{command}",
        "KohakuTerrarium 是用 {manager} 安装的。请使用：{command}",
        "KohakuTerrarium は {manager} でインストールされています。次を使ってください: "
        "{command}",
        "KohakuTerrarium은 {manager}(으)로 설치되었습니다. 다음을 사용하세요: {command}",
        "KohakuTerrarium wurde mit {manager} installiert. Benutze: {command}",
    ),
    UNPACKING: (
        "正在解開 {version}，只需要做一次，可能要一兩分鐘。",
        "正在解压 {version}，只需要做一次，可能要一两分钟。",
        "{version} を展開しています。最初の一度だけで、1～2 分かかることがあります。",
        "{version}의 압축을 푸는 중입니다. 한 번만 하면 되며 1~2분 걸릴 수 있습니다.",
        "{version} wird entpackt, nur dieses eine Mal. Das kann ein, zwei Minuten dauern.",
    ),
    TRYING: (
        "正在試用",
        "正在试用",
        "動作を確認しています",
        "동작을 확인하는 중",
        "Wird ausprobiert",
    ),
    INSTALLED: (
        "KohakuTerrarium {version} 已安裝",
        "KohakuTerrarium {version} 已安装",
        "KohakuTerrarium {version} をインストールしました",
        "KohakuTerrarium {version} 설치 완료",
        "KohakuTerrarium {version} ist installiert",
    ),
    FIRST_START: (
        "正在啟動，第一次會久一點。",
        "正在启动，第一次会久一点。",
        "起動しています。初回は少し時間がかかります。",
        "시작하는 중입니다. 처음에는 조금 더 걸립니다.",
        "Wird gestartet. Beim ersten Mal dauert es etwas länger.",
    ),
}


def say(sentence: str, /, **values: str) -> str:
    """``sentence`` in the language of the system, filled in with ``values``."""
    language = system_language()
    if language in TRANSLATED:
        sentence = WORDS[sentence][TRANSLATED.index(language)]
    return sentence.format(**values)


__all__ = ["WORDS", "say"]
