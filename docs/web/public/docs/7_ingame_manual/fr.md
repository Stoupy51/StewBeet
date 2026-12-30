
# Générer le manual en jeu

Le plugin `ingame_manual` construit un manual en jeu à partir des items de votre `Mem.definitions` : une page d'introduction, un navigateur de catégories, une page par catégorie, et une page par item avec ses recipes et ses wiki buttons (les boutons par item définis avec `Item(wiki_buttons=...)`). Une page d'item affiche aussi les effets que l'item donne quand il est consommé, un lien vers le récipient qu'il laisse (`remainder`) et un lien vers les graines qui poussent et le font tomber. Vous pouvez modifier la page de n'importe quel item, insérer des pages sans rapport avec les items, contrôler le placement des boutons, et rendre des pages appuyées sur votre propre texture. Chaque classe publique de l'API (les sous-classes de `Page`, `ButtonLayout`, `BakedText`, `PageRef`, `CraftRenderer`, `Manual` lui-même) est une dataclass Python.

L'entrée du manual dans le pipeline est `stewbeet.plugins.ingame_manual`, placée après `custom_recipes` et avant les plugins du datapack.

- Fichier d'exemple : [extensive/src/definitions/manual_customization.py](https://github.com/Stoupy51/StewBeet/blob/main/templates/extensive/src/definitions/manual_customization.py)
- Code source : [stewbeet/plugins/ingame_manual/](https://github.com/Stoupy51/StewBeet/blob/main/python_package/stewbeet/plugins/ingame_manual/)

Ce que fait le plugin :

- Génère une page de recipe pour chaque item (crafting, smelting, smithing, stonecutting, mining, et types de recipes custom).
- Insère, remplace et réordonne des pages par une API Python.
- Lance vos functions à des étapes fixes de la création du manual (hooks `Phase`).
- Remplace le fond du livre ou la texture du bouton home sur une seule page (`book_texture`, `home_texture`).
- Relie les pages entre elles : le bouton de recipe d'un autre item, ou un bouton de lien vers sa page (`extra_buttons`).
- Garde la navigation correcte après tout insert ou réordonnancement, grâce aux liens `PageRef` différés.

Personnalisez-le en appelant `get_manual()` dans votre `setup_definitions`, après la définition des items, pour enregistrer des pages et des hooks. La sortie est un dialog Minecraft par page, accessible par le menu vanilla des quick actions, et par l'item `manual` quand `use_dialog` vaut `1`.

## Features showcase

<video src="/ingame_manual.mp4" poster="/ingame_manual_poster.jpg" controls loop muted playsinline preload="auto" style="width: min(480px, 100%)">
</video>

## Configuration

À définir dans `beet.yml` sous `meta.stewbeet.manual` :

| Clé                 | Type            | Défaut               | Description                                                              |
| ------------------- | --------------- | -------------------- | ------------------------------------------------------------------------ |
| `use_dialog`        | `int`           | `1`                  | `1` = dialog + item `manual` qui l'ouvre, `2` = dialog seul (pas d'item). Toute autre valeur devient `1` |
| `cache_assets`      | `bool`          | `true`               | Évite de refaire le rendu et de retélécharger les textures d'items qui existent déjà |
| `max_items_per_row` | `int`           | `5`                  | Largeur de la grille de catégorie (max 6)                                |
| `max_rows_per_page` | `int`           | `5`                  | Hauteur de la grille de catégorie (max 7)                                |
| `name`              | `str`           | `"{project} Manual"` | Titre du manual, moins de 32 caractères                                  |
| `first_page_text`   | `TextComponent` | `""`                 | Texte de la page d'intro                                                 |
| `manual_overrides`  | `str`           | `""`                 | Dossier de textures qui remplacent les défauts fournis                   |
| `showcase_image`    | `int`           | `3`                  | `0` désactivé, `1` items du manual, `2` tous les items, `3` les deux     |
| `item_layout`       | `str`           | `"craft"`            | Ce que montre une page d'item : `"craft"`, `"item"` ou `"item+craft"`, voir plus bas |
| `item_box_gap`      | `int`           | `4`                  | Pixels entre la boîte de l'item et la recipe de `"item+craft"`            |
| `content_offset`    | `[x, y]`        | `[0, 0]`             | Pixels déplaçant toutes les pages vers la droite et le bas, pour un livre plus grand |
| `debug_mode`        | `bool`          | `false`              | Dessine une grille en surimpression pour déboguer la mise en page        |
| `json_dump_path`    | `str`           | `""`                 | Dump de débogage optionnel des pages rendues                             |

