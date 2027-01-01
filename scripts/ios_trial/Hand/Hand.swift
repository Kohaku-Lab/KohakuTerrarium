import XCTest

/// The finger of the trial: it adds the page that Safari shows to the home screen, and opens it there.
/// Each step leaves a picture and the list of what was on the screen in the folder OUT.
@MainActor
final class Hand: XCTestCase {
    lazy var safari = XCUIApplication(bundleIdentifier: "com.apple.mobilesafari")
    lazy var board = XCUIApplication(bundleIdentifier: "com.apple.springboard")
    let out = ProcessInfo.processInfo.environment["OUT"] ?? NSTemporaryDirectory()
    var step = 0

    func keep(_ what: String, _ app: XCUIApplication) {
        step += 1
        let path = "\(out)/\(String(format: "%02d", step))-\(what)"
        let picture = XCUIScreen.main.screenshot()
        try? picture.pngRepresentation.write(to: URL(fileURLWithPath: path + ".png"))
        try? app.debugDescription.write(toFile: path + ".txt", atomically: true, encoding: .utf8)
        let kept = XCTAttachment(screenshot: picture)
        kept.name = what
        kept.lifetime = .keepAlways
        add(kept)
    }

    /// What is called `label` and can be pressed, but is no part of the page itself.
    func find(_ label: String, in app: XCUIApplication) -> XCUIElement? {
        let named = NSPredicate(format: "label ==[c] %@ OR identifier ==[c] %@", label, label)
        let ofPage = app.webViews.descendants(matching: .any).matching(named)
            .allElementsBoundByIndex.prefix(8).map(\.frame)
        return app.descendants(matching: .any).matching(named).allElementsBoundByIndex.prefix(12)
            .last { $0.exists && $0.isHittable && !ofPage.contains($0.frame) }
    }

    func testAdd() {
        continueAfterFailure = true
        safari.activate()
        sleep(3)
        keep("safari", safari)
        let wanted = "Add to Home Screen"
        let ways = ["Continue", "Not Now", "View More", "Share", "ShareButton", "More", "MoreMenuButton",
                    "PageFormatMenuButton", "Page Menu", "Edit Actions…"]
        var pressed: [String: Int] = [:]
        var asked = false
        for _ in 0..<14 {
            if let add = find(wanted, in: safari) {
                add.tap()
                asked = true
                break
            }
            guard let way = ways.first(where: { pressed[$0, default: 0] < 2 && find($0, in: safari) != nil }),
                  let button = find(way, in: safari)
            else {
                safari.swipeUp()
                keep("swiped", safari)
                continue
            }
            pressed[way, default: 0] += 1
            button.tap()
            sleep(2)
            keep("after \(way)", safari)
        }
        XCTAssertTrue(asked, "no way to \(wanted)")
        for _ in 0..<10 {
            sleep(1)
            if let add = find("Add", in: safari) ?? find("Add", in: board) {
                keep("the question", safari)
                add.tap()
                sleep(3)
                keep("added", board)
                return
            }
        }
        keep("no Add", safari)
        XCTFail("no button Add")
    }

    func testOpen() {
        XCUIDevice.shared.press(.home)
        sleep(2)
        let named = NSPredicate(format: "label BEGINSWITH 'KT' OR label BEGINSWITH 'Kohaku'")
        for _ in 0..<5 {
            let icon = board.icons.matching(named).firstMatch
            if icon.exists && icon.isHittable {
                keep("home screen", board)
                icon.tap()
                sleep(5)
                keep("opened", board)
                return
            }
            board.swipeLeft()
            sleep(1)
        }
        keep("no icon", board)
        XCTFail("no icon of KT")
    }
}
