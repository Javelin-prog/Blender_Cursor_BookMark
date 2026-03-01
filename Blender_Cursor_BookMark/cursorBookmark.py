"""
cursorBookmark.py  –  Core logic for [JavStud] Cursor Bookmark addon
Two bookmark lists:
  • "Local"  – stored in scene.cursor_bookmarks   (per .blend, persistent via blend file)
  • "Global" – stored in a JSON file next to the addon  (cross-.blend, persistent on disk)
"""

import bpy
import json
import os
import mathutils
from bpy.props import (StringProperty, FloatVectorProperty,
                       CollectionProperty, IntProperty, BoolProperty)
from bpy.types import PropertyGroup, Operator, Panel, UIList

# ---------------------------------------------------------------------------
# JSON helpers
# ---------------------------------------------------------------------------

def _json_path():
    """Return path to the global bookmarks JSON file (next to this .py)."""
    return os.path.join(os.path.dirname(os.path.abspath(__file__)),
                        "cursor_global_bookmarks.json")


def _load_global_json():
    path = _json_path()
    if os.path.exists(path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    return []


def _save_global_json(data):
    path = _json_path()
    try:
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)
    except Exception as e:
        print(f"[CursorBookmark] Could not save global JSON: {e}")


# ---------------------------------------------------------------------------
# Property Groups
# ---------------------------------------------------------------------------

class CursorBookmarkItem(PropertyGroup):
    """One saved cursor entry (local, stored in .blend)."""
    name: StringProperty(name="Name", default="Bookmark")
    location: FloatVectorProperty(name="Location", size=3, default=(0, 0, 0))
    rotation: FloatVectorProperty(name="Rotation", size=4, default=(1, 0, 0, 0),
                                   subtype='QUATERNION')


class GlobalBookmarkItem(PropertyGroup):
    """Runtime mirror of a global JSON entry (rebuilt on load)."""
    name: StringProperty(name="Name", default="Global Bookmark")
    location: FloatVectorProperty(name="Location", size=3, default=(0, 0, 0))
    rotation: FloatVectorProperty(name="Rotation", size=4, default=(1, 0, 0, 0),
                                   subtype='QUATERNION')


class CursorBookmarkSettings(PropertyGroup):
    """Scene-level container + UI state."""
    # Local bookmarks (saved inside the .blend)
    bookmarks: CollectionProperty(type=CursorBookmarkItem)
    bookmark_index: IntProperty(name="Active Bookmark", default=0)

    # Global bookmarks – runtime mirror only, source-of-truth is JSON
    global_bookmarks: CollectionProperty(type=GlobalBookmarkItem)
    global_index: IntProperty(name="Active Global Bookmark", default=0)

    # Last cursor state (auto-saved before any move)
    last_location: FloatVectorProperty(name="Last Location", size=3, default=(0, 0, 0))
    last_rotation: FloatVectorProperty(name="Last Rotation", size=4, default=(1, 0, 0, 0),
                                        subtype='QUATERNION')
    has_last: BoolProperty(default=False)

    # Pending name for new bookmark
    new_bookmark_name: StringProperty(name="Name", default="New Bookmark")


# ---------------------------------------------------------------------------
# Utilities
# ---------------------------------------------------------------------------

def get_cursor(context):
    return context.scene.cursor


def cursor_to_dict(cursor):
    return {
        "location": list(cursor.location),
        "rotation": list(cursor.rotation_quaternion),
    }


def apply_cursor(cursor, location, rotation_quat):
    cursor.location = location
    cursor.rotation_quaternion = rotation_quat


def save_last(context):
    """Snapshot the current cursor into last_*."""
    s = context.scene.cursor_bookmark_settings
    cursor = get_cursor(context)
    s.last_location = cursor.location
    s.last_rotation = cursor.rotation_quaternion
    s.has_last = True


def _rebuild_global_mirror(settings):
    """Reload the JSON into the runtime CollectionProperty."""
    settings.global_bookmarks.clear()
    for entry in _load_global_json():
        item = settings.global_bookmarks.add()
        item.name = entry.get("name", "Global")
        item.location = entry.get("location", [0, 0, 0])
        item.rotation = entry.get("rotation", [1, 0, 0, 0])


