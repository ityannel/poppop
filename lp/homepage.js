/* なつかしいホームページの飾り：動くデスクトップ、窓のバー、ニュースのテロップ、ステッカー、バッジ、マウスのキラキラ。
 * 中のデモ（lp.js）には触らない。飾りはすべて aria-hidden で、動きを減らす設定では止まる。
 */
(() => {
  const root = document.documentElement;
  const EN = root.lang === "en";
  const L = (ja, en) => (EN ? en : ja);
  const reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  const fine = window.matchMedia("(pointer: fine)").matches;
  const here = document.currentScript ? document.currentScript.src : location.href;
  const asset = (path) => new URL(path, here).href;
  const pop = (n) => asset(`img/pop/pop-${String(n).padStart(2, "0")}.webp`);
  const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);
  const rand = (a, b) => a + Math.random() * (b - a);
  root.classList.add("is-homepage");

  /* ---------- 動くデスクトップ：うしろの市松と、ふわふわ上っていく飾り ---------- */
  const desk = document.createElement("div");
  desk.className = "desk";
  desk.setAttribute("aria-hidden", "true");
  const KINDS = ["star", "star", "pop", "ring", "star", "pop", "plus"];
  const COLORS = ["#ff5fa8", "#ffd23f", "#3ddc97", "#59b8ff", "#a98bff", "#ff9f1c"];
  const count = window.innerWidth < 720 ? 10 : 18;
  let html = "";
  for (let i = 0; i < count; i += 1) {
    const kind = KINDS[i % KINDS.length];
    const style = [
      `left:${rand(1, 97).toFixed(1)}%`,
      `--s:${rand(.7, 1.5).toFixed(2)}`,
      `--t:${rand(18, 34).toFixed(1)}s`,
      `--d:-${rand(0, 34).toFixed(1)}s`,
      `--sway:${rand(14, 46).toFixed(0)}px`,
      `--c:${COLORS[i % COLORS.length]}`,
    ].join(";");
    html += kind === "pop"
      ? `<i class="fl fl-pop" style="${style}"><img src="${pop(1 + (i % 15))}" alt="" decoding="async" loading="lazy"></i>`
      : `<i class="fl fl-${kind}" style="${style}"></i>`;
  }
  desk.innerHTML = html;
  document.body.prepend(desk);

  /* ---------- ニュースのテロップ（いちばん上） ---------- */
  const NEWS = [
    L("ようこそ！ PopCorn のホームページへ", "Welcome to the PopCorn homepage!"),
    L("標準ライブラリが 110 こ ふえました", "110 new functions in the standard library"),
    L("エラーは日本語でかえってくる", "Errors come back in plain words"),
    L("インストールなしで、ブラウザで動く", "Runs in your browser, nothing to install"),
    L("AI にも聞ける（Ask）", "Ask the AI from your code (Ask)"),
    L("ただいまアルファ版", "Now in alpha"),
    L("ポップコーンは、さわるとはじける", "Tap the popcorn and it pops"),
  ];
  const nav = document.getElementById("nav");
  if (nav) {
    const ticker = document.createElement("div");
    ticker.className = "ticker";
    ticker.setAttribute("aria-hidden", "true");
    const items = NEWS.map((t) => `<span><b>★</b>${esc(t)}</span>`).join("");
    ticker.innerHTML = `<div class="ticker-track">${items}${items}</div>`;
    nav.after(ticker);
  }

  /* ---------- 窓のバー：data-win の名前で ---------- */
  document.querySelectorAll("[data-win]").forEach((el, i) => {
    const bar = document.createElement("div");
    bar.className = "win-bar";
    bar.setAttribute("aria-hidden", "true");
    bar.innerHTML = `<i class="win-box"></i><b>${esc(el.dataset.win)}</b><i class="win-spin"><img src="${pop(1 + ((i * 4) % 15))}" alt="" decoding="async"></i><i class="win-box win-zoom"></i>`;
    el.prepend(bar);
    el.classList.add("win");
  });

  /* ---------- トップのステッカー ---------- */
  const demo = document.querySelector(".hero-demo");
  if (demo) {
    demo.insertAdjacentHTML("beforeend", `<span class="sticker sticker-new" aria-hidden="true"><b>NEW!</b><small>${esc(L("標準ライブラリ +110", "+110 functions"))}</small></span>`);
  }

  /* ---------- 足もと：バッジと、工事中の看板 ---------- */
  const footer = document.querySelector(".footer-inner");
  if (footer) {
    const BADGES = [
      ["POPCORN", "1", "b-ink"],
      [">>", "PIPE", "b-yellow"],
      [L("エラー", "ERRORS"), L("日本語", "PLAIN"), "b-pink"],
      ["NO", "INSTALL", "b-mint"],
      ["PYTHON", "3.10+", "b-sky"],
      ["MADE IN", "HAKODATE", "b-lav"],
      ["CODE", "MIT", "b-orange"],
    ];
    footer.insertAdjacentHTML("beforeend", `
      <div class="badges" aria-hidden="true">${BADGES.map(([a, b, c], i) => `<span class="badge88 ${c}${i === 2 ? " blink" : ""}"><b>${esc(a)}</b><i>${esc(b)}</i></span>`).join("")}</div>
      <p class="construction"><span aria-hidden="true">🚧</span>${esc(L("アルファ版：ただいま工事中", "Alpha: under construction"))}<span aria-hidden="true">🚧</span></p>`);
  }

  /* ---------- マウスのキラキラ ---------- */
  if (reduced || !fine) return;
  const layer = document.createElement("div");
  layer.className = "sparkles";
  layer.setAttribute("aria-hidden", "true");
  document.body.append(layer);
  let last = 0;
  let live = 0;
  window.addEventListener("pointermove", (event) => {
    if (event.pointerType !== "mouse") return;
    const now = performance.now();
    if (now - last < 45 || live > 26) return;
    last = now;
    const s = document.createElement("i");
    s.className = "spark";
    s.style.cssText = `left:${event.clientX}px;top:${event.clientY}px;--c:${COLORS[Math.floor(Math.random() * COLORS.length)]};--dx:${rand(-18, 18).toFixed(0)}px;--dy:${rand(10, 34).toFixed(0)}px;--s:${rand(.6, 1.2).toFixed(2)}`;
    layer.append(s);
    live += 1;
    s.addEventListener("animationend", () => { s.remove(); live -= 1; }, { once: true });
  }, { passive: true });
})();
