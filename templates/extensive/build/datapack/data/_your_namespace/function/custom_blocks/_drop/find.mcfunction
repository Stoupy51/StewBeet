
#> _your_namespace:custom_blocks/_drop/find
#
# @executed	as @e[type=item_display,tag=_your_namespace.custom_block,distance=..0.1]
#
# @within	_your_namespace:custom_blocks/steel_block/destroy {host: "minecraft:iron_block"}
#			_your_namespace:custom_blocks/raw_steel_block/destroy {host: "minecraft:raw_iron_block"}
#			_your_namespace:custom_blocks/super_stone/destroy {host: "minecraft:cobblestone"}
#			_your_namespace:custom_blocks/vb_no_facing/destroy {host: "minecraft:cobblestone"}
#			_your_namespace:custom_blocks/vb_visual_facing/destroy {host: "minecraft:glass"}
#			_your_namespace:custom_blocks/vb_block_facing/destroy {host: "minecraft:furnace"}
#			_your_namespace:custom_blocks/vb_block_states/destroy {host: "minecraft:furnace"}
#			_your_namespace:custom_blocks/crate/destroy {host: "minecraft:diamond_block"}
#			_your_namespace:custom_blocks/plank_slab/destroy {host: "minecraft:oak_slab"}
#			_your_namespace:custom_blocks/plank_stairs/destroy {host: "minecraft:oak_stairs"}
#			_your_namespace:custom_blocks/fast_furnace/destroy {host: "minecraft:furnace"}
#			_your_namespace:custom_blocks/fluid_tank/destroy {host: "minecraft:glass"}
#			_your_namespace:custom_blocks/fluid_pipe/destroy {host: "minecraft:glass"}
#
# @args		host (string)
#

# The nearest item of the host, else the stack of an explosion since the last check, 2 ticks ago
$execute as @n[type=item,nbt={Item:{id:"$(host)"}},nbt=!{Item:{components:{"minecraft:custom_data":{}}}},distance=..1] run return run function _your_namespace:custom_blocks/_drop/take_one
$execute as @n[type=item,nbt={Age:0s,Item:{id:"$(host)"}},nbt=!{Item:{components:{"minecraft:custom_data":{}}}},distance=..16] run return run function _your_namespace:custom_blocks/_drop/take_one
$execute as @n[type=item,nbt={Age:1s,Item:{id:"$(host)"}},nbt=!{Item:{components:{"minecraft:custom_data":{}}}},distance=..16] run return run function _your_namespace:custom_blocks/_drop/take_one