def _flush_global_to_json(settings):
    """Write the runtime CollectionProperty back to JSON."""
    data = []
    for item in settings.global_bookmarks:
        data.append({
            "name": item.name,
            "location": list(item.location),
            "rotation": list(item.rotation),
        })
    _save_global_json(data)


# ---------------------------------------------------------------------------
# Cursor move hook  (msgbus – fires on any cursor location change)
# ---------------------------------------------------------------------------

_msgbus_owner = object()


def _on_cursor_change():
    """Called by msgbus whenever the 3D cursor moves."""
    for window in bpy.context.window_manager.windows:
        for area in window.screen.areas:
            if area.type == 'VIEW_3D':
                ctx = bpy.context.copy()
                ctx['area'] = area
                # We snapshot "before" by reading the PREVIOUS value stored in has_last.
                # We just always keep the last known position up to date.
                # The real "before restore" snapshot is done manually in operators.
                break


def register_msgbus():
    bpy.msgbus.subscribe_rna(
        key=(bpy.types.SpaceView3D, "cursor_location"),
        owner=_msgbus_owner,
        args=(),
        notify=_on_cursor_change,
    )


def unregister_msgbus():
    bpy.msgbus.clear_by_owner(_msgbus_owner)


# ---------------------------------------------------------------------------
# Operators  –  LOCAL bookmarks
# ---------------------------------------------------------------------------

class CURSOR_OT_SaveLocal(Operator):
    bl_idname = "cursor_bookmark.save_local"
    bl_label = "Save Cursor (Local)"
    bl_description = "Save current cursor position to this .blend file"

    def invoke(self, context, event):
        return context.window_manager.invoke_props_dialog(self, width=300)

    def draw(self, context):
        s = context.scene.cursor_bookmark_settings
        self.layout.prop(s, "new_bookmark_name", text="Name")

    def execute(self, context):
        s = context.scene.cursor_bookmark_settings
        name = s.new_bookmark_name.strip() or "Bookmark"
        cursor = get_cursor(context)
        item = s.bookmarks.add()
        item.name = name
        item.location = cursor.location
        item.rotation = cursor.rotation_quaternion
        s.bookmark_index = len(s.bookmarks) - 1
        self.report({'INFO'}, f"Saved local bookmark: {name}")
        return {'FINISHED'}


class CURSOR_OT_RestoreLocal(Operator):
    bl_idname = "cursor_bookmark.restore_local"
    bl_label = "Restore"
    bl_description = "Restore cursor to this saved position"

    index: IntProperty()

    def execute(self, context):
        s = context.scene.cursor_bookmark_settings
        if 0 <= self.index < len(s.bookmarks):
            save_last(context)
            item = s.bookmarks[self.index]
            apply_cursor(get_cursor(context), item.location, item.rotation)
            self.report({'INFO'}, f"Cursor restored to: {item.name}")
        return {'FINISHED'}


class CURSOR_OT_DeleteLocal(Operator):
    bl_idname = "cursor_bookmark.delete_local"
    bl_label = "Delete"
    bl_description = "Delete this local bookmark"

    index: IntProperty()

    def execute(self, context):
        s = context.scene.cursor_bookmark_settings
        if 0 <= self.index < len(s.bookmarks):
            name = s.bookmarks[self.index].name
            s.bookmarks.remove(self.index)
            s.bookmark_index = max(0, self.index - 1)
            self.report({'INFO'}, f"Deleted local bookmark: {name}")
        return {'FINISHED'}


class CURSOR_OT_DeleteAllLocal(Operator):
    bl_idname = "cursor_bookmark.delete_all_local"
    bl_label = "Delete All Local"
    bl_description = "Delete all local bookmarks for this .blend"

    def invoke(self, context, event):
        return context.window_manager.invoke_confirm(self, event)

    def execute(self, context):
        context.scene.cursor_bookmark_settings.bookmarks.clear()
        self.report({'INFO'}, "All local bookmarks deleted")
        return {'FINISHED'}


# ---------------------------------------------------------------------------
# Operators  –  GLOBAL bookmarks
# ---------------------------------------------------------------------------

