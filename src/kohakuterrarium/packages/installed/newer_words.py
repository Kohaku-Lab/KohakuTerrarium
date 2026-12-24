"""What is said about an installed package that is behind."""

from kohakuterrarium.utils.sentences import Table

NEWER = "{version} is there: {command}"
NEWER_STATE = "A newer state is there: {command}"
NEWER_THAN_LINK = "{version} is out; this one is a folder of your own"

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
    NEWER_THAN_LINK: (
        "{version} 已發布；這個是你自己的資料夾",
        "{version} 已发布；这个是你自己的文件夹",
        "{version} が公開されています。これは自分のフォルダーです",
        "{version} 버전이 나왔습니다. 이 패키지는 내 폴더입니다",
        "{version} ist erschienen; dieses hier ist ein eigener Ordner",
    ),
}
