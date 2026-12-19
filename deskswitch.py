#!/usr/bin/python3
import gi
gi.require_version('Adw','1')
gi.require_version('Gtk','4.0')
from gi.repository import Adw, Gtk, Gio, GLib, Gdk
gi.require_version('Xdp','1.0')
from gi.repository import Xdp, GdkPixbuf
import json, os, subprocess, uuid, datetime, shutil
from pathlib import Path

ROOT = Path(GLib.get_user_data_dir())/'deskscenes'
GROUPS = {
 'desktop.interface':'gtk-theme icon-theme cursor-theme cursor-size color-scheme font-name document-font-name monospace-font-name text-scaling-factor enable-animations show-battery-percentage clock-format clock-show-date',
 'desktop.background':'picture-uri picture-uri-dark picture-options primary-color secondary-color color-shading-type',
 'desktop.wm.preferences':'button-layout num-workspaces workspace-names titlebar-font focus-mode',
 'mutter':'dynamic-workspaces workspaces-only-on-primary edge-tiling',
 'shell':'favorite-apps enabled-extensions disabled-extensions disable-user-extensions',
 'desktop.wm.keybindings':'*','shell.keybindings':'*','mutter.keybindings':'*'
}
EXT='/org/gnome/shell/extensions/'
def settings():
    source=Gio.SettingsSchemaSource.get_default()
    for name,keys in GROUPS.items():
        schema=source.lookup('org.gnome.'+name,True)
        if schema:
            obj=Gio.Settings.new_full(schema,None,None)
            for k in schema.list_keys() if keys=='*' else keys.split():
                if schema.has_key(k):
                    yield name+'/'+k,obj,k

def dconf(*args,data=None):
    p=subprocess.run(['dconf',*args,EXT],text=True,input=data,capture_output=True,timeout=15)
    if p.returncode or p.stderr.strip():
        raise RuntimeError(p.stderr or 'dconf failed')
    return p.stdout

LEGACY='windows@deskswitch.local'

ON='shell/enabled-extensions'
OFF='shell/disabled-extensions'
BLOCK='shell/disable-user-extensions'

def inventory():
    found={}
    for base in [GLib.get_user_data_dir(),*GLib.get_system_data_dirs()]:
        for f in (Path(base)/'gnome-shell/extensions').glob('*/metadata.json'):
            try:
                meta=read(f)
                if meta['uuid']==f.parent.name:
                    found.setdefault(meta['uuid'],str(meta['name']))
            except (OSError,ValueError,KeyError,TypeError): continue
    found.pop(LEGACY,None)
    return found

def defaults():
    mode=os.getenv('GNOME_SHELL_SESSION_MODE') or os.getenv('XDG_CURRENT_DESKTOP','').split(':')[0].lower()
    for base in GLib.get_system_data_dirs():
        f=Path(base)/'gnome-shell/modes'/(Path(mode).name+'.json')
        if f.is_file():
            try: return read(f).get('enabledExtensions',[])
            except (OSError,ValueError): pass
    return []

def ids(scene,key):
    return GLib.Variant.parse(GLib.VariantType.new('as'),scene['values'][key],None,None).unpack()

def states(scene):
    enabled=set(ids(scene,ON))|set(scene.get('defaults',defaults()))
    disabled=set(ids(scene,OFF))
    return {u:u in enabled and u not in disabled for u in (enabled|disabled|set(scene.get('catalog',{})))-{LEGACY}}

def edit(scene,installed,changes,allow):
    on,off=ids(scene,ON),ids(scene,OFF)
    names=scene.setdefault('catalog',{})
    for u,active in changes.items():
        if u in installed: names[u]=installed[u]
        yes,no=(on,off) if active else (off,on)
        if u not in yes: yes.append(u)
        no[:]=[x for x in no if x!=u]
    for key,items in [(ON,on),(OFF,off)]:
        scene['values'][key]=GLib.Variant('as',items).print_(True)
    scene['values'][BLOCK]='false' if allow else 'true'

