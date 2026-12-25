/* «Отчёт» → «Скачать PDF». Чистый фронтенд: страницы A4 рисуются на canvas системным шрифтом
   (кириллица всегда чёткая), затем упаковываются в настоящий PDF 1.4 (JPEG-страницы).
   Без внешних библиотек и без изменений бэкенда. */
(function () {
  "use strict";

  const PT_W = 595.28, PT_H = 841.89; // A4 в пунктах PDF
  const SCALE = 2.2; // ~158 dpi
  const W = Math.round(PT_W * SCALE), H = Math.round(PT_H * SCALE);
  const M = Math.round(46 * SCALE); // поля
  const FONT = '"Segoe UI", "Inter", Roboto, "Helvetica Neue", Arial, "Noto Sans", sans-serif';
  const C = { text: "#0f172a", sub: "#475569", muted: "#64748b", blue: "#1d4ed8", border: "#d6e0ee", card: "#f8fafc", line: "#e2e8f0" };
  const px = (pt) => pt * SCALE;
  const font = (pt, weight) => `${weight || 400} ${Math.round(px(pt))}px ${FONT}`;

  function makeCanvas() {
    const c = document.createElement("canvas");
    c.width = W; c.height = H;
    const ctx = c.getContext("2d");
    ctx.fillStyle = "#ffffff";
    ctx.fillRect(0, 0, W, H);
    ctx.textBaseline = "alphabetic";
    return { c, ctx };
  }

  function wrapText(ctx, text, maxW) {
    const out = [];
    String(text == null ? "" : text).replace(/\r/g, "").split("\n").forEach((para) => {
      const words = para.split(/\s+/).filter(Boolean);
      if (!words.length) { out.push(""); return; }
      let cur = "";
      words.forEach((w0) => {
        let w = w0;
        // очень длинные слова (пути, ссылки) режем по символам
        while (ctx.measureText(w).width > maxW && w.length > 1) {
          let k = w.length;
          while (k > 1 && ctx.measureText(w.slice(0, k)).width > maxW) k--;
          if (cur) { out.push(cur); cur = ""; }
          out.push(w.slice(0, k));
          w = w.slice(k);
        }
        const next = cur ? cur + " " + w : w;
        if (ctx.measureText(next).width <= maxW) cur = next;
        else { if (cur) out.push(cur); cur = w; }
      });
      out.push(cur);
    });
    return out;
  }

  function roundRect(ctx, x, y, w, h, r) {
    ctx.beginPath();
    ctx.moveTo(x + r, y);
    ctx.arcTo(x + w, y, x + w, y + h, r);
    ctx.arcTo(x + w, y + h, x, y + h, r);
    ctx.arcTo(x, y + h, x, y, r);
    ctx.arcTo(x, y, x + w, y, r);
    ctx.closePath();
  }

  function translit(s) {
    const map = { а:"a",б:"b",в:"v",г:"g",д:"d",е:"e",ё:"e",ж:"zh",з:"z",и:"i",й:"y",к:"k",л:"l",м:"m",н:"n",о:"o",п:"p",р:"r",с:"s",т:"t",у:"u",ф:"f",х:"h",ц:"ts",ч:"ch",ш:"sh",щ:"sch",ъ:"",ы:"y",ь:"",э:"e",ю:"yu",я:"ya" };
    return String(s || "").toLowerCase().split("").map((ch) => (map[ch] !== undefined ? map[ch] : ch)).join("")
      .replace(/[^a-z0-9]+/g, "-").replace(/^-+|-+$/g, "").slice(0, 40) || "site";
  }

  /** Рисует отчёт и возвращает массив canvas-страниц. */
  function renderPages(data) {
    const items = Array.isArray(data.items) ? data.items : [];
    const siteName = data.siteName || "";
    const now = data.date instanceof Date ? data.date : new Date();
    const dateStr = now.toLocaleDateString("ru-RU", { day: "2-digit", month: "2-digit", year: "numeric" });
    const pages = [];
    let pg = makeCanvas();
    let y = 0;
    const contentW = W - 2 * M;
    const bottom = H - M - px(22);
    const padX = px(14);
    const innerW = contentW - 2 * padX - px(10);
    const lineH = px(15.5);

    function header(first) {
      const ctx = pg.ctx;
      if (first) {
        ctx.fillStyle = C.blue;
        ctx.fillRect(0, 0, W, px(8));
        y = M + px(12);
        ctx.fillStyle = C.text;
        ctx.font = font(24, 800);
        y += px(24);
        ctx.fillText("Отчёт для заказчика", M, y);
        y += px(12);
        ctx.font = font(13, 600);
        ctx.fillStyle = C.blue;
        wrapText(ctx, siteName ? `Сайт: «${siteName}»` : "Сайт", contentW).forEach((ln) => { y += px(18); ctx.fillText(ln, M, y); });
        ctx.font = font(10.5, 400);
        ctx.fillStyle = C.sub;
        y += px(17);
        ctx.fillText(`Дата формирования: ${dateStr}    ·    Принято задач: ${items.length}`, M, y);
        y += px(12);
        ctx.strokeStyle = C.border;
        ctx.lineWidth = Math.max(1, px(0.8));
        ctx.beginPath(); ctx.moveTo(M, y); ctx.lineTo(W - M, y); ctx.stroke();
        y += px(18);
      } else {
        y = M - px(10);
        ctx.font = font(9.5, 600);
        ctx.fillStyle = C.muted;
        ctx.fillText(`Отчёт для заказчика${siteName ? " · «" + siteName + "»" : ""}`, M, y);
        y += px(7);
        ctx.strokeStyle = C.line;
        ctx.lineWidth = 1;
        ctx.beginPath(); ctx.moveTo(M, y); ctx.lineTo(W - M, y); ctx.stroke();
        y += px(20);
      }
    }

    function newPage() {
      pages.push(pg);
      pg = makeCanvas();
      header(false);
    }

    header(true);

    if (!items.length) {
      const ctx = pg.ctx;
      ctx.font = font(12, 400);
      ctx.fillStyle = C.sub;
      ctx.fillText("Пока нет принятых задач для отчёта заказчику.", M, y + px(12));
    }

    const measure = document.createElement("canvas").getContext("2d");

    items.forEach((it, i) => {
      const title = `${i + 1}. ${it.title || "Обновление сайта"}`;
      const meta = [it.code, it.accepted_at_label ? `Принято ${it.accepted_at_label}` : ""].filter(Boolean).join("   ·   ");
      const files = Array.isArray(it.changed_files) ? it.changed_files.filter(Boolean) : [];
      const metaDone = [files.length ? `Файлы: ${files.join(", ")}` : "", it.commit_short ? `Коммит ${it.commit_short}` : ""].filter(Boolean).join("   ·   ");
      const verify = Array.isArray(it.how_to_verify) && it.how_to_verify.length ? it.how_to_verify : ["Проверьте визуально, что изменение отображается на сайте."];

      measure.font = font(14, 700);
      const titleLines = wrapText(measure, title, contentW - 2 * padX);
      const headH = px(12) + titleLines.length * px(19) + (meta ? px(15) : 0) + px(8);

      const sections = [
        { label: "Что просили", text: it.what_requested || "—" },
        { label: "Что сделано", text: it.what_done || "Правка выполнена и применена к сайту.", meta: metaDone },
        { label: "Как проверить", bullets: verify.map(String) },
      ];
      measure.font = font(11.5, 400);
      sections.forEach((s) => {
        if (s.bullets) s.lines = s.bullets.map((b) => wrapText(measure, b, innerW - px(14)));
        else s.lines = wrapText(measure, s.text, innerW);
        if (s.meta) { measure.font = font(10.5, 400); s.metaLines = wrapText(measure, s.meta, innerW); measure.font = font(11.5, 400); }
      });

      // если заголовок задачи и начало первого раздела не помещаются — начинаем карточку с новой страницы
      if (y + headH + px(60) > bottom && y > M + px(40)) newPage();

      // Текст карточки рисуется на прозрачном слое, а фон/рамка — под ним в конце сегмента страницы.
      let layer = null;
      let layerTop = 0;
      let lctx = null;
      const startSegment = () => {
        layer = document.createElement("canvas");
        layer.width = W; layer.height = H;
        lctx = layer.getContext("2d");
        lctx.textBaseline = "alphabetic";
        layerTop = y;
      };
      const endSegment = () => {
        const segBottom = Math.min(y + px(10), bottom + px(8));
        const ctx = pg.ctx;
        ctx.save();
        ctx.fillStyle = C.card;
        ctx.strokeStyle = C.border;
        ctx.lineWidth = Math.max(1, px(0.8));
        roundRect(ctx, M, layerTop, contentW, Math.max(px(10), segBottom - layerTop), px(8));
        ctx.fill(); ctx.stroke();
        ctx.restore();
        ctx.drawImage(layer, 0, 0);
        layer = null;
      };
      const breakPage = () => {
        endSegment();
        newPage();
        startSegment();
      };

      startSegment();
      y += px(12);
      lctx.fillStyle = C.text;
      lctx.font = font(14, 700);
      titleLines.forEach((ln) => { y += px(19); lctx.fillText(ln, M + padX, y - px(4)); });
      if (meta) {
        lctx.font = font(10, 500);
        lctx.fillStyle = C.sub;
        y += px(15);
        lctx.fillText(meta, M + padX, y - px(4));
      }
      y += px(6);
      lctx.strokeStyle = C.line;
      lctx.lineWidth = 1;
      lctx.beginPath(); lctx.moveTo(M + padX, y); lctx.lineTo(W - M - padX, y); lctx.stroke();
      y += px(6);

      sections.forEach((s) => {
        const labelH = px(17);
        const firstH = s.bullets ? s.lines[0].length * lineH : lineH;
        if (y + labelH + firstH + px(8) > bottom) breakPage();
        y += px(6);
        y += labelH;
        lctx.fillStyle = C.blue;
        lctx.font = font(9.5, 700);
        lctx.fillText(s.label.toUpperCase(), M + padX + px(10), y - px(4));
        let barStart = y - labelH + px(2);
        const drawBar = (toY) => {
          lctx.fillStyle = C.blue;
          lctx.fillRect(M + padX, barStart, px(2.5), Math.max(0, toY - barStart));
        };
        const drawLines = (lines, indent, bullet, size, color) => {
          lines.forEach((ln, k) => {
            if (y + lineH > bottom) {
              drawBar(y + px(2));
              breakPage();
              barStart = y;
            }
            lctx.font = font(size, 400);
            lctx.fillStyle = color;
            y += lineH;
            if (bullet && k === 0) {
              lctx.fillStyle = C.blue;
              lctx.beginPath(); lctx.arc(M + padX + px(10) + px(3), y - px(8), px(2), 0, Math.PI * 2); lctx.fill();
              lctx.fillStyle = color;
            }
            lctx.fillText(ln, M + padX + px(10) + indent, y - px(4));
          });
        };
        if (s.bullets) s.lines.forEach((bl) => drawLines(bl, px(14), true, 11.5, C.text));
        else drawLines(s.lines, 0, false, 11.5, C.text);
        if (s.metaLines && s.metaLines.length) drawLines(s.metaLines, 0, false, 10.5, C.sub);
        drawBar(y + px(1));
        y += px(4);
      });
      endSegment();
      y += px(22);
    });

    pages.push(pg);

    pages.forEach((p, k) => {
      const ctx = p.ctx;
      ctx.strokeStyle = C.line;
      ctx.lineWidth = 1;
      ctx.beginPath(); ctx.moveTo(M, H - M - px(6)); ctx.lineTo(W - M, H - M - px(6)); ctx.stroke();
      ctx.font = font(9, 400);
      ctx.fillStyle = C.muted;
      ctx.fillText("Site4Sites · Отчёт для заказчика", M, H - M + px(8));
      const right = `Страница ${k + 1} из ${pages.length}`;
      ctx.fillText(right, W - M - ctx.measureText(right).width, H - M + px(8));
    });
    return pages.map((p) => p.c);
  }

  function dataUrlToBytes(url) {
    const bin = atob(url.split(",")[1]);
    const arr = new Uint8Array(bin.length);
    for (let i = 0; i < bin.length; i++) arr[i] = bin.charCodeAt(i);
    return arr;
  }

  /** Собирает PDF 1.4 из JPEG-страниц. */
  function buildPdf(canvases) {
    const enc = new TextEncoder();
    const chunks = [];
    let offset = 0;
    const offsets = [];
    const push = (part) => {
      const b = typeof part === "string" ? enc.encode(part) : part;
      chunks.push(b); offset += b.length;
    };
    const obj = (n, body, stream) => {
      offsets[n] = offset;
      push(`${n} 0 obj\n${body}\n`);
      if (stream) { push("stream\n"); push(stream); push("\nendstream\n"); }
      push("endobj\n");
    };
    push("%PDF-1.4\n%\xE2\xE3\xCF\xD3\n");
    const n = canvases.length;
    const kids = canvases.map((_, i) => `${3 + i * 3} 0 R`).join(" ");
    obj(1, "<< /Type /Catalog /Pages 2 0 R >>");
    obj(2, `<< /Type /Pages /Kids [${kids}] /Count ${n} >>`);
    canvases.forEach((c, i) => {
      const pageId = 3 + i * 3, contId = pageId + 1, imgId = pageId + 2;
      const jpg = dataUrlToBytes(c.toDataURL("image/jpeg", 0.92));
      obj(pageId, `<< /Type /Page /Parent 2 0 R /MediaBox [0 0 ${PT_W} ${PT_H}] /Resources << /XObject << /Im0 ${imgId} 0 R >> >> /Contents ${contId} 0 R >>`);
      const content = `q ${PT_W} 0 0 ${PT_H} 0 0 cm /Im0 Do Q`;
      obj(contId, `<< /Length ${content.length} >>`, content);
      obj(imgId, `<< /Type /XObject /Subtype /Image /Width ${c.width} /Height ${c.height} /ColorSpace /DeviceRGB /BitsPerComponent 8 /Filter /DCTDecode /Length ${jpg.length} >>`, jpg);
    });
    const infoId = 3 + n * 3;
    obj(infoId, "<< /Title (Site4Sites report) /Producer (Site4Sites) >>");
    const xref = offset;
    const total = infoId + 1;
    let x = `xref\n0 ${total}\n0000000000 65535 f \n`;
    for (let k = 1; k < total; k++) x += String(offsets[k]).padStart(10, "0") + " 00000 n \n";
    x += `trailer\n<< /Size ${total} /Root 1 0 R /Info ${infoId} 0 R >>\nstartxref\n${xref}\n%%EOF\n`;
    push(x);
    return new Blob(chunks, { type: "application/pdf" });
  }

  function download(blob, filename) {
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = filename;
    a.style.display = "none";
    document.body.appendChild(a);
    a.click();
    setTimeout(() => { a.remove(); URL.revokeObjectURL(url); }, 4000);
  }

  async function downloadReportPdf(data) {
    if (document.fonts && document.fonts.ready) { try { await document.fonts.ready; } catch (e) {} }
    const canvases = renderPages(data || {});
    const blob = buildPdf(canvases);
    const d = new Date();
    const iso = `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
    const filename = `report-${translit(data && data.siteName)}-${iso}.pdf`;
    download(blob, filename);
    return { blob, filename, pages: canvases.length };
  }

  window.Site4SiteReportPdf = { downloadReportPdf, renderPages, buildPdf };
})();
