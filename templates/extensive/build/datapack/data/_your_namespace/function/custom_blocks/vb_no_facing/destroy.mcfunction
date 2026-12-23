
#> _your_namespace:custom_blocks/vb_no_facing/destroy
#
# @executed	as @e[type=item_display,tag=_your_namespace.custom_block,distance=..0.1]
#
# @within	_your_namespace:custom_blocks/_groups/minecraft_cobblestone
#

# Replace the item with the custom one
function _your_namespace:custom_blocks/_drop/find {host: "minecraft:cobblestone"}
execute as @e[type=item, tag=_your_namespace.drop, distance=..16] run function _your_namespace:custom_blocks/vb_no_facing/replace_item

# Decrease count scores
scoreboard players remove #total_custom_blocks _your_namespace.data 1
scoreboard players remove #total_vanilla_cobblestone _your_namespace.data 1
scoreboard players remove #total_vb_no_facing _your_namespace.data 1

# Kill the custom block entity
kill @s

