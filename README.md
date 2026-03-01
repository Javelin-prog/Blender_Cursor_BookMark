# [JavStud] Cursor Bookmarks

A Blender add-on to save and restore 3D cursor positions with custom names, across one or multiple .blend files

## Features

- save and restore cursor positions (location + rotation)
- two bookmark lists: local (per .blend) and global (cross-.blend, stored in JSON)
- last-position undo to jump back to where the cursor was before any restore
- zero-reset buttons for location and rotation
- mirrored native cursor panel for quick access

## Installation

1. Download the zip file from the latest release
2. Open Blender
3. Go to `Edit` > `Preferences` > `Add-ons` > `drop-down arrow`
4. Click `Install...` and select the ZIP file you downloaded
5. Enable the addon by checking the box

## location

`View3D` > `Sidebar` > `Cursor` tab

## Usage

### saving a bookmark

1. Position your 3D cursor where you want
2. Type a name in the name field
3. Click `+` to save as a local or global bookmark

### restoring a bookmark

1. Select a bookmark from the list
2. Click the restore button `↩` next to it

### last position undo

- after any restore, click `Restore Last` to jump back to where the cursor was before

### global vs local

- **local** bookmarks are saved inside the `.blend` file
- **global** bookmarks are saved to a JSON file next to the addon and persist across all `.blend` files

## Notes

1. global bookmarks are stored in `cursor_global_bookmarks.json` next to the addon files
2. the addon mirrors the native 3D cursor panel so you don't need to switch tabs to adjust location or rotation mode

## License

MIT License
