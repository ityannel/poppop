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
  const KINDS = ["star", "bubble", "pop", "ring", "star", "bubble", "pop", "plus", "bubble"];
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

  /* ---------- 窓のバー：data-win の名前で ---------- */
  const ARROW = '<svg viewBox="0 0 7 7" shape-rendering="crispEdges" aria-hidden="true"><path d="M3 0h1v1h1v1h1v1h-2v4h-1v-4h-2v-1h1v-1h1z"/></svg>';
  document.querySelectorAll("[data-win]").forEach((el, i) => {
    const bar = document.createElement("div");
    bar.className = "win-bar";
    bar.innerHTML = `<button type="button" class="win-box win-prev" data-go="-1" title="${esc(L("ひとつ前の窓へ", "Previous window"))}" aria-label="${esc(L("ひとつ前の窓へ", "Previous window"))}">${ARROW}</button><b aria-hidden="true">${esc(el.dataset.win)}</b><button type="button" class="win-spin" data-pop title="${esc(L("さわるとポップ", "Tap to pop"))}" aria-label="${esc(L("ポップする", "Pop"))}"><img src="${pop(1 + ((i * 4) % 15))}" alt="" decoding="async"></button><button type="button" class="win-box win-next" data-go="1" title="${esc(L("つぎの窓へ", "Next window"))}" aria-label="${esc(L("つぎの窓へ", "Next window"))}">${ARROW}</button>`;
    el.prepend(bar);
    el.classList.add("win");
  });
  document.addEventListener("click", (event) => {
    const go = event.target.closest(".win-bar [data-go]");
    if (!go) return;
    const wins = [...document.querySelectorAll("[data-win]")];
    const here = wins.indexOf(go.closest("[data-win]"));
    const next = here + Number(go.dataset.go);
    const target = next < 0 || next >= wins.length ? document.body : wins[next];
    if (target === document.body) window.scrollTo({ top: 0, behavior: reduced ? "auto" : "smooth" });
    else target.scrollIntoView({ behavior: reduced ? "auto" : "smooth", block: "start" });
  });

  /* ---------- トップのステッカー ---------- */
  const demo = document.querySelector(".hero-demo");
  if (demo) {
    demo.insertAdjacentHTML("beforeend", `<span class="sticker sticker-new" aria-hidden="true"><b>NEW!</b><strong>+110</strong><small>${esc(L("標準ライブラリ", "functions"))}</small></span>`);
  }

  /* ---------- 足もと（info.pop）：バッジ ---------- */
  const footer = document.querySelector(".footer-inner");
  if (footer) {
    const BADGES = [
      ["POPCORN", "1", "b-ink"],
      [">>", "PIPE", "b-yellow"],
      [L("エラー", "ERRORS"), L("日本語", "PLAIN"), "b-pink"],
      ["NO", "INSTALL", "b-mint"],
      ["PYTHON", "3.10+", "b-sky"],
      ["MADE IN", "HAKO\nDATE", "b-lav"],
    ];
    footer.insertAdjacentHTML("beforeend", `
      <div class="badges" aria-hidden="true">${BADGES.map(([a, b, c], i) => `<span class="badge88 ${c}${i === 2 ? " blink" : ""}"><b>${esc(a)}</b><i>${esc(b)}</i></span>`).join("")}</div>
      <p class="credits"><span>${esc(L("言語・ウェブサイト・キャラクター：", "Language, website, characters: "))}<a href="https://x.com/1itya" rel="noopener">${esc(L("いちゃ", "Itya"))}（@1itya）</a></span><span>${esc(L("音楽：", "Music: "))}<a href="https://x.com/sta0z" rel="noopener">${esc(L("たいよう", "Taiyo"))}（@sta0z）</a></span></p>`);
  }

  /* ---------- 昔のゲームの音：音がオンのときだけ、小さく ---------- */
  const soundIsOn = () => document.getElementById("soundToggle")?.getAttribute("aria-pressed") === "true";
  let audio = null;
  const blip = (freq, len = 0.04, vol = 0.03) => {
    if (!soundIsOn()) return;
    try {
      audio = audio || new (window.AudioContext || window.webkitAudioContext)();
      const t = audio.currentTime;
      const osc = audio.createOscillator();
      const gain = audio.createGain();
      osc.type = "square";
      osc.frequency.value = freq;
      gain.gain.setValueAtTime(vol, t);
      gain.gain.exponentialRampToValueAtTime(0.0001, t + len);
      osc.connect(gain).connect(audio.destination);
      osc.start(t);
      osc.stop(t + len + 0.02);
    } catch (error) { /* 音が出せない端末では鳴らさない */ }
  };

  /* ---------- 飾りを重ねる層（キラキラ・ドットのはじけ・ゲームの矢印） ---------- */
  const layer = document.createElement("div");
  layer.className = "sparkles";
  layer.setAttribute("aria-hidden", "true");
  document.body.append(layer);

  const burst = (x, y, n = 8) => {
    if (reduced) return;
    for (let i = 0; i < n; i += 1) {
      const a = (Math.PI * 2 * i) / n + rand(-0.25, 0.25);
      const d = rand(24, 46);
      const bit = document.createElement("i");
      bit.className = "px-bit";
      bit.style.cssText = `left:${x}px;top:${y}px;--c:${COLORS[i % COLORS.length]};--dx:${(Math.cos(a) * d).toFixed(0)}px;--dy:${(Math.sin(a) * d).toFixed(0)}px`;
      layer.append(bit);
      bit.addEventListener("animationend", () => bit.remove(), { once: true });
    }
  };
  document.addEventListener("pointerdown", (event) => {
    const hit = event.target.closest("button, a[href], [role='tab'], [role='button'], summary");
    if (!hit || hit.closest(".tray, .kernel")) return;
    burst(event.clientX, event.clientY);
  }, { passive: true });

  /* ---------- 窓はゲームのメニューのようにカクカク開き、見出しは会話のように1文字ずつ ---------- */
  const splitChars = (heading) => {
    const walker = document.createTreeWalker(heading, NodeFilter.SHOW_TEXT);
    const nodes = [];
    while (walker.nextNode()) nodes.push(walker.currentNode);
    nodes.forEach((node) => {
      if (!node.data.trim()) return;
      const frag = document.createDocumentFragment();
      Array.from(node.data).forEach((ch) => {
        if (/\s/.test(ch)) { frag.append(ch); return; }
        const span = document.createElement("span");
        span.className = "tw";
        span.textContent = ch;
        frag.append(span);
      });
      node.replaceWith(frag);
    });
    heading.classList.add("tw-wait");
  };
  const typeIn = (heading) => {
    const chars = heading.querySelectorAll(".tw");
    let i = 0;
    const step = () => {
      if (i > 0) chars[i - 1].classList.remove("tw-cur");
      if (i >= chars.length) { heading.classList.remove("tw-wait"); return; }
      chars[i].classList.add("tw-on", "tw-cur");
      if (i % 2 === 0) blip(i % 4 ? 988 : 784, 0.03, 0.02);
      i += 1;
      setTimeout(step, 60);
    };
    step();
  };
  const wins = [...document.querySelectorAll("[data-win]")];
  if (!reduced && "IntersectionObserver" in window) {
    const opener = new IntersectionObserver((entries) => {
      entries.forEach((entry) => {
        if (!entry.isIntersecting) return;
        const win = entry.target;
        opener.unobserve(win);
        win.classList.add("win-opening");
        blip(523, 0.05);
        setTimeout(() => blip(784, 0.07), 90);
        const done = () => win.classList.remove("win-wait", "win-opening");
        win.addEventListener("animationend", (event) => { if (event.target === win) done(); });
        setTimeout(done, 1400);
        const heading = win.querySelector(".tw-wait");
        if (heading) setTimeout(() => typeIn(heading), 480);
      });
    }, { rootMargin: "0px 0px -12% 0px" });
    wins.forEach((win) => {
      win.classList.add("win-wait");
      const heading = win.querySelector(".section-head h2, .finale h2");
      if (heading) splitChars(heading);
      opener.observe(win);
    });
  }

  /* ---------- 「タップ」などの印：押すと動いて、その窓でさわれる所が光る ---------- */
  const TARGETS = {
    tap: "button, a.btn, [role='tab'], summary, label.switch",
    drag: "[draggable='true'], #labPalette button",
    hold: ".hold-btn",
    type: "textarea, input[type='text']",
  };
  const shown = (el) => el.getClientRects().length && !el.closest(".section-head, .win-bar, [hidden]") && getComputedStyle(el).visibility !== "hidden";
  let pointer = null;
  const poke = (how) => {
    const kind = (how.className.match(/how-(\w+)/) || [])[1];
    how.classList.remove("poke");
    void how.offsetWidth;
    how.classList.add("poke");
    blip(660, 0.05);
    setTimeout(() => blip(990, 0.07), 70);
    const r = how.getBoundingClientRect();
    burst(r.left + 10, r.top + r.height / 2, 10);
    const section = how.closest("section");
    if (!section || !TARGETS[kind]) return;
    const targets = [...section.querySelectorAll(TARGETS[kind])].filter(shown).slice(0, 30);
    targets.forEach((el, i) => {
      el.animate([
        { outline: "3px dashed #ff5fa8", outlineOffset: "5px", easing: "step-end" },
        { outline: "3px dashed #2f6bff", outlineOffset: "2px", easing: "step-end" },
        { outline: "3px dashed #ff5fa8", outlineOffset: "5px" },
      ], { duration: 320, iterations: 4, delay: reduced ? 0 : i * 40 });
    });
    const first = targets[0];
    if (!first) return;
    const fr = first.getBoundingClientRect();
    if (fr.top < 70 || fr.bottom > window.innerHeight - 20) first.scrollIntoView({ behavior: reduced ? "auto" : "smooth", block: "center" });
    setTimeout(() => {
      const box = first.getBoundingClientRect();
      if (pointer) pointer.remove();
      pointer = document.createElement("i");
      pointer.className = "game-cursor";
      pointer.style.cssText = `left:${Math.max(4, box.left - 26)}px;top:${box.top + box.height / 2}px`;
      layer.append(pointer);
      const mine = pointer;
      setTimeout(() => mine.remove(), 1600);
    }, fr.top < 70 || fr.bottom > window.innerHeight - 20 ? 420 : 0);
  };
  document.querySelectorAll(".section-head .how").forEach((how) => {
    how.setAttribute("role", "button");
    how.setAttribute("tabindex", "0");
    how.addEventListener("click", () => poke(how));
    how.addEventListener("keydown", (event) => {
      if (event.key !== "Enter" && event.key !== " ") return;
      event.preventDefault();
      poke(how);
    });
  });

  /* ---------- マウスのキラキラ ---------- */
  if (reduced || !fine) return;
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