class CURSOR_OT_SaveGlobal(Operator):
    bl_idname = "cursor_bookmark.save_global"
    bl_label = "Save Cursor (Global)"
    bl_description = "Save current cursor position to global JSON (cross-.blend)"

    def invoke(self, context, event):
        return context.window_manager.invoke_props_dialog(self, width=300)

    def draw(self, context):
        s = context.scene.cursor_bookmark_settings
        self.layout.prop(s, "new_bookmark_name", text="Name")

    def execute(self, context):
        s = context.scene.cursor_bookmark_settings
        name = s.new_bookmark_name.strip() or "Global Bookmark"
        cursor = get_cursor(context)
        item = s.global_bookmarks.add()
        item.name = name
        item.location = cursor.location
        item.rotation = cursor.rotation_quaternion
        s.global_index = len(s.global_bookmarks) - 1
        _flush_global_to_json(s)
        self.report({'INFO'}, f"Saved global bookmark: {name}")
        return {'FINISHED'}


class CURSOR_OT_RestoreGlobal(Operator):
    bl_idname = "cursor_bookmark.restore_global"
    bl_label = "Restore"
    bl_description = "Restore cursor to this global saved position"

    index: IntProperty()

    def execute(self, context):
        s = context.scene.cursor_bookmark_settings
        if 0 <= self.index < len(s.global_bookmarks):
            save_last(context)
            item = s.global_bookmarks[self.index]
            apply_cursor(get_cursor(context), item.location, item.rotation)
            self.report({'INFO'}, f"Cursor restored to: {item.name}")
        return {'FINISHED'}


class CURSOR_OT_DeleteGlobal(Operator):
    bl_idname = "cursor_bookmark.delete_global"
    bl_label = "Delete"
    bl_description = "Delete this global bookmark"

    index: IntProperty()

    def execute(self, context):
        s = context.scene.cursor_bookmark_settings
        if 0 <= self.index < len(s.global_bookmarks):
            name = s.global_bookmarks[self.index].name
            s.global_bookmarks.remove(self.index)
            s.global_index = max(0, self.index - 1)
            _flush_global_to_json(s)
            self.report({'INFO'}, f"Deleted global bookmark: {name}")
        return {'FINISHED'}


class CURSOR_OT_DeleteAllGlobal(Operator):
    bl_idname = "cursor_bookmark.delete_all_global"
    bl_label = "Delete All Global"
    bl_description = "Delete all global bookmarks (JSON)"

    def invoke(self, context, event):
        return context.window_manager.invoke_confirm(self, event)

    def execute(self, context):
        s = context.scene.cursor_bookmark_settings
        s.global_bookmarks.clear()
        _save_global_json([])
        self.report({'INFO'}, "All global bookmarks deleted")
        return {'FINISHED'}


# ---------------------------------------------------------------------------
# Operators  –  LAST / RESET
# ---------------------------------------------------------------------------

class CURSOR_OT_RestoreLast(Operator):
    bl_idname = "cursor_bookmark.restore_last"
    bl_label = "↩  Restore Last Position"
    bl_description = "Go back to the cursor position before the last restore"

    def execute(self, context):
        s = context.scene.cursor_bookmark_settings
        if not s.has_last:
            self.report({'WARNING'}, "No last position recorded yet")
            return {'CANCELLED'}
        apply_cursor(get_cursor(context), s.last_location, s.last_rotation)
        self.report({'INFO'}, "Cursor restored to last position")
        return {'FINISHED'}


class CURSOR_OT_ResetLocation(Operator):
    bl_idname = "cursor_bookmark.reset_location"
    bl_label = "Reset Location to Zero"
    bl_description = "Set cursor translation to (0, 0, 0)"

    def execute(self, context):
        save_last(context)
        get_cursor(context).location = (0.0, 0.0, 0.0)
        return {'FINISHED'}


class CURSOR_OT_ResetRotation(Operator):
    bl_idname = "cursor_bookmark.reset_rotation"
    bl_label = "Reset Rotation to Zero"
    bl_description = "Set cursor rotation to identity"

    def execute(self, context):
        save_last(context)
        cursor = get_cursor(context)
        cursor.rotation_euler = (0.0, 0.0, 0.0)
        cursor.rotation_quaternion = (1.0, 0.0, 0.0, 0.0)
        return {'FINISHED'}