Les rendus d'items vivent dans le `iso_renders_path` de premier niveau, et les fonts et textures générées dans `.beet_cache`.

### Mise en page d'une page d'item

`item_layout` choisit ce que montre chaque page d'item. `"craft"` est la recipe principale, ou l'item dans sa boîte quand il n'en a pas. `"item"` est la boîte seule, même pour un item qui a une recipe. `"item+craft"` place la boîte à `item_box_gap` pixels à gauche de la recipe.

Le dialog centre chaque ligne séparément, donc chaque ligne de la recipe finit par un espace négatif aussi large que la boîte plus l'écart : la boîte et la recipe sont centrées ensemble. Un écart négatif ramène la recipe sur la marge vide à gauche de sa grille, puis sur la boîte. `ItemPage.layout` et `ItemPage.box_gap` remplacent ces deux réglages sur une page :

```python
def change_steel_ingot(page: ItemPage, manual: Manual) -> None:
	if page.anchor == "item:steel_ingot":
		page.layout = "item+craft"
		page.box_gap = -8
manual.on_item_page(change_steel_ingot)
```

Pour composer une page sur un `book_texture` plus grand, `content_offset = (x, y)` déplace une page entière, de n'importe quel type, `x` au pixel près et `y` en lignes de texte entières (9 pixels). `content_offset` dans `beet.yml` déplace toutes les pages d'un coup, et la valeur fixée sur une page la remplace. Une `RawPage`, composée à la main, ne suit que sa propre valeur. Un composant dans une liste se déplace d'un bloc : gardez les lignes à centrer en composants ou chaînes séparés. Le corps du dialog fait 140 pixels de large et une ligne passe à la suivante dès que sa largeur plus un `x` positif le dépasse : une rangée de six boutons wiki (138 pixels) demande un `x` négatif ou nul. `ItemPage.box_offset` déplace la boîte seule vers le bas, ou vers le haut en négatif, au pixel près. La boîte garde son infobulle sur chaque ligne qu'elle couvre.

`ItemPage.show_result = False` dessine une grille de craft sans sa case de résultat, pour une page dont la boîte montre déjà le résultat. La grille reste centrée seule.

---

## API d'extension

Récupérez le manual en cours une fois vos items définis :

```python
from stewbeet import get_manual, Phase, CustomPage, TexturePage, BakedText, ButtonLayout

manual = get_manual()
```

### Hooks et phases

Enregistrez des functions à lancer pendant la création du manual. C'est le principal mécanisme d'extension, car les pages par défaut n'existent que pendant le build.

```python
@manual.on(Phase.PREPARED)
def tweak(m):
    page = m.get_page_for_item("steel_ingot")
    if page is not None:
        text = {"text": "\nGreat metal!", "font": "minecraft:default", "color": "dark_gray"}
        page.transformers.append(lambda content, _m: [*content, text])
```

Donnez la font `minecraft:default` au texte que vous ajoutez à une page par défaut : ces pages sont dessinées dans la font du manual, qui a des images et pas de lettres.

