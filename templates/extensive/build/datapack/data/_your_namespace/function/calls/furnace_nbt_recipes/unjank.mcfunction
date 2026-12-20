
#> _your_namespace:calls/furnace_nbt_recipes/unjank
#
# @within	#furnace_nbt_recipes:v1/configure_furnace
#

execute if block ~ ~ ~ minecraft:furnace unless data block ~ ~ ~ components."minecraft:custom_data".unjank.container_id run data modify block ~ ~ ~ components."minecraft:custom_data".unjank.container_id set value "furnace_nbt_recipes:smelting"
execute if block ~ ~ ~ minecraft:blast_furnace unless data block ~ ~ ~ components."minecraft:custom_data".unjank.container_id run data modify block ~ ~ ~ components."minecraft:custom_data".unjank.container_id set value "furnace_nbt_recipes:blasting"

