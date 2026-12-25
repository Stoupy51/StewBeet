
# Integration test

End-to-end proof that the forwarded providers answer inside StewBeet mcfunction blocks, run against the real extension and the real Spyglass in a VS Code extension host.

```sh
npm run test:integration          # from extension/vscode/
```

A VS Code window opens, runs the checks and closes itself. Takes about 25 seconds with a warm Spyglass cache; the first ever run downloads mcmeta summaries and takes minutes. Set `VSCODE_EXE` if the launcher cannot find your VS Code.

## With Glare

```sh
SB_GLARE=<folder of an unpacked Glare extension> node test/integration/run.js
```

Runs any of these tests with Glare in place of Spyglass, and writes `result-glare.json`.

## The probe

```sh
SB_TESTS=probe node test/integration/run.js
```

A measurement rather than a set of assertions, for questions the unit tests cannot answer: does a virtual document stay reachable, does the server report on one nobody asked about, and does loading generated files evict it. It is what found the two faults 1.5.0 fixes, and rerunning it is the fastest way to tell a dead relay from a slow one.

It types into `demo.py`, and VS Code saves a dirty document when the window closes, so `run.js` snapshots the fixture and puts it back afterwards.

## Against a real pack

```sh
SB_TESTS=simplenergy SB_WORKSPACE=d:/advanced_desktop/SimplEnergy   SB_GUARD=d:/advanced_desktop/SimplEnergy/src/utils/machines.py   node test/integration/run.js
```

A fixture with four blocks and three generated files answers none of the questions a pack of 270 functions and 117 source maps raises. This opens SimplEnergy, types the `reslt` typo into `machines.py` line 245, times how long the squiggle takes to appear, types the fix, and times how long it takes to go.

`SB_GUARD` lists the files a run may type into. Each is snapshotted before launch and written back afterwards, whatever the run did, because VS Code saves a dirty document when the window closes.

## Every diagnostic on a pack

```sh
SB_TESTS=sweep SB_WORKSPACE=d:/advanced_desktop/projects/MC_Guns_System node test/integration/run.js
```

Opens every Python file under `src/` that could hold a block and lists each diagnostic the relay puts on it in `result.json`, with the line it sits on. A pack that builds cleanly has few real mistakes, so most of the list is the extension misreading its input. `SB_FILES` narrows the run to a comma-separated list of paths relative to the workspace. A whole pack takes about forty minutes.

## Lenses on a large pack

```sh
SB_TESTS=lenses SB_WORKSPACE=d:/advanced_desktop/projects/Switch SB_GUARD= SB_FILES=build/datapack/data/switch/function/modes/tnt_run/dash/use.mcfunction,src/datapack/modes/tnt_run/main.py node test/integration/run.js
```

VS Code shows none of a file's lenses until every provider has answered. On a pack of 3500 maps with Spyglass busy, a provider waiting for the map index hides even the header lens of a generated file, which needs no index. This checks that header lens answers within a second while the maps are reindexed, and that every listed file has its lenses once the index is built.

## Why it exists

It is the regression guard for the assumption the whole design rests on: **Spyglass's document selector carries no scheme filter**, so it attaches to the virtual documents this extension serves. If a future Spyglass release adds one, every provider silently stops answering and nothing else notices.

## What it checks

| Check | Asserts |
|---|---|
| `control_realFileCompletions` | Spyglass answers on a real `.mcfunction`. Without this the rest proves nothing, so the run reports INCONCLUSIVE rather than FAIL. |
| US1 completion inside a block | Completions arrive mid-command inside a `write_function` string. |
| US1 offers vanilla commands | `say` is among them. |
| US1 offers the project's own function paths | `probe:alpha` is offered mid resource location, proving the virtual document sees the project symbol table. |
| US1 no mcfunction items outside a block | Providers stay out of the way in ordinary Python. |
| US2 hover | Hover answers on a selector. |
| US3 definition | Resolves to the generated `alpha.mcfunction`. |
| Setting gate | `StewBeet.languageFeatures: false` stops all forwarding. |

### The trap in the outside-a-block check

VS Code's word-based suggestions collect words from the open document, and `say` and `execute` both appear inside the fixture's mcfunction string. Asserting on those made the check fail with the extension behaving perfectly. It now turns word-based suggestions off and asserts on commands that are **not** words in `demo.py` (`advancement`, `bossbar`, `ban-ip`, ...), with a paired positive control confirming those same tokens do appear inside a block.

## Launch traps

`run.js` exists to avoid two of them:

1. Launched from VS Code's own terminal or an extension host, `ELECTRON_RUN_AS_NODE=1` is inherited and `Code.exe` behaves as plain Node, rejecting every flag with `bad option:`. `VSCODE_IPC_HOOK` is worse: the launch attaches to the running editor instead of starting a new one. Both are stripped.
2. The `code` CLI wrapper detaches, returning 0 immediately with no result. The Electron binary is invoked directly.

## Fixture

**The throwaway VS Code profile lives in the OS temp dir, never in the repo.** A profile inside the workspace puts the git extension's askpass sockets under a directory Spyglass' file watcher cannot `scandir`; the resulting EPERM restarts the language server until it stops retrying. Gitignoring it is not enough, because Spyglass watches the project root and does not read `.gitignore`.

`fixture/` is a minimal datapack (`pack.mcmeta`, `probe:alpha`, `probe:beta`) plus `demo.py` containing one `write_function` block. The datapack exists so there is a project symbol table to complete against.

## What this run establishes

Two assumptions the design rests on, neither of which is guaranteed by any API, both re-checked
on every run:

- **Spyglass attaches to our virtual documents.** Its document selector carries no scheme filter.
  If a release ever adds one, every forwarded provider goes quiet and only this test notices.
- **`vscode.executeDefinitionProvider` resolves to `Location`, not `LocationLink`.** Recorded as
  `us3_answerShape` in `result.json`. Both shapes are handled in `src/navigation.js`, because
  which one arrives depends on the answering provider rather than on us, but the observed value
  is the one the rewriting is exercised against.

Deleting `fixture/data/probe/function/alpha.mcfunction.map` turns the US3 checks into the step A
behaviour: definition falls back to the generated `.mcfunction` and completion is unaffected.
That is the degradation path for a workspace with no build, and it has been verified by hand.

