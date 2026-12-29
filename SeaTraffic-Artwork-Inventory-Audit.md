# SeaTraffic independent repository — artwork inventory audit

Accepted program: SeaTraffic v3.5. Original published distribution: v3.5.1. Companion repositories are independent.

## Evidence

| Input | Records | SHA-256 of input |
|---|---:|---|
| Historic combined inventory | 1139 | `ffbb2e11e810ce6ac8df3eab786985fa99df0f7fadd339b26bbabd02169347a7` |
| Current runtime and Artwork file report | 564 | `551f6b19f30de66bf1e2df499e3d3704db902f9ff95dfb640354c84c4a83b557` |

The runtime plugin checksum remains `aac995d1109fd10b18ab1773bdf3fa9b84242cdd7f7e7fb3faf1ed9830ee9eb6`.

The captured report contains 533 artwork files outside documentation: 528 runtime assets and five editable Blender source assets. All 532 previously listed retained assets match the original recorded SHA-256. No existing artwork classifications, terms or provenance statements have been changed. The 32 removed historical icon records are absent from the reported runtime. The 575 Studio inventory rows are covered separately in the standalone Studio repository and remain in the original combined inventory.

The only new inventory entry is `SeaTraffic/map_icons/vessel_types.png` (SHA-256 `e03ff34e3c5c0a9fe67a70006bce9afeeb80fe4a2494c84582e8ea5f79591efa`). On 29 December 2026 the maintainer explicitly approved distribution of the original project-generated atlas under CC BY-SA 4.0, with attribution to SeaTraffic project contributors.

## Inventory locations and scope

- `Licences/FINAL-ARTWORK-LICENCES.csv`: 533 records, Runtime and Source.
- `SeaTraffic/Licences/FINAL-ARTWORK-LICENCES.csv`: 528 records, Runtime only.
- Runtime paths in the CSV are relative to the SeaTraffic plugin directory; Source paths are relative to the repository root (`Artwork/`). This preserves the historic CSV package/path conventions.
- Preserve the original combined inventory and historical licence notices, including notices referenced by unchanged v3.2 records. This audit verifies the supplied checksum evidence and explicit maintainer approval; it is not a new legal clearance of inherited or third-party assets and does not extend to user-added material, route databases, or documentation images.

## Removed historical icon records

- `icon_cargo.png`
- `icon_cruise.png`
- `icon_ped_med.png`
- `icon_ped_sml.png`
- `icon_power.png`
- `icon_tanker.png`
- `icon_tour.png`
- `icon_veh_big.png`
- `icon_veh_med.png`
- `icon_veh_sml.png`
- `ships/Aframax_tanker_BLUE_HORIZON_icon.png`
- `ships/COSCO_container_COSCO_FAITH_icon.png`
- `ships/Crude_tanker_PACIFIC_SPIRIT_icon.png`
- `ships/Evergreen_container_EVER_GIVEN_icon.png`
- `ships/Ferry_Blue_ropax_CHANNEL_STAR_icon.png`
- `ships/Ferry_Red_ropax_ISLAND_QUEEN_icon.png`
- `ships/Generic_container_ATLANTIC_TRADER_icon.png`
- `ships/Generic_container_OCEAN_ENTERPRISE_icon.png`
- `ships/Generic_container_OCEAN_NAVIGATOR_icon.png`
- `ships/Generic_container_OCEAN_TRADER_icon.png`
- `ships/Generic_container_OCEAN_VOYAGER_icon.png`
- `ships/Generic_ropax_CHANNEL_SPIRIT_icon.png`
- `ships/Generic_tanker_ATLANTIC_PIONEER_icon.png`
- `ships/LNG_Blue_lng_GAS_ENERGY_icon.png`
- `ships/LNG_Grey_lng_ARCTIC_GAS_icon.png`
- `ships/LNG_Red_lng_GAS_PIONEER_icon.png`
- `ships/MSC_container_MSC_GULSUN_icon.png`
- `ships/Maersk_Tankers_tanker_MAERSK_MAGELLAN_icon.png`
- `ships/Maersk_container_MAERSK_ESSEX_icon.png`
- `ships/ONE_container_ONE_APUS_icon.png`
- `ships/PO_Ferries_ropax_SPIRIT_OF_BRITAIN_icon.png`
- `ships/Product_tanker_NORDIC_STAR_icon.png`

The shared atlas replaces these legacy category and vessel sidecar map icons. No model textures or runtime assets have been altered by this inventory update.
