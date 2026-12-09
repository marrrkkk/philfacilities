# Atlas boundaries

Boundary geometry is PSA / NAMRIA (CC BY-IGO), distributed through
[OCHA COD-AB](https://data.humdata.org/dataset/cod-ab-phl) and packaged as
GeoJSON by [philippines-json-maps](https://github.com/faeldon/philippines-json-maps) (MIT).

Keep the attribution in the atlas panel (`apps/website/src/components/atlas/facility-atlas.tsx`)
whenever these files or their source change.

The files use the reference map's 9- or 10-digit PSGC ids. `apps/website/src/lib/atlas.ts`
left-pads only the 9-digit ids to the 10-digit API form and rewinds rings for `d3-geo`; do not
change one without the other.
