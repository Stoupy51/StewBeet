// @ts-check
"use strict";

// Pure text-scanning logic for locating mcfunction string blocks inside
// StewBeet write_* calls. Kept free of any "vscode" dependency so it can be
// unit-tested with plain Node (see test/blocks.test.js).

// Constants

/** The StewBeet functions that take mcfunction content. */
const WRITE_FUNCS = [
  "write_function",
  "write_versioned_function",
  "write_scheduled_function",
  "write_load_file",
  "write_unload_file",
  "write_tick_file",
];

/** A call to any of them, or to any name in `names`. */
function callRegex(names = WRITE_FUNCS) {
  return new RegExp(`\\b(${names.join("|")})\\s*\\(`, "g");
}

const FUNC_RE = callRegex();

/** Functions where the mcfunction content is the 2nd argument (after a path). */
const FUNCS_2ND_ARG = new Set([
  "write_function",
  "write_versioned_function",
  "write_scheduled_function",
]);

/** beet's own way of writing a function: `... [path] = Function(<content>)`.
 *
 * The subscript before `=` is what makes this safe to claim. `Function` alone is a beet class
 * whose name is common enough to appear in unrelated Python, while a subscripted assignment of
 * one is a datapack function and nothing else. All three spellings land here, since
 * `ctx.data.functions[p]`, `ctx.data["ns"].functions[p]` and `ctx.data[Function][p]` differ only
 * in what precedes the subscript. */