# ---------------------------------------------------------------------------
# Operator  –  Intercept native Blender cursor placement to track "last"
# ---------------------------------------------------------------------------

class CURSOR_OT_InterceptSet(Operator):
    """Wrap bpy.ops.view3d.cursor3d so we auto-save 'last' before each native move."""
    bl_idname = "cursor_bookmark.intercept_set"
    bl_label = "Set 3D Cursor (tracked)"
    bl_description = "Place 3D cursor (saves last position automatically)"

    use_depth: BoolProperty(default=True)
    orientation: StringProperty(default='SURFACE')

    @classmethod
    def poll(cls, context):
        return context.area and context.area.type == 'VIEW_3D'

    def invoke(self, context, event):
        save_last(context)
        return bpy.ops.view3d.cursor3d('INVOKE_DEFAULT',
                                        use_depth=self.use_depth,
                                        orientation=self.orientation)


# ---------------------------------------------------------------------------
# UI Lists
# ---------------------------------------------------------------------------

class CURSOR_UL_LocalList(UIList):
    bl_idname = "CURSOR_UL_local_list"

    def draw_item(self, context, layout, data, item, icon, active_data, active_propname):
        row = layout.row(align=True)
        row.label(text=item.name, icon='CURSOR')


class CURSOR_UL_GlobalList(UIList):
    bl_idname = "CURSOR_UL_global_list"

    def draw_item(self, context, layout, data, item, icon, active_data, active_propname):
        row = layout.row(align=True)
        row.label(text=item.name, icon='WORLD')


# ---------------------------------------------------------------------------
# Panels
# ---------------------------------------------------------------------------

class CURSOR_PT_MainPanel(Panel):
    bl_label = "Cursor Bookmarks"
    bl_idname = "CURSOR_PT_main_panel"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "Cursor"
    bl_order = 0

    def draw(self, context):
        layout = self.layout
        scene = context.scene
        cursor = scene.cursor
        s = scene.cursor_bookmark_settings

        # ── Mirror of the native "3D Cursor" subpanel ──────────────────────
        box = layout.box()
        box.label(text="3D Cursor", icon='CURSOR')
        col = box.column()
        col.prop(cursor, "location", text="Location")
        if cursor.rotation_mode == 'QUATERNION':
            col.prop(cursor, "rotation_quaternion", text="Rotation")
        elif cursor.rotation_mode == 'AXIS_ANGLE':
            col.prop(cursor, "rotation_axis_angle", text="Rotation")
        else:
            col.prop(cursor, "rotation_euler", text="Rotation")
        col.prop(cursor, "rotation_mode", text="Mode")

        # Quick reset row
        row = col.row(align=True)
        row.operator("cursor_bookmark.reset_location", text="Zero Location", icon='ORIENTATION_GLOBAL')
        row.operator("cursor_bookmark.reset_rotation", text="Zero Rotation", icon='LOOP_BACK')

        layout.separator()

        # ── Restore Last ───────────────────────────────────────────────────
        sub = layout.row()
        sub.enabled = s.has_last
        sub.operator("cursor_bookmark.restore_last", icon='LOOP_BACK')

        layout.separator()


class CURSOR_PT_LocalPanel(Panel):
    bl_label = "Local Bookmarks  (.blend)"
    bl_idname = "CURSOR_PT_local_panel"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "Cursor"
    bl_parent_id = "CURSOR_PT_main_panel"
    bl_order = 1

    def draw(self, context):
        layout = self.layout
        s = context.scene.cursor_bookmark_settings

        # Save button + name field
        row = layout.row(align=True)
        row.prop(s, "new_bookmark_name", text="")
        row.operator("cursor_bookmark.save_local", text="", icon='ADD')

        # List
        layout.template_list(
            "CURSOR_UL_local_list", "",
            s, "bookmarks",
            s, "bookmark_index",
            rows=4,
        )

        # Per-item action buttons
        if s.bookmarks:
            idx = s.bookmark_index
            if 0 <= idx < len(s.bookmarks):
                row = layout.row(align=True)
                op = row.operator("cursor_bookmark.restore_local",
                                  text=f"↩ {s.bookmarks[idx].name}", icon='CURSOR')
                op.index = idx
                op2 = row.operator("cursor_bookmark.delete_local",
                                   text="", icon='TRASH')
                op2.index = idx

        layout.operator("cursor_bookmark.delete_all_local",
                        text="Delete All Local", icon='X')


