
#> _your_namespace:custom_blocks/plank_stairs/replace_item
#
# @executed	as @e[type=item,tag=_your_namespace.drop,distance=..16]
#
# @within	_your_namespace:custom_blocks/plank_stairs/destroy [ as @e[type=item,tag=_your_namespace.drop,distance=..16] ]
#

# The item destroy found or summoned for this block
tag @s remove _your_namespace.drop

# Replace the item with the custom one
data modify entity @s Item.id set from storage _your_namespace:items all.plank_stairs.id
data modify entity @s Item.components set from storage _your_namespace:items all.plank_stairs.components

