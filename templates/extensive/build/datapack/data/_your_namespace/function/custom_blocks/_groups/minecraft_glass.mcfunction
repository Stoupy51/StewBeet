
#> _your_namespace:custom_blocks/_groups/minecraft_glass
#
# @executed	as @e[type=item_display,tag=_your_namespace.custom_block,distance=..0.1]
#
# @within	_your_namespace:custom_blocks/destroy
#

execute if score #total_vb_visual_facing _your_namespace.data matches 1.. if entity @s[tag=_your_namespace.vb_visual_facing] run function _your_namespace:custom_blocks/vb_visual_facing/destroy
execute if score #total_fluid_tank _your_namespace.data matches 1.. if entity @s[tag=_your_namespace.fluid_tank] run function _your_namespace:custom_blocks/fluid_tank/destroy
execute if score #total_fluid_pipe _your_namespace.data matches 1.. if entity @s[tag=_your_namespace.fluid_pipe] run function _your_namespace:custom_blocks/fluid_pipe/destroy

