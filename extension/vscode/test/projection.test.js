// @ts-check
"use strict";

const { test } = require("node:test");
const assert = require("node:assert/strict");

const { findBlockOffsets, findInterpolationSpans, findEscapes, findBlankedOffsets, findContinuations } = require("../src/blocks");
const {
  project, resolveLine, knownValues, toVirtual, toPython, explainedByMask, inTrailingWhitespace, crossesSubstitution,
  virtualPath, blockIndexFromPath, sanitizeName,
} = require("../src/projection");

/** Project the first block of a Python source, masking its interpolations. */
function projectFirstBlock(text) {
  const [block] = findBlockOffsets(text);
  assert.ok(block, "expected the fixture to contain a block");
  return project(text, block.start, block.end, findInterpolationSpans(text, block)).text;
}

// findInterpolationSpans

test("plain string has no interpolation spans", () => {
  const text = 'write_function("ns:p", """\nsay hi\n""")';
  const [block] = findBlockOffsets(text);
  assert.deepEqual(findInterpolationSpans(text, block), []);
});

test("single interpolation span covers its braces", () => {
  const text = 'write_tick_file(f"say {name}")';
  const [block] = findBlockOffsets(text);
  const [span] = findInterpolationSpans(text, block);
  assert.equal(text.slice(span.start, span.end), "{name}");
});

test("nested braces stay inside one span", () => {
  const text = 'write_tick_file(f"say {d[\'k\'] + f(1)}")';
  const [block] = findBlockOffsets(text);
  const spans = findInterpolationSpans(text, block);
  assert.equal(spans.length, 1);
  assert.equal(text.slice(spans[0].start, spans[0].end), "{d['k'] + f(1)}");
});

test("literal double brace is not an interpolation", () => {
  const text = 'write_tick_file(f"summon pig ~ ~ ~ {{Tags:[a]}}")';
  const [block] = findBlockOffsets(text);
  assert.deepEqual(findInterpolationSpans(text, block), []);
});

test("interpolation containing a quoted string is one span", () => {
  const text = 'write_function("ns:p", f"""\nsay {obj.get(\'key\')}\n""")';
  const [block] = findBlockOffsets(text);
  const spans = findInterpolationSpans(text, block);
  assert.equal(spans.length, 1);
  assert.equal(text.slice(spans[0].start, spans[0].end), "{obj.get('key')}");
});

test("several interpolations produce sorted non-overlapping spans", () => {
  const text = 'write_tick_file(f"scoreboard players set {a} {b} 1")';
  const [block] = findBlockOffsets(text);
  const spans = findInterpolationSpans(text, block);
  assert.equal(spans.length, 2);
  assert.ok(spans[0].end <= spans[1].start);
});

// Position identity
// The property the whole forwarding design rests on: a line and a column of the
// Python document are the same line and column of the virtual one.

test("a line of the block keeps its number and its columns, and every other line is empty", () => {
  const text = 'x = 1\nwrite_function("ns:p", """say a\n\tsay b\n""", tags=["t"])\nother()\n';
  const [block] = findBlockOffsets(text);
  assert.deepEqual(project(text, block.contentStart, block.contentEnd).text.split("\n"),
    ["", " ".repeat('write_function("ns:p", """'.length) + "say a", "\tsay b", "", "", ""]);
});

test("typing outside a block leaves its document as it was, so the server has nothing to read again", () => {
  const projected = (/** @type {string} */ text) => {
    const block = findBlockOffsets(text)[1];
    return project(text, block.contentStart, block.contentEnd).text;
  };
  assert.equal(projected('write_tick_file("say a")\nwrite_tick_file("say b")\nx = 1\n'),
    projected('write_tick_file("say a longer")\nwrite_tick_file("say b")\nx = 1000\n'));
});

test("interpolations are masked to underscores of the same width", () => {
  const text = 'write_tick_file(f"say {name}")';
  const out = projectFirstBlock(text);
  assert.ok(out.includes("say ______"), `expected masked interpolation, got: ${out}`);
  assert.ok(!out.includes("name"), "interpolation must not leak Python into the virtual document");
});

test("a multi-line interpolation keeps its newlines so line counts match", () => {
  const text = 'write_function("ns:p", f"""\nsay {foo(\n  1)}\n""")';
  const out = projectFirstBlock(text);
  assert.equal((out.match(/\n/g) || []).length, (text.match(/\n/g) || []).length);
});

// Virtual URI paths

