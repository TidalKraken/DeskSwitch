#!/bin/sh
set -eu
cd "$(dirname "$0")"
stage=$(mktemp -d)
trap 'rm -rf "$stage"' EXIT
id=io.github.deskswitch.Local
install -Dm644 control "$stage/DEBIAN/control"
install -Dm755 deskswitch.py "$stage/usr/bin/deskswitch"
install -Dm644 README.md "$stage/usr/share/doc/deskswitch/README.md"
install -Dm644 "$id.desktop" "$stage/usr/share/applications/$id.desktop"
install -Dm644 "$id.metainfo.xml" "$stage/usr/share/metainfo/$id.metainfo.xml"
/usr/bin/python3 - "$stage" <<'PY'
import gi,sys
gi.require_version('GdkPixbuf','2.0')
from gi.repository import GdkPixbuf as G
from pathlib import Path
icon=G.Pixbuf.new_from_file('icon.png')
for n in (32,48,64,128,256,512):
    d=Path(sys.argv[1])/f'usr/share/icons/hicolor/{n}x{n}/apps'
    d.mkdir(parents=True,exist_ok=True)
    icon.scale_simple(n,n,G.InterpType.HYPER).savev(str(d/'io.github.deskswitch.Local.png'),'png',[],[])
PY
dpkg-deb --root-owner-group --build "$stage" .
