
#> _your_namespace:custom_blocks/fluid_pipe/place_secondary
#
# @executed	at @s
#
# @within	_your_namespace:custom_blocks/fluid_pipe/place_main [ at @s ]
#

# Add convention and utils tags, and the custom block tag
tag @s add global.ignore
tag @s add global.ignore.kill
tag @s add smithed.entity
tag @s add smithed.block
tag @s add _your_namespace.custom_block
tag @s add _your_namespace.fluid_pipe
tag @s add _your_namespace.vanilla.minecraft_glass

# Add a custom name
data merge entity @s {CustomName: {translate: "_your_namespace.fluid_pipe",fallback: "Fluid Pipe"}}

# Modify item display entity to match the custom block
item replace entity @s contents with minecraft:furnace[item_model="_your_namespace:fluid_pipe"]
function _your_namespace:custom_blocks/compute_brightness

# Fluid part
tag @s add fluid.pipe
scoreboard players set @s fluid.transfer_rate 100
function fluid:v1/api/init_pipe

