# Power Select Plus

Select and drag mesh, curve and UV elements with hover previews

Activate **Power Select Plus** in the left toolbar of the 3D Viewport or UV Editor. Press **T** if the toolbar is hidden. Hover to see what the next drag will move. Click to select or hold the left mouse button and drag to move.

## Try it on a mesh

In Edit Mode, move the pointer between a vertex, an edge and a face. You can pick all three without switching selection modes. Open the gear menu and turn on **Outline highlights** to see Blender's selection colors inside the highlight.

- Drag from empty space to box select. Hold **Ctrl** for a lasso.
- **Ctrl + drag** from an element to brush over the selection. Hold **Shift** as well to add or subtract using the panel's **+ / −** setting.
- Hover over an edge. A blue dot marks the insertion point. Press **Period (.)** to insert a vertex.
- Enable the **square with a dot** for click-to-insert and Auto Merge. Drag a single vertex onto another and release to merge.

## Curves and UVs

Drag control points and visible Bézier handles. Insert points on Bézier and Poly segments or merge neighboring points. In the UV Editor, hover over vertices, edges or faces to move them. With UV Sync enabled, brush selection previews changes until you release the mouse button.

Press **F1** to show or hide shortcuts for the current mode. Use the gear menu to adjust highlight color, pick distances and double-click editing.

## Compatibility

Tested on Blender 5.2.5 LTS for Windows. Disable any other Power Select installation before enabling this extension. This edition uses the original Power Select toolbar icon and Blender's built-in cursors. Insertion on NURBS and surfaces is unsupported. Modifier cage highlighting depends on a valid mapping back to the original mesh.

Power Select Plus is an independent fork of [Power Select by Seth Fentress](https://www.sethfentress.com/), maintained by [OZazello](https://github.com/OZazello/Power-Select-Plus) with AI-assisted development using OpenAI Codex.

The add-on code is licensed under GPL-3.0-or-later. Seth Fentress's original toolbar icon is included under [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/).
