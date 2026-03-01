bl_info = {
    "name": "[JavStud] Cursor Bookmarks",
    "author": "'Javelin' Jérôme Noël",
    "version": (1, 0),
    "blender": (5, 0, 0),
    "location": "View3D > Sidebar > Cursor Tab",
    "description": (
        "Save and restore 3D Cursor positions with custom names. "
        "Two bookmark lists: Local (per .blend) and Global (cross-.blend JSON). "
        "Includes last-position undo, zero-reset buttons, and a mirrored native cursor panel."
    ),
    "category": "3D View",
}

import bpy


def register():
    from . import cursorBookmark
    cursorBookmark.register()


def unregister():
    from . import cursorBookmark
    cursorBookmark.unregister()


if __name__ == "__main__":
    register()
