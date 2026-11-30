
# Migrate an existing pack

`stewbeet migrate` turns a datapack or resource pack you already have into a StewBeet project. Your files move into `src/`, a template adds `beet.yml` and the rest of a project around them, and `stewbeet build` gives you your pack back. Your `data/` and `assets/` folders move as they are, without a line edited.

It is meant for packs made by hand or with other tools. A folder that already has a beet configuration is refused, since it is a beet project already.

New to beet? [How StewBeet fits with beet](../how_it_fits/en.md) shows who makes beet, bolt, mecha and StewBeet.

## Before you start

- **Commit the folder to git, or copy it.** The migration moves files.
- **Open a terminal in your pack's folder, or the folder above it.** A pack is a `pack.mcmeta` next to a `data/` folder, an `assets/` folder, or both, and it is looked for up to two folders deep.
- **One datapack and one resource pack at most.** A single folder holding both counts as one pack.

## 1. Preview the migration

```bash
uvx stewbeet migrate basic --dry-run
```

`--dry-run` prints everything the migration would do and changes nothing. Here the pack is `My Pack/`, a datapack and a resource pack sharing one `pack.mcmeta`:

```text
Found datapack and resource pack in My Pack
Migration plan:
  add     .gitignore
  add     definitions_debug.json
  add     pyproject.toml
  skip    assets/pack.png (replaced by your pack.png)
  add     assets/textures/README.md
  add     src/link.py
  add     src/setup_definitions.py
  skip    src/data/basic_template/function/enjoy.mcfunction (replaced by your datapack)
  add     src/definitions/additions.py
  add     src/definitions/ores.py
  write   beet.yml
            name: My Pack
            id: mypack
            description: from pack.mcmeta
  move    My Pack/data -> src/data
  move    My Pack/assets -> src/assets
  move    My Pack/pack.png -> assets/pack.png
  delete  My Pack/pack.mcmeta (beet.yml and StewBeet write it at build time)
  remove  My Pack/ (empty once moved)
WARNING Set author in beet.yml: it still names the template's author
Dry run: nothing was changed. Run the same command without --dry-run to apply this plan.
```

| Line | Meaning |
|------|---------|
| `add` | A template file, written because you have nothing at that path |
| `skip` | A template file left out, with the reason |
| `write` | `beet.yml`, with the values taken from your pack listed under it |
| `move` | One of your files or folders, moved as it is |
| `delete` | A `pack.mcmeta` that held only a description and a pack format |
| `remove` | A folder left empty by the moves |

### Which template

| Template | What you get |
|----------|--------------|
| `minimal` | beet with a single StewBeet plugin. The closest to the pack you had. |
| `basic` | Every StewBeet plugin configured and commented. The template the [tutorial](../0_getting_started/en.md) uses. |

Without a name, the command asks, and pressing Enter picks `minimal`. With `--yes` and no name, it picks `minimal` without asking. `extensive` is not offered, because its example items would mix with yours.

## 2. Migrate

```bash
uvx stewbeet migrate basic
```

It prints the same plan, then asks `Apply this plan? (y/n)`. Add `--yes` (or `-y`) to skip the question, in a script for instance.

## 3. Check `beet.yml`, then build

`name` is set to the name of your pack's folder. The warnings under the plan list what is left to do by hand, for the templates whose `beet.yml` has these keys (`basic` does, `minimal` does not):

- **`author`** still holds the template's author. Put your name there.
- **`id`** is set from your namespace, the folder under `data/` other than `minecraft`. With several namespaces it is not set, so choose the one StewBeet should generate its functions under.

Then build:

```bash
uv run stewbeet build
```

`build/` holds your datapack and resource pack, with a `pack.mcmeta` written for the `minecraft` version set in `beet.yml`. If you kept a `pyproject.toml` of your own, the template's was skipped: add `stewbeet` to its dependencies, or build with `uvx stewbeet build`.

## Optional: write the datapack as Python

By default your `data/` moves as it is. `--python` goes further and writes the functions, the tags and the JSON files (advancements, loot tables, predicates, recipes...) as StewBeet calls, one Python file per folder, so you can generate and share parts of them from code.

```bash
uvx stewbeet migrate minimal --python
```

<img src="/img/migration/migrate-python.svg" alt="stewbeet migrate on Incendium: after the confirmations, its 2,314 functions and 908 JSON files and tags become Python, its 381 structures and 22 other files are copied, and stewbeet build gives back all 3,625 files." width="1280" height="720">

