"""What is said about an installed package that is behind."""

from kohakuterrarium.utils.wording.sentences import Table

NEWER = "{version} is there: {command}"
NEWER_STATE = "A newer state is there: {command}"
NEWER_THAN_LINK = "{version} is out; this one is a folder of your own"
NEWER_ONES = (
    "Newer versions of your packages are there: {names}. To update them: {command}"
)

# The translations are in the order of ``utils.sentences.LANGUAGES``.
WORDS: Table = {
    NEWER: (
        "已經有 {version}：{command}",
        "已经有 {version}：{command}",
        "{version} があります: {command}",
        "{version} 버전이 있습니다: {command}",
        "{version} ist da: {command}",
    ),
    NEWER_STATE: (
        "已經有更新的內容：{command}",
        "已经有更新的内容：{command}",
        "新しい内容があります: {command}",
        "새 내용이 있습니다: {command}",
        "Es gibt einen neueren Stand: {command}",
    ),
    NEWER_ONES: (
        "套件有較新的版本：{names}。全部更新：{command}",
        "以下扩展包有新版本：{names}。全部更新：{command}",
        "パッケージの新しいバージョンがあります: {names}。すべて更新: {command}",
        "패키지의 새 버전이 있습니다: {names}. 모두 업데이트: {command}",
        "Für deine Pakete gibt es neuere Versionen: {names}. Alle aktualisieren: {command}",
    ),
    NEWER_THAN_LINK: (
        "{version} 已發布；這個是你自己的資料夾",
        "{version} 已发布；这个是你自己的文件夹",
        "{version} が公開されています。これは自分のフォルダーです",
        "{version} 버전이 나왔습니다. 이 패키지는 내 폴더입니다",
        "{version} ist erschienen; dieses hier ist ein eigener Ordner",
    ),
}