test("virtual path round-trips its block index", () => {
  for (const i of [0, 1, 7, 42]) {
    assert.equal(blockIndexFromPath(virtualPath(i, "demo.py")), i);
  }
});

test("virtual path ends in .mcfunction so VS Code assigns the language id", () => {
  assert.ok(virtualPath(0, "demo.py").endsWith(".mcfunction"));
});

test("unsafe base names are sanitised", () => {
  assert.equal(sanitizeName("a b/c"), "a_b_c");
  assert.equal(sanitizeName(""), "embedded");
});

test("blockIndexFromPath rejects a foreign path", () => {
  assert.equal(blockIndexFromPath("/nope/demo.mcfunction"), undefined);
});

// resolveLine

/** Line-local spans of every `{...}` in a single line. @param {string} line */
function spansOf(line) {
  const spans = [];
  const re = /\{[^}]*\}/g;
  let m;
  while ((m = re.exec(line)) !== null) spans.push({ start: m.index, end: m.index + m[0].length });
  return spans;
}

/** Mask a single line the way project() does, so resolveLine sees what it expects. @param {string} line */
function mask(line) {
  return spansOf(line).reduce(
    (acc, s) => acc.slice(0, s.start) + "_".repeat(s.end - s.start) + acc.slice(s.end), line);
}

/** @param {string} pythonLine @param {string} generatedLine */
function resolve(pythonLine, generatedLine) {
  return resolveLine(mask(pythonLine), generatedLine, spansOf(pythonLine));
}

test("a single interpolation is read off the generated line", () => {
  assert.deepEqual(
    resolve("function {ns}:utils/foo", "function simplenergy:utils/foo"),
    [{ start: 9, end: 13, value: "simplenergy" }]);
});

test("an interpolation ending the line takes the rest of it", () => {
  assert.deepEqual(
    resolve("function {path}", "function simplenergy:utils/foo"),
    [{ start: 9, end: 15, value: "simplenergy:utils/foo" }]);
});

test("two interpolations are separated by the literal between them", () => {
  assert.deepEqual(
    resolve("scoreboard players set #a {obj} {n}", "scoreboard players set #a energy.storage 42"),
    [{ start: 26, end: 31, value: "energy.storage" }, { start: 32, end: 35, value: "42" }]);
});

test("a line with no interpolation resolves to nothing rather than failing", () => {
  assert.deepEqual(resolve("say hi", "say hi"), []);
});

test("indentation differences on either side do not break the anchors", () => {
  assert.deepEqual(
    resolve("\texecute if score #h {ns}.data matches 1..  ", "  execute if score #h simplenergy.data matches 1.."),
    [{ start: 21, end: 25, value: "simplenergy" }]);
});

test("a stale build is a mismatch, and a mismatch resolves to null", () => {
  assert.equal(resolve("function {ns}:utils/foo", "function simplenergy:utils/renamed"), null);
  assert.equal(resolve("function {ns}:utils/foo", "say something else entirely"), null);
});

test("adjacent interpolations cannot be told apart and resolve to null", () => {
  assert.equal(resolve("say {a}{b}", "say hello"), null);
});

test("a generated value spanning lines is refused", () => {
  assert.equal(resolve("function {ns}:foo", "function a\nb:foo"), null);
});

// Substitution

/** Project the first block of a Python source against a table of generated lines. */
function projectWith(text, generatedLines) {
  const [block] = findBlockOffsets(text);
  return project(text, block.start, block.end, findInterpolationSpans(text, block), new Map(generatedLines));
}

const INTERPOLATED = 'write_function(f"{ns}:p", f"""\nfunction {ns}:utils/foo\nsay done\n""")\nx = 1\n';

test("substituting a longer value keeps the line count", () => {
  const { text } = projectWith(INTERPOLATED, [[1, "function simplenergy:utils/foo"]]);
  assert.equal(text.split("\n").length, INTERPOLATED.split("\n").length);
  assert.match(text, /function simplenergy:utils\/foo/);
});

test("substituting keeps every line's content on its own line", () => {
  const { text } = projectWith(INTERPOLATED, [[1, "function simplenergy:utils/foo"]]);
  const lines = text.split("\n");
  assert.equal(lines[1], "function simplenergy:utils/foo");
  assert.equal(lines[2], "say done");
});

test("a line with no generated counterpart keeps its mask", () => {
  const { text, table } = projectWith(INTERPOLATED, []);
  assert.match(text, /function ____:utils\/foo/);
  assert.equal(table.size, 0);
});

