"""What is said of a terrarium recipe, beside what is said of any config."""

WORDS: dict[str, tuple[str, ...]] = {
    "`{where}` names the channel '{name}', which the recipe does not declare": (
        "`{where}` 寫了頻道「{name}」，但這份配方沒有宣告它",
        "`{where}` 写了频道“{name}”，但这份配方没有声明它",
        "`{where}` にチャンネル「{name}」がありますが、このレシピでは宣言されていません",
        "`{where}`에 채널 '{name}'이(가) 있지만 이 레시피에는 선언되어 있지 않습니다",
        "`{where}` nennt den Kanal „{name}“, den das Rezept nicht deklariert",
    ),
    "`{where}` names the channel '{name}', which the recipe does not declare; did you mean '{meant}'?": (
        "`{where}` 寫了頻道「{name}」，但這份配方沒有宣告它；你是不是要寫「{meant}」？",
        "`{where}` 写了频道“{name}”，但这份配方没有声明它；你是不是要写“{meant}”？",
        "`{where}` にチャンネル「{name}」がありますが、このレシピでは宣言されていません。「{meant}」のことですか？",
        "`{where}`에 채널 '{name}'이(가) 있지만 이 레시피에는 선언되어 있지 않습니다. '{meant}'인가요?",
        "`{where}` nennt den Kanal „{name}“, den das Rezept nicht deklariert; ist „{meant}“ gemeint?",
    ),
    "The output of '{name}' is wired to '{target}', and no creature of the team has that name": (
        "「{name}」的輸出接到「{target}」，但團隊裡沒有叫這個名稱的生物",
        "“{name}”的输出接到“{target}”，但团队里没有叫这个名称的生物",
        "「{name}」の出力は「{target}」につながっていますが、チームにその名前のクリーチャーはいません",
        "'{name}'의 출력이 '{target}'(으)로 연결되어 있지만 팀에 그런 이름의 크리처가 없습니다",
        "Die Ausgabe von „{name}“ geht an „{target}“, und keine Kreatur des Teams heißt so",
    ),
    "The output of '{name}' is wired to '{target}', and no creature of the team has that name; did you mean '{meant}'?": (
        "「{name}」的輸出接到「{target}」，但團隊裡沒有叫這個名稱的生物；你是不是要寫「{meant}」？",
        "“{name}”的输出接到“{target}”，但团队里没有叫这个名称的生物；你是不是要写“{meant}”？",
        "「{name}」の出力は「{target}」につながっていますが、チームにその名前のクリーチャーはいません。「{meant}」のことですか？",
        "'{name}'의 출력이 '{target}'(으)로 연결되어 있지만 팀에 그런 이름의 크리처가 없습니다. '{meant}'인가요?",
        "Die Ausgabe von „{name}“ geht an „{target}“, und keine Kreatur des Teams heißt so; ist „{meant}“ gemeint?",
    ),
    "The output of '{name}' is wired to 'root', and the team has no privileged creature": (
        "「{name}」的輸出接到 'root'，但團隊裡沒有特權生物",
        "“{name}”的输出接到 'root'，但团队里没有特权生物",
        "「{name}」の出力は 'root' につながっていますが、チームに特権クリーチャーはいません",
        "'{name}'의 출력이 'root'(으)로 연결되어 있지만 팀에 특권 크리처가 없습니다",
        "Die Ausgabe von „{name}“ geht an 'root', und das Team hat keine privilegierte Kreatur",
    ),
    "`root.name` has no effect: the root is always called `root`": (
        "`root.name` 沒有作用：root 永遠叫做 `root`",
        "`root.name` 没有作用：root 永远叫做 `root`",
        "`root.name` は効きません。root の名前はいつも `root` です",
        "`root.name`은(는) 효과가 없습니다. root의 이름은 항상 `root`입니다",
        "`root.name` hat keine Wirkung: Die Wurzel heißt immer `root`",
    ),
    "Terrarium recipe contains duplicate logical creature name(s): {names}. Logical creature names must be unique within one recipe.": (
        "這份配方裡有好幾隻生物同名：{names}。同一份配方裡，每隻生物的名稱都要不同。",
        "这份配方里有好几只生物同名：{names}。同一份配方里，每只生物的名称都要不同。",
        "このレシピには同じ名前のクリーチャーが複数あります: {names}。一つのレシピの中では、名前はすべて違っていなければなりません。",
        "이 레시피에 이름이 같은 크리처가 여럿 있습니다: {names}. 한 레시피 안에서는 이름이 모두 달라야 합니다.",
        "Mehrere Kreaturen des Rezepts heißen gleich: {names}. In einem Rezept braucht jede ihren eigenen Namen.",
    ),
    "Terrarium recipe cannot declare both a root section and a regular creature named 'root'": (
        "這份配方有 `root:`，就不能再有一個名叫 'root' 的生物",
        "这份配方有 `root:`，就不能再有一个名叫 'root' 的生物",
        "このレシピには `root:` があるので、'root' という名前のクリーチャーはほかに置けません",
        "이 레시피에는 `root:`가 있으므로 이름이 'root'인 크리처를 따로 둘 수 없습니다",
        "Das Rezept hat `root:`, also darf keine andere Kreatur 'root' heißen",
    ),
    "Terrarium recipe contains duplicate creature name alias(es): {names}. Display and configured names must be unique within one graph.": (
        "團隊裡有好幾隻生物用到同一個名稱：{names}。每隻生物的名稱都要不同。",
        "团队里有好几只生物用到同一个名称：{names}。每只生物的名称都要不同。",
        "チームの複数のクリーチャーが同じ名前を使っています: {names}。名前はすべて違っていなければなりません。",
        "팀의 여러 크리처가 같은 이름을 씁니다: {names}. 이름은 모두 달라야 합니다.",
        "Mehrere Kreaturen des Teams haben denselben Namen: {names}. Jede braucht ihren eigenen.",
    ),
}
