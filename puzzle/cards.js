// 印刷用カードを puzzle-data.json から作る。
// シンプルなカードはこのページが QR ごと描くので、カードを足したら開き直すだけで増える。
// ピース形のシールは tools/build_puzzle_stickers.py で作った stickers/<番号>.png（表）と
// stickers/back/<番号>.png（裏の QR）を並べる。
(() => {
  "use strict";

  const KIND_NAME = { value: "値", tool: "道具", end: "おわり" };
  let data = null;

  function qrSvg(text) {
    const qr = window.qrcode(0, "M");
    qr.addData(text);
    qr.make();
    return qr.createSvgTag({ cellSize: 4, margin: 8, scalable: true });
  }

  function codeSize(code) {
    if (code.length <= 8) return "9mm";
    if (code.length <= 12) return "7.5mm";
    if (code.length <= 16) return "6mm";
    return "4.8mm";
  }

  function cardElement(card) {
    const el = document.createElement("article");
    el.className = `card ${card.kind}`;

    const band = document.createElement("div");
    band.className = "band";
    const kind = document.createElement("span");
    kind.textContent = KIND_NAME[card.kind];
    const id = document.createElement("span");
    id.className = "id";
    id.textContent = card.id;
    band.append(kind, id);

    const code = document.createElement("div");
    code.className = "code";
    code.style.fontSize = codeSize(card.code);
    code.textContent = card.code;

    const label = document.createElement("p");
    label.className = "label";
    label.textContent = card.label;

    const qr = document.createElement("div");
    qr.className = "qr";
    qr.innerHTML = qrSvg(data.qrPrefix + card.id);

    const foot = document.createElement("div");
    foot.className = "foot";
    foot.textContent = "PopCorn スキャン・パズル";

    el.append(band, code, label, qr, foot);
    return el;
  }

  function stickerElement(card) {
    const img = document.createElement("img");
    img.className = "sticker";
    img.src = `stickers/${card.id}.png`;
    img.alt = `${KIND_NAME[card.kind]} ${card.id}：${card.code}（${card.label}）`;
    return img;
  }

  function backElement(card) {
    const img = stickerElement(card);
    img.src = `stickers/back/${card.id}.png`;
    img.alt = `裏の QR ${card.id}：${card.code}`;
    return img;
  }

  function currentMode() {
    const checked = document.querySelector('input[name="mode"]:checked');
    return checked ? checked.value : "stickers";
  }

  function render() {
    const copies = Math.max(1, Math.min(5, Number(document.getElementById("copies").value) || 1));
    const mode = currentMode();
    const sheet = document.getElementById("sheet");
    sheet.innerHTML = "";
    sheet.classList.toggle("stickers", mode !== "cards");
    document.getElementById("guideStickers").hidden = mode !== "stickers";
    document.getElementById("guideBacks").hidden = mode !== "backs";
    document.getElementById("guideCards").hidden = mode !== "cards";
    const make = { stickers: stickerElement, backs: backElement, cards: cardElement }[mode] || stickerElement;
    for (const card of data.cards) {
      for (let i = 0; i < copies; i += 1) sheet.appendChild(make(card));
    }
  }

  async function init() {
    const res = await fetch("puzzle-data.json", { cache: "no-cache" });
    data = await res.json();
    render();
    document.getElementById("copies").addEventListener("change", render);
    for (const radio of document.querySelectorAll('input[name="mode"]')) radio.addEventListener("change", render);
    document.getElementById("printBtn").addEventListener("click", () => window.print());
  }

  init();
})();
