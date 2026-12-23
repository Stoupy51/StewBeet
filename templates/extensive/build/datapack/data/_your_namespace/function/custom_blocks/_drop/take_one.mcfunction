
#> _your_namespace:custom_blocks/_drop/take_one
#
# @executed	as @e[type=item_display,tag=_your_namespace.custom_block,distance=..0.1]
#
# @within	_your_namespace:custom_blocks/_drop/find
#

# A single item is the drop itself
execute if items entity @s contents *[count=1] run return run tag @s add _your_namespace.drop

# A stack gives one of its items, as a placeholder, and keeps the others
item modify entity @s contents {type: "minecraft:set_count", count: -1, add: true}
summon item ~ ~ ~ {Item: {id: "minecraft:stone"}, Tags: ["_your_namespace.drop"], PickupDelay: 10s}