test("a generated line that does not match keeps the mask too", () => {
  const { text, table } = projectWith(INTERPOLATED, [[1, "say nothing to do with it"]]);
  assert.match(text, /function ____:utils\/foo/);
  assert.equal(table.size, 0);
});

test("the table records only the spans whose width changed", () => {
  const { table } = projectWith(INTERPOLATED, [[1, "function simplenergy:utils/foo"]]);
  assert.deepEqual(table.get(1), [{ start: 9, pythonWidth: 4, virtualWidth: 11 }]);
  assert.equal(table.has(2), false, "an untouched line stays out of the table");
});

test("a same-width substitution needs no translation and stays out of the table", () => {
  const { text, table } = projectWith(INTERPOLATED, [[1, "function fooo:utils/foo"]]);
  assert.match(text, /function fooo:utils\/foo/);
  assert.equal(table.size, 0);
});

test("a multi-line interpolation is never substituted", () => {
  const text = 'write_function("ns:p", f"""\nsay {foo(\n  1)}\n""")';
  const out = projectWith(text, [[1, "say resolved"], [2, "say resolved"]]);
  assert.equal(out.text, projectWith(text, []).text, "the mask stays");
  assert.equal(out.table.size, 0);
});

test("CRLF survives a substitution that changes a line's width", () => {
  const source = INTERPOLATED.replace(/\n/g, "\r\n");
  const { text } = projectWith(source, [[1, "function simplenergy:utils/foo"]]);
  assert.equal((text.match(/\r\n/g) || []).length, (source.match(/\r\n/g) || []).length);
  assert.equal(text.split("\r\n")[1], "function simplenergy:utils/foo");
});

// Borrowed values
// Commands assembled in a variable reach their call as one point in the map, so no line of that
// block is covered and nothing on it can be read off a build. What the same name resolved to
// elsewhere in the file is the only thing that makes those paths clickable.

const VARIABLE_BLOCK = [
  'write_function(f"{ns}:machines/tick", f"""',
  "function {ns}:turbine/tick",
  '""")',
  'work: McFunction = f"""',
  "loot replace block ~ ~ ~ container.1 loot {ns}:pulverizer/iron_dust",
  '"""',
  'write_function(f"{ns}:machines/pulverizer/work", work)',
  "",
].join("\n");

/** Project one block of a source against what the build covers and what is already known. */
function projectBlock(text, index, generatedLines, known = null) {
  const block = findBlockOffsets(text)[index];
  assert.ok(block, `expected a block at index ${index}`);
  return project(
    text, block.contentStart, block.contentEnd, findInterpolationSpans(text, block),
    generatedLines === null ? null : new Map(generatedLines), [], known);
}

const COVERED = [[1, "function voltaic:turbine/tick"]];

test("what a covered line resolved is offered to the rest of the document", () => {
  const { observed } = projectBlock(VARIABLE_BLOCK, 0, COVERED);
  assert.deepEqual([...knownValues([observed])], [["{ns}", "voltaic"]]);
});

test("a block the build covers nowhere borrows what another block resolved", () => {
  const { observed } = projectBlock(VARIABLE_BLOCK, 0, COVERED);
  const { text, masked } = projectBlock(VARIABLE_BLOCK, 1, null, knownValues([observed]));
  assert.match(text, /loot voltaic:pulverizer\/iron_dust/,
    "the loot table is a real resource location once {ns} is filled in, which is what makes it clickable");
  assert.equal(masked.size, 0, "a borrowed span is no placeholder, so nothing about it is suppressed");
});

test("an expression the build resolved two ways is not borrowed", () => {
  const source = 'write_function("ns:p", f"""\nsay {n}\nsay {n}\n""")';
  const { observed } = projectBlock(source, 0, [[1, "say 20"], [2, "say 5"]]);
  assert.deepEqual([...knownValues([observed])], [],
    "a loop writes one function per iteration, and guessing which one is worse than the mask");
});

test("a borrowed value records its width, or every column after it lands wrong", () => {
  const { table } = projectBlock(VARIABLE_BLOCK, 1, null, new Map([["{ns}", "voltaic"]]));
  const [span] = table.get(4) ?? [];
  assert.ok(span, "line 4 holds the borrowed span");
  assert.deepEqual([span.pythonWidth, span.virtualWidth], [4, 7]);
});

test("the line's own build text wins over a borrowed value", () => {
  const { text } = projectBlock(VARIABLE_BLOCK, 0, COVERED, new Map([["{ns}", "stale"]]));
  assert.match(text, /function voltaic:turbine\/tick/);
});