const ASSIGN_FUNCTION_RE = /(?:\.functions|\[\s*Function\s*\])\s*\[[^\]\n]*\]\s*=\s*Function\s*\(/g;

/** An append onto a function already in the pack, ex: `ctx.data.functions[p].append("say hi")`.
 *
 * `.lines` is the list of commands behind a `Function`, so `.lines.append(...)` and
 * `.lines.extend([...])` write the same content one level down. A `Function` has no `extend` of
 * its own, and claiming one would colour an `AttributeError` as if it were a command. */
const APPEND_FUNCTION_RE =
  /(?:\.functions|\[\s*Function\s*\])\s*\[[^\]\n]*\]\s*\.\s*(?:append|prepend|lines\s*\.\s*(?:append|extend))\s*\(/g;

/** An append through a StewBeet resource's own beet file, ex:
 *  `Block.from_id("x").functions.place_secondary.obj.append("say hi")`.
 *  `.obj` is the beet object behind a resource, so what follows reaches beet with no helper in
 *  between, which is why the Python side records it and this side has to see it too. */
const APPEND_OBJ_RE = /\.\s*obj\s*\.\s*(?:append|prepend|lines\s*\.\s*(?:append|extend))\s*\(/g;

/** A `def`, with its parameter list, so a project's own wrappers can be found. */
const DEF_RE = /\bdef\s+([A-Za-z_]\w*)\s*\(([^)]*)\)/g;

/** A parameter annotated McFunction, ex: `content: McFunction = ""`. */
const MCFUNCTION_PARAM_RE = /^\s*[A-Za-z_]\w*\s*:\s*McFunction\b/;

/** One string literal, or a chain of them Python concatenates, with how each part after the first was joined.
 *  @typedef {{ start:number, end:number, contentStart:number, contentEnd:number, join?: "line" | "plus" }} Part
 *  @typedef {{ start:number, end:number, parts?: Part[] }} Block */

// String scanning

/**
 * Return the string prefix letters (e.g. "f", "rf") sitting immediately before
 * a quote, or "" when the preceding letters don't form a Python string prefix.
 * @param {string} text
 * @param {number} quoteIdx  Index of the opening quote character.
 */
function stringPrefixAt(text, quoteIdx) {
  let j = quoteIdx;
  while (j > 0 && /[A-Za-z]/.test(text[j - 1])) j--;
  const run = text.slice(j, quoteIdx);
  return /^[rRbBuUfF]{1,2}$/.test(run) ? run : "";
}

/**
 * Find the index of the closing quote of a string whose content starts at `from`.
 * For f-strings, `{...}` interpolations are skipped entirely: they may contain
 * nested strings (including triple-quoted f-strings) whose quotes must not be
 * mistaken for the closing quote.
 * @param {string} text
 * @param {string} quoteStyle  One of `"""`, `'''`, `"`, `'`.
 * @param {number} from  Index of the first content character.
 * @param {boolean} [isFString]
 * @returns {number}  Index of the closing quote, or -1 if unterminated.
 */
function findClosingQuote(text, quoteStyle, from, isFString = false) {
  const multiline = quoteStyle.length === 3;
  let i = from;
  while (i < text.length) {
    if (text.startsWith(quoteStyle, i)) return i;
    const c = text[i];
    if (!multiline && c === "\n") return -1;
    if (c === "\\") { i += 2; continue; }
    if (isFString && c === "{") {
      if (text[i + 1] === "{") { i += 2; continue; } // literal {{
      i = skipInterpolation(text, i + 1);
      if (i === -1) return -1;
      continue;
    }
    i++;
  }
  return -1;
}

/**
 * Skip a Python f-string interpolation body, starting just after its `{`.
 * Handles nested parens/brackets/braces and nested string literals.
 * @param {string} text
 * @param {number} i  Index just after the opening `{`.
 * @returns {number}  Index just after the matching `}`, or -1.
 */
function skipInterpolation(text, i) {
  let depth = 0;
  while (i < text.length) {
    const c = text[i];
    if (c === "}") {
      if (depth === 0) return i + 1;
      depth--; i++; continue;
    }
    if (c === "(" || c === "[" || c === "{") { depth++; i++; continue; }
    if (c === ")" || c === "]") { depth--; i++; continue; }
    if (c === '"' || c === "'") {
      const style = text.startsWith(c.repeat(3), i) ? c.repeat(3) : c;
      const isF = /[fF]/.test(stringPrefixAt(text, i));
      const close = findClosingQuote(text, style, i + style.length, isF);
      if (close === -1) return -1;
      i = close + style.length;
      continue;
    }
    i++;
  }
  return -1;
}

// Block detection

/**
 * Skip past the first argument of a write_* call (the path), stopping just
 * after the separating comma. Handles nested parens/brackets and strings.
 * Returns the index of the first non-whitespace character after the comma, or -1.
 * @param {string} text
 * @param {number} start  Index just after the opening '(' of the call.
 */
function skipFirstArg(text, start) {
  let i = start;
  let depth = 0;

  while (i < text.length) {
    const c = text[i];

    if (c === "(" || c === "[" || c === "{") { depth++; i++; continue; }
    if (c === ")" || c === "]" || c === "}") {
      if (depth === 0) return -1;
      depth--; i++; continue;
    }
    if (depth === 0 && c === ",") {
      i++;
      while (i < text.length && /[ \t\r\n]/.test(text[i])) i++;
      return i;
    }

    // Skip over string literals so their commas/brackets are ignored.
    if (c === '"' || c === "'") {
      const style = text.startsWith(c.repeat(3), i) ? c.repeat(3) : c;
      const isF = /[fF]/.test(stringPrefixAt(text, i));
      const close = findClosingQuote(text, style, i + style.length, isF);
      if (close === -1) return -1;
      i = close + style.length;
      continue;
    }

    i++;
  }
  return -1;
}

/**
 * Read the opening quote (optionally preceded by a string prefix like f/rf)
 * at position i, skipping leading whitespace.
 * Returns { quoteStyle, quoteStart, contentStart, isFString } or null.
 * quoteStart includes the prefix if present.
 * @param {string} text
 * @param {number} i
 */
function readOpeningQuote(text, i) {
  while (i < text.length && /[ \t\r\n]/.test(text[i])) i++;
  const start = i;
  let isFString = false;
  while (i < text.length && i - start < 2 && /[A-Za-z]/.test(text[i])) {
    if (text[i] === "f" || text[i] === "F") isFString = true;
    i++;
  }
  for (const qs of ['"""', "'''", '"', "'"]) {
    if (text.startsWith(qs, i)) {
      return { quoteStyle: qs, quoteStart: start, contentStart: i + qs.length, isFString };
    }
  }
  return null;
}

/**
 * Find all mcfunction string blocks in Python source text.
 * @param {string} text
 * @returns {{ start:number, end:number, contentStart:number, contentEnd:number }[]}
 *   `start` is the opening quote with its prefix and `end` is just past the closing quote,
 *   which is what a decoration should cover. `contentStart` and `contentEnd` bound the
 *   commands alone: the quotes are Python, and a projection that hands them to a datapack
 *   parser gets told, correctly, that `\"\"\"` is not a command. `callStart` is the offset of
 *   the `write_*` call these commands reach, which is the block itself when they are written
 *   inline and a line further down when they arrive in a variable.
 *   A function annotated `-> McFunction` reaches no call of its own, so its `return` stands in.
 */
function findBlockOffsets(text) {
  const blocks = [];
  /** Names handed to a write_* call instead of a literal, to the offsets of the calls taking them.
   *  A name is often reused, `content` above all, so each of its blocks belongs to the call after it rather than to the first one seen. */
  const variables = new Map();
  /** @param {string} name @param {number} callStart */
  const consume = (name, callStart) => variables.set(name, [...(variables.get(name) ?? []), callStart]);
  const wrappers = mcfunctionWrappers(text);
  const callRe = wrappers.size === 0 ? FUNC_RE : callRegex([...wrappers.keys(), ...WRITE_FUNCS]);

  callRe.lastIndex = 0;
  let m;
  while ((m = callRe.exec(text)) !== null) {
    // The `def` or `class` naming a wrapper is no call of it.
    if (/\b(?:def|class)[ \t]+$/.test(text.slice(Math.max(0, m.index - 8), m.index))) continue;
    const { index, keyword } = wrappers.get(m[1]) ?? { index: Number(FUNCS_2ND_ARG.has(m[1])), keyword: "content" };
    const contentIdx = argumentAt(text, m.index + m[0].length, index, keyword);
    if (contentIdx !== -1) claimContent(text, contentIdx, m.index, blocks, consume);
  }

  // A function returning McFunction hands its commands to whoever calls it, exactly as a write_* argument would.
  for (const { returnStart, valueStart } of findMcFunctionReturns(text)) {
    claimContent(text, valueStart, returnStart, blocks, consume);
  }

  blocks.push(...findBeetWrites(text));
  if (variables.size > 0) blocks.push(...findAssignedBlocks(text, variables));
  return blocks.sort((a, b) => a.start - b.start);
}

/**
 * Record what one content argument holds: a literal as a block, a `.join` as its entries or its list, a name for later.
 *
 * @param {string} text
 * @param {number} contentIdx  First character of the argument, whitespace included.
 * @param {number} callStart  Offset of the call, or of the `return`, the commands reach.
 * @param {{ start:number, end:number, contentStart:number, contentEnd:number, callStart:number }[]} blocks  Appended to.
 * @param {(name: string, callStart: number) => void} consume  Told about a name handed over instead of a literal.
 */
function claimContent(text, contentIdx, callStart, blocks, consume) {
  if (!readOpeningQuote(text, contentIdx)) {
    const name = readArgumentName(text, contentIdx);
    if (name) {
      consume(name, callStart);
      return;
    }
    // `content + f"""..."""` adds commands to the ones `content` holds, so both the name and what follows are claimed.
    ADDED_OPERAND_RE.lastIndex = contentIdx;
    const added = ADDED_OPERAND_RE.exec(text);
    if (!added) return;
    if (/^[A-Za-z_]\w*$/.test(added[1])) consume(added[1], callStart);
    claimContent(text, contentIdx + added[0].length, callStart, blocks, consume);
    return;
  }

  const literal = readLiteral(text, contentIdx, true);
  if (!literal) return;

  // `"\n".join(lines)` hands the commands over in `lines`, and the literal separating them holds no command of its own.
  // Reading it as one both decorates a `"\n"` and hides every line the list was built from, which is all of a loop-written function.
  const joined = readJoinArgument(text, literal.end);
  if (joined !== null) {
    if ("name" in joined) consume(joined.name, callStart);
    else for (const entry of joined.entries) blocks.push({ ...entry, callStart });
    return;
  }

  // `"say a" if cond else "say b"` hands over either, and `"say a\n" + "\n".join(lines)` both, so all of them are commands.
  const added = skipSpace(text, literal.end);
  // A separator such as the `"\n"` of `"\n" + "\n".join(lines)` holds no command of its own.
  const separator = text[added] === "+" && !/\S/.test(text.slice(literal.contentStart, literal.contentEnd).replace(/\\[nrt]/g, ""));
  if (!separator) blocks.push({ ...literal, callStart });
  const otherwise = conditionalElse(text, literal.end);
  if (otherwise !== -1) claimContent(text, otherwise, callStart, blocks, consume);
  if (text[added] === "+") claimContent(text, added + 1, callStart, blocks, consume);
}

/**
 * Where the value of one argument of a call starts: by keyword when the call names it, by position otherwise.
 * @param {string} text
 * @param {number} afterOpen  Index just after the call's opening parenthesis.
 * @param {number} index  0-based position of the argument among the positional ones.
 * @param {string} keyword  Its name, for a call passing it by keyword.
 * @returns {number}  -1 when the call does not pass it.
 *
 * >>> argumentAt('Bonus(name="x", commands="say")', 6, 2, "commands")
 * 25
 */
function argumentAt(text, afterOpen, index, keyword) {
  let positional = 0;
  for (let at = skipSpace(text, afterOpen); at !== -1 && at < text.length && text[at] !== ")"; at = skipFirstArg(text, at)) {
    KEYWORD_ARGUMENT.lastIndex = at;
    const named = KEYWORD_ARGUMENT.exec(text);
    if (named) {
      if (named[1] === keyword) return skipSpace(text, at + named[0].length);
    } else if (positional++ === index) {
      return at;
    }
  }
  return -1;
}

/** `name=` opening an argument, which `==` does not. Sticky. */
const KEYWORD_ARGUMENT = /([A-Za-z_]\w*)[ \t]*=(?!=)/y;

/** What opens an argument when something is added to it, ex: the `content + ` of `content + f"""say done"""`. Sticky. */
const ADDED_OPERAND_RE = /[ \t\r\n]*([A-Za-z_][\w.]*(?:\([^()\n]*\)|\[[^[\]\n]*\])*)[ \t]*\+(?!=)/y;

/**
 * Where the value after `else` starts, when a literal is the first branch of a conditional expression.
 * @param {string} text
 * @param {number} i  Just past the literal.
 * @returns {number}  -1 when no `if ... else` follows it within the argument.
 *
 * >>> conditionalElse('"a" if x == ")" else "b"', 3)
 * 20
 */
function conditionalElse(text, i) {
  let at = skipSpace(text, i);
  if (!/^if\b/.test(text.slice(at, at + 3))) return -1;
  let depth = 0;
  for (at += 2; at < text.length; at++) {
    const c = text[at];
    if (c === '"' || c === "'") {
      const style = text.startsWith(c.repeat(3), at) ? c.repeat(3) : c;
      const close = findClosingQuote(text, style, at + style.length, /[fF]/.test(stringPrefixAt(text, at)));
      if (close === -1) return -1;
      at = close + style.length - 1;
    } else if ("([{".includes(c)) depth++;
    else if (")]}".includes(c) && depth-- === 0) return -1;
    else if (c === "," && depth === 0) return -1;
    else if (depth === 0 && /^else\b/.test(text.slice(at, at + 5)) && !/\w/.test(text[at - 1])) return at + 4;
  }
  return -1;
}

/**
 * Every `return` of a function annotated `-> McFunction`, with where its value starts.
 *
 * One pass over the file that steps over strings, comments and bracketed continuations, so a
 * `return` inside a block's commands or a `def` inside a docstring is never taken for Python.
 * A `return` belongs to the innermost `def` indented less than it, which is Python's own rule.
 *
 * @param {string} text
 * @returns {{ returnStart: number, valueStart: number }[]}
 *
 * >>> findMcFunctionReturns("def f() -> McFunction:\n\treturn 'say hi'").length
 * 1
 */
function findMcFunctionReturns(text) {
  const found = [];
  /** Enclosing defs, innermost last. @type {{ indent: number, returnsMcFunction: boolean }[]} */
  const defs = [];
  let depth = 0;
  let atLineStart = true;
  let i = 0;

  while (i < text.length) {
    // A line starts a statement unless a bracket is still open.
    if (atLineStart) {
      atLineStart = false;
      const statement = depth === 0 ? readStatement(text, i) : null;
      if (statement) {
        while (defs.length > 0 && defs[defs.length - 1].indent >= statement.indent) defs.pop();
        if (statement.valueStart !== undefined && defs.at(-1)?.returnsMcFunction) {
          found.push({ returnStart: i + statement.indent, valueStart: statement.valueStart });
        }
        if (statement.returnsMcFunction !== undefined) defs.push({ indent: statement.indent, returnsMcFunction: statement.returnsMcFunction });
        i = statement.next;
        continue;
      }
    }

    const c = text[i];
    if (c === "#") { while (i < text.length && text[i] !== "\n") i++; continue; }
    if (c === '"' || c === "'") {
      const style = text.startsWith(c.repeat(3), i) ? c.repeat(3) : c;
      const close = findClosingQuote(text, style, i + style.length, /[fF]/.test(stringPrefixAt(text, i)));
      i = close === -1 ? i + style.length : close + style.length;
      continue;
    }
    if (c === "(" || c === "[" || c === "{") depth++;
    else if (c === ")" || c === "]" || c === "}") depth = Math.max(0, depth - 1);
    else if (c === "\n") atLineStart = true;
    i++;
  }
  return found;
}

/**
 * The statement a line opens with, as far as findMcFunctionReturns cares.
 * @param {string} text
 * @param {number} lineStart
 * @returns {{ indent: number, next: number, valueStart?: number, returnsMcFunction?: boolean } | null}
 *   null for a blank or comment line, which says nothing about indentation.
 *   `next` is where scanning resumes: past a whole `def` header, which may span lines, and otherwise at the first character.
 */
function readStatement(text, lineStart) {
  let at = lineStart;
  while (text[at] === " " || text[at] === "\t") at++;
  if (at >= text.length || "\r\n#".includes(text[at])) return null;
  const indent = at - lineStart;

  RETURN_RE.lastIndex = at;
  const returned = RETURN_RE.exec(text);
  if (returned) {
    const valueStart = at + returned[0].length;
    return { indent, next: valueStart, valueStart: "\r\n#;".includes(text[valueStart] ?? "\n") ? undefined : valueStart };
  }

  DEF_HEADER_RE.lastIndex = at;
  const header = DEF_HEADER_RE.exec(text);
  if (header) return { indent, next: at + header[0].length, returnsMcFunction: header[1] !== undefined };
  return { indent, next: at };
}

/** A `return` keyword and the spaces after it. Sticky, so it matches only where it is placed. */
const RETURN_RE = /return\b[ \t]*\(?[ \t]*/y;

/** A whole `def` header up to its colon, capturing McFunction when that is what it returns. Sticky, like RETURN_RE. */
const DEF_HEADER_RE = /(?:async[ \t]+)?def[ \t]+[A-Za-z_]\w*[ \t]*\([^)]*\)[ \t]*(?:->[ \t]*(?:["']?(McFunction)["']?[ \t]*|[^:\n]*))?:/y;

/**
 * The project's own functions taking commands, mapped to which argument carries them.
 *
 * `def write(path: str, cont: McFunction)` makes `write("say hi")`'s second argument a block,
 * the same as `write_function`'s. A grammar cannot do this, since the `def` and the call share
 * no text, but a scan of the whole document can.
 *
 * A class whose field is annotated McFunction is the same thing at its constructor, which is how a
 * dataclass holding commands is built: `Bonus(name="speed", commands="...")`.
 *
 * @param {string} text
 * @returns {Map<string, { index: number, keyword: string }>}  0-based position of the annotated parameter, and its name.
 *
 * >>> mcfunctionWrappers("def w(p: str, c: McFunction): pass")
 * Map(1) { 'w' => { index: 1, keyword: 'c' } }
 */
function mcfunctionWrappers(text) {
  /** @type {Map<string, { index: number, keyword: string }>} */
  const found = new Map();
  DEF_RE.lastIndex = 0;
  let m;
  while ((m = DEF_RE.exec(text)) !== null) {
    const params = splitParams(m[2]);
    const index = params.findIndex(p => MCFUNCTION_PARAM_RE.test(p));
    // `self` never carries commands, and counting it would shift every call site's argument.
    const offset = /^\s*(self|cls)\s*(?:[,:]|$)/.test(params[0] ?? "") ? 1 : 0;
    if (index >= offset) found.set(m[1], { index: index - offset, keyword: params[index].trim().split(/\s*:/)[0] });
  }
  for (const [name, fields] of classFields(text)) {
    const index = fields.findIndex(field => MCFUNCTION_TYPE_RE.test(field.annotation));
    if (index !== -1) found.set(name, { index, keyword: fields[index].name });
  }
  return found;
}

/** A class header. Capture 1 is its indentation and 2 its name. */
const CLASS_RE = /^([ \t]*)class[ \t]+([A-Za-z_]\w*)[^\n]*:[ \t]*\r?$/gm;

/** An annotated field of a class body. Capture 1 is its indentation, 2 its name and 3 its annotation. */
const FIELD_RE = /^([ \t]+)([A-Za-z_]\w*)[ \t]*:[ \t]*([^=\n#]+?)[ \t]*(?:=[^\n]*)?\r?$/;

/** The annotation of a field holding commands. */
const MCFUNCTION_TYPE_RE = /^(?:McFunction|"McFunction"|'McFunction')(?:[ \t]*\|[ \t]*None)?$/;

/**
 * The annotated fields of every class, in the order a dataclass constructor takes them.
 * A `ClassVar` is no constructor argument, and a docstring's lines are no fields whatever they look like.
 * @param {string} text
 * @returns {Map<string, { name: string, annotation: string }[]>}
 *
 * >>> classFields("class A:\n\tname: str\n\tcommands: McFunction\n").get("A")?.map(f => f.name)
 * [ 'name', 'commands' ]
 */
function classFields(text) {
  /** @type {Map<string, { name: string, annotation: string }[]>} */
  const found = new Map();
  const lines = text.split("\n");
  CLASS_RE.lastIndex = 0;
  let m;
  while ((m = CLASS_RE.exec(text)) !== null) {
    const fields = [];
    let body = null;
    let docstring = false;
    for (const line of lines.slice(text.slice(0, m.index).split("\n").length)) {
      if (!line.trim()) continue;
      const indent = line.length - line.trimStart().length;
      if (indent <= m[1].length) break;
      body ??= indent;
      // A docstring opening without closing on its line hides every line up to the one that does.
      const quotes = (line.match(/"""|'''/g) ?? []).length;
      if (docstring || quotes % 2 === 1) { if (quotes % 2 === 1) docstring = !docstring; continue; }
      const field = indent === body ? FIELD_RE.exec(line) : null;
      if (field && !/\bClassVar\b/.test(field[3])) fields.push({ name: field[2], annotation: field[3] });
    }
    found.set(m[2], fields);
  }
  return found;
}

/**
 * Find every block beet's own writers open, with no StewBeet helper involved.
 *
 * `ctx.data.functions[p] = Function("say hi")` is how a plain beet plugin writes a function, and
 * how a StewBeet one does when it wants the object rather than the helper. Both a string and the
 * entries of a list literal count, since `Function(["say a", "say b"])` is the same content
 * spelled differently.
 *
 * @param {string} text
 * @returns {{ start:number, end:number, contentStart:number, contentEnd:number, callStart:number }[]}
 */
function findBeetWrites(text) {
  const blocks = [];

  for (const pattern of [ASSIGN_FUNCTION_RE, APPEND_FUNCTION_RE, APPEND_OBJ_RE]) {
    pattern.lastIndex = 0;
    let m;
    while ((m = pattern.exec(text)) !== null) {
      // A list literal holds one block per entry, wherever the `[` sits; anything else holds at most one.
      const at = skipSpace(text, m.index + m[0].length);
      const found = text[at] === "[" ? readListEntries(text, at) : literalAt(text, at, true);
      for (const literal of found) blocks.push({ ...literal, callStart: m.index });
    }
  }
  return blocks;
}

/**
 * Split a parameter list on the commas that separate parameters.
 *
 * @param {string} params  Everything between the parentheses of a `def`.
 * @returns {string[]}
 *
 * >>> splitParams("a: dict[str, int], b: McFunction")
 * [ 'a: dict[str, int]', ' b: McFunction' ]
 */
function splitParams(params) {
  const parts = [];
  let depth = 0;
  let start = 0;
  for (let i = 0; i < params.length; i++) {
    const c = params[i];
    if (c === "[" || c === "{" || c === "(") depth++;
    else if (c === "]" || c === "}" || c === ")") depth--;
    else if (c === "," && depth === 0) { parts.push(params.slice(start, i)); start = i + 1; }
  }
  parts.push(params.slice(start));
  return parts;
}

/**
 * The name of a whole argument, when the argument is exactly one identifier.
 *
 * `write_function(path, content)` hands the commands over in a variable, which is how a third
 * of a real project's blocks are written. Anything else, a call or an expression, is not a
 * name we could find an assignment for, so it returns null.
 *
 * @param {string} text
 * @param {number} i  First character of the argument, whitespace included.
 * @returns {string | null}
 */
function readArgumentName(text, i) {
  while (i < text.length && /[ \t\r\n]/.test(text[i])) i++;
  const start = i;
  while (i < text.length && /[A-Za-z0-9_]/.test(text[i])) i++;
  if (i === start || /[0-9]/.test(text[start])) return null;

  // The end of a statement ends a returned name, and a `)` or `,` ends an argument.
  let after = i;
  while (after < text.length && /[ \t]/.test(text[after])) after++;
  if (after === text.length || "\r\n;#".includes(text[after])) return text.slice(start, i);
  while (after < text.length && /[ \t\r\n]/.test(text[after])) after++;
  return text[after] === ")" || text[after] === "," ? text.slice(start, i) : null;
}

/**
 * What a string literal is separating, when it is the separator of a `.join(...)`.
 *
 * `write_function(path, "\n".join(lines))` is how a function built one command at a time is written, and the commands are in `lines`.
 * A generator is the other half of the idiom, `"\n".join(f"say {i}" for i in items)`, where the element is the command.
 *
 * @param {string} text
 * @param {number} i  Just past the closing quote of the literal.
 * @returns {{ name: string } | { entries: { start:number, end:number, contentStart:number, contentEnd:number }[] } | null}
 *   The name joined, the commands joined, or null when this is not a `.join(` at all.
 */
function readJoinArgument(text, i) {
  const match = /^\.[ \t]*join[ \t]*\(/.exec(text.slice(skipSpace(text, i), skipSpace(text, i) + 16));
  if (!match) return null;

  const inner = skipSpace(text, skipSpace(text, i) + match[0].length);
  const name = readArgumentName(text, inner);
  if (name) return { name };
  return { entries: text[inner] === "[" ? readListEntries(text, inner) : literalAt(text, inner, true) };
}

/**
 * Every string literal directly inside a list literal, as its own block.
 *
 * `lines: list[McFunction] = ["say a", "say b"]` is one command per entry, which is what the grammar already colours them as.
 * `[f"say {i}" for i in items]` is one command evaluated per item, and what comes after the `for` is plumbing rather than element, so `if name == "abc"` contributes nothing.
 *
 * @param {string} text
 * @param {number} open  Index of the `[`.
 * @returns {{ start:number, end:number, contentStart:number, contentEnd:number }[]}
 */
function readListEntries(text, open) {
  const entries = [];
  let i = open + 1;
  let depth = 0;

  while (i < text.length) {
    const c = text[i];
    if (c === "(" || c === "[" || c === "{") { depth++; i++; continue; }
    if (c === ")" || c === "}") { depth--; i++; continue; }
    if (c === "]") {
      if (depth === 0) break;
      depth--; i++; continue;
    }
    if (depth === 0 && /^for\b/.test(text.slice(i, i + 4)) && !/\w/.test(text[i - 1] ?? "")) break;
    if (c !== '"' && c !== "'") { i++; continue; }

    const literal = readLiteral(text, i - stringPrefixAt(text, i).length, true);
    if (!literal) break;

    // A nested entry is part of an expression rather than a command of its own.
    // So is a literal something is called on: `", ".join(parts)` is a separator, not a command.
    if (depth === 0 && text[skipSpace(text, literal.end)] !== ".") entries.push(literal);
    i = literal.end;
  }

  return entries;
}

/** The next index at or after `i` that is not whitespace. @param {string} text @param {number} i */
function skipSpace(text, i) {
  while (i < text.length && /[ \t\r\n]/.test(text[i])) i++;
  return i;
}

/** A line adding to a name: an assignment, an `+=`, or an `.append(...)` or `.extend(...)` onto a list. */
const CONTRIBUTION_RE = /(?:^|\n)[ \t]*([A-Za-z_]\w*)[ \t]*(?:(?::[^=\n]*)?\+?=|\.[ \t]*(?:append|extend)[ \t]*\()[ \t]*/g;

/**
 * The commands added to any of `names`, as blocks.
 *
 * A function assembled in a variable is written in every shape Python offers: assigned whole, grown with `+=`, appended to a line at a time, extended a list at a time, or listed.
 * All of them count, and all of them feed the call that later consumes the name.
 *
 * @param {string} text
 * @param {Map<string, number[]>} names  Name to the offsets of the write_* calls consuming it.
 * @returns {{ start:number, end:number, contentStart:number, contentEnd:number, callStart:number }[]}
 */
function findAssignedBlocks(text, names) {
  const blocks = [];

  CONTRIBUTION_RE.lastIndex = 0;
  let m;
  while ((m = CONTRIBUTION_RE.exec(text)) !== null) {
    const calls = names.get(m[1]);
    if (!calls) continue;

    const value = skipSpace(text, m.index + m[0].length);
    const found = text[value] === "[" ? readListEntries(text, value) : literalAt(text, value, m[0].trimEnd().endsWith("("));
    if (found.length === 0) continue;

    // The call a name reaches is the first one after these commands.
    // A name reused later in the file, `content` above all, is a different function every time.
    const last = found[found.length - 1].end;
    const callStart = calls.find(offset => offset > last) ?? calls[calls.length - 1];
    for (const entry of found) blocks.push({ ...entry, callStart });
    CONTRIBUTION_RE.lastIndex = last;
  }

  return blocks;
}

/**
 * The string literal at `i`, as a one-element array, or an empty one when there is none.
 * @param {string} text
 * @param {number} i
 * @param {boolean} [bracketed]  As readLiteral's.
 */
function literalAt(text, i, bracketed = false) {
  const literal = readLiteral(text, i, bracketed);
  return literal ? [literal] : [];
}

/**
 * The string literal at `i`, with every literal Python concatenates onto it.
 *
 * `f'tellraw {target} '` followed by `f'["",...]'` on the next line is one command to Python, and a parser handed the first half alone reports a missing argument.
 * Two joins count: an implicit one across lines, legal only inside brackets, and a `+` on the same line, with or without a name or call between two literals.
 *
 * @param {string} text
 * @param {number} i  First character of the literal, whitespace included.
 * @param {boolean} bracketed  Whether the literal sits inside brackets, where a literal on the next line continues it.
 * @returns {{ start:number, end:number, contentStart:number, contentEnd:number, parts?: { start:number, end:number, contentStart:number, contentEnd:number, join?: "line" | "plus" }[] } | null}
 *   `parts` is present only when something was concatenated, and `join` says how each part after the first was.
 *
 * >>> readLiteral("('say ' + name + '!')", 1, true).parts.map(p => p.join)
 * [ undefined, 'plus' ]
 */
function readLiteral(text, i, bracketed) {
  const first = readPart(text, skipSpace(text, i));
  if (!first) return null;
  const parts = [first];

  for (;;) {
    const last = parts[parts.length - 1];
    let at = last.end;
    while (text[at] === " " || text[at] === "\t") at++;

    /** @type {"line" | "plus"} */
    let join = "plus";
    if (text[at] === "+") {
      at++;
      while (text[at] === " " || text[at] === "\t") at++;
      if (!readPart(text, at)) {
        // `'a' + name + 'b'`: the name joins two literals, and a literal ends the chain.
        OPERAND_RE.lastIndex = at;
        const operand = OPERAND_RE.exec(text);
        if (!operand) break;
        at += operand[0].length;
        while (text[at] === " " || text[at] === "\t") at++;
        if (text[at] !== "+") break;
        at++;
        while (text[at] === " " || text[at] === "\t") at++;
      }
    } else if (bracketed && (text[at] === "\n" || text[at] === "\r")) {
      join = "line";
      at = skipSpace(text, at);
    } else break;

    const next = readPart(text, at);
    if (!next || (join === "plus" && text.slice(last.end, next.start).includes("\n"))) break;
    // `f"..." + "\n".join(lines)` adds what `.join` returns, which binds before `+` does: the separator is no part of the command.
    if (text[skipSpace(text, next.end)] === ".") break;
    parts.push({ ...next, join });
  }

  const last = parts[parts.length - 1];
  const bounds = { start: first.start, end: last.end, contentStart: first.contentStart, contentEnd: last.contentEnd };
  return parts.length === 1 ? bounds : { ...bounds, parts };
}

/** A name, attribute chain, call or subscript between two `+`, ex: `MGS_TAG` or `Mem.ctx.project_id`. Sticky. */
const OPERAND_RE = /[A-Za-z_][\w.]*(?:\([^()\n]*\)|\[[^[\]\n]*\])*/y;

/**
 * One string literal starting exactly at `i`, prefix included, or null.
 * @param {string} text
 * @param {number} i
 */
function readPart(text, i) {
  if (!/[A-Za-z"']/.test(text[i] ?? "")) return null;
  const opening = readOpeningQuote(text, i);
  if (!opening) return null;
  const closeIdx = findClosingQuote(text, opening.quoteStyle, opening.contentStart, opening.isFString);
  if (closeIdx === -1) return null;
  return {
    start: opening.quoteStart, end: closeIdx + opening.quoteStyle.length,
    contentStart: opening.contentStart, contentEnd: closeIdx,
  };
}

/**
 * Offsets of the redundant brace in every `{{` and `}}` escape inside one block.
 *
 * An f-string writes a literal brace by doubling it, so `{{"Slot":0b}}` is the NBT `{"Slot":0b}`
 * and a datapack parser handed the doubled form reports a missing key. Blanking one brace of each
 * pair leaves `{ "Slot":0b }`, which is the same compound and the same number of characters, so
 * the projection stays column for column with the Python.
 *
 * The opening pair blanks its second brace and the closing pair its first, which keeps each
 * remaining brace where the command's own brace really is.
 *
 * Returns [] for a non-f-string block, where `{{` is genuinely two braces.
 * @param {string} text
 * @param {Block} block  One entry from findBlockOffsets.
 * @returns {number[]}  Sorted offsets, each of one character to blank.
 */
function findEscapedBraces(text, block) {
  if (block.parts) return block.parts.flatMap(part => findEscapedBraces(text, part));
  const opening = readOpeningQuote(text, block.start);
  if (!opening || !opening.isFString) return [];

  const found = [];
  const contentEnd = block.end - opening.quoteStyle.length;
  let i = opening.contentStart;

  while (i < contentEnd - 1) {
    const c = text[i];
    if (c === "\\") { i += 2; continue; }
    if (c === "{" && text[i + 1] === "{") { found.push(i + 1); i += 2; continue; }
    if (c === "}" && text[i + 1] === "}") { found.push(i); i += 2; continue; }
    if (c === "{") {
      // A real interpolation, whose Python may hold braces of its own.
      const after = skipInterpolation(text, i + 1);
      if (after === -1) break;
      i = after;
      continue;
    }
    i++;
  }
  return found;
}

/** Escapes standing for the character behind the backslash, so only the backslash is spelling. */
const LITERAL_ESCAPES = new Set(["\\", '"', "'"]);

/** Hex digits following the letter of each numeric escape, so the whole run is blanked together. */
const NUMERIC_ESCAPES = { x: 2, u: 4, U: 8 };

/**
 * Offsets of every character of every escape sequence inside one block that spells something
 * other than itself.
 *
 * `write_function(path, "\n")` writes an empty function, and a parser handed the two characters
 * the author typed is told, correctly, that `\n` is not a command. A string holding several
 * commands is the same thing at greater length: the escape is the line break, and the projection
 * keeps one Python line to one virtual line, so the break cannot be projected as one.
 *
 * `\\` and `\"` keep the character they stand for and blank only the backslash, the way a doubled
 * brace keeps one brace.
 *
 * A backslash ending a line is kept, and findContinuations says what it is projected as.
 *
 * Returns [] for a raw string, where a backslash is a backslash.
 * @param {string} text
 * @param {Block} block  One entry from findBlockOffsets.
 * @returns {number[]}  Sorted offsets, each of one character to blank.
 */
function findEscapes(text, block) {
  if (block.parts) return block.parts.flatMap(part => findEscapes(text, part));
  const opening = readOpeningQuote(text, block.start);
  if (!opening) return [];
  if (/[rR]/.test(text.slice(block.start, opening.contentStart))) return [];

  const found = [];
  const contentEnd = block.end - opening.quoteStyle.length;
  let i = opening.contentStart;

  while (i < contentEnd - 1) {
    if (opening.isFString && text[i] === "{") {
      if (text[i + 1] === "{") { i += 2; continue; }
      // An interpolation holds Python, which the mask covers already.
      const after = skipInterpolation(text, i + 1);
      if (after === -1) break;
      i = after;
      continue;
    }
    if (text[i] !== "\\") { i++; continue; }
    if (text[i + 1] === "\n" || (text[i + 1] === "\r" && text[i + 2] === "\n")) { i += 2; continue; }

    found.push(i);
    const digits = NUMERIC_ESCAPES[text[i + 1]] ?? 0;
    if (!LITERAL_ESCAPES.has(text[i + 1])) {
      for (let k = 1; k <= 1 + digits && i + k < contentEnd; k++) found.push(i + k);
    }
    i += 2 + digits;
  }
  return found;
}

/**
 * Every offset of one block whose character is Python spelling rather than a command character.
 *
 * The doubled brace of an f-string and an escape sequence are the two of them, and a consumer
 * blanking both hands the parser the command the author wrote at the columns they wrote it in.
 * @param {string} text
 * @param {Block} block  One entry from findBlockOffsets.
 * @returns {number[]}  Sorted offsets, each of one character to blank.
 */
function findBlankedOffsets(text, block) {
  const between = linesJoined(block).flatMap(({ before, after }) => {
    const offsets = [];
    for (let i = before.contentEnd + 1; i < after.contentStart; i++) if (text[i] !== "\n" && text[i] !== "\r") offsets.push(i);
    return offsets;
  });
  return [...findEscapedBraces(text, block), ...findEscapes(text, block), ...between].sort((a, b) => a - b);
}

/** A backslash that ends a line, escaped by none before it, when the next line starts with whitespace. */
const CONTINUED_WITH_WHITESPACE_RE = /(?<!\\)(?:\\\\)*\\(?=\r?\n[ \t])/g;

/**
 * What to project where a line of a block goes on with the next, each as the offset of the character it replaces and its text.
 *
 * Python joins `'tellraw @a '` and `'["hi"]'` written on two lines, and a line to the next after a backslash.
 * A datapack parser joins two lines when the first ends in a backslash too, but drops the whitespace the second starts with,
 * so a space Python keeps there goes before the backslash.
 * The closing quote is the one column a literal's line has to spare, since everything after it is Python.
 * A literal ending in `\n` ends its command, and the next one starts another.
 * @param {string} text
 * @param {Block} block  One entry from findBlockOffsets.
 * @returns {[number, string][]}
 */
function findContinuations(text, block) {
  const joint = (/** @type {ReturnType<typeof linesJoined>[number]} */ { before, after }) => {
    if (text.slice(before.contentStart, before.contentEnd).endsWith("\\n")) return " ";
    return /\s/.test(text[after.contentStart]) ? " \\" : "\\";
  };
  return [
    ...linesJoined(block).map(pair => /** @type {[number, string]} */ ([pair.before.contentEnd, joint(pair)])),
    ...(block.parts ?? [block]).filter(part => !/[rR]/.test(text.slice(part.start, part.contentStart))).flatMap(part =>
      [...text.slice(part.contentStart, part.contentEnd).matchAll(CONTINUED_WITH_WHITESPACE_RE)]
        .map(found => /** @type {[number, string]} */ ([part.contentStart + found.index + found[0].length - 1, " \\"]))),
  ];
}

/**
 * Each pair of consecutive parts of a block that Python joins across a line break.
 * @param {Block} block
 */
function linesJoined(block) {
  const parts = block.parts ?? [];
  return parts.slice(1).flatMap((after, i) => (after.join === "line" ? [{ before: parts[i], after }] : []));
}

/**
 * Find the `{...}` interpolation spans inside one block, braces included.
 * Those spans hold Python, not mcfunction, so a consumer projecting the block
 * into an mcfunction document must mask them.
 * Returns [] for a non-f-string block, which has no interpolations by definition.
 * @param {string} text
 * @param {Block} block  One entry from findBlockOffsets.
 * @returns {{ start:number, end:number }[]}  Sorted, non-overlapping.
 */
function findInterpolationSpans(text, block) {
  // Between two literals joined by `+` is Python, exactly as inside an interpolation, and its value is resolved or masked the same way.
  if (block.parts) {
    const parts = block.parts;
    return parts.flatMap((part, i) => [
      ...(part.join === "plus" ? [{ start: parts[i - 1].contentEnd, end: part.contentStart }] : []),
      ...findInterpolationSpans(text, part),
    ]);
  }
  const opening = readOpeningQuote(text, block.start);
  if (!opening) return [];
  if (!opening.isFString) return formatFields(text, block, opening);

  const spans = [];
  const contentEnd = block.end - opening.quoteStyle.length;
  let i = opening.contentStart;

  while (i < contentEnd) {
    const c = text[i];
    if (c === "\\") { i += 2; continue; }
    if (c !== "{") { i++; continue; }
    if (text[i + 1] === "{") { i += 2; continue; } // literal {{
    const after = skipInterpolation(text, i + 1);
    if (after === -1) break;
    spans.push({ start: i, end: Math.min(after, contentEnd) });
    i = after;
  }

  return spans;
}

/** A `str.format` replacement field naming a value, ex: `{ns}` or `{self.tag}`. NBT and JSON never hold a bare name in braces. */
const FORMAT_FIELD_RE = /\{[A-Za-z_]\w*(?:\.\w+)*\}/g;

/**
 * The `{name}` fields of a plain string, which is a template `str.format` fills in later.
 *
 * `commands: McFunction = """scoreboard players add @s {tag}.speed 1"""` is formatted with the
 * namespace and tag once they are known, so `{tag}` holds Python exactly as an f-string's would.
 * A raw string is left alone: what it holds is a macro or JSON written to be read verbatim.
 *
 * @param {string} text
 * @param {Block} block
 * @param {{ quoteStyle: string, contentStart: number }} opening
 * @returns {{ start:number, end:number }[]}
 *
 * >>> findInterpolationSpans('"say {tag}.speed {}"', { start: 0, end: 20, contentStart: 1, contentEnd: 19 })
 * [ { start: 5, end: 10 } ]
 */
function formatFields(text, block, opening) {
  if (/[rR]/.test(text.slice(block.start, opening.contentStart))) return [];
  const content = text.slice(opening.contentStart, block.end - opening.quoteStyle.length);
  return [...content.matchAll(FORMAT_FIELD_RE)].map(found => {
    const start = opening.contentStart + (found.index ?? 0);
    return { start, end: start + found[0].length };
  });
}

module.exports = {
  FUNC_RE,
  FUNCS_2ND_ARG,
  stringPrefixAt,
  findClosingQuote,
  skipInterpolation,
  skipFirstArg,
  readOpeningQuote,
  findBlockOffsets,
  findBeetWrites,
  readArgumentName,
  findAssignedBlocks,
  findInterpolationSpans,
  findEscapedBraces,
  findEscapes,
  findBlankedOffsets,
  findContinuations,
};
