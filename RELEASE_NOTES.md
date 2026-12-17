# Power Select Plus 1.0.5

The insertion marker on mesh edges now appears only when point insertion is enabled. Normal dragging keeps the edge highlight without the marker.

Маркер на ребре появляется только в режиме добавления точек. При обычном перетаскивании остаётся подсветка ребра без кружка.

# Power Select Plus 1.0.4

Replaced the custom module loader with standard Python imports. Viewport and UV draw handlers now run only while Power Select Plus is active in the corresponding editor. Switching tools, closing editors or disabling the extension releases the handlers.

Заменили собственный загрузчик модулей обычными импортами Python. Обработчики отрисовки включаются при активации Power Select Plus в соответствующем редакторе и снимаются при смене инструмента, закрытии редактора или отключении расширения.

# Power Select Plus 1.0.3

Seth Fentress confirmed CC0 1.0 for the original toolbar icon. The extension includes the CC0 text and updated credits. The code remains GPL-3.0-or-later.

Сет Фентресс подтвердил CC0 1.0 для оригинальной иконки. В архив расширения добавлен текст CC0, обновлены сведения об авторстве. Код по-прежнему распространяется под GPL-3.0-or-later.

# Power Select Plus 1.0.2

**New in Edit Mesh** — hover over an edge to see a blue dot where the next vertex will be inserted. Press **Period (.)** to insert it.

Power Select Plus is now a Blender Extension. One ZIP works for installation from disk and submission to Blender Extensions. The extension uses the original Power Select toolbar icon and Blender's built-in cursors on all systems. Tested with Blender 5.2.5 LTS on Windows.

**Upgrading from 1.0.1 or earlier** — note your settings and disable the old add-on first. Open **Edit → Preferences → Get Extensions → Install from Disk…** and select **Power_Select_Plus_v1.0.2.zip**. Preferences do not migrate automatically.

**Новое в Edit Mesh** — при наведении на ребро синяя точка показывает место вставки вершины. Нажмите **точку (.)**, чтобы добавить её.

Power Select Plus теперь устанавливается как Blender Extension. В расширении используются стандартные курсоры Blender и исходный значок Power Select. Проверено в Blender 5.2.5 LTS на Windows.

**При переходе с 1.0.1 и более ранних версий** запишите свои настройки и отключите старый аддон. Установите **Power_Select_Plus_v1.0.2.zip** через меню **Edit → Preferences → Get Extensions → Install from Disk…**. Настройки автоматически не переносятся.

# Power Select Plus 1.0.1

**Auto Merge** is now available in Edit Mesh and Edit Curve. Enable the square with a dot, drag a single vertex or control point onto another in the same object, and release LMB. The target stays in place. Adjust **Vertex Pick Radius** to change the snap distance. **Ctrl+Z** undoes both actions together.

For Bézier and Poly curves, merge adjacent points, close a spline, or join open ends of the same type. Group moves and handle drags skip merging.

**Auto Merge** теперь работает в Edit Mesh и Edit Curve. Включите квадрат с точкой, перетащите одну вершину или точку кривой на другую в том же объекте и отпустите ЛКМ. Целевая точка останется на месте. Радиус задаётся в **Vertex Pick Radius**. Один **Ctrl+Z** отменяет перенос и слияние.

На Bézier и Poly можно объединять соседние точки, замыкать сплайн и соединять открытые концы сплайнов одного типа. При переносе группы и ручек слияние отключено.

[English](https://github.com/OZazello/Power-Select-Plus/blob/v1.0.1/README.md) · [Русский](https://github.com/OZazello/Power-Select-Plus/blob/v1.0.1/README.ru.md)

# Power Select Plus 1.0

**English** | [Русский](#power-select-plus-10--русский)

First public release of Power Select Plus, a fork of Power Select by Seth Fentress, maintained by OZazello with Codex (OpenAI).

- Contextual dragging of mesh vertices, edges and faces.
- Curve control point and Bézier handle highlighting.
- Box, lasso and laser selection with Shift add/subtract control.
- UV editing and an interactive preview for synced UV brush selection.
- Solid and outline hover styles, including inset face contours.
- Insert a mesh vertex or a Bézier/Poly curve point with `.`, or use the panel button to insert and drag.
- Compact viewport controls and a mode-specific F1 shortcut reference.

Tested with Blender 5.2.5 LTS on Windows. The Cross C Windows cursor is included.

Install **Power_Select_Plus_v1.0.zip** through **Edit → Preferences → Add-ons → Install from Disk…**, then choose Power Select Plus in the editor toolbar.

Development builds were numbered 3.x. This first public release uses 1.0. The internal Blender module remains `power_select` to preserve settings and avoid duplicate tools. Disable the previous add-on before installing this ZIP.

Credits and the unresolved original archive license status are documented in [AUTHORS.md](AUTHORS.md) and [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

## Power Select Plus 1.0 — Русский

Первый публичный выпуск Power Select Plus — форка Power Select от Seth Fentress, который развивает OZazello при участии Codex (OpenAI).

- Перенос вершин, рёбер и граней под курсором.
- Подсветка точек кривой и ручек Bézier.
- Рамка, лассо и лазер с переключением добавления/вычитания через Shift.
- Работа в UV Editor и предпросмотр выделения лазером при UV Sync.
- Сплошная и контурная подсветка, включая внутренний контур грани.
- Вставка вершины меша или точки Bézier/Poly по `.`, а также вставка и перенос через кнопку панели.
- Компактная панель и справка по F1 для текущего режима.

Проверено в Blender 5.2.5 LTS на Windows. В архив включён системный курсор Cross C для Windows.

Установите **Power_Select_Plus_v1.0.zip** через **Edit → Preferences → Add-ons → Install from Disk…** и выберите Power Select Plus в панели инструментов редактора.

Тестовые сборки имели версии 3.x. Первый публичный выпуск обозначен 1.0. Внутреннее имя модуля Blender остаётся `power_select` для переноса настроек. Перед установкой отключите предыдущую сборку.

Авторство и статус непроверенной лицензии исходного архива указаны в [AUTHORS.md](AUTHORS.md) и [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