| Phase         | Se déclenche après      | Usage typique                       |
| ------------- | ----------------------- | ----------------------------------- |
| `DISCOVERED`  | création des pages par défaut | insérer et réordonner des pages |
| `PREPARED`    | collecte des données par page | modifier les pages d'items, définir les button layouts |
| `ORDERED`     | calcul de l'ordre final | réordonnancement de dernière minute |
| `RENDERED`    | rendu des pages         | modifier `m.pages_content`          |
| `RESOLVED`    | résolution des liens    | inspecter les liens finaux          |
| `BEFORE_EMIT` | juste avant la sortie   | derniers ajustements                |

`manual.on_item_page(fn)` lance `fn(page, manual)` sur chaque page d'item pendant la préparation.

### Pages custom et pages de texture

`insert_page` accepte `before=` ou `after=` (une ancre), ou `index=`. Les ancres par défaut sont `"intro"`, `"category_browser"`, `"category:<Title>"` et `"item:<id>"`. Un titre de catégorie est le nom de la catégorie en title case, suivi de ` #2`, ` #3` et ainsi de suite quand ses items remplissent plusieurs pages (`"category:Materials #2"`).

```python
# A free-form page (any text components)
manual.insert_page(CustomPage(
    anchor="welcome", title="Welcome",
    body=[{"text": "Hello from a custom page!", "color": "black"}],
), after="intro")

# A page whose body is a texture, with text baked into the image itself
from PIL import Image
manual.insert_page(TexturePage(
    anchor="credits", title="Credits",
    background=Image.new("RGBA", (256, 128), (30, 30, 46, 255)),  # or a PNG path
    baked_texts=[BakedText(text="Made with StewBeet", xy=(128, 40), align="center", color=(255, 255, 255, 255))],
    body=[{"text": "\n[the text above is part of the image]", "color": "black"}],
    glyph_height=64,
    left_padding=10,  # nudge the texture to the right (see below)
), after="welcome")
```

Attributs de placement de `TexturePage` :

| Attribut                        | Description                                                                 |
| ------------------------------- | --------------------------------------------------------------------------- |
| `glyph_ascent` / `glyph_height` | Placement bitmap de la texture de la page : taille et décalage en Y (défauts 1 et 131) |
| `left_padding` / `right_padding` | Pixels invisibles émis avant et après le glyphe de la texture, le décalage en X |

Le dialog centre la ligne, donc `left_padding` décale la texture vers la droite et `right_padding` vers la gauche, chacun de la moitié du padding. Gardez la largeur de la texture plus les paddings dans le corps du dialog (140px), sinon la ligne passe à la ligne suivante.