test("an expression nothing resolved keeps its mask", () => {
  const { text } = projectBlock(VARIABLE_BLOCK, 1, null, new Map([["{other}", "voltaic"]]));
  assert.match(text, /loot ____:pulverizer\/iron_dust/);
});

test("nothing is learned from a document with no build behind it", () => {
  const { observed } = projectBlock(VARIABLE_BLOCK, 0, null);
  assert.deepEqual([...knownValues([observed])], []);
});

// Column translation
// The round trip is the property that protects the user's buffer: a range that comes back
// from Spyglass and is applied as an edit must land where the author was actually typing.

const TABLE = new Map([[1, [{ start: 9, pythonWidth: 4, virtualWidth: 11 }]]]);

/** @param {number} character */
const at = (character) => ({ line: 1, character });

test("a column before the span is unchanged in both directions", () => {
  assert.deepEqual(toVirtual(at(3), TABLE), at(3));
  assert.deepEqual(toPython(at(3), TABLE), at(3));
});

test("a column after the span shifts by the width delta", () => {
  assert.deepEqual(toVirtual(at(13), TABLE), at(20));
  assert.deepEqual(toPython(at(20), TABLE), at(13));
});

test("a column inside the span collapses onto its start", () => {
  assert.deepEqual(toVirtual(at(11), TABLE), at(9));
  assert.deepEqual(toPython(at(14), TABLE), at(9));
});

test("toPython round-trips every column outside a span", () => {
  for (const character of [0, 5, 8, 9, 13, 14, 30]) {
    assert.deepEqual(toPython(toVirtual(at(character), TABLE), TABLE), at(character),
      `column ${character} must survive the round trip`);
  }
});

test("a column inside a span round-trips to the span start and stays there", () => {
  const once = toPython(toVirtual(at(11), TABLE), TABLE);
  assert.deepEqual(once, at(9));
  assert.deepEqual(toPython(toVirtual(once, TABLE), TABLE), at(9));
});

test("a line absent from the table is returned untouched", () => {
  assert.deepEqual(toVirtual({ line: 0, character: 7 }, TABLE), { line: 0, character: 7 });
  assert.deepEqual(toPython({ line: 0, character: 7 }, TABLE), { line: 0, character: 7 });
});

test("two spans on one line accumulate their deltas", () => {
  const table = new Map([[1, [
    { start: 4, pythonWidth: 3, virtualWidth: 5 },
    { start: 10, pythonWidth: 3, virtualWidth: 1 },
  ]]]);
  assert.deepEqual(toVirtual(at(7), table), at(9));
  assert.deepEqual(toVirtual(at(13), table), at(13));
  for (const character of [0, 4, 7, 9, 10, 13, 25]) {
    assert.deepEqual(toPython(toVirtual(at(character), table), table), at(character));
  }
});

test("crossesSubstitution catches a range covering a substituted span", () => {
  assert.equal(crossesSubstitution(at(9), at(20), TABLE), true);
  assert.equal(crossesSubstitution(at(0), at(30), TABLE), true);
  assert.equal(crossesSubstitution(at(14), at(16), TABLE), true);
});

// Diagnostics about the mask
// The rule has to separate two things that both touch a masked run: the parser complaining
// about the placeholder, which is noise, and the parser complaining about a real mistake on a
// line that happens to contain one, which is the whole point of having diagnostics.

// The typo stops the line matching what was built, so `{ns}` stays masked at columns 33 to 37.
const TYPO_LINE = "execute store reslt score #level ____.data run data get entity @s Pos[1]";
const TYPO_MASK = new Map([[0, [{ start: 33, end: 37 }]]]);

/** Whether the mask explains a diagnostic from one column to another of the typo's line. @param {number} from @param {number} [to] */
const masksTypo = (from, to = TYPO_LINE.length) =>
  explainedByMask({ start: { line: 0, character: from }, end: { line: 0, character: to } }, TYPO_MASK, TYPO_LINE);

test("a diagnostic pointing at the mask is about the mask", () => {
  assert.equal(masksTypo(33), true);
  assert.equal(masksTypo(35), true);
});

test("a typo earlier on the line is reported even though the line carries a mask", () => {
  // `reslt` sits at column 14. Its diagnostic runs to the end of the line and therefore
  // overlaps the mask, which is why an overlap test silently swallowed the error.
  assert.equal(masksTypo(14), false);
  assert.equal(masksTypo(32), false);
});