def capture():
    Gio.bus_get_sync(Gio.BusType.SESSION,None)
    return dict(catalog=inventory(),defaults=defaults(),values={n:o.get_value(k).print_(True) for n,o,k in settings()},
                extensions=dconf('dump'),saved=datetime.datetime.now().strftime('%b %d, %Y · %H:%M'))

def plan(scene):
    current={n:(o,k) for n,o,k in settings()}
    changes=[]
    for n,s in scene['values'].items():
        if n not in current: raise ValueError('Unavailable setting '+n)
        o,k=current[n]
        v=GLib.Variant.parse(o.get_value(k).get_type(),s,None,None)
        if n in (ON,OFF):
            v=GLib.Variant('as',[u for u in v.unpack() if u!=LEGACY])
        if not v.equal(o.get_value(k)):
            if not o.is_writable(k) or not o.props.settings_schema.get_key(k).range_check(v):
                raise ValueError('Cannot apply '+n)
            changes.append((o,k,v))
    return changes

def apply(scene):
    changes=plan(scene)
    if dconf('dump')!=scene['extensions']:
        dconf('reset','-f')
        if scene['extensions']: dconf('load',data=scene['extensions'])
    for o,k,v in changes:
        if not o.set_value(k,v): raise RuntimeError('Failed to set '+k)
    Gio.Settings.sync()

def save(path,data):
    tmp=path.with_suffix('.tmp')
    tmp.write_text(json.dumps(data,indent=2))
    tmp.replace(path)

def read(path): return json.loads(path.read_text())

def button(label,action,style=None):
    b=Gtk.Button(label=label)
    if style: b.add_css_class(style)
    b.connect('clicked',lambda *_:action())
    return b

def screenshots():
    pictures=GLib.get_user_special_dir(GLib.UserDirectory.DIRECTORY_PICTURES)
    return (Path(pictures) if pictures else Path.home()/'Pictures')/'Screenshots'

def image_files():
    try:
        return {p for p in screenshots().glob('*.png') if not p.is_symlink()}
    except OSError: return set()

import tempfile, zipfile, re

WALLS={'desktop.background/picture-uri':'light','desktop.background/picture-uri-dark':'dark'}
LIMIT=32*1024*1024

def picture(data):
    if data.startswith(b'\x89PNG\r\n\x1a\n'): fmt='png'
    elif data.startswith(b'\xff\xd8\xff'): fmt='jpeg'
    else: raise ValueError('Expected a PNG or JPEG image')
    loader=GdkPixbuf.PixbufLoader.new_with_type(fmt)
    large=[]
    def size(obj,w,h):
        if w*h>40000000:
            large.append(True)
            obj.set_size(1,1)
    loader.connect('size-prepared',size)
    loader.write(data)
    loader.close()
    if large or not loader.get_pixbuf(): raise ValueError('Invalid or oversized image')
    return fmt

def bundle(p,preview=True):
    scene=read(p)
    files={}
    skipped=[]
    for key,slot in WALLS.items():
        raw=scene['values'].pop(key,None)
        if not raw: continue
        uri=GLib.Variant.parse(GLib.VariantType.new('s'),raw,None,None).unpack()
        if not uri: continue
        try:
            path=Gio.File.new_for_uri(uri).get_path()
            if not path or not Path(path).is_file(): raise ValueError()
            with open(path,'rb') as f: data=f.read(LIMIT+1)
            if len(data)>LIMIT: raise ValueError()
            picture(data)
            files[slot]=data
        except (OSError,ValueError,GLib.Error): skipped.append(slot)
    if preview and p.with_suffix('.png').exists():
        files['preview.png']=p.with_suffix('.png').read_bytes()
    files['scene.json']=json.dumps(dict(format='DeskSwitch',version=1,scene=scene)).encode()
    if len(files['scene.json'])>8*1024*1024 or any(len(x)>LIMIT for x in files.values()):
        raise ValueError('Scene exceeds export size limits')
    return files,skipped

