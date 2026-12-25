// @ts-check
"use strict";

// The language servers the string blocks are for, and what the author is told when none or two of them answer.
//
// They are soft dependencies on purpose: the grammar, the decorations, the lenses and every source-map jump work without one.
// What does not work is the half a reader assumes is there, completion and errors inside the strings, and nothing in the UI says why.
// The offer is that missing sentence, shown where it is relevant and settled either way with one click.
//
// Free of any "vscode" dependency, so the decision is testable under plain `node --test`.

// Constants

/** Marketplace ids of the language servers that answer for mcfunction. */
const SPYGLASS_EXTENSION_ID = "SPGoding.datapack-language-server";
const GLARE_EXTENSION_ID = "glare.glare";

/** What the source of each server's diagnostics starts with. Spyglass adds the game version after it. */
const SERVER_SOURCES = ["spyglassmc", "glare"];

/** What the prompt says. Named here so a test can hold it to naming the extension and the reason. */
const OFFER_MESSAGE =
  "These mcfunction strings can have completion, hover and error checking, from the Spyglass " +
  "language server. It is not installed, so they are highlighted and navigable but not checked.";

/** Labels of the three answers, in the order they are shown. */
const OFFER_ACTIONS = ["Install Spyglass", "Not now", "Never"];

/** What the prompt says when both servers answer in the blocks. Glare is the one kept, for its speed. */
const BOTH_MESSAGE =
  "Spyglass and Glare both check your mcfunction strings, so completions and errors come twice. " +
  "Glare is the faster one, so Spyglass is the one to turn off.";

/** Labels of the two answers. VS Code lets an extension uninstall another one, but not disable it. */
const BOTH_ACTIONS = ["Uninstall Spyglass and reload", "Open its page to disable it"];

// Deciding

/**
 * Whether to offer the install, or to take one server off, given everything already known about the session.
 *
 * @param {object} state
 * @param {number}  state.installed         How many of the language servers are there. With one, there is nothing to offer.
 * @param {boolean} state.suggest           The `suggestSpyglass` setting, which "Never" turns off.
 * @param {boolean} state.languageFeatures  Offering a server for features that are switched off is noise.
 * @param {boolean} state.asked             Already asked in this session.
 * @param {number}  state.blocks            Blocks in the document, which is what makes it relevant.
 * @returns {boolean}
 */
function shouldOffer(state) {
  if (state.installed === 1 || !state.suggest || !state.languageFeatures || state.asked) return false;
  return state.blocks > 0;
}

/** Whether a language server raised a diagnostic. @param {{ source?: string }} diagnostic */
function fromServer(diagnostic) {
  return SERVER_SOURCES.some(source => diagnostic.source?.startsWith(source));
}

module.exports = {
  SPYGLASS_EXTENSION_ID,
  GLARE_EXTENSION_ID,
  OFFER_MESSAGE,
  OFFER_ACTIONS,
  BOTH_MESSAGE,
  BOTH_ACTIONS,
  shouldOffer,
  fromServer,
};
