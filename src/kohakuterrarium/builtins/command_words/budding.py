"""What is said when a creature becomes two."""

# In the order zh-TW, zh-CN, ja, ko, de.
WORDS: dict[str, tuple[str, ...]] = {
    "Let this creature become two: the second goes on with the same past": (
        "讓這隻生物分化成兩隻：第二隻帶著同樣的過去往下走",
        "让这只生物分化成两只：新生物带着之前的全部上下文独立往下走",
        "このクリーチャーを 2 つに分ける：2 つ目は同じ過去を持って進みます",
        "이 크리처를 둘로 나누기: 둘째는 같은 과거를 가지고 이어 갑니다",
        "Diese Kreatur wird zu zweien: Die zweite macht mit derselben Vergangenheit weiter",
    ),
    "Have this bud tell the creature it came from what it learned, and leave": (
        "讓這隻芽體把學到的告訴原本那隻，然後離開",
        "让这只芽体把所得结论汇报给原生物，随后离开",
        "この芽に、学んだことを元のクリーチャーへ伝えてもらい、去らせる",
        "이 싹이 배운 것을 원래 크리처에게 알리고 떠나게 하기",
        "Dieser Ableger sagt der Kreatur, von der er stammt, was er gelernt hat, und geht",
    ),
    "{name} is an agent outside KohakuTerrarium. Its conversation is not here, so it cannot become two.": (
        "{name} 是 KohakuTerrarium 外面的 agent。它的對話不在這裡，所以不能分化。",
        "{name} 是 KohakuTerrarium 外部的 Agent。它的聊天记录不在这里，所以不能分化。",
        "{name} は KohakuTerrarium の外のエージェントです。会話がここにないので、2 つに分けられません。",
        "{name}은(는) KohakuTerrarium 밖의 에이전트입니다. 대화가 여기에 없어서 둘로 나눌 수 없습니다.",
        "{name} ist ein Agent außerhalb von KohakuTerrarium. Das Gespräch liegt nicht hier, deshalb kann er nicht zu zweien werden.",
    ),
    "{name} is run by another program, which keeps the conversation itself. It cannot be copied, so {name} cannot become two.": (
        "{name} 由另一個程式執行，對話存在那個程式裡，無法複製，所以 {name} 不能分化。",
        "{name} 由另一个程序运行，聊天记录存在那个程序里，无法复制，所以 {name} 不能分化。",
        "{name} は別のプログラムが動かしていて、会話もそのプログラムの中にあります。コピーできないので、{name} は 2 つに分けられません。",
        "{name}은(는) 다른 프로그램이 실행하며 대화도 그 프로그램 안에 있습니다. 복사할 수 없어서 {name}을(를) 둘로 나눌 수 없습니다.",
        "{name} wird von einem anderen Programm ausgeführt, das das Gespräch selbst aufbewahrt. Es lässt sich nicht kopieren, deshalb kann {name} nicht zu zweien werden.",
    ),
    "{name} has no saved session, so it cannot become two.": (
        "{name} 沒有存下紀錄，所以不能分化。",
        "{name} 没有保存对话记录，所以不能分化。",
        "{name} には保存されたセッションがないので、2 つに分けられません。",
        "{name}에는 저장된 세션이 없어서 둘로 나눌 수 없습니다.",
        "{name} hat keine gespeicherte Sitzung und kann deshalb nicht zu zweien werden.",
    ),
    "{name} is there now. It knows all that {of} knows, and goes on by itself.": (
        "{name} 來了。{of} 知道的它都知道，接下來各走各的。",
        "{name} 来了。{of} 知道的它都知道，接下来各走各的。",
        "{name} が生まれました。{of} の知っていることをすべて知っていて、ここからは自分で進みます。",
        "{name}이(가) 생겼습니다. {of}이(가) 아는 것을 모두 알고, 이제부터 스스로 나아갑니다.",
        "{name} ist jetzt da. Es weiß alles, was {of} weiß, und geht von hier an seinen eigenen Weg.",
    ),
    "Both work in {folder} and change the same files.": (
        "兩隻都在 {folder} 工作，會改到同一批檔案。",
        "两只都在 {folder} 里工作，会改到同一批文件。",
        "どちらも {folder} で作業し、同じファイルを変更します。",
        "둘 다 {folder}에서 작업하며 같은 파일을 바꿉니다.",
        "Beide arbeiten in {folder} und ändern dieselben Dateien.",
    ),
    "It works in a copy of the project of its own: {folder}, branch {branch}.": (
        "它在專案的另一份副本裡工作：{folder}，分支 {branch}。",
        "它在项目的另一份副本里工作：{folder}，分支 {branch}。",
        "プロジェクトの自分用のコピーで作業します：{folder}、ブランチ {branch}。",
        "프로젝트의 자기 사본에서 작업합니다: {folder}, 브랜치 {branch}.",
        "Es arbeitet in einer eigenen Kopie des Projekts: {folder}, Branch {branch}.",
    ),
    "{name} is no bud.": (
        "{name} 不是分化出來的。",
        "{name} 不是分化出来的。",
        "{name} は分かれて生まれたものではありません。",
        "{name}은(는) 나뉘어 생긴 크리처가 아닙니다.",
        "{name} ist kein Ableger.",
    ),
    "{name} writes down what {of} should know, and leaves after that.": (
        "{name} 會把 {of} 該知道的寫下來，然後離開。",
        "{name} 会把 {of} 该知道的写下来，然后离开。",
        "{name} は {of} が知っておくべきことを書き、そのあと去ります。",
        "{name}이(가) {of}이(가) 알아야 할 것을 적은 뒤 떠납니다.",
        "{name} schreibt auf, was {of} wissen sollte, und geht danach.",
    ),
}


def words(nth: int) -> dict[str, str]:
    """The sentences in the ``nth`` language."""
    return {english: translated[nth] for english, translated in WORDS.items()}


__all__ = ["WORDS", "words"]