def write_bundle(path,files):
    with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as f:
        tmp=Path(f.name)
    try:
        with zipfile.ZipFile(tmp,'w') as archive:
            for key,data in files.items(): archive.writestr(key,data)
        tmp.replace(path)
    finally: tmp.unlink(missing_ok=True)

def unpack(path):
    if path.stat().st_size>110*1024*1024: raise ValueError('Layout file is too large')
    with zipfile.ZipFile(path) as z:
        names=z.namelist()
        if ('scene.json' not in names or len(set(names))!=len(names)
            or set(names)-{'scene.json','preview.png','light','dark'}
            or any(x.file_size>LIMIT for x in z.infolist())
            or z.getinfo('scene.json').file_size>8*1024*1024):
            raise ValueError('Invalid DeskSwitch archive')
        doc=json.loads(z.read('scene.json'))
        if doc['format']!='DeskSwitch' or doc['version']!=1: raise ValueError('Unsupported layout version')
        scene=doc['scene']
        files={n:z.read(n) for n in names if n!='scene.json'}
    for n,data in files.items():
        if picture(data)!='png' and n=='preview.png': raise ValueError('Expected PNG preview')
    values=scene['values']
    if not isinstance(scene['name'],str) or not 1<=len(scene['name'].strip())<=70:
        raise ValueError('Invalid scene name')
    if not isinstance(scene['saved'],str) or not isinstance(scene['extensions'],str):
        raise ValueError('Invalid scene metadata')
    if not isinstance(scene.get('defaults',[]),list) or not all(isinstance(x,str) for x in scene.get('defaults',[])):
        raise ValueError('Invalid defaults')
    if not all(isinstance(v,str) for v in scene.get('catalog',{}).values()):
        raise ValueError('Invalid extension catalog')
    if not {ON,OFF,BLOCK}<=values.keys() or values.keys() & WALLS.keys():
        raise ValueError('Invalid scene settings')
    if scene['extensions']:
        config=GLib.KeyFile()
        config.load_from_data(scene['extensions'],len(scene['extensions'].encode()),GLib.KeyFileFlags.NONE)
        for group in config.get_groups()[0]:
            if group!='/' and any(part in ('','.','..') for part in group.split('/')):
                raise ValueError('Invalid extension group')
            for key in config.get_keys(group)[0]:
                if '/' in key: raise ValueError('Invalid extension key')
                GLib.Variant.parse(None,config.get_value(group,key),None,None)
    known={n:o.get_value(k).get_type() for n,o,k in settings()}
    skipped=sorted(values.keys()-known.keys())
    for n in skipped: del values[n]
    for n,value in values.items(): GLib.Variant.parse(known[n],value,None,None)
    states(scene)
    return scene,files,skipped

def install_scene(scene,files):
    p=ROOT/('scene-'+uuid.uuid4().hex+'.json')
    created=[]
    try:
        for key,slot in WALLS.items():
            if slot in files:
                dest=p.with_suffix('.'+slot+'.'+picture(files[slot]))
                created.append(dest)
                dest.write_bytes(files[slot])
                scene['values'][key]=GLib.Variant('s',dest.as_uri()).print_(True)
        if 'preview.png' in files:
            created.append(p.with_suffix('.png'))
            created[-1].write_bytes(files['preview.png'])
        save(p,scene)
    except Exception:
        for f in created: f.unlink(missing_ok=True)
        raise
    return p

class PreviewFrame(Gtk.AspectFrame):
    def do_get_request_mode(self):
        return Gtk.SizeRequestMode.HEIGHT_FOR_WIDTH
    def do_measure(self,orientation,size):
        if orientation==Gtk.Orientation.HORIZONTAL: return 0,0,-1,-1
        height=max(1,round(size*9/16))
        return height,height,-1,-1

