// @ts-check
"use strict";

// Diagnostics on the source that wrote the command, from two sources.
//
// The one that matters is the projection: Spyglass reports on the virtual documents in
// ./virtual.js, whose lines are in lockstep with the Python or bolt they came from, so an error
// comes home with no build and no source map. That is `live`, and it is why nothing under the
// build output is ever opened here.
//
// The other is the generated .mcfunction files, the ones the author has open with Spyglass and
// all of them with Glare. What the server says about each is kept in `captured`, because VS Code disposes a document nothing is
// looking at and the server drops its diagnostics with it. Where the two describe the same
// mistake, the live one wins: it knows the columns, and the generated file knows only a line.

const fs = require("fs");
const path = require("path");
const vscode = require("vscode");
const sourcemap = require("./sourcemap");
const navigation = require("./navigation");
const drift = require("./drift");
const virtual = require("./virtual");

// Constants

const CFG_KEY = "StewBeet";

const COLLECTION_NAME = "stewbeet";

/** Rules silenced by default. `undeclaredSymbol` fires on every objective a dependency
 *  declares, which Spyglass cannot see, and those are far more intrusive on a line you wrote
 *  than in a generated file nobody opens. */
const DEFAULT_DENYLIST = ["undeclaredSymbol"];

/** What Glare calls the `undeclaredSymbol` of Spyglass. */
const GLARE_UNDECLARED = ["correctness/undefined-symbol", "correctness/undefined-function", "correctness/undefined-function-tag"];

/** Spyglass names the rule at the end of the message rather than in `code`. */
const RULE_IN_MESSAGE = /\(rule:\s*([^)\s]+)\s*\)\s*$/;

/** How long after a keystroke the blocks are read again, since another usually follows. */
const LIVE_DEBOUNCE_MS = 120;

/** The same once the server has spoken, which it does in bursts. Glare answers a wake before it reports,
 *  so what it says always waits for this one. */
const REPORT_DEBOUNCE_MS = 25;

/** How often the blocks are woken with nothing having changed. VS Code lets go of a document
 *  nothing is showing once too many have been opened, and the server stops reporting on it
 *  with no event to say so, so the only way back is to ask again every so often. */
const KEEPALIVE_MS = 30000;

/** @type {vscode.DiagnosticCollection | undefined} */
let collection;

/** @type {vscode.OutputChannel | undefined} */
let output;

/**
 * Trace one step of the relay into the StewBeet output channel.
 * This path has several places where doing nothing looks exactly like working, so it says out
 * loud what it found: no maps, no open source file, nothing the server would report on.
 * @param {string} message
 */
function log(message) {
  if (output) output.appendLine(`[${new Date().toISOString().slice(11, 19)}] ${message}`);
}

// What the server said

/** Diagnostics per generated file, kept after its document closes. @type {Map<string, readonly vscode.Diagnostic[]>} */
const captured = new Map();

/**
 * Record what the server currently says about one generated file.
 *
 * An empty set for a document that is no longer open means the server dropped the file when
 * VS Code collected it, not that the file became clean, so the last known set is kept. A
 * deliberate reload clears the entry first, which is what lets a fixed error disappear.
 *
 * @param {vscode.Uri} uri
 * @returns {boolean}  Whether anything changed.
 */
function capture(uri) {
  const diagnostics = vscode.languages.getDiagnostics(uri);
  const isOpen = () => vscode.workspace.textDocuments.some(doc => doc.uri.toString() === uri.toString());
  if (diagnostics.length === 0 && captured.has(uri.fsPath) && !isOpen()) return false;

  captured.set(uri.fsPath, diagnostics);
  return true;
}

/** @param {vscode.Uri} uri */
function isGenerated(uri) {
  return uri.scheme === "file" && uri.fsPath.endsWith(".mcfunction");
}

/** @type {NodeJS.Timeout | undefined} */
let publishTimer;