class CURSOR_PT_GlobalPanel(Panel):
    bl_label = "Global Bookmarks  (cross-.blend)"
    bl_idname = "CURSOR_PT_global_panel"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "Cursor"
    bl_parent_id = "CURSOR_PT_main_panel"
    bl_order = 2

    def draw(self, context):
        layout = self.layout
        s = context.scene.cursor_bookmark_settings

        # Save button + name field
        row = layout.row(align=True)
        row.prop(s, "new_bookmark_name", text="")
        row.operator("cursor_bookmark.save_global", text="", icon='ADD')

        # List
        layout.template_list(
            "CURSOR_UL_global_list", "",
            s, "global_bookmarks",
            s, "global_index",
            rows=4,
        )

        # Per-item action buttons
        if s.global_bookmarks:
            idx = s.global_index
            if 0 <= idx < len(s.global_bookmarks):
                row = layout.row(align=True)
                op = row.operator("cursor_bookmark.restore_global",
                                  text=f"↩ {s.global_bookmarks[idx].name}", icon='WORLD')
                op.index = idx
                op2 = row.operator("cursor_bookmark.delete_global",
                                   text="", icon='TRASH')
                op2.index = idx

        layout.operator("cursor_bookmark.delete_all_global",
                        text="Delete All Global", icon='X')


# ---------------------------------------------------------------------------
# Load handler  – rebuild global mirror when a blend file is loaded / created
# ---------------------------------------------------------------------------

@bpy.app.handlers.persistent
def _on_load(dummy):
    for scene in bpy.data.scenes:
        if hasattr(scene, "cursor_bookmark_settings"):
            _rebuild_global_mirror(scene.cursor_bookmark_settings)


# ---------------------------------------------------------------------------
# Classes list
# ---------------------------------------------------------------------------

classes = (
    CursorBookmarkItem,
    GlobalBookmarkItem,
    CursorBookmarkSettings,
    CURSOR_OT_SaveLocal,
    CURSOR_OT_RestoreLocal,
    CURSOR_OT_DeleteLocal,
    CURSOR_OT_DeleteAllLocal,
    CURSOR_OT_SaveGlobal,
    CURSOR_OT_RestoreGlobal,
    CURSOR_OT_DeleteGlobal,
    CURSOR_OT_DeleteAllGlobal,
    CURSOR_OT_RestoreLast,
    CURSOR_OT_ResetLocation,
    CURSOR_OT_ResetRotation,
    CURSOR_OT_InterceptSet,
    CURSOR_UL_LocalList,
    CURSOR_UL_GlobalList,
    CURSOR_PT_MainPanel,
    CURSOR_PT_LocalPanel,
    CURSOR_PT_GlobalPanel,
)


# ---------------------------------------------------------------------------
# Register / Unregister
# ---------------------------------------------------------------------------

def register():
    for cls in classes:
        bpy.utils.register_class(cls)

    bpy.types.Scene.cursor_bookmark_settings = bpy.props.PointerProperty(
        type=CursorBookmarkSettings
    )

    bpy.app.handlers.load_post.append(_on_load)
    bpy.app.handlers.load_factory_startup_post.append(_on_load)

    # Rebuild global mirror for scenes already in memory (e.g. re-enabling the addon).
    # During a fresh install bpy.data is a _RestrictData proxy with no .scenes,
    # so we guard against that; the load_post handler will rebuild on the next file open.
    try:
        for scene in bpy.data.scenes:
            _rebuild_global_mirror(scene.cursor_bookmark_settings)
    except AttributeError:
        pass


def unregister():
    bpy.app.handlers.load_post.remove(_on_load)
    bpy.app.handlers.load_factory_startup_post.remove(_on_load)

    del bpy.types.Scene.cursor_bookmark_settings

    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)
