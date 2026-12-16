# DeskSwitch

Launch DeskSwitch from the application menu or run deskswitch in your GNOME session. Requires system Python 3 with PyGObject, GTK 4.8+, libadwaita 1.4+, dconf-cli and a screenshot portal for previews.

Save your starting scene first. Change a desktop preference, save another scene, then restore the first. Undo Restore keeps one previous configuration.

Scenes live in ~/.local/share/deskscenes by default. Keep them private. Screenshots and extension preferences can contain sensitive information. The screenshot portal may keep its own copy.

Restore replaces the entire /org/gnome/shell/extensions/ dconf subtree. Extension preferences stored elsewhere are outside its scope. Themes, wallpaper files and extensions must remain installed. Open windows and monitor positions are excluded. Some changes need a new login.

The old data folder is retained for compatibility. Use the camera button to update a preview without overwriting settings. Screenshots are gallery previews only.
Open Extensions on a scene to search and change selections. Save updates only the scene. Restore applies the changes. Missing extensions must be installed separately.
Select a tile to expand the scene and access its controls. Click All scenes or press Escape to return to the gallery.
After capture, the preview picker opens in Pictures/Screenshots. Press Enter to use the selected image or choose another. No window helper is required.

## Build and install on Ubuntu or Zorin OS

```sh
sudo apt install dpkg python3-gi gir1.2-gdkpixbuf-2.0
sh build.sh
sudo apt install ./deskswitch_0.6.0-1_all.deb
```

To run from source with the runtime dependencies listed in `control`, use `/usr/bin/python3 deskswitch.py`.
