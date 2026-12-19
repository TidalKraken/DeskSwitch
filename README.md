# DeskSwitch

![A GNOME desktop with a centered dock and an ultrawide blue and orange wallpaper](desktop.png)

DeskSwitch saves your GNOME desktop as a named scene so you can try a new dock, theme or extension setup and get back to the one you liked. Keep a minimal layout for presentations and a keyboard-driven setup for work, then pick the one you need from a gallery of screenshots.

[Download DeskSwitch for GNOME](https://github.com/TidalKraken/DeskSwitch/releases/latest)

## Try your first scene

1. Click **Save Scene**, give your current setup a name and optionally add a screenshot.
2. Change your wallpaper or dock settings and save a second scene.
3. Select a preview and click **Restore** to switch back. **Undo Restore** brings back the settings from just before your last switch.

Open **Extensions** on a scene to change its selections or check for missing extensions. Edits take effect when you restore the scene.

## What gets restored

DeskSwitch saves wallpaper paths, appearance preferences, shortcuts, workspace settings and GNOME Shell extension selections. Restoring a scene replaces the entire `/org/gnome/shell/extensions/` dconf subtree. Extensions that store preferences elsewhere may need separate configuration.

Keep themes, extensions and wallpaper files installed. Some changes require a new login. Screenshots are previews only. Open windows and monitor positions are outside the scope of a scene.

Scenes and previews stay in `~/.local/share/deskscenes` by default. Keep this folder private because screenshots and extension preferences can contain sensitive information.

## Install on Ubuntu or Zorin OS

Download the Debian package from the release page and open it in your software installer. Launch **DeskSwitch** from the applications menu.

## Build from source

```sh
sudo apt install dpkg python3-gi gir1.2-gdkpixbuf-2.0
sh build.sh
sudo apt install ./deskswitch_0.7.0-1_all.deb
```

With the dependencies in `control` installed, run `/usr/bin/python3 deskswitch.py` in a GNOME session to launch directly from source.

## Move a scene to another computer

Select a scene and click **Export Layout…**. Save the .deskswitch file, optionally including its screenshot. Copy it to the other computer, open DeskSwitch 0.7 or later and click **Import**. Review missing extensions and give the scene a name. Import creates a separate copy. Click **Restore** when ready.

The archive includes GNOME settings, extension selections and preferences, and available local JPEG or PNG wallpapers up to 32 MiB and 40 megapixels each. Keep both computers on compatible GNOME versions. Install extensions, fonts and themes separately. Settings that refer to other local files may need adjustment.

Files are unencrypted. Extension preferences can include private information or commands. Only restore layouts from trusted sources.