Une image de page de plus de 256 pixels de haut ou de large, le fond d'une `TexturePage` comme un `book_texture` ou un `home_texture`, est découpée toute seule en une grille de glyphes, avec le même découpage qu'un `render` de [Images d'items dans le texte](../plugins/auto.text_renders.fr.md). La hauteur affichée reste la même, la largeur suit le ratio de l'image, et la grille avance comme le glyphe unique le ferait. Chaque tuile est une texture. Les templates remplacés par `manual_overrides` (`book.png`, `shaped_3x3.png`...) ne sont pas découpés et doivent rester dans 256 pixels.

Pour composer une page à la main avec des fonts (décalages négatifs, plusieurs images côte à côte, texte aligné sur un dessin), [DynamicBookBreakdown](https://github.com/Stoupy51/DynamicBookBreakdown) est un cours qui reconstruit un livre complet à partir d'une font et d'un dialog : providers, `ascent` et `height`, avance d'un glyphe, espacement. Il explique pourquoi les glyphes du manual sont placés comme ils le sont.

### Fond de livre et bouton home par page

Chaque page (toute sous-classe de `Page`) accepte `book_texture` pour remplacer le fond du livre (`book.png`) et `home_texture` pour remplacer le bouton home (`home.png`) sur cette page seulement, par exemple un livre fermé sur la première page. Les deux prennent une image PIL prête, ou un chemin résolu d'abord comme chemin du projet, puis par rapport au dossier des templates, donc un nom de fichier de votre dossier `manual_overrides` fonctionne. `template_path(filename)` renvoie le chemin effectif d'un asset de template fourni ou remplacé. Un fond de livre est dessiné aussi large que `book.png`, donc une image plus haute que large dessine un livre plus haut. Toutes les pages du manuel sont complétées pour montrer le livre le plus haut en entier, donc elles commencent toutes à la même hauteur.

```python
from stewbeet import CustomPage, Mem, Phase, get_manual

manual = get_manual()

# From the extensive template: a welcome page with its own book background and home arrow
textures_folder: str = Mem.ctx.meta["stewbeet"]["textures_folder"]
manual.insert_page(
    CustomPage(
        anchor="welcome", title="Welcome",
        body=[{"text": "Welcome to the Extensive Template!", "color": "black", "bold": True}],
        book_texture=f"{textures_folder}/manual/a_custom_book_page.png",
        home_texture=f"{textures_folder}/manual/home_for_welcome_page.png",
    ),
    after="intro",
)

# Existing pages work too, e.g. a closed book from your manual_overrides folder on the intro page
@manual.on(Phase.DISCOVERED)
def closed_book_intro(m):
    m.get_page("intro").book_texture = "closed_book.png"  # resolved from manual_overrides
```

Gardez une `home_texture` proche des proportions 16x16 de celle par défaut, puisque l'avance du glyphe suit le contenu de l'image : une flèche plus large décale les boutons précédent et suivant sur cette page. La première page n'affiche jamais le bouton home, puisque c'est la page d'accueil (un espaceur invisible garde la disposition des boutons précédent et suivant inchangée). Toute autre page peut le masquer avec `home_button=False`.

### Placement des boutons

Contrôlez où les wiki buttons sont rendus, par page ou comme défaut pour tout le manual (`manual.config.button_layout`, 6 colonnes et 42 boutons tant que vous ne le remplacez pas) :

```python
manual.on_item_page(lambda page, _m: setattr(
    page, "button_layout", ButtonLayout(columns=6, max_buttons=42, position="after_recipe")
))
```

| Champ           | Description                                                              |
| --------------- | ------------------------------------------------------------------------ |
| `columns`       | Boutons par ligne (défaut 5)                                             |
| `max_buttons`   | Plafond strict, le surplus est écarté par priorité (défaut 20)           |
| `position`      | `"after_recipe"` (défaut), `"top"`, `"bottom"`, ou un callable           |
| `order`         | Clé de tri, ex : `lambda b: -b.priority`                                 |
| `include`       | Prédicat `(button) -> bool` pour filtrer                                 |
| `extra_buttons` | `WikiButtonRender` supplémentaires à ajouter                             |
| `side_grid`     | `SideGrid(count, columns, gap, lines)` : les `count` premiers boutons dans une seconde grille à gauche, à `gap` pixels et `lines` lignes plus bas |
| `offset`        | `(x, y)` qui déplace la grille, `x` au pixel près et `y` en lignes entières (9 pixels) |

### Gestion des pages

| Méthode                                             | Description          |
| --------------------------------------------------- | -------------------- |
| `manual.add_page(page)`                             | Ajoute une page à la fin |
| `manual.insert_page(page, *, before/after/index)`   | Insère à une position |
| `manual.replace_page(anchor, page)`                 | Remplace une page    |
| `manual.move_page(anchor, *, before/after/index)`   | Déplace une page     |
| `manual.remove_page(anchor)`                        | Retire une page      |
| `manual.get_page(anchor)` / `get_page_for_item(id)` | Retrouve une page    |

Les opérations de page appelées depuis le setup sont différées et rejouées une fois les pages par défaut créées, donc vous pouvez référencer directement des ancres par défaut comme `"intro"`.

---

## Autres exemples

### Insérer une page de lore entre deux catégories

```python
manual.insert_page(CustomPage(
    anchor="lore", title="Lore",
    body=[{"text": "Long ago, the world ran on steel...", "color": "black"}],
), after="category:Materials")
```

### Remplacer entièrement la page d'un item

```python
@manual.on(Phase.DISCOVERED)
def custom_infuser_page(m):
    m.replace_page("item:starlight_infuser", CustomPage(
        anchor="item:starlight_infuser", item_id="starlight_infuser", title="Starlight Infuser",
        body=[{"text": "A hand-written page for the Starlight Infuser.", "color": "black"}],
    ))
```

### Ajouter un pied de page à chaque page

```python
@manual.on(Phase.PREPARED)
def add_footer(m):
    footer = {"text": "\n- Stardust Fragment", "font": "minecraft:default", "color": "dark_gray"}
    for page in m.pages:
        page.transformers.append(lambda content, _m: [*content, footer])
```

### Réordonner les pages (mettre une catégorie juste après le navigateur)

```python
@manual.on(Phase.DISCOVERED)
def reorder(m):
    m.move_page("category:Energy", after="category_browser")
```

### Filtrer et trier les wiki buttons d'un item

```python
@manual.on(Phase.PREPARED)
def tidy_buttons(m):
    page = m.get_page_for_item("simplunium_ingot")
    if page is not None:
        page.button_layout = ButtonLayout(
            columns=5,
            include=lambda b: not b.blue_craft,   # keep only recipes that produce a result
            order=lambda b: -b.priority,          # highest priority first
        )
```

### Composer le category browser et les pages de catégorie

`on_item_page` ne voit que les pages d'item. Le category browser et les pages de catégorie s'atteignent une fois les pages par défaut créées, toutes d'un coup par leur type, ou une par une avec `m.get_page("category_browser")` et `m.get_page("category:Energy")`. `columns` fixe les cases par ligne d'une page, `max_items_per_row` par défaut. Une page de catégorie contient toujours `max_items_per_row * max_rows_per_page` items, donc baissez l'un des deux quand moins de colonnes demanderaient plus que les 7 lignes qu'une page peut montrer. `icon_size` est la taille d'une icône en pixels, 16 par défaut, et `icon_gap` les pixels entre deux icônes, en largeur et en hauteur, `(3, 2)` par défaut. Une rangée et son écart prennent des lignes de texte entières (9 pixels), arrondies au-dessus. Un écart négatif rapproche les icônes plus que leur propre taille. `icon_offsets` déplace des icônes seules vers la droite et le bas depuis leur place, au pixel près, pour un livre avec un dessin sous chacune : `{0: (-8, -23)}` déplace la première icône de la page de 8 pixels à gauche et 23 en haut. Des icônes plus grandes laissent la place à moins de rangées, et une grille trop haute pour le livre en sort. `content_offset`, `book_texture` et `home_texture` fonctionnent comme sur toute page.

```python
@manual.on(Phase.PREPARED)
def category_layout(m):
    for page in m.pages:
        if isinstance(page, (CategoryBrowserPage, CategoryPage)):
            page.columns = 3
            page.icon_size = 32
            page.icon_gap = (4, 4)
            page.content_offset = (0, 9)
```

### Modifier la page du Heavy Workbench

StewBeet ajoute cette page quand une recipe de crafting a un item custom en ingrédient, puisque cette recipe demande le Heavy Workbench de [`smithed.crafter`](../5_dependencies/fr.md). Son ancre est `"item:heavy_workbench"`. C'est une page d'item, donc [sa mise en page](#mise-en-page-dune-page-ditem) et [son livre](#fond-de-livre-et-bouton-home-par-page) se changent comme sur les autres. Son texte est la seule liste du contenu de la page, ce qui permet à un transformer de le trouver, pour le déplacer ou le remplacer :

```python
def lower_text(content, _m):
    return [["\n\n", part] if isinstance(part, list) else part for part in content]  # two lines lower

def own_text(content, _m):
    text = {"text": "\nCraft your machines here.", "font": "minecraft:default", "color": "black"}
    return [text if isinstance(part, list) else part for part in content]

def change_heavy_workbench(page: ItemPage, manual: Manual) -> None:
    if page.anchor == "item:heavy_workbench":
        page.transformers.append(lower_text)  # or own_text
manual.on_item_page(change_heavy_workbench)
```

Le workbench est dessiné à partir de [`heavy_workbench.png`](https://github.com/Stoupy51/StewBeet/blob/main/python_package/stewbeet/plugins/ingame_manual/assets/heavy_workbench.png) (64x32). Mettez le vôtre sous le même nom dans votre dossier `manual_overrides`, puis lancez `stewbeet rebuild`, puisque `cache_assets` garde le rendu précédent.

### Choisir la recipe principale d'une page d'item

Par défaut, la recipe principale est la façon dont l'item est miné, quand il tombe d'un ore. Définissez `ItemPage.main_craft` pour en afficher une autre à la place. Les autres restent disponibles en boutons.

```python
@manual.on(Phase.PREPARED)
def craft_first(m):
    page = m.get_page_for_item("stardust_fragment")
    if page is not None:
        page.main_craft = next(c for c in page.crafts if c["type"].startswith("crafting"))
```

### Afficher une recipe sans item custom

Une recipe dont les ingrédients et le résultat sont tous vanilla n'a pas de page propre : affichez-la sur la page d'un de vos items. Un craft est le dict d'un objet recipe, avec un `result` puisque ce n'est pas l'item de la page. Ajoutez-le à `page.crafts` pour un bouton wiki montrant la recipe au survol, ou définissez-le comme `page.main_craft` pour le dessiner sur la page.

```python
furnace = CraftingShapedRecipe(
    shape=["###", "# #", "###"], ingredients={"#": Ingr("minecraft:cobblestone")}, result=Ingr("minecraft:furnace"),
).to_dict()
def show_furnace(page: ItemPage, manual: Manual) -> None:
    if page.anchor == "item:steel_block":
        page.crafts.append(furnace)
manual.on_item_page(show_furnace)
```

### Relier deux pages d'items liés

`ItemPage.extra_buttons` contient les wiki buttons ajoutés par le développeur, ajoutés après les automatiques. Construisez-les avec :

- `manual.recipes.button_for_item(item_id, index=0)` : le bouton de recipe d'un autre item. Au survol il affiche cette recipe et un clic ouvre la page de l'item. `index` choisit lequel de ses crafts, et l'appel renvoie `None` avec un avertissement s'il n'y a pas un tel craft.
- `manual.recipes.link_button(item_id, hover=None)` : un lien de page, l'icône de l'item dans un slot de wiki qui ouvre sa page au clic. `hover` vaut par défaut le nom de l'item plus une indication de clic.

```python
# Example from Stardust Fragment: the Starlight Infuser summons the Stardust Pillar boss,
# so each page points to the other.
@manual.on(Phase.PREPARED)
def link_pillar_and_infuser(m):
    pillar = m.get_page_for_item("stardust_pillar")
    infuser = m.get_page_for_item("starlight_infuser")
    if pillar is not None and infuser is not None:
        # Show the Starlight Infuser's recipe on the Stardust Pillar page (click -> its page)
        button = m.recipes.button_for_item("starlight_infuser")
        if button is not None:
            pillar.extra_buttons.append(button)
        # And link back: a button on the Starlight Infuser page opening the Stardust Pillar page
        infuser.extra_buttons.append(m.recipes.link_button("stardust_pillar"))
```

### Insérer une page de texture depuis un fichier PNG

```python
manual.insert_page(TexturePage(
    anchor="tutorial", title="Tutorial",
    background="assets/manual/tutorial_bg.png",   # your own texture
    baked_texts=[BakedText(text="Step 1: mine ore", xy=(20, 40))],
), before="category:Materials")
```

### Ajouter une page seulement quand une condition est remplie

```python
@manual.on(Phase.DISCOVERED)
def maybe_boss_notes(m):
    if m.get_page_for_item("stardust_pillar") is not None:
        m.insert_page(CustomPage(anchor="boss_notes", title="Boss notes",
            body=[{"text": "The Stardust Pillar is enabled in this build.", "color": "red"}]), index=1)
```

---

## Types de recipes custom

Une page de recipe, c'est deux couches : un **template**, l'image des slots vides et de la flèche, et les **items** dessinés par-dessus. Pour montrer les recipes de votre propre machine, vous donnez au manual une classe de recipe, un PNG de template et un `CraftRenderer` qui assemble les deux couches.

![Deux pages de manual d'une Electric Press : à gauche l'ingrédient, une flèche et la plaque en ligne, à droite une autre plaque avec les mêmes slots de haut en bas](../../img/manual/custom_recipe_type.png)

### Dessiner le template

Partez de [`pulverizing.png`](https://github.com/Stoupy51/StewBeet/blob/main/python_package/stewbeet/plugins/ingame_manual/assets/pulverizing.png) (188x110) et enregistrez votre version sous `manual/electric_press.png` dans votre dossier de textures. Changez le titre et la flèche, et laissez les deux slots où ils sont : les items sont placés pour eux.

### Enregistrer le type de recipe

Cet exemple donne à une Electric Press la mise en page du Pulverizer, un ingrédient à gauche et le résultat à droite. Enregistrez-le sous `src/definitions/electric_press.py`, et appelez son `main()` dans `setup_definitions.py` avec ceux de vos autres définitions :

```python
from dataclasses import dataclass
from typing import ClassVar

from PIL import Image
from stewbeet import Ingr, Item, Mem, RecipeBase, get_manual, register_craft_renderer
from stewbeet.plugins.ingame_manual.glyphs import HOVER_EQUIVALENTS
from stewbeet.plugins.ingame_manual.recipes.types.linear import LinearRenderer

@dataclass(kw_only=True)
class ElectricPressRecipe(RecipeBase):
    ingredient: Ingr
    type: str = "electric_press"

    def __post_init__(self) -> None:  # replaces the check of RecipeBase, which only accepts the built-in types
        self.validate_ingredient(self.ingredient)

@dataclass
class ElectricPressRenderer(LinearRenderer):
    types: ClassVar[tuple[str, ...]] = ("electric_press",)  # the recipe types this class draws
    name: ClassVar[str] = "Electric Press"                  # title of the wiki button's tooltip
    template: str

    def static_glyph(self, craft):
        return self.template

def main() -> None:
    Item(id="iron_plate", manual_category="materials", recipes=[
        ElectricPressRecipe(ingredient=Ingr("minecraft:iron_ingot")),
    ])

    images = get_manual().images
    image = Image.open(f"{Mem.ctx.meta['stewbeet']['textures_folder']}/manual/electric_press.png")
    template = images.register_full_page_glyph(image, "electric_press", ascent=4, height=58)
    HOVER_EQUIVALENTS[template] = images.register_full_page_glyph(image, "electric_press_hover", ascent=1, height=58)
    register_craft_renderer(ElectricPressRenderer(template=template))
```

La recipe n'existe que dans le manual : StewBeet n'écrit aucun fichier de recipe pour elle, et ce sont les fonctions de votre machine qui font le craft. Une recipe dont le type n'a pas de renderer reçoit une page vide.

### Ce que renvoie `static_glyph`

Minecraft ne sait montrer une image dans un dialog que sous la forme d'un caractère de font. `register_full_page_glyph` copie votre PNG dans le resource pack, l'associe à un caractère libre, et renvoie ce caractère. `static_glyph` le redonne au manual, qui l'écrit sur la première ligne de la page.

- **Enregistrez une seule fois, dans votre setup.** Le manual appelle `static_glyph` plusieurs fois par recipe, et enregistrer à cet endroit ajouterait un nouveau caractère à chaque appel.
- `height` est la hauteur de l'image à l'écran, en pixels de GUI. La largeur suit : 188x110 avec `height=58` fait 99 pixels de large, et une ligne en contient 132.
- `ascent` monte l'image quand il augmente, la descend quand il diminue.
- `HOVER_EQUIVALENTS` remplace le caractère dans le tooltip des boutons wiki. Les lignes y font 10 pixels de haut contre 9 sur la page, donc le template a besoin d'un autre `ascent` pour rester derrière les items.
- Renvoyez un autre caractère selon `craft` pour avoir plusieurs templates, comme le font les grilles de crafting 2x2 et 3x3. Sans `static_glyph`, la page n'a pas de template.

### Placer les items vous-même

Pour une autre mise en page, écrivez `render_body`, qui ajoute les lignes contenant les items sous celle du template. Celle-ci va de haut en bas, sur un template de 40x110 dont les slots sont à y 0 à 41 et 68 à 109 :

```python
from stewbeet import CraftRenderer
from stewbeet.plugins.ingame_manual.glyphs import MICRO_NONE_FONT, SMALL_NONE_FONT

@dataclass
class ElectricPressRenderer(CraftRenderer):
    types: ClassVar[tuple[str, ...]] = ("electric_press",)
    name: ClassVar[str] = "Electric Press"
    template: str

    def static_glyph(self, craft):
        return self.template

    def render_body(self, r, craft, name, content, result_component, page_font, use_dialog, add_change_page_to_ingr):
        ingredient = r.item_component(craft["ingredient"], add_change_page=add_change_page_to_ingr)
        for item in (ingredient, result_component):
            for row in range(2):  # the item, then an invisible copy that shows its tooltip over the lower half
                content.append(SMALL_NONE_FONT)
                r.append_or_invisible(content, item, row)
                content.append(MICRO_NONE_FONT + "\n")
            content.append("\n\n")
```

Enregistrez son template avec `ascent=1`, et `ascent=-2` pour le tooltip.

**De haut en bas**, comptez les lignes. Le template est sur la ligne 0, et un item de la ligne `n` a son centre `9 * n + 8` pixels plus bas (`10 * n + 8` dans un tooltip). Un slot centré à `y` dans votre PNG est `7 - ascent + y * height / image_height` pixels plus bas. Prenez les lignes les plus proches de vos slots, puis ajustez `ascent`. Ici les slots sont à 17 et 53, ce qui donne les lignes 1 et 5.

**De gauche à droite**, équilibrez les blancs. Le dialog centre chaque ligne séparément, donc un blanc ajouté en fin de ligne la décale à gauche de la moitié de sa largeur. Ouvrez chaque ligne par `SMALL_NONE_FONT`, comme le fait celle du template.

| Blanc de `ingame_manual.glyphs` | Largeur en pixels |
| --- | --- |
| `MICRO_NONE_FONT` | 2 |
| `VERY_SMALL_NONE_FONT` | 3 |
| `SMALL_NONE_FONT` | 8 |
| `INVISIBLE_ITEM_WIDTH` | 19, comme un item |

Une recipe à plusieurs ingrédients a aussi besoin de `append_hover(self, r, craft, hover)`, qui écrit la liste d'ingrédients du tooltip. Par défaut, c'est une seule ligne pour `craft["ingredient"]`. Les renderers intégrés, un par fichier dans [`recipes/types/`](https://github.com/Stoupy51/StewBeet/tree/main/python_package/stewbeet/plugins/ingame_manual/recipes/types), donnent un exemple de chaque mise en page ci-dessus.

## Pour continuer

- [Definitions](../1_definitions_setup/fr.md) : les items dont chaque page de manual est générée.
- [Recipes](../plugins/custom_recipes.fr.md) : d'où viennent les grilles de crafting dessinées.
- [Référence de beet.yml](../3_beet_config/fr.md#manual) : chaque option `manual` à côté des autres.
- [DynamicBookBreakdown](https://github.com/Stoupy51/DynamicBookBreakdown) : comment les fonts, les dialogs et les advancements font un livre, pour des mises en page au-delà des pages du manual.

