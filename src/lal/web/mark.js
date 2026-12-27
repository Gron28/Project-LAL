// Models write Markdown. This turns it into a page, block by block, so that a long answer grows at its end and nothing above it moves. Everything is made safe
// first, and only then dressed: no tag that a model writes ever becomes one.
const Mark = {
  /** What is dressed already waits in `codes`, and a number between two \u0000 stands for it. An address must never take such a number in, or a whole link would end up
      inside the address of another one, and there it could say anything. */
  inline(text) {
    const codes = [], put = html => `\u0000${codes.push(html) - 1}\u0000`, link = (to, name) => put(`<a href="${to}" target="_blank" rel="noreferrer noopener">${name}</a>`);
    return safe(text.replace(/\u0000/g, "")).replace(/(`+)(.+?)\1/g, (_, t, c) => put(`<code>${c.trim()}</code>`))
      .replace(/\[([^\]]+)\]\((https?:\/\/[^\s)\u0000]+)\)/g, (_, name, to) => link(to, name)).replace(/https?:\/\/[^\s<>"')\]\u0000]+[^\s<>"')\].,;:!?\u0000]/g, to => link(to, to))
      .replace(/\*\*(?=\S)(.+?)(?<=\S)\*\*/g, "<b>$1</b>").replace(/(?<![\w*])\*(?=\S)([^*]+?)(?<=\S)\*(?![\w*])/g, "<i>$1</i>").replace(/(?<!\w)_(?=\S)([^_]+?)(?<=\S)_(?!\w)/g, "<i>$1</i>")
      .replace(/~~(?=\S)(.+?)(?<=\S)~~/g, "<s>$1</s>").replace(/(?: {2,}|\\)\n/g, "<br>").replace(/\u0000(\d+)\u0000/g, (_, i) => codes[i]).replace(/\u0000(\d+)\u0000/g, (_, i) => codes[i]);
  },
  ITEM: /^(\s*)([-*+•]|\d{1,3}[.)])\s+(.*)$/,
  list(lines) {
    const first = lines[0].match(Mark.ITEM), deep = first[1].length, items = [];
    for (const line of lines) {
      const m = line.match(Mark.ITEM);
      if (m && m[1].length < deep + 2) items.push([m[3]]); else items.at(-1).push(line);
    }
    const tag = /\d/.test(first[2]) ? "ol" : "ul";
    return `<${tag}${tag === "ol" && parseInt(first[2]) !== 1 ? ` start="${parseInt(first[2])}"` : ""}>${items.map(([head, ...rest]) => {
      const at = rest.findIndex(l => Mark.ITEM.test(l)), text = [head, ...(at < 0 ? rest : rest.slice(0, at)).map(l => l.trim())].filter(Boolean).join("\n"), box = text.match(/^\[([ xX])\]\s+([^]*)/);
      return `<li${box ? ` class="check${box[1] === " " ? "" : " done"}"` : ""}>${Mark.inline(box ? box[2] : text)}${at < 0 ? "" : Mark.list(rest.slice(at).filter(l => l.trim()))}</li>`;
    }).join("")}</${tag}>`;
  },
  row: line => line.trim().replace(/^\||\|$/g, "").split(/(?<!\\)\|/).map(c => Mark.inline(c.trim().replace(/\\\|/g, "|"))),
  /** The answer as a list of blocks, each one a piece of HTML with one element. `starts` gets the line on which each of them begins. */
  blocks(text, starts = []) {
    const lines = text.replace(/\r/g, "").split("\n"), out = [];
    for (let i = 0; i < lines.length;) {
      const line = lines[i], fence = line.match(/^\s*(`{3,}|~{3,})\s*([\w+#.-]*)/);
      if (!line.trim()) { i++; continue }
      starts.push(i);
      if (fence) {
        const inside = [];
        for (i++; i < lines.length && !lines[i].trim().startsWith(fence[1]); i++) inside.push(lines[i]);
        i++;
        out.push(`${Mark.CODE}<header><span>${safe(fence[2] || "text")}</span><button class="quiet" data-do="copy-code">Copy</button></header><pre><code>${safe(inside.join("\n"))}${Mark.END}`);
      } else if (/^\s*#{1,6}\s/.test(line)) { const n = Math.min(6, line.trim().match(/^#+/)[0].length + 2); out.push(`<h${n}>${Mark.inline(line.trim().replace(/^#+\s+|\s+#+$/g, ""))}</h${n}>`); i++ }
      else if (/^\s*([-*_])(?:\s*\1){2,}\s*$/.test(line)) { out.push("<hr>"); i++ }
      else if (line.includes("|") && /^\s*\|?\s*:?-+:?\s*(\|\s*:?-+:?\s*)*\|?\s*$/.test(lines[i + 1] ?? "") && lines[i + 1].includes("-")) {
        const head = Mark.row(line), body = [];
        for (i += 2; i < lines.length && lines[i].includes("|"); i++) body.push(Mark.row(lines[i]));
        out.push(`<div class="scroll"><table><thead><tr>${head.map(c => `<th>${c}</th>`).join("")}</tr></thead><tbody>${body.map(r => `<tr>${head.map((_, k) => `<td${r[k]?.length > 16 ? ' class="long"' : ""}>${r[k] ?? ""}</td>`).join("")}</tr>`).join("")}</tbody></table></div>`);
      } else if (Mark.ITEM.test(line)) {
        const inside = [];
        for (; i < lines.length; i++) {
          if (lines[i].trim() ? Mark.ITEM.test(lines[i]) || /^\s{2,}/.test(lines[i]) || lines[i - 1].trim() && !/^\s*(#{1,6}\s|```)/.test(lines[i]) : Mark.ITEM.test(lines[i + 1] ?? "") || /^\s{2,}\S/.test(lines[i + 1] ?? "")) inside.push(lines[i]); else break;
        }
        out.push(Mark.list(inside));
      } else if (/^\s*>/.test(line)) {
        const inside = [];
        for (; i < lines.length && /^\s*>/.test(lines[i]); i++) inside.push(lines[i].replace(/^\s*>\s?/, ""));
        out.push(`<blockquote>${Mark.blocks(inside.join("\n")).join("")}</blockquote>`);
      } else {
        const inside = [];
        for (; i < lines.length && lines[i].trim() && !/^\s*(#{1,6}\s|>|`{3,}|~{3,})/.test(lines[i]) && !(inside.length && Mark.ITEM.test(lines[i])); i++) inside.push(lines[i]);
        out.push(`<p>${Mark.inline(inside.join("\n"))}</p>`);
      }
    }
    return out;
  },
  CODE: '<div class="code">', END: "</code></pre></div>",
  /** The last line while it still comes: what is open is closed for now, so that no signs flash by before they mean something. */
  mend(line) {
    line = line.replace(/\[([^\]]*)\]\([^)\s]*$/, "$1");
    const plain = line.replace(/(`+).+?\1/g, ""), shut = sign => line.trimEnd().endsWith(sign) ? line.trimEnd().slice(0, -sign.length) : line.trimEnd() + sign;
    if (plain.includes("`")) return shut("`");
    const open = plain.lastIndexOf("**");
    if (plain.split("**").length % 2 === 0 && (open + 2 === plain.length || !/\w/.test(plain[open - 1] ?? ""))) { line = line.replace(/([^*])\*$/, "$1"); return shut("**") }
    return /(?<![\w*])\*(?=\S)[^*]+$/.test(plain) ? shut("*") : line;
  },
  /** Brings a place up to date: only blocks that changed are made again, and a new one fades in. While an answer grows, only its end is read again: what comes
      before the last two blocks cannot change any more, and `place.kept` remembers it. */
  into(place, text, grows) {
    text = text.replace(/\r/g, "");
    const kept = place.kept && text.startsWith(place.kept.text) ? place.kept : { text: "", blocks: 0 }, rest = text.slice(kept.text.length), starts = [], old = place.marks ??= [];
    let now = Mark.blocks(rest, starts);
    if (now.length > 2) {
      let end = 0;
      for (let line = starts.at(-2); line; line--) end = rest.indexOf("\n", end) + 1;
      place.kept = { text: kept.text + rest.slice(0, end), blocks: kept.blocks + now.length - 2 };
    }
    if (grows && now.length && !now.at(-1).startsWith(Mark.CODE)) {
      const at = rest.lastIndexOf("\n") + 1, last = rest.slice(at), mended = Mark.mend(last);
      if (mended !== last) now = Mark.blocks(rest.slice(0, at) + mended);
      if (/^<p>(?:\||(?:&gt;|[-*_#~`+]){1,5}<)/.test(now.at(-1))) now.pop();                    // the first signs of a table, a line or a heading
    }
    now.forEach((html, k) => {
      const i = kept.blocks + k, one = place.children[i], was = old[i] ?? "";
      if (was === html) return;
      if (one && was.startsWith(Mark.CODE) && html.startsWith(was.slice(0, -Mark.END.length)))         // code grows at its end: a long one stays cheap, and what is marked in it stays marked
        return $("code", one).insertAdjacentHTML("beforeend", html.slice(was.length - Mark.END.length, -Mark.END.length));
      const box = document.createElement("template");
      box.innerHTML = html;
      const made = box.content.firstElementChild;
      if (one) one.replaceWith(made); else { place.append(made); if (grows) Move.go(made, [{ opacity: 0, transform: "translateY(5px)" }, {}], 320) }
    });
    old.splice(kept.blocks, old.length, ...now);
    while (place.children.length > old.length) place.lastElementChild.remove();
  }
};