/** @param {vscode.DiagnosticChangeEvent} event */
function onDiagnosticsChanged(event) {
  let touched = false;
  for (const uri of event.uris) {
    // Reading only: the server has just spoken, and waking it here would make it speak again.
    if (uri.scheme === virtual.SCHEME) { scheduleLive({ wake: "none" }); continue; }
    if (isGenerated(uri) && capture(uri)) touched = true;
  }
  // Glare reports on every generated file as the project opens, and each publish goes through all of them.
  if (touched) {
    clearTimeout(publishTimer);
    publishTimer = setTimeout(publish, LIVE_DEBOUNCE_MS);
  }
}

// Relay

/**
 * The rule a diagnostic was raised under, as a plain string.
 *
 * `code` is where the protocol puts it, as a string, a number or `{ value, target }`. Spyglass
 * leaves it empty and writes `(rule: undeclaredSymbol)` at the end of the message instead, so
 * both are read.
 *
 * @param {vscode.Diagnostic} diagnostic
 */
function ruleOf(diagnostic) {
  const code = diagnostic.code;
  if (code !== undefined && code !== null) {
    const value = typeof code === "object" ? code.value : code;
    if (value !== undefined && value !== null && String(value) !== "") return String(value);
  }
  const named = RULE_IN_MESSAGE.exec(diagnostic.message || "");
  return named ? named[1] : "";
}

/**
 * Tag a diagnostic as ours while keeping whoever raised it visible.
 * Every diagnostic on a source file goes through this, whether it came from a generated file
 * or straight off the projection, so one glance says where it came from.
 * @param {string | undefined} source
 */
function label(source) {
  return source ? `${COLLECTION_NAME} (${source})` : COLLECTION_NAME;
}

/**
 * Move one diagnostic onto the source line that wrote it, or drop it.
 * @param {vscode.Diagnostic} diagnostic
 * @param {string} generatedPath
 * @returns {{ file: string, diagnostic: vscode.Diagnostic } | null}
 */
function relocate(diagnostic, generatedPath) {
  const origin = sourcemap.originOf(generatedPath, diagnostic.range.start.line);
  if (!origin) return null; // an unmapped line is always safe to skip (G4)

  const range = new vscode.Range(origin.line, 0, origin.line, Number.MAX_SAFE_INTEGER);
  const moved = new vscode.Diagnostic(range, diagnostic.message, diagnostic.severity);
  moved.source = label(diagnostic.source);
  moved.code = diagnostic.code;
  return { file: origin.file, diagnostic: moved };
}

/** Diagnostics read off the virtual documents, per source file. @type {Map<string, vscode.Diagnostic[]>} */
const live = new Map();

/** When the running pass started, or 0 when none is. Bursts of edits must not stack round
 *  trips, but a pass that never finishes must not be able to stop every later one either. */
let collectingSince = 0;

/** Past this, a pass counts as lost and the next one runs regardless. */
const PASS_TIMEOUT_MS = 20000;

/** Passes made, so the status command shows a relay that is spinning as clearly as a dead one. */
let livePasses = 0;

/**
 * Ask Spyglass about the blocks of every open file the projection covers.
 *
 * This is the path that needs no build and no generated file: the virtual documents are open
 * already for completion, their lines are in lockstep with the source, and the server reports
 * on them as the author types.
 */
async function collectLive() {
  // Asked again rather than dropped: the running pass may have read a file before it changed.
  if (collectingSince && Date.now() - collectingSince < PASS_TIMEOUT_MS) return scheduleLive({ wake: "none" });
  collectingSince = Date.now();
  livePasses++;
  const wake = wakeNext;
  wakeNext = "none";
  const startedAt = Date.now();
  const collected = new Map();
  let blocks = 0;
  try {
    for (const doc of vscode.workspace.textDocuments) {
      if (!virtual.isProjected(doc) || doc.uri.scheme !== "file") continue;
      blocks += virtual.blocksOf(doc).length;
      const found = await virtual.diagnosticsFor(doc, { wake });
      for (const diagnostic of found) diagnostic.source = label(diagnostic.source);
      if (found.length > 0) collected.set(doc.uri.fsPath, found);
    }
  } catch (e) {
    // Never let this path fail silently: it is the one the author notices as "nothing happens".
    log(`reading the projection failed: ${e && e.stack ? e.stack : e}`);
    return;
  } finally {
    collectingSince = 0;
  }

  live.clear();
  for (const [file, found] of collected) live.set(file, found);
  log(`${wake === "none" ? "read" : `woke (${wake}) and read`} `
    + `${[...live.values()].reduce((n, d) => n + d.length, 0)} live diagnostic(s) `
    + `from ${blocks} block(s) in ${collected.size} file(s) in ${Date.now() - startedAt}ms`);
  publish();
}

