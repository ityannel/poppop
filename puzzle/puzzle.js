// PopCorn スキャン・パズル
// 印刷したカードの QR を読んで 1 行のプログラムを組み立て、
// Playground と同じワーカー（本物の PopCorn インタプリタ）で実行して答え合わせをする。
(() => {
  "use strict";

  const $ = (id) => document.getElementById(id);
  const CLEARED_KEY = "popcorn.puzzle.cleared";
  const SAME_CARD_COOLDOWN_MS = 1800;
  const SCAN_INTERVAL_MS = 120;
  const KIND_NAME = { value: "値", tool: "道具", end: "おわり" };

  let data = null;
  let cards = new Map();
  let levelIndex = 0; // -1 = じゆうに作る
  // 読んだ順。ピンクの「おわり」から読みはじめたら逆向き（プログラムは反対にしたもの）
  let reads = [];
  let hintStep = 0;
  let running = false;
  let ready = false;
  let worker = null;
  let stdout = [];
  let stderr = [];
  let lastRead = { id: null, at: 0 };
  let stream = null;
  let detector = null;
  let scanTimer = 0;
  let toastTimer = 0;
  let audio = null;

  const canvas = document.createElement("canvas");
  const ctx = canvas.getContext("2d", { willReadFrequently: true });

  // ---------- 記録 ----------
  function readCleared() {
    try { return new Set(JSON.parse(localStorage.getItem(CLEARED_KEY) || "[]")); } catch { return new Set(); }
  }
  function markCleared(id) {
    const set = readCleared();
    set.add(id);
    try { localStorage.setItem(CLEARED_KEY, JSON.stringify([...set])); } catch { /* 保存できなくても遊べる */ }
  }

  // ---------- 表示 ----------
  function toast(text) {
    const el = $("toast");
    el.textContent = text;
    el.hidden = false;
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => { el.hidden = true; }, 2600);
  }

  function setStatus(text) { $("scanStatus").textContent = text; }

  function level() { return levelIndex >= 0 ? data.levels[levelIndex] : null; }

  function renderLevels() {
    const cleared = readCleared();
    const box = $("levels");
    box.innerHTML = "";
    data.levels.forEach((lv, i) => {
      const b = document.createElement("button");
      b.type = "button";
      b.textContent = String(i + 1);
      b.title = lv.title;
      b.setAttribute("aria-label", `お題 ${i + 1}: ${lv.title}${cleared.has(lv.id) ? "（クリア）" : ""}`);
      if (cleared.has(lv.id)) b.classList.add("cleared");
      if (i === levelIndex) b.classList.add("current");
      b.addEventListener("click", () => selectLevel(i));
      box.appendChild(b);
    });
  }

  function renderGoal() {
    const lv = level();
    $("hint").hidden = true;
    hintStep = 0;
    if (lv) {
      $("goalTitle").textContent = `お題 ${levelIndex + 1}：${lv.title}`;
      $("goalOutput").textContent = lv.output;
      $("goalNote").textContent = "この結果が画面に出るように、カードをならべよう。";
      $("hintBtn").disabled = false;
    } else {
      $("goalTitle").textContent = "じゆうに作る";
      $("goalOutput").textContent = "？";
      $("goalNote").textContent = "好きなカードをつないで、何が出るか試してみよう。";
      $("hintBtn").disabled = true;
    }
    $("freeBtn").textContent = lv ? "じゆうに作る" : "お題にもどる";
  }

  function sourceOf(seq) {
    return seq.map((id) => cards.get(id).code).join(" ");
  }

  function isReverse() {
    return reads.length > 0 && cards.get(reads[0]).kind === "end";
  }

  function program() {
    return isReverse() ? reads.slice().reverse() : reads.slice();
  }

  function isComplete() {
    if (reads.length < 2) return false;
    const last = cards.get(reads[reads.length - 1]).kind;
    return isReverse() ? last === "value" : last === "end";
  }

  function renderAssembly() {
    const sequence = program();
    const box = $("assembly");
    box.innerHTML = "";
    if (!sequence.length) {
      const span = document.createElement("span");
      span.className = "empty";
      span.textContent = "まだカードがありません。黄色い値カードか、ピンクのおわりカードから読んでね。";
      box.appendChild(span);
    }
    for (const id of sequence) {
      const card = cards.get(id);
      const chip = document.createElement("span");
      chip.className = `chip ${card.kind}`;
      const code = document.createElement("span");
      code.textContent = card.code;
      const small = document.createElement("small");
      small.textContent = card.label;
      chip.append(code, small);
      box.appendChild(chip);
    }
    const src = $("source");
    src.hidden = !sequence.length;
    src.textContent = sourceOf(sequence);
    $("undoBtn").disabled = !reads.length || running;
    $("clearBtn").disabled = !reads.length || running;
    $("runBtn").disabled = !reads.length || running || !ready;
    for (const b of $("deck").querySelectorAll("button")) {
      b.disabled = sequence.includes(b.dataset.id) || running;
    }
  }

  function renderDeck() {
    const deck = $("deck");
    deck.innerHTML = "";
    for (const card of data.cards) {
      const b = document.createElement("button");
      b.type = "button";
      b.className = card.kind;
      b.dataset.id = card.id;
      b.textContent = card.code;
      const small = document.createElement("small");
      small.textContent = `${KIND_NAME[card.kind]}・${card.label}`;
      b.appendChild(small);
      b.addEventListener("click", () => addCard(card.id));
      deck.appendChild(b);
    }
  }

  function clearResult() {
    const r = $("result");
    r.hidden = true;
    r.className = "result";
    r.innerHTML = "";
  }

  function showResult(kind, title, output, note) {
    const r = $("result");
    r.className = `result ${kind}`;
    r.innerHTML = "";
    const p = document.createElement("p");
    p.className = "big";
    p.textContent = title;
    r.appendChild(p);
    if (output !== null) {
      const pre = document.createElement("pre");
      pre.textContent = output === "" ? "（何も表示されなかったよ）" : output;
      r.appendChild(pre);
    }
    if (note) {
      const n = document.createElement("p");
      n.textContent = note;
      r.appendChild(n);
    }
    r.hidden = false;
  }

  function selectLevel(i) {
    levelIndex = i;
    reads = [];
    clearResult();
    renderLevels();
    renderGoal();
    renderAssembly();
  }

  // ---------- カードを足す ----------
  function addCard(id) {
    if (running) return;
    const card = cards.get(id);
    if (!card) return;
    if (reads.includes(id)) {
      toast("そのカードはもう入っているよ。次のカードをかざしてね。");
      return;
    }
    if (isComplete()) {
      toast("もう完成しているよ。やり直すときは「ぜんぶ消す」を押してね。");
      return;
    }
    if (!reads.length && card.kind === "tool") {
      toast("はしのカードから始めよう！ 黄色い「値」か、ピンクの「おわり」から。");
      return;
    }
    if (reads.length && isReverse() && card.kind === "end") {
      toast("ピンクの「おわり」カードは 1 枚だけだよ。");
      return;
    }
    if (reads.length && !isReverse() && card.kind === "value") {
      toast("黄色い「値」カードは最初の 1 枚だけだよ。");
      return;
    }
    clearResult();
    reads.push(id);
    pop();
    flash();
    renderAssembly();
    if (isComplete()) {
      setStatus("完成！ 実行しています…");
      setTimeout(run, 350);
    } else {
      setStatus(`「${card.code}」を読んだよ。次のカードをかざしてね。`);
    }
  }

  // ---------- 実行と答え合わせ ----------
  function startWorker() {
    worker = new Worker("../playground-worker.js");
    worker.addEventListener("message", (event) => {
      const m = event.data || {};
      if (m.type === "ready") {
        ready = true;
        setStatus(stream ? "カードを 1 枚ずつ枠の中にかざしてね。" : "準備 OK！ カメラをつけて、カードをかざしてね。");
        renderAssembly();
      } else if (m.type === "boot-error") {
        setStatus("PopCorn を読み込めませんでした。ネットにつながっているか確かめて、ページを読み込み直してね。");
      } else if (m.type === "stream") {
        (m.channel === "stderr" ? stderr : stdout).push(String(m.text));
      } else if (m.type === "result") {
        finish(m);
      } else if (m.type === "input") {
        // パズルでは入力を使わない。止まらないよう空で返す。
        worker.postMessage({ type: "input-result", id: m.id, value: "" });
      }
    });
    // 最初の 1 回でインタプリタを起動しておく（来場者を待たせないため）
    worker.postMessage({ type: "validate-source", source: "1.", requestId: "warmup" });
  }

  function run() {
    if (running || !reads.length) return;
    if (!ready) {
      toast("PopCorn を準備中です。少し待ってね。");
      return;
    }
    if (!isComplete()) {
      toast(isReverse() ? "最後に黄色い「値」カードを読もう！" : "最後にピンクの「>> Display.」カードをつなげよう！");
      return;
    }
    running = true;
    stdout = [];
    stderr = [];
    renderAssembly();
    worker.postMessage({ type: "run", source: sourceOf(program()) });
  }

  function finish(m) {
    running = false;
    const output = stdout.join("\n").replace(/\s+$/, "");
    const lv = level();
    if (!m.ok) {
      const loc = window.PopCornLocalization;
      const message = loc ? loc.localizeError(String(m.error || "")) : String(m.error || "");
      showResult("ng", "エラーになっちゃった", null,
        `${message} カードの組み合わせを変えてみよう。`);
      setStatus("「1 枚もどす」でやり直せるよ。");
    } else if (!lv) {
      showResult("ok", "動いた！", output, "ほかのカードも試してみよう。");
      setStatus("「ぜんぶ消す」で新しいプログラムを作れるよ。");
    } else if (output === lv.output) {
      markCleared(lv.id);
      renderLevels();
      const next = levelIndex + 1 < data.levels.length;
      showResult("ok", "せいかい！🍿", output,
        next ? "次のお題に進もう。" : "ぜんぶクリア！ PopCorn マスターだね。");
      setStatus("せいかい！");
      celebrate();
      if (next) addNextButton();
    } else {
      showResult("ng", "おしい！ 出てきたのはこれ", output,
        `お題は「${lv.output}」。カードを入れかえてみよう。`);
      setStatus("「1 枚もどす」でやり直せるよ。");
    }
    renderAssembly();
  }

  function addNextButton() {
    const b = document.createElement("button");
    b.type = "button";
    b.className = "btn primary";
    b.textContent = "次のお題へ";
    b.style.marginTop = "10px";
    b.addEventListener("click", () => selectLevel(levelIndex + 1));
    $("result").appendChild(b);
    b.focus();
  }

  // ---------- ヒント ----------
  function showHint() {
    const lv = level();
    if (!lv) return;
    hintStep += 1;
    const el = $("hint");
    if (hintStep === 1) {
      el.textContent = lv.hint;
    } else if (hintStep === 2) {
      el.textContent = `${lv.hint} カードは ${lv.answer.length} 枚使うよ。`;
    } else {
      el.textContent = `答えの一つ：${sourceOf(lv.answer)}`;
    }
    el.hidden = false;
  }

  // ---------- カメラ ----------
  async function startCamera() {
    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
      setStatus("この端末ではカメラが使えません。下の「カメラなしで遊ぶ」から遊べます。");
      $("deckBox").open = true;
      return;
    }
    try {
      stream = await navigator.mediaDevices.getUserMedia({
        video: { facingMode: "environment", width: { ideal: 1280 }, height: { ideal: 720 } },
        audio: false,
      });
    } catch {
      setStatus("カメラを使えませんでした。許可を確かめるか、「カメラなしで遊ぶ」を使ってね。");
      $("deckBox").open = true;
      return;
    }
    const video = $("video");
    video.srcObject = stream;
    await video.play().catch(() => {});
    $("placeholder").hidden = true;
    $("frame").hidden = false;
    if ("BarcodeDetector" in window) {
      try {
        const formats = await window.BarcodeDetector.getSupportedFormats();
        if (formats.includes("qr_code")) detector = new window.BarcodeDetector({ formats: ["qr_code"] });
      } catch { detector = null; }
    }
    setStatus(ready ? "カードを 1 枚ずつ枠の中にかざしてね。" : "カメラ OK。PopCorn の準備が終わるまで少し待ってね。");
    scanLoop();
  }

  async function readFrame() {
    const video = $("video");
    if (video.readyState < 2 || !video.videoWidth) return null;
    if (detector) {
      const codes = await detector.detect(video);
      return codes.length ? codes.map((c) => c.rawValue) : null;
    }
    const scale = Math.min(1, 640 / video.videoWidth);
    canvas.width = Math.round(video.videoWidth * scale);
    canvas.height = Math.round(video.videoHeight * scale);
    ctx.drawImage(video, 0, 0, canvas.width, canvas.height);
    const image = ctx.getImageData(0, 0, canvas.width, canvas.height);
    const code = window.jsQR(image.data, image.width, image.height, { inversionAttempts: "dontInvert" });
    return code ? [code.data] : null;
  }

  function scanLoop() {
    clearTimeout(scanTimer);
    scanTimer = setTimeout(async () => {
      try {
        const values = await readFrame();
        if (values) for (const v of values) handleCode(v);
      } catch { /* 1 フレーム読めなくても次で読む */ }
      if (stream) scanLoop();
    }, SCAN_INTERVAL_MS);
  }

  function handleCode(text) {
    if (typeof text !== "string" || !text.startsWith(data.qrPrefix)) return;
    const id = text.slice(data.qrPrefix.length);
    if (!cards.has(id)) return;
    const now = Date.now();
    if (lastRead.id === id && now - lastRead.at < SAME_CARD_COOLDOWN_MS) {
      lastRead.at = now;
      return;
    }
    lastRead = { id, at: now };
    if (!ready) {
      toast("PopCorn を準備中です。少し待ってね。");
      return;
    }
    // 直前に読んだカードを、かざしたままにしているだけなら知らせない
    if (reads[reads.length - 1] === id) return;
    addCard(id);
  }

  function flash() {
    const cam = $("camera");
    cam.classList.add("flash");
    setTimeout(() => cam.classList.remove("flash"), 300);
  }

  // ---------- 音と演出 ----------
  function pop() {
    try {
      audio = audio || new (window.AudioContext || window.webkitAudioContext)();
      const t = audio.currentTime;
      const osc = audio.createOscillator();
      const gain = audio.createGain();
      osc.type = "triangle";
      osc.frequency.setValueAtTime(880, t);
      osc.frequency.exponentialRampToValueAtTime(220, t + 0.09);
      gain.gain.setValueAtTime(0.25, t);
      gain.gain.exponentialRampToValueAtTime(0.001, t + 0.12);
      osc.connect(gain).connect(audio.destination);
      osc.start(t);
      osc.stop(t + 0.13);
    } catch { /* 音が出せなくても遊べる */ }
  }

  function celebrate() {
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    const rect = $("result").getBoundingClientRect();
    for (let i = 0; i < 18; i += 1) {
      const s = document.createElement("span");
      s.className = "burst";
      s.textContent = "🍿";
      s.style.left = `${rect.left + rect.width / 2}px`;
      s.style.top = `${rect.top + 20}px`;
      s.style.setProperty("--dx", `${Math.round((Math.random() - 0.5) * 520)}px`);
      s.style.setProperty("--dy", `${Math.round(-60 - Math.random() * 300)}px`);
      s.style.setProperty("--rot", `${Math.round((Math.random() - 0.5) * 540)}deg`);
      document.body.appendChild(s);
      setTimeout(() => s.remove(), 1200);
    }
  }

  // ---------- 起動 ----------
  async function init() {
    const res = await fetch("puzzle-data.json", { cache: "no-cache" });
    data = await res.json();
    cards = new Map(data.cards.map((c) => [c.id, c]));
    const cleared = readCleared();
    const firstOpen = data.levels.findIndex((lv) => !cleared.has(lv.id));
    levelIndex = firstOpen === -1 ? 0 : firstOpen;

    renderDeck();
    selectLevel(levelIndex);

    $("cameraBtn").addEventListener("click", startCamera);
    $("undoBtn").addEventListener("click", () => { reads.pop(); clearResult(); renderAssembly(); });
    $("clearBtn").addEventListener("click", () => { reads = []; clearResult(); renderAssembly(); setStatus("カードを 1 枚ずつ枠の中にかざしてね。"); });
    $("runBtn").addEventListener("click", run);
    $("hintBtn").addEventListener("click", showHint);
    $("freeBtn").addEventListener("click", () => {
      if (levelIndex >= 0) selectLevel(-1);
      else {
        const firstLeft = data.levels.findIndex((lv) => !readCleared().has(lv.id));
        selectLevel(firstLeft === -1 ? 0 : firstLeft);
      }
    });
    $("resetBtn").addEventListener("click", () => {
      try { localStorage.removeItem(CLEARED_KEY); } catch { /* なにもしない */ }
      selectLevel(0);
      toast("クリアの記録を消しました。");
    });

    startWorker();
  }

  init().catch(() => {
    setStatus("パズルのデータを読み込めませんでした。ページを読み込み直してね。");
  });
})();
