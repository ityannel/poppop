((root, factory) => {
  const formatter = factory();
  if (typeof module === "object" && module.exports) module.exports = formatter;
  else root.PopCornFormatter = formatter;
})(typeof globalThis !== "undefined" ? globalThis : this, () => {
  "use strict";

  function maskNonCode(line) {
    const characters = line.split("");

    for (let index = 0; index < line.length; index += 1) {
      if (line[index] === "/" && line[index + 1] === "/") {
        for (let commentIndex = index; commentIndex < line.length; commentIndex += 1) {
          characters[commentIndex] = " ";
        }
        break;
      }

      if (line[index] === "`") {
        characters[index] = " ";
        index += 1;
        while (index < line.length) {
          characters[index] = " ";
          if (line[index] === "`") break;
          index += 1;
        }
        continue;
      }

      if (line[index] === "\"" || line[index] === "'") {
        const quote = line[index];
        characters[index] = " ";
        index += 1;
        while (index < line.length) {
          characters[index] = " ";
          if (line[index] === "\\") {
            index += 1;
            if (index < line.length) characters[index] = " ";
          } else if (line[index] === quote) {
            break;
          }
          index += 1;
        }
      }
    }

    return characters.join("");
  }

  function normalizePipelineSpacing(line, code) {
    let result = "";
    let index = 0;
    while (index < line.length) {
      const match = /^(>[?!]?>)/.exec(code.slice(index));
      if (match) {
        result = result.replace(/[ \t]+$/, "");
        result += ` ${match[1]} `;
        index += match[1].length;
        while (index < line.length && /[ \t]/.test(line[index])) index += 1;
      } else {
        result += line[index];
        index += 1;
      }
    }
    return result.trim();
  }

  function isBlockColon(code, index, innermostBracket) {
    if (innermostBracket === "{" || innermostBracket === "[") return false;
    if (code[index + 1] === ":" || code[index - 1] === ":") return false;
    const label = /^\s*([a-z_][a-zA-Z0-9_]*)\s*:/.exec(code);
    return !(label && label[0].length - 1 === index && !/^(when|else)$/.test(label[1]));
  }

  function formatDocument(text, indentSize = 4) {
    const eol = text.includes("\r\n") ? "\r\n" : "\n";
    const rawLines = text.split(/\r?\n/);
    const blocks = [];
    const brackets = [];
    const levelOf = openBrackets => new Set(openBrackets.map(bracket => bracket.line)).size;

    let previousBlank = false;

    const formatted = rawLines.map((rawLine, lineIndex) => {
      const trimmed = rawLine.trim();
      if (!trimmed) {
        previousBlank = true;
        return "";
      }

      const code = maskNonCode(trimmed);
      const rawIndent = rawLine.length - rawLine.trimStart().length;
      const isCommentOnly = trimmed.startsWith("//");
      const leadingCloses = (/^[)\]}]+/.exec(code.replace(/\s+/g, "")) || [""])[0].length;
      const visibleBrackets = brackets.slice(0, Math.max(0, brackets.length - leadingCloses));
      if (!isCommentOnly) {
        const top = blocks[blocks.length - 1];
        if (top?.awaitingBody) {
          top.awaitingBody = false;
          if (rawIndent <= top.indent) top.flushIndent = rawIndent;
        } else {
          let siblingUsed = false;
          while (blocks.length && blocks[blocks.length - 1].depth === visibleBrackets.length) {
            const block = blocks[blocks.length - 1];
            let ends;
            if (block.flushIndent === undefined) {
              ends = rawIndent <= block.indent;
            } else if (previousBlank || rawIndent < block.flushIndent) {
              ends = true;
            } else if (!siblingUsed && /^\s*(?:>[?!]?>|(?:when|else|Catch)\b)/.test(code)) {
              ends = true;
              siblingUsed = true;
            } else {
              ends = false;
            }
            if (!ends) break;
            blocks.pop();
          }
        }
        previousBlank = false;
      }
      let openBlocks = blocks.filter(block => block.depth <= visibleBrackets.length).length;
      if (isCommentOnly) {
        let kept = 0;
        for (const block of blocks.slice(0, openBlocks)) {
          const inside = block.flushIndent === undefined ? rawIndent > block.indent : rawIndent >= block.flushIndent;
          if (!inside) break;
          kept += 1;
        }
        openBlocks = kept;
      }
      const level = openBlocks + levelOf(visibleBrackets);
      const line = " ".repeat(level * indentSize) + normalizePipelineSpacing(trimmed, code);

      if (!isCommentOnly) {
        let opened;
        let openedAt = -1;
        for (let index = 0; index < code.length; index += 1) {
          const ch = code[index];
          if (ch === "(" || ch === "[" || ch === "{") brackets.push({ ch, line: lineIndex });
          else if (ch === ")" || ch === "]" || ch === "}") {
            brackets.pop();
            while (blocks.length && blocks[blocks.length - 1].depth > brackets.length) blocks.pop();
            if (opened && opened.depth > brackets.length) opened = undefined;
          } else if (ch === ":" && !opened && isBlockColon(code, index, brackets[brackets.length - 1]?.ch)) {
            opened = { indent: rawIndent, depth: brackets.length };
            openedAt = index;
          }
        }
        if (opened) {
          opened.awaitingBody = /^\s*(?:\/\/.*)?$/.test(trimmed.slice(openedAt + 1));
          blocks.push(opened);
        }
      }
      return line;
    });
    return formatted.join(eol);
  }

  const OLD_CHECK_HEADER = /^(\s*)(when\b.*|else)\s*:\s*$/;

  function hasOldCheckSyntax(code) {
    return String(code).split(/\r?\n/).some((line) => OLD_CHECK_HEADER.test(line));
  }

  function migrateOldCheckSyntax(code) {
    const eol = String(code).includes("\r\n") ? "\r\n" : "\n";
    const lines = String(code).replace(/\r\n/g, "\n").split("\n");
    const out = [];
    let i = 0;
    while (i < lines.length) {
      const match = OLD_CHECK_HEADER.exec(lines[i]);
      if (!match) { out.push(lines[i]); i += 1; continue; }
      const depth = match[1].length;
      out.push(`${match[1]}${match[2]} {`);
      i += 1;
      while (i < lines.length && (!lines[i].trim() || lines[i].length - lines[i].trimStart().length > depth)) {
        out.push(lines[i]);
        i += 1;
      }
      const tail = [];
      while (out.length && !out[out.length - 1].trim()) tail.push(out.pop());
      out.push(`${" ".repeat(depth)}}`);
      out.push(...tail.reverse());
    }
    return out.join(eol);
  }

  function opensBlockAtEnd(line) {
    const code = line
      .replace(/"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|`[^`]*`/g, "S")
      .replace(/\/\/.*$/, "")
      .trimEnd();
    return /(^|[^:]):$/.test(code);
  }

  function nextLineIndent(line, unit = "    ") {
    const indent = /^[ \t]*/.exec(line)[0];
    return opensBlockAtEnd(line) ? indent + unit : indent;
  }

  function isBranchLine(line) {
    return /^\s*(?:else\s*:|Catch\b|when\b.*:)/.test(line);
  }

  return Object.freeze({ formatDocument, hasOldCheckSyntax, migrateOldCheckSyntax, nextLineIndent, isBranchLine });
});