Without the flag the command asks. It always asks to be sure, since `data/` is replaced by the Python files and there is no way back: **back up your pack first.** `--yes` skips the questions but converts nothing without `--python`, and `--dry-run` shows what would be written without asking anything.

- **A folder becomes a file named after it.** `data/mypack/function/zoom/` becomes `src/functions/zoom.py`. A folder that has subfolders, or more than 40 statements, becomes a package.
- **`{ns}` and `v{version}` replace your namespace and your `v1.2.3` folder**, so the code follows the `id` and `version` the migration sets in `beet.yml`.
- **Worldgen files** (structures, template pools, biomes, dimensions) are converted too. beet only loads them through `beet.contrib.worldgen`, which the migration adds to `require` in `beet.yml`, with or without `--python`.
- **Binary files** (structure `.nbt`) are copied to `src/data/` as they are. **Files of a kind beet has no registry for**, such as the folders of a mod, go to `src/extra/`, and `src/generate.py` adds them to the built pack with one short function. So do files whose name is not a valid resource location and functions that are not UTF-8.
- **Every file of `data/` is converted, copied or skipped**, and the plan prints the count of each.
- **JSON is written compactly**: anything that fits in 100 columns goes on one line, and only the first level of a file is always one entry per line.
- **A pack StewBeet built** keeps only what its author wrote: the load tags, the dependency checks and the bundled libraries are written again by StewBeet. The plan lists the files it drops from other namespaces. Migrate it onto `basic`, the template that sets that up.
- **Some packs are refused.** Two folders that would be written to the same Python file (`a-b/` and `a_b/`), a folder with more than 40 files and a subfolder named `part_1`, a symbolic link in `data/`, or a pack with no namespace besides `minecraft`. Nothing is changed.
- **Loot tables stay long as Python.** A pack with hundreds of item loot tables gets files of thousands of lines: keep those as data with the default migration.

## Before and after

The example above, migrated onto `basic`:

```text
Before                                  After
.                                       .
└── My Pack/                            ├── beet.yml           id, name and description from your pack
    ├── pack.mcmeta                     ├── pyproject.toml
    ├── pack.png                        ├── assets/
    ├── data/                           │   └── pack.png       your icon
    │   ├── minecraft/tags/...          └── src/
    │   └── mypack/function/...             ├── data/          your datapack, unchanged
    └── assets/                             ├── assets/        your resource pack, unchanged
        └── mypack/lang/en_us.json          ├── definitions/   from the template, no items yet
                                            ├── link.py
                                            └── setup_definitions.py
```

## What happens to each file

- **`data/` and `assets/`** move to `src/data/` and `src/assets/`, content untouched.
- **`pack.mcmeta`** holding only a description and a pack format is deleted: its description goes into `beet.yml`, and StewBeet writes a new `pack.mcmeta` on every build. One holding more, such as `overlays` or `filter`, moves to `src/pack.mcmeta`. StewBeet keeps its extra keys but still sets `pack_format` and `description`.
- **`pack.png`** moves to where the template keeps its icon: `src/` for `minimal`, `assets/` for `basic`. When the datapack and the resource pack each have one, the datapack's is used and the other stays where it is.
- **Files the template ships that you already have**, like `.gitignore` or `pyproject.toml`, are kept. The template's copy is skipped.
- **A resource pack migrated onto `minimal`** gets a `resource_pack` section added to `beet.yml`, since that template only builds a datapack.
- **The folders your pack sat in** are removed once they are empty.

## When it refuses

Every check runs before the first file moves, so a refusal leaves the folder as it was.

| Message | What to do |
|---------|------------|
| `This folder already has a beet configuration` | The folder is a beet project already: there is nothing to migrate. |
| `No pack found` | The `pack.mcmeta` is missing, or more than two folders down. Run the command closer to it. |
| `Found 2 datapacks` | A project holds one datapack and one resource pack. Run the command from a folder that only contains the pack to migrate. |
| `Nothing was changed, because: src/data already exists` | Something is already where your files would go. Move it away and run again. |
| `Could not download the 'basic' template` | Templates are downloaded from GitHub for your StewBeet version, so this needs a connection. |

## Next steps

- [Items and blocks](../items_and_blocks/en.md): turn the items you give with hand-written loot tables into definitions, one at a time. StewBeet then writes their loot tables, models and manual pages.
- [Configuring the build](../3_beet_config/en.md): every option of your `beet.yml`.