test("a diagnostic after the mask is the parser lost in the placeholder", () => {
  // Everything a parser says once it has swallowed `____` describes a line the author never
  // wrote. Reporting it fills the file with red that no edit can clear.
  assert.equal(masksTypo(37), true);
  assert.equal(masksTypo(70), true);
});

test("a word unknown for the mask in it is about the mask, and the words before it are the author's", () => {
  // SimplEnergy pulverizer.py: `container.{gui_slot}`, which Glare reports from the start of the word.
  const line = "execute if itms block ~ ~ ~ container.____ *";
  const masked = new Map([[0, [{ start: 38, end: 42 }]]]);
  const explained = (/** @type {number} */ from, /** @type {number} */ to) =>
    explainedByMask({ start: { line: 0, character: from }, end: { line: 0, character: to } }, masked, line);
  assert.equal(explained(28, 42), true);
  assert.equal(explained(28, 37), false, "a range that stops before the mask does not need it to be wrong");
  assert.equal(explained(11, 15), false);
});

test("a line with no mask never suppresses anything", () => {
  const range = { start: { line: 1, character: 35 }, end: { line: 1, character: 36 } };
  assert.equal(explainedByMask(range, TYPO_MASK, `${TYPO_LINE}\n${TYPO_LINE}`), false);
});

test("crossesSubstitution leaves a range clear of every span alone", () => {
  assert.equal(crossesSubstitution(at(0), at(9), TABLE), false);
  assert.equal(crossesSubstitution(at(20), at(30), TABLE), false);
  assert.equal(crossesSubstitution({ line: 0, character: 0 }, { line: 0, character: 40 }, TABLE), false);
});

// Escape sequences, which a one-line string writes its newlines as

/** Project the first block of a Python source, blanking its Python spelling. */
function projectBlanked(text) {
  const [block] = findBlockOffsets(text);
  assert.ok(block, "expected the fixture to contain a block");
  return project(text, block.contentStart, block.contentEnd,
    findInterpolationSpans(text, block), null, findBlankedOffsets(text, block)).text;
}

test("a function written as one escaped newline reaches the parser as the empty function it is", () => {
  // `write_function(f"{path}/stop", "\n")` writes nothing, and the parser handed the backslash
  // and the n the author typed answered with the list of every command in the game.
  const source = 'write_function(f"{path}/stop", "\\n")';
  const projected = projectBlanked(source);
  assert.equal(projected.trim(), "", `nothing should be left to parse, got ${JSON.stringify(projected)}`);
});

test("an escape that stands for its own character keeps that character", () => {
  const projected = projectBlanked('write_function(p, "say \\"hi\\"")');
  assert.ok(projected.includes('say  "hi "'), `the quotes are the command's, got ${JSON.stringify(projected)}`);
});

test("a doubled backslash keeps one backslash", () => {
  const projected = projectBlanked('write_function(p, "say a\\\\b")');
  assert.ok(projected.includes("say a \\b"), JSON.stringify(projected));
});

test("a numeric escape is blanked whole", () => {
  const projected = projectBlanked('write_function(p, "say \\u00a7cred")');
  assert.ok(projected.includes("say       cred"), `the hex digits are spelling too, got ${JSON.stringify(projected)}`);
});

test("a raw string's backslash is a backslash", () => {
  const source = 'write_function(p, r"say a\\nb")';
  const [block] = findBlockOffsets(source);
  assert.deepEqual(findEscapes(source, block), [],
    "an r prefix means the author wrote the two characters on purpose");
});

test("a backslash inside an interpolation is the Python's own", () => {
  const source = 'write_function(p, f"say {x.replace(chr(92), \'/\')}")';
  const [block] = findBlockOffsets(source);
  assert.deepEqual(findEscapes(source, block), [],
    "the mask covers an interpolation already, and its Python is not the command's");
});

test("literals joined across a line break reach the parser as one continued command", () => {
  const source = "lines.append(\n\tf'tellraw {target} '\n\tf'[\"hi\"]'\n)\nwrite_function('ns:p', '\\n'.join(lines))\n";
  const [block] = findBlockOffsets(source);
  const lines = project(source, block.contentStart, block.contentEnd, findInterpolationSpans(source, block), null,
    findBlankedOffsets(source, block), null, findContinuations(source, block)).text.split("\n");
  assert.equal(lines[1].trimEnd(), "   tellraw ________ \\", "the closing quote becomes the continuation");
  assert.equal(lines[2].trimEnd(), '   ["hi"]', "the prefix and quotes of the next literal are Python");
});

