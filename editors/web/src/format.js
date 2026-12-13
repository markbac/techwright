// The writing toolbar's changes to Markdown, worked out on the text alone so they can be tested without an editor.
// format(text, from, to, kind) gives { from, to, insert, anchor, head }: replace text[from, to) with insert, then
// select [anchor, head).

const INLINE = { bold: "**", italic: "_", code: "`", strike: "~~" };
const PLACEHOLDER = { bold: "bold text", italic: "italic text", code: "code", strike: "struck text" };
const PREFIX = { bullet: "- ", numbered: "1. ", task: "- [ ] ", quote: "> " };
const LIST = /^(\s*)(?:[-*+] \[[ xX]\] |[-*+] |\d+[.)] |> )/;  // a list item, task or quote: one kind replaces another
const HEADING = /^(#{1,6}) /;

export const KINDS = [...Object.keys(INLINE), "link", "image", "heading", ...Object.keys(PREFIX), "codeblock", "table", "rule"];

export function format(text, from, to, kind) {
  if (from > to) [from, to] = [to, from];
  if (INLINE[kind]) return inline(text, from, to, INLINE[kind], PLACEHOLDER[kind]);
  if (kind === "link" || kind === "image") return link(text, from, to, kind === "image");
  if (kind === "heading") return heading(text, from, to);
  if (PREFIX[kind]) return prefix(text, from, to, PREFIX[kind]);
  if (kind === "codeblock") return block(text, from, to, (body) => "```\n" + (body || "code") + "\n```", 4);
  if (kind === "table") return block(text, from, to, () => "| Column | Column |\n| ------ | ------ |\n| Text   | Text   |", 2);
  if (kind === "rule") return block(text, from, to, () => "---", null);
  throw new Error("Not a kind of format: " + kind);
}

// **bold** and the like: wrapped, or unwrapped when it is already
function inline(text, from, to, mark, placeholder) {
  const n = mark.length;
  const chosen = text.slice(from, to);
  if (chosen.length >= 2 * n && chosen.startsWith(mark) && chosen.endsWith(mark)) {
    const inner = chosen.slice(n, -n);
    return { from, to, insert: inner, anchor: from, head: from + inner.length };
  }
  if (text.slice(from - n, from) === mark && text.slice(to, to + n) === mark) {
    return { from: from - n, to: to + n, insert: chosen, anchor: from - n, head: to - n };
  }
  const body = chosen || placeholder;
  return { from, to, insert: mark + body + mark, anchor: from + n, head: from + n + body.length };
}

// [text](address): the address chosen, to type over; with nothing chosen, the text
function link(text, from, to, image) {
  const chosen = text.slice(from, to);
  const start = image ? "![" : "[";
  if (/^(https?:\/\/|\.{0,2}\/)\S+$/.test(chosen)) {  // an address was chosen: it becomes the link's target
    const words = image ? "A description of the picture" : "text";
    const insert = `${start}${words}](${chosen})`;
    return { from, to, insert, anchor: from + start.length, head: from + start.length + words.length };
  }
  const words = chosen || (image ? "A description of the picture" : "text");
  const address = image ? "picture.png" : "page.md";
  const insert = `${start}${words}](${address})`;
  const at = from + start.length + words.length + 2;
  return chosen ? { from, to, insert, anchor: at, head: at + address.length }
    : { from, to, insert, anchor: from + start.length, head: from + start.length + words.length };
}

function lines(text, from, to) {
  const start = text.lastIndexOf("\n", from - 1) + 1;
  let end = text.indexOf("\n", to > from && text[to - 1] === "\n" ? to - 1 : to);
  if (end < 0) end = text.length;
  return { start, end, list: text.slice(start, end).split("\n") };
}

// A heading one level further, as # → ## → ### → none; a plain line becomes ##
function heading(text, from, to) {
  const { start, end, list } = lines(text, from, to);
  const changed = list.map((line) => {
    const found = HEADING.exec(line);
    if (!found) return "## " + line.replace(LIST, "$1");
    const level = found[1].length;
    return level >= 4 ? line.slice(level + 1) : "#".repeat(level + 1) + " " + line.slice(level + 1);
  });
  return whole(start, end, changed);
}

// - item, 1. item, - [ ] task, > quote: put on each line, or taken off when every line has it already
function prefix(text, from, to, mark) {
  const { start, end, list } = lines(text, from, to);
  const filled = list.filter((line) => line.trim());
  const has = (line) => { const found = LIST.exec(line); return found && found[0].trimStart() === mark; };
  const numbered = mark === "1. ";
  const hasNumber = (line) => /^\s*\d+[.)] /.test(line);
  const off = filled.length > 0 && filled.every((line) => (numbered ? hasNumber(line) : has(line)));
  let count = 0;
  const changed = list.map((line) => {
    if (!line.trim()) return line;
    const bare = line.replace(LIST, "$1");
    if (off) return bare;
    const indent = /^\s*/.exec(bare)[0];
    return indent + (numbered ? `${++count}. ` : mark) + bare.slice(indent.length);
  });
  return whole(start, end, changed);
}

function whole(start, end, changed) {
  const insert = changed.join("\n");
  return { from: start, to: end, insert, anchor: start + insert.length, head: start + insert.length };
}

// A block on lines of its own, with a blank line around it; ``choose`` is where to put the selection in it
function block(text, from, to, make, choose) {
  const chosen = text.slice(from, to);
  const body = make(chosen);
  const before = from === 0 || text.slice(0, from).endsWith("\n\n") ? "" : text[from - 1] === "\n" ? "\n" : "\n\n";
  const rest = text.slice(to);
  const after = rest.startsWith("\n\n") || rest === "" ? "" : rest.startsWith("\n") ? "\n" : "\n\n";
  const insert = before + body + after;
  const at = from + before.length;
  if (choose === 4) { const inner = chosen || "code"; return { from, to, insert, anchor: at + 4, head: at + 4 + inner.length }; }
  if (choose === 2) return { from, to, insert, anchor: at + 2, head: at + 8 };
  return { from, to, insert, anchor: from + insert.length, head: from + insert.length };
}
