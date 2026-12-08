// 印刷用カードを puzzle-data.json から作る。カードを足したら、このページを開き直すだけで QR も増える。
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

  function render() {
    const copies = Math.max(1, Math.min(5, Number(document.getElementById("copies").value) || 1));
    const sheet = document.getElementById("sheet");
    sheet.innerHTML = "";
    for (const card of data.cards) {
      for (let i = 0; i < copies; i += 1) sheet.appendChild(cardElement(card));
    }
  }

  async function init() {
    const res = await fetch("puzzle-data.json", { cache: "no-cache" });
    data = await res.json();
    render();
    document.getElementById("copies").addEventListener("change", render);
    document.getElementById("printBtn").addEventListener("click", () => window.print());
  }

  init();
})();