test("SimplEnergy pulverizer.py: the space a continued line starts with goes before the backslash", () => {
  // The game drops it when it joins the two lines, which would make `simplenergy.datarun` of this command.
  const continued = (/** @type {string} */ source) => {
    const [block] = findBlockOffsets(source);
    return project(source, block.contentStart, block.contentEnd, [], null, findBlankedOffsets(source, block), null, findContinuations(source, block))
      .text.split("\n")[0].trimEnd();
  };
  assert.ok(continued('write_function(p, """scoreboard players set #a ns.data\\\n run say b""")').endsWith("ns.data \\"));
  assert.ok(continued('write_function(p, """tellraw @a {\\\n"text":"b"}""")').endsWith("@a {\\"), "none is made up where Python keeps none");
  assert.ok(continued('write_function(p, r"""say a\\\n b""")').endsWith("say a\\"), "a raw string writes the backslash itself, for the game to read");
  assert.ok(continued("write_function(p, 'tellraw @a'\n ' \"b\"')").endsWith("tellraw @a \\"));
  assert.ok(continued("write_function(p, 'say a\\n'\n '$say $(b)')").endsWith("say a"), "a literal ending its line starts another command");
});

test("the Python between literals joined by + is masked like an interpolation", () => {
  const source = "write_function('ns:p', '$tellraw @s [\"\",' + TAG + ',\"$(name)\"]')";
  const [block] = findBlockOffsets(source);
  const text = project(source, block.contentStart, block.contentEnd, findInterpolationSpans(source, block)).text;
  assert.equal(text.trim(), '$tellraw @s ["",___________,"$(name)"]');
});

test("a macro line whose argument hides in an interpolation shows one in its mask", () => {
  const source = 'write_function(p, f"$data modify storage ns:temp dialog.actions append value {b}")';
  const [block] = findBlockOffsets(source);
  const { text, table, masked } = project(source, block.contentStart, block.contentEnd, findInterpolationSpans(source, block));
  assert.ok(text.includes("append value $(_)"), `a macro line needs an argument somewhere, got ${JSON.stringify(text)}`);
  assert.deepEqual(table.get(0)?.map(s => s.virtualWidth - s.pythonWidth), [1], "`{b}` is one column too narrow, which the table accounts for");
  assert.equal(masked.get(0)?.length, 1, "and stays masked, so nothing said about it is reported");
});

test("a macro line with an argument of its own keeps its masks", () => {
  const source = 'write_function(p, f"$say $(name) from {team}")';
  const [block] = findBlockOffsets(source);
  const { text } = project(source, block.contentStart, block.contentEnd, findInterpolationSpans(source, block));
  assert.ok(text.includes("$say $(name) from ______"), JSON.stringify(text));
});

test("a backslash ending a line is kept as the datapack's own line continuation", () => {
  // Python joins the two lines, and a parser handed `type:"x",` alone reads it as an unknown command.
  const source = 'write_function(p, f"""$data modify storage ns:temp dialog set value {{\\\ntype:"minecraft:multi_action",\\\r\ntitle:$(title)\\\n}}""")';
  const [block] = findBlockOffsets(source);
  assert.deepEqual(findEscapes(source, block), []);
  const projected = projectBlanked(source).split(/\r?\n/).map(line => line.trimEnd());
  assert.ok(projected[0].endsWith("{ \\"), projected[0]);
  assert.equal(projected[1], 'type:"minecraft:multi_action",\\');
});

test("a triple quoted block, whose newlines are real, is left alone", () => {
  const source = 'write_function(p, """\nsay a\nsay b\n""")';
  const [block] = findBlockOffsets(source);
  assert.deepEqual(findEscapes(source, block), []);
});

test("the whitespace a trailing escape leaves after a command is not a missing argument", () => {
  const source = 'content += f"tag @a remove x\\n"';
  const [block] = findBlockOffsets(source + "\nwrite_function('ns:p', content)");
  const text = project(source, block.contentStart, block.contentEnd, [], null, findBlankedOffsets(source, block)).text;
  assert.equal(text.trimEnd(), "             tag @a remove x");
  assert.ok(inTrailingWhitespace(text, { line: 0, character: "             tag @a remove x".length }));
  assert.ok(!inTrailingWhitespace(text, { line: 0, character: "             tag @a remove".length }));
  assert.ok(!inTrailingWhitespace("execute as @a run\r\n", { line: 0, character: "execute as @a run".length }), "that command is unfinished");
});