/** What the relay currently knows, for the status command and the integration test. */
function status() {
  return {
    captured: captured.size,
    liveFiles: live.size,
    liveCount: [...live.values()].reduce((n, d) => n + d.length, 0),
    livePasses,
    driftFiles: drift.size(),
    openSources: vscode.workspace.textDocuments.filter(d => virtual.isProjected(d)).length,
    published: published.size,
  };
}

/** @type {NodeJS.Timeout | undefined} */
let liveTimer;

/** How much waking the next pass owes, the strongest of what its callers asked for.
 *  @type {"none" | "changed" | "all"} */
let wakeNext = "none";

/** @type {Record<"none" | "changed" | "all", number>} */
const WAKE_RANK = { none: 0, changed: 1, all: 2 };

/**
 * Ask for a pass, coalescing the burst the server reports in into one.
 * @param {{ wake: "none" | "changed" | "all" }} options  How much waking it owes, see ./virtual.js.
 */
function scheduleLive({ wake }) {
  if (WAKE_RANK[wake] > WAKE_RANK[wakeNext]) wakeNext = wake;
  if (liveTimer) clearTimeout(liveTimer);
  const delay = wakeNext === "none" ? REPORT_DEBOUNCE_MS : LIVE_DEBOUNCE_MS;
  liveTimer = setTimeout(() => { liveTimer = undefined; void collectLive(); }, delay);
}

/** What was last published on each source file. @type {Map<string, string>} */
const published = new Map();

/**
 * Rebuild the source-side collection from both sources.
 *
 * The denylist is applied here rather than at capture time, so changing the setting takes
 * effect without waiting for a rebuild. Writing the collection fires `onDidChangeDiagnostics`,
 * which is what calls this in the first place, so a file whose diagnostics are unchanged is not
 * written and the cycle stops. A keystroke then costs its own file, not the thousands of
 * diagnostics Glare has about the rest of the project.
 */
function publish() {
  if (!collection) return;
  const config = vscode.workspace.getConfiguration(CFG_KEY);
  if (!config.get("sourceMapDiagnostics", true)) {
    published.clear();
    collection.clear();
    return;
  }
  const denylist = new Set(config.get("diagnosticRuleDenylist", DEFAULT_DENYLIST));
  if (denylist.has("undeclaredSymbol") && !namesDependencies()) GLARE_UNDECLARED.forEach(rule => denylist.add(rule));

  /** @type {Map<string, vscode.Diagnostic[]>} */
  const bySourceFile = new Map();

  // Live first, and a build diagnostic saying the same thing about the same line is dropped
  // rather than added beside it. Both describe one mistake; the live one knows which columns
  // it covers, and all the generated file can say is which line it was on.
  const seen = new Set();
  for (const [file, diagnostics] of live) {
    const bucket = [];
    for (const diagnostic of diagnostics) {
      if (denylist.has(ruleOf(diagnostic))) continue;
      seen.add(`${file} ${diagnostic.range.start.line} ${diagnostic.message}`);
      bucket.push(diagnostic);
    }
    if (bucket.length > 0) bySourceFile.set(file, bucket);
  }

  for (const [generatedPath, diagnostics] of captured) {
    for (const diagnostic of diagnostics) {
      if (denylist.has(ruleOf(diagnostic))) continue;
      const moved = relocate(diagnostic, generatedPath);
      if (!moved) continue;
      if (seen.has(`${moved.file} ${moved.diagnostic.range.start.line} ${moved.diagnostic.message}`)) continue;
      const bucket = bySourceFile.get(moved.file);
      if (bucket) bucket.push(moved.diagnostic);
      else bySourceFile.set(moved.file, [moved.diagnostic]);
    }
  }

  for (const file of new Set([...published.keys(), ...bySourceFile.keys()])) {
    const diagnostics = bySourceFile.get(file) ?? [];
    const fingerprint = JSON.stringify(diagnostics.map(d => `${d.range.start.line} ${d.message}`).sort());
    if (fingerprint === published.get(file)) continue;
    published.set(file, fingerprint);
    log(`relaying ${diagnostics.length} diagnostic(s) onto ${file}, from ${captured.size} captured generated file(s)`);
    collection.set(vscode.Uri.file(file), diagnostics);
  }
}