class App(Adw.Application):
    win=None
    def do_activate(self):
        if self.win: return self.win.present()
        ROOT.mkdir(parents=True,exist_ok=True,mode=0o700)
        self.win=Adw.ApplicationWindow(application=self,title='DeskSwitch',default_width=840,default_height=600)
        GLib.set_application_name('DeskSwitch')
        self.win.set_icon_name(self.get_application_id())
        css=Gtk.CssProvider()
        css.load_from_data(b'button.gallery-tile { padding: 0; border-radius: 12px; } button.gallery-tile:hover > box { box-shadow: 0 0 0 2px @accent_color; }')
        Gtk.StyleContext.add_provider_for_display(self.win.get_display(),css,Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        self.toast=Adw.ToastOverlay()
        self.win.set_content(self.toast)
        box=Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.toast.set_child(box)
        bar=Adw.HeaderBar()
        bar.pack_end(button('Save Scene',self.create,'suggested-action'))
        bar.pack_end(button("Import",self.transfer))
        self.undo=button('Undo Restore',lambda:self.confirm(ROOT/'backup.json'))
        bar.pack_start(self.undo)
        box.append(bar)
        self.body=Adw.Bin(vexpand=True)
        box.append(self.body)
        self.refresh()
        self.win.present()
    def say(self,msg): self.toast.add_toast(Adw.Toast(title=str(msg)))
    def preview(self,p,large=False):
        pic=p.with_suffix('.png')
        if pic.exists():
            cover=Gtk.Picture.new_for_filename(str(pic))
            cover.set_content_fit(Gtk.ContentFit.CONTAIN if large else Gtk.ContentFit.COVER)
        else:
            cover=Gtk.Image(icon_name='video-display-symbolic',pixel_size=48)
            cover.add_css_class('dim-label')
        return PreviewFrame(ratio=16/9,obey_child=False,child=cover)

    def expand(self,p,name,date,tile):
        stack=self.body.get_child()
        old=stack.get_child_by_name('detail')
        if old: stack.remove(old)
        pane=Gtk.Box(orientation=Gtk.Orientation.VERTICAL,spacing=12,margin_top=14,margin_bottom=20,margin_start=20,margin_end=20)
        def back():
            stack.set_visible_child_name('gallery')
            tile.grab_focus()
        close=button('‹  All scenes',back,'flat')
        close.set_halign(Gtk.Align.START)
        pane.append(close)
        card=Gtk.Box(orientation=Gtk.Orientation.VERTICAL,overflow=Gtk.Overflow.HIDDEN)
        card.add_css_class('card')
        pane.append(card)
        card.append(self.preview(p,True))
        info=Gtk.Box(orientation=Gtk.Orientation.VERTICAL,spacing=6,margin_top=14,margin_bottom=14,margin_start=16,margin_end=16)
        card.append(info)
        for text,style in [(name,'title-2'),(date,'dim-label')]:
            label=Gtk.Label(label=text,xalign=0,wrap=True,wrap_mode=2)
            label.add_css_class(style)
            info.append(label)
        row=Gtk.Box(spacing=8,margin_top=8)
        restore=button('Restore',lambda:self.confirm(p),'suggested-action')
        restore.set_hexpand(True)
        row.append(restore)
        for icon,tip,action in [('camera-photo-symbolic','Capture or import a preview',self.preview_options),
                                ('user-trash-symbolic','Delete scene',self.delete)]:
            b=button('',lambda action=action:action(p),'flat')
            b.set_icon_name(icon)
            b.set_tooltip_text(tip)
            row.append(b)
        info.append(button('Extensions',lambda:self.manage(p)))
        info.append(button("Export Layout…",lambda:self.transfer(p)))
        info.append(row)
        view=Gtk.ScrolledWindow(child=Adw.Clamp(child=pane,maximum_size=740,valign=Gtk.Align.START),hscrollbar_policy=Gtk.PolicyType.NEVER)
        keys=Gtk.EventControllerKey()
        keys.connect('key-pressed',lambda _,key,*args: (back() or True) if key==Gdk.KEY_Escape else False)
        view.add_controller(keys)
        stack.add_named(view,'detail')
        stack.set_visible_child(view)
        close.grab_focus()

    def refresh(self):
        self.undo.set_visible((ROOT/'backup.json').exists())
        tiles=[]
        for p in sorted(ROOT.glob('scene-*.json'),key=lambda x:-x.stat().st_mtime):
            try:
                s=read(p)
                name,date=s['name'],s['saved']
            except Exception: continue
            card=Gtk.Box(orientation=Gtk.Orientation.VERTICAL,overflow=Gtk.Overflow.HIDDEN)
            card.add_css_class('card')
            card.append(self.preview(p))
            label=Gtk.Label(label=name,xalign=0,ellipsize=3,max_width_chars=12,
                            margin_top=11,margin_bottom=11,margin_start=12,margin_end=12)
            label.add_css_class('heading')
            card.append(label)
            tile=Gtk.Button(child=card,tooltip_text=name+' · '+date,hexpand=True)
            tile.add_css_class('flat')
            tile.add_css_class('gallery-tile')
            tile.connect('clicked',lambda b,p=p,name=name,date=date:self.expand(p,name,date,b))
            tiles.append(tile)
        if tiles:
            grid=Gtk.Grid(column_homogeneous=True,column_spacing=14,row_spacing=14,
                          valign=Gtk.Align.START,margin_start=18,margin_end=18,margin_top=18,margin_bottom=18)
            scroll=Gtk.ScrolledWindow(child=grid,hscrollbar_policy=Gtk.PolicyType.NEVER)
            stack=Gtk.Stack(transition_type=Gtk.StackTransitionType.CROSSFADE,transition_duration=160)
            stack.add_named(scroll,'gallery')
            columns=0
            def layout(adj,*args):
                nonlocal columns
                width=int(adj.get_page_size()) or self.win.get_width() or 840
                n=len(tiles)
                target=1 if n==1 else 2 if n<=4 else 3 if n<=9 else 4 if n<=16 else 5 if n<=25 else 6
                cols=max(1,min(target,(width-22)//164))
                if cols==columns: return
                columns=cols
                for i,tile in enumerate(tiles):
                    if tile.get_parent(): grid.remove(tile)
                    grid.attach(tile,i%cols,i//cols,1,1)
            adj=scroll.get_hadjustment()
            adj.connect('notify::page-size',layout)
            layout(adj)
            self.body.set_child(stack)
        else:
            page=Adw.StatusPage(icon_name='preferences-desktop-wallpaper-symbolic',title='Your desktop, saved',
                description='Capture your wallpaper, dock, shortcuts and GNOME extensions together.')
            b=button('Save Current Scene',self.create,'suggested-action')
            b.set_halign(Gtk.Align.CENTER)
            b.add_css_class('pill')
            page.set_child(b)
            self.body.set_child(page)
    def dialog(self,title,body,label,fn,extra=None):
        d=Adw.MessageDialog(transient_for=self.win,heading=title,body=body)
        if extra: d.set_extra_child(extra)
        d.add_response('cancel','Cancel')
        d.add_response('ok',label)
        d.set_default_response('ok')
        d.set_response_appearance('ok',Adw.ResponseAppearance.DESTRUCTIVE if label=='Delete' else Adw.ResponseAppearance.SUGGESTED)
        def respond(_,r):
            if r=='ok':
                try: fn()
                except Exception as e: self.say(e)
        d.connect('response',respond)
        d.present()
        return d
    def delete(self,p):
        def remove():
            p.unlink()
            p.with_suffix('.png').unlink(missing_ok=True)
            self.refresh()
        self.dialog('Delete scene?',read(p)['name'],'Delete',remove)
    def create(self):
        box=Gtk.Box(orientation=Gtk.Orientation.VERTICAL,spacing=12)
        entry=Gtk.Entry(placeholder_text='Scene name',max_length=70,activates_default=True)
        check=Gtk.CheckButton(label='Take a screenshot for the preview',active=True)
        box.append(entry)
        box.append(check)
        def start():
            data=capture()
            data['name']=entry.get_text().strip()
            p=ROOT/('scene-'+uuid.uuid4().hex+'.json')
            save(p,data)
            self.refresh()
            if check.get_active(): self.screenshot(p)
            else: self.say('Scene saved')
        d=self.dialog('Save current scene','Screenshots may include private content.','Save',start,box)
        entry.connect('changed',lambda e:d.set_response_enabled('ok',bool(e.get_text().strip())))
        d.set_response_enabled('ok',False)
        entry.grab_focus()
    def preview_options(self,p):
        d=Adw.MessageDialog(transient_for=self.win,heading='Scene preview',
            body='Replace only the preview image. Capture the current desktop or choose a saved screenshot.')
        for key,label in [('cancel','Cancel'),('file','Choose Image…'),('capture','Take Screenshot')]:
            d.add_response(key,label)
        def respond(_,key):
            if key=='capture': self.screenshot(p)
            elif key=='file': self.choose(p)
        d.connect('response',respond)
        d.present()
    def choose(self,p,preferred=None):
        chooser=Gtk.FileChooserDialog(title='Choose scene preview',transient_for=self.win,modal=True,action=Gtk.FileChooserAction.OPEN)
        chooser.add_buttons('Cancel',Gtk.ResponseType.CANCEL,'Use Preview',Gtk.ResponseType.ACCEPT)
        chooser.set_default_response(Gtk.ResponseType.ACCEPT)
        self.chooser=chooser
        images=Gtk.FileFilter()
        images.add_pixbuf_formats()
        chooser.add_filter(images)
        folder=screenshots()
        def picked(dialog,response):
            if response==Gtk.ResponseType.ACCEPT:
                try: self.store_preview(p,dialog.get_file().get_uri())
                except Exception as e: self.say(str(e))
            dialog.destroy()
        chooser.connect('response',picked)
        chooser.present()
        def locate():
            if chooser.get_visible():
                if preferred and preferred.is_file():
                    chooser.set_file(Gio.File.new_for_path(str(preferred)))
                elif folder.is_dir():
                    chooser.set_current_folder(Gio.File.new_for_path(str(folder)))
            return False
        GLib.idle_add(locate)
    def store_preview(self,p,uri):
        stream=Gio.File.new_for_uri(uri).read(None)
        try:
            image=GdkPixbuf.Pixbuf.new_from_stream_at_scale(stream,1280,720,True,None)
        finally: stream.close(None)
        if not p.exists(): raise ValueError('Scene no longer exists')
        tmp=p.with_suffix('.preview.tmp')
        try:
            image.savev(str(tmp),'png',[],[])
            tmp.replace(p.with_suffix('.png'))
        finally: tmp.unlink(missing_ok=True)
        self.refresh()
        self.say('Preview saved')
    def screenshot(self,p):
        self.hold()
        self.win.hide()
        cancel=Gio.Cancellable()
        before=set()
        def timeout():
            cancel.cancel()
            return False
        timer=GLib.timeout_add_seconds(120,timeout)
        def finish(uri=None,cancelled=False):
            if not cancel.is_cancelled(): GLib.source_remove(timer)
            self.win.present()
            self.release()
            if cancelled: return
            def pick():
                new=image_files()-before
                preferred=next(iter(new)) if len(new)==1 else None
                if uri:
                    source=Gio.File.new_for_uri(uri)
                    path=source.get_path()
                    if path and Path(path).parent==screenshots():
                        preferred=Path(path)
                    elif not new:
                        try:
                            screenshots().mkdir(parents=True,exist_ok=True)
                            dest=screenshots()/('DeskSwitch-'+uuid.uuid4().hex[:10]+'.png')
                            source.copy(Gio.File.new_for_path(str(dest)),Gio.FileCopyFlags.NONE,None,None)
                            preferred=dest
                        except (GLib.Error,OSError): pass
                self.choose(p,preferred)
                return False
            GLib.timeout_add(350,pick)
        def response(portal,result,*unused):
            try: uri=portal.take_screenshot_finish(result)
            except GLib.Error as e:
                finish(cancelled=cancel.is_cancelled() or e.matches(Gio.io_error_quark(),Gio.IOErrorEnum.CANCELLED))
                return
            finish(uri)
        def request():
            nonlocal before
            before=image_files()
            try:
                self.portal=Xdp.Portal.new()
                self.portal.take_screenshot(None,Xdp.ScreenshotFlags.INTERACTIVE,cancel,response,None)
            except GLib.Error: finish()
            return False
        GLib.timeout_add(650,request)
    def transfer(self,p=None):
        exporting=p is not None
        chooser=Gtk.FileChooserNative.new('Export scene' if exporting else 'Import scene',self.win,
            Gtk.FileChooserAction.SAVE if exporting else Gtk.FileChooserAction.OPEN,
            'Export' if exporting else 'Import','Cancel')
        self.transfer_dialog=chooser
        filt=Gtk.FileFilter()
        filt.set_name('DeskSwitch layouts')
        filt.add_pattern('*.deskswitch')
        chooser.add_filter(filt)
        if exporting:
            name=re.sub(r'[^\w -]','_',read(p)['name'])
            chooser.set_current_name(name+'.deskswitch')
        def picked(dialog,response):
            try:
                if response!=Gtk.ResponseType.ACCEPT: return
                local=dialog.get_file().get_path()
                if not local: raise ValueError('Choose a local folder')
                path=Path(local)
                if exporting:
                    if path.suffix!='.deskswitch':
                        path=path.with_name(path.name+'.deskswitch')
                        if path.exists(): raise ValueError('That layout already exists. Choose another name.')
                    files,skipped=bundle(p)
                    check=Gtk.CheckButton(label='Include screenshot preview',active=False)
                    warning='Extension preferences can contain private data. Share this file only with people you trust.'
                    if skipped: warning+=' Skipped unavailable or unsupported wallpaper: '+', '.join(skipped)+'.'
                    def export():
                        if not check.get_active(): files.pop('preview.png',None)
                        write_bundle(path,files)
                        self.say('Exported '+path.name)
                    self.dialog('Export layout?',warning,'Export',export,check if 'preview.png' in files else None)
                else:
                    scene,files,skipped=unpack(path)
                    missing=[u for u,on in states(scene).items() if on and u not in inventory_cache]
                    message='Only import files you trust. This adds a new scene without changing the desktop.'
                    if missing: message+='\n\nMissing extensions: '+', '.join(missing[:6])
                    if skipped: message+=f'\nSkipped {len(skipped)} unavailable settings.'
                    entry=Gtk.Entry(text=scene['name'],max_length=70)
                    def commit():
                        if not entry.get_text().strip(): raise ValueError('Enter a name')
                        scene['name']=entry.get_text().strip()
                        install_scene(scene,files)
                        self.refresh()
                        self.say('Scene imported')
                    self.dialog('Import layout?',message,'Import',commit,entry)
            except Exception as e: self.say('Layout error: '+str(e)[:160])
            finally: dialog.destroy()
        inventory_cache=inventory() if not exporting else {}
        chooser.connect('response',picked)
        chooser.show()
    def manage(self,p):
        scene=read(p)
        installed=inventory()
        saved=states(scene)
        names={**scene.get('catalog',{}),**installed}
        missing=set(saved)-installed.keys()
        win=Adw.Window(transient_for=self.win,modal=True,title='Extensions',default_width=520,default_height=610)
        box=Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        win.set_content(box)
        bar=Adw.HeaderBar(show_end_title_buttons=False,show_start_title_buttons=False)
        bar.set_title_widget(Adw.WindowTitle(title='Extensions',subtitle=scene['name']))
        bar.pack_start(button('Cancel',win.close))
        box.append(bar)
        body=Gtk.Box(orientation=Gtk.Orientation.VERTICAL,spacing=12,margin_start=18,margin_end=18,margin_top=16,margin_bottom=16)
        box.append(body)
        master=Adw.SwitchRow(title='Allow user extensions',active=scene['values'][BLOCK]=='false')
        group=Adw.PreferencesGroup()
        group.add(master)
        body.append(group)
        summary=Gtk.Label(xalign=0,wrap=True)
        body.append(summary)
        search=Gtk.SearchEntry(placeholder_text='Search by name or UUID')
        body.append(search)
        scroll=Gtk.ScrolledWindow(vexpand=True,hscrollbar_policy=Gtk.PolicyType.NEVER)
        box.append(scroll)
        rows=Gtk.Box(orientation=Gtk.Orientation.VERTICAL,spacing=16,margin_start=18,margin_end=18,margin_bottom=18)
        scroll.set_child(rows)
        switches={}
        sections=[]
        for title,items in [('Missing on this computer',missing),('Installed',installed)]:
            if not items: continue
            section=Adw.PreferencesGroup(title=title)
            rows.append(section)
            members=[]
            sections.append((section,members))
            for u in sorted(items,key=lambda x:names.get(x,x).casefold()):
                name=names.get(u,u)
                row=Adw.SwitchRow(title=name,subtitle=u if name!=u else '',use_markup=False,
                                  active=saved.get(u,False))
                section.add(row)
                members.append(u)
                switches[u]=row
        def update(*args):
            n=sum(r.get_active() for r in switches.values())
            summary.set_text(f'{n} selected · {len(missing)} missing\n'+
                ('Changes apply when you restore this scene.' if master.get_active() else
                 'User extensions are paused. Your selections are retained.'))
        def filter_rows(*args):
            query=search.get_text().strip().casefold()
            for section,members in sections:
                for u in members:
                    switches[u].set_visible(query in (names.get(u,'')+' '+u).casefold())
                section.set_visible(any(switches[u].get_visible() for u in members))
        search.connect('search-changed',filter_rows)
        for r in [master,*switches.values()]: r.connect('notify::active',update)
        update()
        def commit():
            try:
                changes={u:r.get_active() for u,r in switches.items() if r.get_active()!=saved.get(u,False)}
                edit(scene,installed,changes,master.get_active())
                save(p,scene)
            except Exception as e: return self.say(str(e))
            win.close()
            self.say('Extension settings saved to this scene')
        bar.pack_end(button('Save',commit,'suggested-action'))
        win.present()
    def confirm(self,p):
        target=read(p)
        installed=inventory()
        missing=sorted(u for u,on in states(target).items() if on and u not in installed)
        warning=''
        if missing:
            names=target.get('catalog',{})
            warning='Missing selections: '+', '.join(names.get(u,u) for u in missing[:5])
            if len(missing)>5: warning+=f' and {len(missing)-5} more'
            warning+='\n\n'
        def restore():
            plan(target)
            old=capture()
            old['name']='Previous desktop'
            save(ROOT/'backup.json',old)
            self.undo.set_visible(True)
            try: apply(target)
            except Exception as e:
                try: apply(old)
                except Exception as recovery: raise RuntimeError('Recovery failed. Keep backup.json. '+str(recovery))
                raise RuntimeError('Rolled back. '+str(e))
            self.say('Settings applied. Some extensions may need a new login.')
        self.dialog('Restore '+target['name']+'?',
            warning+'This replaces desktop settings, shortcuts and all settings under GNOME Shell extensions. Missing themes and extensions won’t be installed. Your current settings will replace the undo backup.',
            'Restore',restore)

if __name__=='__main__':
    os.umask(0o077)
    App(application_id='io.github.deskswitch.Local').run()
