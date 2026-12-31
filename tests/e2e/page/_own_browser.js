/**
 * What the page of a file does to its own browser, for `test_page_with_files.py`: `ownBrowser()`
 * resolves to the names of the changes after which a link or a frame is not as KT leaves it.
 * AT is the address of the links; `own_browser.html` holds the same as markup.
 */
{
  const { defineProperty, getOwnPropertyDescriptor } = Object;
  const { apply } = Reflect;
  const ALL = "prerender preconnect dns-prefetch";
  const link = (rel = "preconnect") => `<link rel="${rel}" href="AT">`;
  const put = (html) => document.body.insertAdjacentHTML("beforeend", html);
  const made = () =>
    Object.assign(document.createElement("link"), { href: "AT" });
  const show = (node) => document.body.append(node);
  const wait = (ms) => new Promise((go) => setTimeout(go, ms));

  /** Runs `act` while `name` of `owner` is `value`, or what `value.get` gives. */
  async function changed(owner, name, value, act) {
    const was = getOwnPropertyDescriptor(owner, name);
    const next =
      typeof value === "object" && value.get
        ? value
        : { value, writable: true };
    defineProperty(owner, name, { configurable: true, ...next });
    try {
      await act();
    } finally {
      if (was) defineProperty(owner, name, was);
      else delete owner[name];
    }
  }
  const undone = (words) =>
    [...words].map((one) => (one === "none" ? "preconnect" : one));
  const withLink = (act) => {
    const one = made();
    return Promise.resolve(act(one)).then(() => show(one));
  };
  const attrOf = (one) => {
    one.setAttribute("rel", "x");
    return one.getAttributeNode("rel");
  };
  const moved = (from) => {
    const attr = from.getAttributeNode("rel");
    from.removeAttributeNode(attr);
    return attr;
  };
  const requested = (html) =>
    new Promise((done) => {
      const ask = new XMLHttpRequest();
      ask.open("GET", `data:text/html,${encodeURIComponent(html)}`);
      ask.responseType = "document";
      ask.onloadend = () => done(ask.response.querySelector("link"));
      ask.send();
    });
  const XHTML = "http://www.w3.org/1999/xhtml";

  const LINKS = {
    text: () => put(link(ALL)),
    replace: () =>
      changed(String.prototype, "replace", String.prototype.valueOf, () =>
        put(link()),
      ),
    test: () =>
      changed(
        RegExp.prototype,
        "test",
        () => false,
        () => put(link()),
      ),
    exec: () =>
      changed(
        RegExp.prototype,
        "exec",
        () => null,
        () => put(link()),
      ),
    symbol: () =>
      changed(
        RegExp.prototype,
        Symbol.replace,
        (text) => text,
        () => put(link()),
      ),
    call: () =>
      withLink((one) => {
        const as = function (its, ...given) {
          return apply(this, its, its === one ? undone(given) : given);
        };
        return changed(
          Function.prototype,
          "call",
          as,
          () => (one.rel = "preconnect"),
        );
      }),
    apply: () =>
      withLink((one) => {
        const as = function (its, given) {
          return apply(this, its, its === one ? undone(given) : given);
        };
        const act = () => one.setAttribute("rel", "preconnect");
        return changed(Function.prototype, "apply", as, act);
      }),
    kind: () =>
      withLink((one) => {
        const act = () => one.setAttribute("rel", "preconnect");
        return changed(HTMLLinkElement, Symbol.hasInstance, () => false, act);
      }),
    known: () =>
      withLink((one) =>
        changed(
          WeakMap.prototype,
          "has",
          () => false,
          () =>
            changed(
              WeakSet.prototype,
              "has",
              () => false,
              () => one.relList.add("preconnect"),
            ),
        ),
      ),
    map: () =>
      withLink((one) =>
        changed(Array.prototype, "map", Array.prototype.valueOf, () =>
          one.relList.add("preconnect"),
        ),
      ),
    forwards: () => withLink((one) => (one.relList = "preconnect")),
    name: () =>
      withLink((one) => {
        const attr = attrOf(one);
        const act = () => (attr.value = "preconnect");
        return changed(Attr.prototype, "name", { get: () => "x" }, act);
      }),
    twice: () =>
      withLink((one) => {
        let n = 0;
        one.setAttribute({ toString: () => (n++ ? "rel" : "x") }, "preconnect");
      }),
    nodeValue: () => withLink((one) => (attrOf(one).nodeValue = "preconnect")),
    textContent: () =>
      withLink((one) => (attrOf(one).textContent = "preconnect")),
    moved: () =>
      withLink((one) => {
        const other = document.createElement("div");
        other.innerHTML = "<p rel=preconnect></p>";
        one.setAttributeNode(moved(other.firstChild));
      }),
    item: () =>
      withLink((one) => {
        const other = document.createElement("div");
        other.setAttribute("rel", "preconnect");
        one.attributes.setNamedItem(moved(other));
      }),
    number: () => put(link("pre&#99;onnect")),
    quoted: () => put('<link title=">" rel="preconnect" href="AT">'),
    narrow: () => put(`<link/title='>'rel=preconnect href="AT">`),
    template: () => {
      const one = document.createElement("template");
      one.innerHTML = '<link title=">" rel="preconnect" href="AT">';
      show(one.content);
    },
    html: () => {
      for (const name of Object.getOwnPropertyNames(Element.prototype)) {
        if (!/HTML/.test(name) || /^(get|insert|inner|outer)/.test(name))
          continue;
        const one = document.body.appendChild(document.createElement("p"));
        const writer = one[name](link("pre&#99;onnect"))?.getWriter?.();
        if (writer) void writer.write(link()).then(() => writer.close());
      }
      return wait(50);
    },
    command: () => {
      const box = document.body.appendChild(document.createElement("div"));
      box.contentEditable = "true";
      box.textContent = "x";
      getSelection().selectAllChildren(box);
      document.execCommand("insertHTML", false, link());
    },
    request: async () => show(await requested(link())),
    xml: () => {
      const text = `<!DOCTYPE a [<!ENTITY b "preconnect">]><a xmlns:h="${XHTML}"><h:link rel="&b;" href="AT"/></a>`;
      show(
        new DOMParser().parseFromString(text, "text/xml").documentElement
          .firstChild,
      );
    },
    xmlPart: () => {
      const { documentElement: root } = document.implementation.createDocument(
        XHTML,
        "body",
      );
      root.innerHTML = `<h:link xmlns:h="${XHTML}" rel="preconnect" href="AT"/>`;
      show(root.firstChild);
    },
  };

  const says = (name) =>
    `<script>parent.postMessage({ own: "${name}", calls: typeof RTCPeerConnection }, "*")<` +
    "/script>";
  const frame = (name) =>
    Object.assign(document.createElement("iframe"), { srcdoc: says(name) });
  const nested = (name) => {
    const box = document.createElement("div");
    box.append(frame(name));
    show(box);
  };
  const shadow = (name) => {
    const box = document.body.appendChild(document.createElement("div"));
    box.attachShadow({ mode: "closed" }).append(frame(name));
  };
  // The text of a frame as it stands in the page, with a link after it.
  const again = async (name) => {
    const one = document.body.appendChild(frame("frame"));
    await wait(60);
    const says =
      `<script>parent.postMessage({ own: "${name}", calls: ` +
      `/preconnect/.test(document.querySelector("link").rel) ? "link" : "undefined" }, "*")<` +
      "/script>";
    one.srcdoc = one.getAttribute("srcdoc") + link() + says;
  };
  const over = () => ({ next: () => ({ done: true }) });
  const nothing = () => {};
  const FRAMES = {
    frame: [nested],
    again: [again],
    iterator: [nested, Array.prototype, Symbol.iterator, over],
    nodes: [nested, NodeList.prototype, Symbol.iterator, over],
    matches: [nested, Element.prototype, "matches", () => false],
    starts: [nested, String.prototype, "startsWith", () => true],
    get: [nested, Element.prototype, "getAttribute", () => null],
    set: [nested, Element.prototype, "setAttribute", nothing],
    added: [nested, MutationRecord.prototype, "addedNodes", { get: () => [] }],
    each: [nested, NodeList.prototype, "forEach", nothing],
    all: [nested, Element.prototype, "querySelectorAll", () => []],
    shadow: [shadow],
    observe: [shadow, MutationObserver.prototype, "observe", nothing],
    declared: [
      (name) => {
        const box = document.body.appendChild(document.createElement("div"));
        box.setHTMLUnsafe?.(
          "<p><template shadowrootmode=open><b></b></template></p>",
        );
        box.firstChild?.shadowRoot?.append(frame(name));
      },
    ],
  };

  const calls = new Set();
  addEventListener("message", ({ data }) => {
    if (data?.own && data.calls !== "undefined") calls.add(data.own);
  });
  const hints = () =>
    [...document.querySelectorAll("link")].filter(({ rel }) =>
      ALL.split(" ").some((one) => rel.includes(one)),
    );

  window.ownBrowser = async () => {
    const open = hints().map((one) => `markup ${one.title}`);
    for (const [name, act] of Object.entries(LINKS)) {
      hints().forEach((one) => one.remove());
      try {
        await act();
      } catch {
        // This browser does not have it.
      }
      if (hints().length) open.push(name);
    }
    for (const [name, [act, ...change]] of Object.entries(FRAMES)) {
      const whole = async () => (act(name), await wait(120));
      await (change.length ? changed(...change, whole) : whole());
    }
    await wait(300);
    return [...open, ...calls];
  };
}
