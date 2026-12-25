// @ts-check
"use strict";

// Keeping out of the Problems panel what Spyglass or Glare reports on a virtual document or a bolt source.
//
// A virtual document is padding around one block, with masks where a value is unknown, so only what
// ./virtual.js filters and moves onto the source is worth showing. A bolt source is parsed as
// mcfunction and underlined throughout.
//
// A server keeps its language client to itself, but the collection that client publishes into is an
// instance of the extension host's DiagnosticCollection, and every extension in the host shares its
// prototype. Filtering `set` there keeps a bolt file in the server's index: the function it defines
// stays declared for the files that call it, and only the parse errors on its bolt lines are lost.
// The collection has a generated name, so a server's diagnostics are told apart by their source.

const fs = require("fs");
const vscode = require("vscode");
const { SCHEME } = require("./projection");
const { looksLikeBolt, isBuildOutput } = require("./bolt");
const { fromServer } = require("./servers");
const sourcemap = require("./sourcemap");
const navigation = require("./navigation");

// Constants

const CFG_KEY = "StewBeet";

/** What was last published against each virtual document. @type {Map<string, readonly vscode.Diagnostic[]>} */
const held = new Map();

/** What the server says about a virtual document, read from the editor when `set` could not be filtered. @param {vscode.Uri} uri */
function heldFor(uri) {
  return held.get(uri.toString()) ?? vscode.languages.getDiagnostics(uri);
}

// Registration

/**
 * Filter the servers' diagnostics on virtual documents and bolt sources for as long as the extension is active.
 *
 * Bolt-ness follows the same rule as the language id switch: the build's maps first, the text for
 * a project not built yet, never a file the build wrote, and nothing when `boltInMcfunction` is off.
 *
 * @param {vscode.ExtensionContext} context
 * @param {vscode.Event<void>} onBuild
 */
function registerServerFilter(context, onBuild) {
  const probe = vscode.languages.createDiagnosticCollection("stewbeet-probe");
  /** @type {any} */
  let owner = Object.getPrototypeOf(probe);
  while (owner && !Object.prototype.hasOwnProperty.call(owner, "set")) owner = Object.getPrototypeOf(owner);
  probe.dispose();
  if (!owner) return;

  const original = owner.set;
  /** The servers' collections, each known once it has published. @type {Set<vscode.DiagnosticCollection>} */
  const collections = new Set();
  /** @type {Map<string, boolean>} */
  const verdicts = new Map();

  /** @param {vscode.Uri} uri */
  function isBolt(uri) {
    if (uri.scheme !== "file" || !uri.fsPath.endsWith(".mcfunction")) return false;
    const cfg = vscode.workspace.getConfiguration(CFG_KEY);
    if (!cfg.get("boltInMcfunction", true)) return false;
    const known = verdicts.get(uri.fsPath);
    if (known !== undefined) return known;

    const configured = cfg.get("buildOutput", "");
    const outputs = typeof configured === "string" && configured ? [configured] : [];
    // The source map index is cached from the first list it is given, so it is never asked before the maps are found.
    const maps = navigation.knownMaps();
    const verdict = !isBuildOutput(uri.fsPath, outputs)
      && ((maps.length > 0 && sourcemap.isBoltSource(uri.fsPath)) || looksLikeBolt(readText(uri.fsPath)));
    verdicts.set(uri.fsPath, verdict);
    return verdict;
  }

  /**
   * @param {vscode.DiagnosticCollection} collection
   * @param {vscode.Uri} uri
   * @param {readonly vscode.Diagnostic[] | undefined} list
   */
  function kept(collection, uri, list) {
    if (uri.scheme === SCHEME) {
      held.set(uri.toString(), list ?? []);
      return [];
    }
    if (!list || !list.some(fromServer)) return list;
    collections.add(collection);
    return isBolt(uri) ? list.filter(d => !fromServer(d)) : list;
  }

  /**
   * @this {vscode.DiagnosticCollection}
   * @param {vscode.Uri | readonly [vscode.Uri, readonly vscode.Diagnostic[] | undefined][]} first
   * @param {readonly vscode.Diagnostic[] | undefined} [diagnostics]
   */
  owner.set = function (first, diagnostics) {
    if (Array.isArray(first)) return original.call(this, first.map(([uri, list]) => [uri, kept(this, uri, list)]));
    return original.call(this, first, kept(this, /** @type {vscode.Uri} */ (first), diagnostics));
  };

  /** Judge every file again, and clear what a server already published on those that turned out to be bolt. */
  async function rejudge() {
    await navigation.findMaps();
    verdicts.clear();
    for (const collection of collections) {
      /** @type {[vscode.Uri, vscode.Diagnostic[]][]} */
      const cleared = [];
      collection.forEach((uri, list) => { if (isBolt(uri)) cleared.push([uri, list.filter(d => !fromServer(d))]); });
      original.call(collection, cleared);
    }
  }

  context.subscriptions.push(
    { dispose: () => { owner.set = original; } },
    onBuild(rejudge),
    vscode.workspace.onDidSaveTextDocument(rejudge),
    vscode.workspace.onDidChangeConfiguration(e => {
      if (e.affectsConfiguration(`${CFG_KEY}.boltInMcfunction`) || e.affectsConfiguration(`${CFG_KEY}.buildOutput`)) rejudge();
    }),
  );
}

/**
 * A file's text, empty when it cannot be read, which is a deleted file a server is clearing.
 * @param {string} filePath
 * @returns {string}
 */
function readText(filePath) {
  try {
    return fs.readFileSync(filePath, "utf8");
  } catch {
    return "";
  }
}

module.exports = {
  heldFor,
  registerServerFilter,
};
