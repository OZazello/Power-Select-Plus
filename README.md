# Power Select Plus

**English** | [Русский](README.ru.md)

**Power Select Plus 1.0.5** is a fork of Power Select by [Seth Fentress](https://www.sethfentress.com/home#3d-and-ui-development), developed for Blender 5.2.5 LTS by [OZazello](https://github.com/OZazello) with **Codex (OpenAI)**.

Select and move objects, mesh vertices, edges, faces and curve points directly under the pointer. Contextual highlighting shows what the next drag will pick up.

![Power Select Plus in Blender](docs/images/power-select-plus.png)

## Download and install

1. Download **[Power_Select_Plus_v1.0.5.zip](https://github.com/OZazello/Power-Select-Plus/releases/download/v1.0.5/Power_Select_Plus_v1.0.5.zip)** from [Releases](https://github.com/OZazello/Power-Select-Plus/releases).
2. Disable any earlier Power Select or Power Select Plus installation in **Edit → Preferences → Add-ons**.
3. Open the top-right menu in **Edit → Preferences → Get Extensions**, choose **Install from Disk…** and select the release ZIP.
4. Enable **Power Select Plus** and choose its tool in the left toolbar of the 3D View or UV Editor. Press **T** to show the toolbar.

Use the installable ZIP attached to the release. To build it from source, see [Development](docs/DEVELOPMENT.md).

Power Select Plus has used the Blender Extension format since 1.0.2. Note your old preferences before upgrading. The new extension ID is `power_select_plus`, so preferences do not transfer automatically.

## Features

- **Object Mode** — drag the object under the pointer, or the current selection when dragging a selected object.
- **Edit Mesh** — pick up vertices, edges and faces regardless of the current selection type.
- **Curves** — highlight control points and visible Bézier handles.
- **UV Editor** — pick and move UV vertices, edges and faces under the pointer.
- **Box, lasso and laser selection** — choose the gesture through modifiers and its starting position.
- **Point insertion** — insert a mesh vertex or a Bézier/Poly curve point with `.` or the panel button.
- **[Auto Merge](#auto-merge)** — drag a single point onto another to merge them on release.
- **Hover styles** — solid highlights or outlines that leave Blender's selection colors visible.
- **F1 reference** — mode-specific shortcuts, grouped actions and miniature panel buttons.

### Hover highlights

Hover over a face, edge or vertex. Cyan marks what you can drag without switching selection modes. Turn on **Outline highlights** to keep Blender’s orange selection visible inside the outline.

![Solid and outline highlights on faces, edges and vertices](docs/images/mesh-highlight.svg)

On curves, grab a control point or a visible Bézier handle. In the UV Editor, hover over a UV vertex, edge or face to preview your target.

![Curve control point, Bézier handle and UV face highlights](docs/images/curve-uv.svg)

### Selection gestures

Drag from empty space to draw a box. Hold **Ctrl** to draw a lasso. Start the same **Ctrl** drag on an element to brush across the mesh or UVs. The cyan dot marks where the drag starts.

![Box, lasso and Ctrl brush selection on mesh and UV faces](docs/images/selection.svg)

### Insert, move and merge

Hover over an edge. A blue dot marks the insertion point. Press **Period (.)** to insert a vertex. Drag the new vertex to reshape the mesh. To merge, enable the **square with a dot** in the panel, drag the vertex onto its neighbor and release.

![Insert a vertex on an edge, drag it and use Auto Merge](docs/images/point-editing.svg)

### Shortcut reference and settings

Press **F1** to hide or show shortcuts for the current mode. Click the **gear** in the bottom panel to adjust the highlight color, outline style and pick distances for vertices and edges.

<p>
  <img src="docs/images/shortcuts.png" width="46%" alt="F1 shortcut reference in Edit Mesh">
  <img src="docs/images/settings.png" width="46%" alt="Power Select Plus settings panel">
</p>

## Controls

**LMB** means the left mouse button. Shift actions follow the **+ / −** panel toggle.

| Action | Input |
|---|---|
| Select an element | LMB click |
| Move the element or selection | LMB drag over an element |
| Add or remove one element in “+” mode | Shift + LMB click |
| Remove one element in “−” mode | Shift + LMB click |
| Box select | LMB drag from empty space |
| Add/subtract with a box | Shift + LMB drag |
| Lasso select | Ctrl + LMB drag from empty space |
| Add/subtract with lasso | Ctrl + Shift + drag from empty space |
| Laser select | Ctrl + LMB drag over an element |
| Add/subtract with laser | Ctrl + Shift + drag over an element |
| Insert a point on an edge or curve | Regular `.` key over an edge or segment |
| Show/hide the reference | F1 |

Without Shift, box, lasso and laser gestures replace the selection. With Shift, “+” adds and “−” subtracts.

In Edit Mesh, the laser runs Blender's native **Circle Select**. Release LMB, press Esc or RMB to finish the gesture. Use Ctrl+Z to restore the previous selection. During a native circle gesture, the mouse wheel or Numpad + / − changes the radius.

With UV Sync enabled, vertex, edge and face brushing shows a preview while dragging and applies the selection to the mesh on LMB release. Orange marks additions and red marks subtraction. This brush has a 15-pixel radius. Esc or RMB cancels it before applying. UV island selection uses Blender's native tool.

Double-click an object to enter Edit Mode and double-click empty space to return to Object Mode. This is controlled by **Double-click to edit**. Double-click a mesh or curve in Edit Mode to select linked elements. Ctrl+click selects the shortest path in Edit Mesh, Curve and Armature modes.

## Panel and settings

The compact panel sits at the bottom center of the editor.

| Button | Action |
|---|---|
| Gear | Open/close settings |
| Triangles | Enable/disable element highlighting |
| Shift + / − | Switch between adding and subtracting |
| Square with a dot | Enable point insertion and Auto Merge in Edit Mesh and Edit Curve |

Object Mode shows settings and the Shift toggle.

**Outline highlights** uses rings around points, two side lines along edges and one inset contour inside a face. Blender's native selection color remains visible in the center. Turn it off for solid highlighting.

The settings also expose the highlight color, **Vertex pick distance** and **Edge pick distance**. Within a face, an edge's pickup distance is limited to 20% of the face's local screen width so narrow faces remain selectable.

With point insertion enabled, click an edge or curve segment to insert a point, or drag to insert and immediately move it. One Undo step reverses the insertion and move. Bézier insertion preserves the curve shape and changes the handles of the adjacent control points to **Free**. Open and cyclic Bézier and Poly splines are supported.

### Auto Merge

Enable the **square with a dot**, drag one point close to another in the same object, then release LMB. The target stays in place. **Vertex Pick Radius** sets the pickup distance on screen (8 px by default). **Ctrl+Z** undoes the move and merge in one step.

In Edit Mesh, the two vertices weld together. On Bézier and Poly curves, you can merge neighboring points, close an open spline, or join the ends of two open splines of the same type. Group moves and Bézier handle drags skip Auto Merge.

## Compatibility and limitations

- Tested in **Blender 5.2.5 LTS on Windows**. Other Blender versions and operating systems have not been independently verified.
- The extension uses the original Power Select toolbar icon and Blender’s built-in cursors.
- Modifier cage highlighting follows **On Cage** when the evaluated coordinates can be mapped to the original topology. Highlighting can be skipped for an intermediate cage in the modifier stack or a topology-changing result.
- Point insertion on NURBS and surfaces is not implemented.
- Grease Pencil support requires a separate port to its current API.

## Authors and origin

- **[Seth Fentress](https://www.sethfentress.com/)** — original Power Select author.
- **[OZazello](https://github.com/OZazello)** — fork development, feature direction, interaction design and testing.
- **Codex (OpenAI)** — AI-assisted development, debugging, implementation and testing.

The add-on code, including SFU, is distributed under [GPL-3.0-or-later](LICENSE). The original toolbar icon by Seth Fentress is available under [CC0 1.0](licenses/CC0-1.0.txt).

[Credits](AUTHORS.md) · [Third-party notices](THIRD_PARTY_NOTICES.md)

## Report an issue

Open an [issue](https://github.com/OZazello/Power-Select-Plus/issues) with your Blender version, operating system, editor mode, UV Sync state and reproduction steps. A small test file without private data helps reproduce the problem.
