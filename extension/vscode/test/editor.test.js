
// @ts-check
"use strict";

// The virtual documents and the diagnostic relay, run against a stand-in for the editor's API.
// What is faked is VS Code and Spyglass; everything between them is the extension's own code.

const { test, after } = require("node:test");
const assert = require("node:assert/strict");
const Module = require("node:module");
const path = require("node:path");

const sleep = (/** @type {number} */ ms) => new Promise(resolve => setTimeout(resolve, ms));

/** @param {string} scheme @param {string} fsPath @param {string} [query] */
const uriOf = (scheme, fsPath, query = "") => ({ scheme, fsPath, path: fsPath, query, toString: () => `${scheme}:${fsPath}?${query}` });

class EventEmitter {
  /** @type {((value: any) => void)[]} */
  listeners = [];
  event = (/** @type {(value: any) => void} */ listener) => { this.listeners.push(listener); return { dispose() {} }; };
  fire(/** @type {any} */ value) { this.listeners.forEach(listener => listener(value)); }
  dispose() {}
}

/** Every collection of the editor, which together are what the Problems panel lists. @type {Collection[]} */
const collections = [];
const diagnosticsChanged = new EventEmitter();

class Collection {
  /** @type {Map<string, { uri: any, list: any[] }>} */
  data = new Map();
  set(/** @type {any} */ uri, /** @type {any[]} */ list) {
    this.data.set(uri.toString(), { uri, list: list ?? [] });
    diagnosticsChanged.fire({ uris: [uri] });
  }
  clear() { this.data.clear(); }
  dispose() {}
}

/** What the language server does when asked about a virtual document. @type {(uri: any) => any} */
let onHover = () => undefined;

const quiet = () => ({ dispose() {} });
const vscode = {
  EventEmitter,
  Uri: { from: (/** @type {any} */ parts) => uriOf(parts.scheme, parts.path, parts.query), file: (/** @type {string} */ file) => uriOf("file", file) },
  Position: class { constructor(/** @type {number} */ line, /** @type {number} */ character) { this.line = line; this.character = character; } },
  Range: class {
    constructor(/** @type {number} */ line, /** @type {number} */ from, /** @type {number} */ endLine, /** @type {number} */ to) {
      this.start = { line, character: from };
      this.end = { line: endLine, character: to };
    }
  },
  Diagnostic: class { constructor(/** @type {any} */ range, /** @type {string} */ message) { this.range = range; this.message = message; } },
  workspace: {
    /** @type {any[]} */
    textDocuments: [],
    getConfiguration: () => ({ get: (/** @type {string} */ _, /** @type {any} */ fallback) => fallback }),
    openTextDocument: async () => ({}),
    registerTextDocumentContentProvider: quiet,
    onDidChangeTextDocument: quiet, onDidOpenTextDocument: quiet, onDidCloseTextDocument: quiet,
    onDidSaveTextDocument: quiet, onDidChangeConfiguration: quiet,
  },
  languages: {
    createDiagnosticCollection: () => { const created = new Collection(); collections.push(created); return created; },
    getDiagnostics: (/** @type {any} */ uri) => uri ? collections.flatMap(c => c.data.get(uri.toString())?.list ?? []) : [],
    onDidChangeDiagnostics: diagnosticsChanged.event,
  },
  commands: { executeCommand: async (/** @type {string} */ _, /** @type {any} */ uri) => onHover(uri), registerCommand: quiet },
  window: { createOutputChannel: () => ({ appendLine() {}, dispose() {} }) },
};

const load = /** @type {any} */ (Module)._load;
/** @type {any} */ (Module)._load = function (/** @type {string} */ request, /** @type {any[]} */ ...rest) {
  return request === "vscode" ? vscode : load.call(this, request, ...rest);
};

const virtual = require("../src/virtual");
const navigation = require("../src/navigation");
const diagnostics = require("../src/diagnostics");
const { registerSpyglassFilter } = require("../src/spyglassfilter");

/** @type {{ subscriptions: { dispose(): void }[] }} */
const context = { subscriptions: [] };
after(() => context.subscriptions.forEach(subscription => subscription.dispose()));

/** An open Python file, whose `edit` is what typing or an agent's write does to it. @param {string} name @param {string} text */
function document(name, text) {
  const doc = {
    uri: uriOf("file", path.resolve(name)),
    languageId: "python",
    version: 1,
    text,
    edit(/** @type {string} */ next) { doc.text = next; doc.version++; },
    getText: () => doc.text,
    positionAt(/** @type {number} */ offset) {
      const lines = doc.text.slice(0, offset).split("\n");
      return { line: lines.length - 1, character: lines[lines.length - 1].length };
    },
    get lineCount() { return doc.text.split("\n").length; },
  };
  return doc;
}

test("Switch shop/display.py: what Spyglass says about a block reaches the Problems panel only on the Python line", async () => {
  const doc = document("display.py", 'write_function(path, f"""execute if score @s {ns}.trigger.shop matches {counter} run say hi""")');
  const virtualUri = virtual.virtualUriFor(/** @type {any} */ (doc), 0);
  registerSpyglassFilter(/** @type {any} */ (context), new EventEmitter().event);
  diagnostics.registerDiagnosticRelay(/** @type {any} */ (context));
  const spyglass = vscode.languages.createDiagnosticCollection();
  const error = (/** @type {number} */ column, /** @type {string} */ message) =>
    ({ ...new vscode.Diagnostic(new vscode.Range(0, column, 0, column + 1), message), source: "spyglassmc(26.4)" });
  const typo = doc.text.indexOf("score");
  onHover = uri => spyglass.set(uri, [error(typo, "typo"), error(doc.text.indexOf("{counter}"), "Expected an integer")]);
  vscode.workspace.textDocuments = [doc];

  diagnostics.reload();
  await sleep(400);

  assert.deepEqual(vscode.languages.getDiagnostics(virtualUri), [], "nothing is listed against the virtual document");
  assert.deepEqual(vscode.languages.getDiagnostics(doc.uri).map(d => [d.range.start.character, d.message]), [[typo, "typo"]],
    "and the one about the author's own text is on the Python, the one about a mask is not");

  // A slow server: the pass has read this file and still waits on another when the fix is published.
  let release = () => {};
  const waiting = new Promise(resolve => { release = () => resolve(undefined); });
  onHover = uri => (uri.query.endsWith("choices.py?") ? waiting : undefined);
  vscode.workspace.textDocuments = [doc, document("choices.py", 'write_function(path, "say other")')];
  diagnostics.reload();
  await sleep(300);
  spyglass.set(virtualUri, []);
  await sleep(300);
  release();
  await sleep(400);

  assert.deepEqual(vscode.languages.getDiagnostics(doc.uri), [], "the fix is read once the running pass ends");
  vscode.workspace.textDocuments = [];
});

test("an edit landing while a block waits for the build is not cached as the new version", async () => {
  const doc = /** @type {any} */ (document("shop.py", 'write_function(path, "say one")'));
  navigation.forgetMaps();
  const pending = virtual.projectionFor(doc, 0);
  doc.edit('write_function(path, "say two")');
  navigation.forgetMaps(); // a build still writing its maps starts the search over
  await pending;

  assert.equal((await virtual.projectionFor(doc, 0))?.text.trim(), "say two");
});