/** Whether a `glare.toml` names the packs this one uses, since a name Glare then finds nowhere is a mistake. */
function namesDependencies() {
  return (vscode.workspace.workspaceFolders ?? []).some(folder => {
    try {
      return /^\s*dependencies\s*=/m.test(fs.readFileSync(path.join(folder.uri.fsPath, "glare.toml"), "utf8"));
    } catch {
      return false;
    }
  });
}

/** Capture every generated file VS Code already has diagnostics for, then publish. */
function refresh() {
  for (const [uri] of vscode.languages.getDiagnostics()) {
    if (isGenerated(uri)) capture(uri);
  }
  publish();
}

/** @param {vscode.Uri} uri */
function forget(uri) {
  if (captured.delete(uri.fsPath)) publish();
}

/**
 * Throw away everything known and ask again from scratch.
 * The escape hatch for a build that finished somewhere the watcher could not see, and the
 * first thing to try when the relay is quiet: the output channel then says why.
 */
function reload() {
  captured.clear();
  published.clear();
  collection?.clear();
  navigation.forgetMaps();
  // The reason to ask for this by hand is a build the watcher could not see, so the lines the
  // maps name are the saved ones again.
  drift.rebase();
  sourcemap.clearCache();
  log("reload requested");
  refresh();
  scheduleLive({ wake: "all" });
}

// Registration

/**
 * Start relaying, and stop cleanly on deactivation.
 * Does nothing observable when no build is present: no map, no origin, no diagnostic moved.
 * @param {vscode.ExtensionContext} context
 */
function registerDiagnosticRelay(context) {
  collection = vscode.languages.createDiagnosticCollection(COLLECTION_NAME);
  output = vscode.window.createOutputChannel("StewBeet");
  const keepalive = setInterval(() => scheduleLive({ wake: "all" }), KEEPALIVE_MS);
  context.subscriptions.push(
    collection,
    output,
    vscode.commands.registerCommand("stewbeet.refreshDiagnostics", reload),
    vscode.commands.registerCommand("stewbeet.diagnosticsStatus", status),
    vscode.languages.onDidChangeDiagnostics(onDiagnosticsChanged),
    vscode.workspace.onDidChangeConfiguration(e => {
      if (e.affectsConfiguration(CFG_KEY)) publish();
    }),
    vscode.workspace.onDidOpenTextDocument(() => scheduleLive({ wake: "changed" })),
    // A closed file keeps nothing: the pass reads the open ones, so what it had drops out of the
    // collection rather than sitting in the Problems panel with no file behind it.
    vscode.workspace.onDidCloseTextDocument(doc => {
      if (virtual.isProjected(doc)) scheduleLive({ wake: "none" });
    }),
    vscode.workspace.onDidChangeTextDocument(e => {
      if (virtual.isProjected(e.document)) scheduleLive({ wake: "changed" });
    }),
    { dispose: () => { clearTimeout(liveTimer); clearTimeout(publishTimer); } },
    { dispose: () => clearInterval(keepalive) },
  );
  refresh();
  scheduleLive({ wake: "changed" });
}

module.exports = {
  COLLECTION_NAME,
  DEFAULT_DENYLIST,
  ruleOf,
  relocate,
  refresh,
  forget,
  publish,
  reload,
  status,
  registerDiagnosticRelay,
};
