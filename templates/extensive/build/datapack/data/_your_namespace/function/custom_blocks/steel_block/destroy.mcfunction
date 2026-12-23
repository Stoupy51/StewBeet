
#> _your_namespace:custom_blocks/steel_block/destroy
#
# @executed	as @e[type=item_display,tag=_your_namespace.custom_block,distance=..0.1]
#
# @within	_your_namespace:custom_blocks/_groups/minecraft_iron_block
#

# Replace the item with the custom one
function _your_namespace:custom_blocks/_drop/find {host: "minecraft:iron_block"}
execute as @e[type=item, tag=_your_namespace.drop, distance=..16] run function _your_namespace:custom_blocks/steel_block/replace_item

# Decrease count scores
scoreboard players remove #total_custom_blocks _your_namespace.data 1
scoreboard players remove #total_vanilla_iron_block _your_namespace.data 1
scoreboard players remove #total_steel_block _your_namespace.data 1

# Kill the custom block entity
kill @s

# Decrease the number of entities with tick tag
scoreboard players remove #tick_entities _your_namespace.data 1

# Decrease the number of entities with second tag
scoreboard players remove #second_entities _your_namespace.data 1

