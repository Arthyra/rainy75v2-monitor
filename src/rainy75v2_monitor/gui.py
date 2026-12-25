"""Rainy75 V2 desktop monitor: safe idle launch, optional explicit V3 live mode."""
from __future__ import annotations
import argparse
import importlib.util
import queue
import sys
import time
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
from pathlib import Path

from .gui_controller import Controller, Settings, State, ALL_GROUPS, load_settings, save_settings
from .snapshot import SystemSnapshot
from .gui_mode import ModeCoordinator, HostSession, load_verification_file

BG="#e8f2f8"
INK="#163b58"
MUTED="#54758c"
PANEL="#f8fcff"
BLUE="#247fae"
DARK="#16364a"

class App:
    def __init__(self,root,controller=None,config=None):
        self.root=root;self.config=config
        self.controller=controller or Controller(load_settings(config))
        self.modes=ModeCoordinator()
        self.root.title("Rainy75 V2 Monitor")
        self.root.geometry("560x490")
        self.root.minsize(520,450)
        self.root.configure(bg=BG)
        self.root.protocol("WM_DELETE_WINDOW",self._on_close)
        self.tray=None;self.tray_events=queue.Queue()
        self.tray_ready=False;self.want_hide=False;self.tray_deadline=None
        self.quit_requested=False
        self._image=None
        self._rendered_key=None
        self._native_frame=None
        self._native_frame_key=None
        self._style()
        self._layout()
        self._refresh()
        self.root.after(100,self._tick)

    def _style(self):
        style=ttk.Style(self.root)
        style.theme_use("clam")
        style.configure("TButton",font=("Segoe UI",10),padding=(12,8),background="#dcecf5",foreground=INK,borderwidth=0,relief="flat")
        style.map("TButton",background=[("active","#c8e2f0"),("disabled","#edf3f6")],foreground=[("disabled","#92a8b6")])
        style.configure("Primary.TButton",background=BLUE,foreground="white",font=("Segoe UI",10,"bold"))
        style.map("Primary.TButton",background=[("active","#216e96"),("disabled","#c1d5e1")],foreground=[("disabled","#607e91")])
        style.configure("TCheckbutton",background=BG,foreground=INK)
        style.configure("TLabel",background=BG,foreground=INK)
        style.configure("TEntry",padding=6)
        style.configure("TCombobox",padding=5)

    def _label(self,parent,text,*,size=10,weight="normal",fg=INK,bg=BG,**kw):
        return tk.Label(parent,text=text,font=("Segoe UI",size,weight),fg=fg,bg=bg,anchor="w",**kw)

    def _layout(self):
        # Controls first. The panel mock is an optional tab, not the app's main face.
        header=tk.Frame(self.root,bg=BG)
        header.pack(fill="x",padx=22,pady=(18,12))
        title=tk.Frame(header,bg=BG);title.pack(side="left")
        self._label(title,"Rainy75 V2",size=21,weight="bold").pack(anchor="w")
        self._label(title,"Screen control center",size=10,fg=MUTED).pack(anchor="w")
        ttk.Button(header,text="Settings",command=self._settings).pack(side="right")
        tabs=ttk.Notebook(self.root)
        tabs.pack(fill="both",expand=True,padx=20,pady=(0,8))
        control=tk.Frame(tabs,bg=PANEL);preview=tk.Frame(tabs,bg=PANEL)
        tabs.add(control,text="Control");tabs.add(preview,text="Preview")
        self.tabs=tabs;self.preview_tab=preview
        tabs.bind("<<NotebookTabChanged>>",lambda e:self._draw_preview())
        content=tk.Frame(control,bg=PANEL);content.pack(fill="both",expand=True,padx=20,pady=20)
        self.state_badge=self._label(content,"Keyboard not checked",size=16,weight="bold",fg=BLUE,bg=PANEL)
        self.state_badge.pack(anchor="w",pady=(0,7))
        self.state_detail=self._label(content,"",fg=MUTED,bg=PANEL,wraplength=450,justify="left")
        self.state_detail.pack(anchor="w",fill="x",pady=(0,18))
        row=tk.Frame(content,bg=PANEL);row.pack(fill="x")
        self.live_button=ttk.Button(row,text="Start monitor…",style="Primary.TButton",command=self._live)
        self.live_button.pack(side="left",fill="x",expand=True)
        self.v4_button=ttk.Button(row,text="V4 / BongoCat",command=self._v4_readiness)
        self.v4_button.pack(side="left",padx=(8,0))
        self.stop_button=ttk.Button(row,text="Stop",command=self._stop)
        self.stop_button.pack(side="left",padx=(8,0))
        self._label(content,"Verified V3 USB only · 5 second updates",fg=MUTED,bg=PANEL).pack(anchor="w",pady=(6,12))
        ttk.Separator(content).pack(fill="x",pady=(4,14))
        self._label(content,"Keyboard pages",size=12,weight="bold",bg=PANEL).pack(anchor="w")
        self.native_hint=self._label(content,"",fg=MUTED,bg=PANEL,wraplength=450,justify="left")
        self.native_hint.pack(anchor="w",fill="x",pady=(5,12))
        self.cat_hint=self._label(content,"",fg=MUTED,bg=PANEL,wraplength=450,justify="left")
        self.cat_hint.pack(anchor="w",fill="x")
        p=tk.Frame(preview,bg=PANEL);p.pack(fill="both",expand=True,padx=18,pady=14)
        self.preview_caption=self._label(p,"Preview only · no device access",fg=MUTED,bg=PANEL)
        self.preview_caption.pack(anchor="w")
        self.canvas=tk.Canvas(p,bg=DARK,highlightthickness=0,width=320,height=172)
        self.canvas.pack(fill="both",expand=True,pady=(10,8))
        self.canvas.bind("<Configure>",lambda e:self._draw_preview())
        actions=tk.Frame(p,bg=PANEL);actions.pack(fill="x")
        self.preview_button=ttk.Button(actions,text="Preview PC data",command=self._preview)
        self.preview_button.pack(side="left")
        self.demo_button=ttk.Button(actions,text="Sample demo",command=self._demo)
        self.demo_button.pack(side="left",padx=8)
        ttk.Button(actions,text="Stop",command=self._stop).pack(side="right")
        self.layout_label=self._label(p,"",fg=MUTED,bg=PANEL,wraplength=450)
        self.layout_label.pack(anchor="w",pady=(8,0))
        self.owner_demo_button=ttk.Button(p,text="V4 owner demo (offline)",command=self._owner_demo)
        self.owner_demo_button.pack(anchor="e",pady=(6,0))
        footer=tk.Frame(self.root,bg=BG);footer.pack(fill="x",padx=20,pady=(0,12))
        self.footer=self._label(footer,"",fg=MUTED,size=9)
        self.footer.pack(side="left")
        ttk.Button(footer,text="Quit",command=self._quit).pack(side="right")
        self.tray_button=ttk.Button(footer,text="Hide to tray",command=self._hide)
        self.tray_button.pack(side="right",padx=6)

    def _draw_preview(self):
        if self.tabs.select()!=str(self.preview_tab):return
        from PIL import Image,ImageTk
        from .renderer import render_frame
        from .pet_state import evaluate_pet_mood
        c=self.controller
        key=(c.revision,c.sample_kind,c.settings.candidate_layout)
        if self._native_frame_key!=key or self._native_frame is None:
            snap=c.snapshot or SystemSnapshot(source="none")
            if c.sample_kind=="v3":
                self._native_frame=render_frame(snap,evaluate_pet_mood(snap),theme="iceblue",history=c.history)
            else:
                from .minimal_preview import render_minimal
                self._native_frame=render_minimal(snap,layout=c.settings.candidate_layout)
            self._native_frame_key=key
        frame=self._native_frame
        width=max(1,self.canvas.winfo_width());height=max(1,self.canvas.winfo_height())
        ratio=min(width/320,height/172)
        ratio=min(ratio,2.0)
        im=frame.resize((max(1,int(320*ratio)),max(1,int(172*ratio))),Image.Resampling.NEAREST)
        self._image=ImageTk.PhotoImage(im)
        self.canvas.delete("all");self.canvas.create_image(width//2,height//2,image=self._image)

    def _refresh(self):
        c=self.controller
        modes=self.modes.present(c,quitting=self.quit_requested)
        self.state_badge.config(text=modes.title,fg=BLUE if self.modes.host not in (HostSession.UNKNOWN,HostSession.STOPPING) else "#a26024")
        self.state_detail.config(text=modes.explanation)
        self.native_hint.config(text=modes.native_hint)
        self.cat_hint.config(text=modes.cat_hint)
        source=c.snapshot.source if c.snapshot else "none"
        if c.state==State.DEMO:caption="Synthetic demo · not your keyboard or PC"
        elif c.state==State.STREAMING:caption=f"Monitor sample · {source}"
        elif c.state==State.PREVIEW:caption=f"PC preview · {source}"
        elif c.snapshot is not None:caption=f"Last sample · {source} (not current)"
        else:caption="Preview only · unknown sensor readings"
        self.preview_caption.config(text=caption)
        self.layout_label.config(text=("320 × 172 · V3 monitor layout" if c.sample_kind=="v3" else f"320 × 172 · Offline V4 preview {c.settings.candidate_layout}"))
        busy=c.busy or self.quit_requested
        for b in (self.preview_button,self.demo_button,self.owner_demo_button):
            b.config(state="disabled" if busy else "normal")
        self.v4_button.config(state="disabled" if busy else "normal")
        self.live_button.config(text=modes.start_text,state="normal" if modes.start_enabled else "disabled")
        self.stop_button.config(text=modes.stop_text,state="normal" if modes.stop_enabled else "disabled")
        self.tray_button.config(state="normal" if sys.platform=="win32" and importlib.util.find_spec("pystray") is not None else "disabled")
        self.footer.config(text="No automatic takeover")
        key=(c.state,c.revision,c.sequence)
        if key!=self._rendered_key:
            self._rendered_key=key;self._draw_preview()

    def _tick(self):
        self.controller.poll()
        while True:
            try:event=self.tray_events.get_nowait()
            except queue.Empty:break
            if event=="ready" and self.tray is not None:
                self.tray_deadline=None;self.tray_ready=True
                if self.want_hide and not self.quit_requested:self.root.withdraw()
            elif event=="show":self.want_hide=False;self.root.deiconify();self.root.lift()
            elif event=="quit":self._quit()
        if self.tray_deadline is not None and time.monotonic()>=self.tray_deadline:
            self.tray_deadline=None;self.want_hide=False
            try:
                if self.tray is not None:self.tray.stop()
            except Exception:pass
            self.tray=None;self.tray_ready=False
            if not self.quit_requested:messagebox.showerror("Tray","Tray did not become ready; window remains visible.",parent=self.root)
        if self.quit_requested and not self.controller.busy:
            try:
                if self.tray is not None:self.tray.stop()
            except Exception:pass
            finally:self.root.destroy()
            return
        self._refresh()
        self.root.after(100,self._tick)

    def _preview(self):
        try:self.controller.start_preview();self._refresh()
        except Exception as e:messagebox.showerror("Preview",str(e),parent=self.root)

    def _demo(self):
        try:self.controller.start_demo();self._refresh()
        except Exception as e:messagebox.showerror("Demo",str(e),parent=self.root)

    def _v4_readiness(self):
        """Inspect one user-selected commissioning record. Never dispatch a device action."""
        from .v457_readiness import (CAT_REQUIREMENTS, LIVE_BLOCKED, NO_RECORD, inspect_program_result,
                                     default_asset_directory, inspect_assets, asset_summary)
        if self.controller.busy or self.quit_requested:
            return
        window=tk.Toplevel(self.root)
        window.title("BongoCat / V4 setup")
        window.transient(self.root)
        window.grab_set()
        body=ttk.Frame(window,padding=18)
        body.pack(fill="both",expand=True)
        def label(text,**kwargs):
            w=ttk.Label(body,text=text,wraplength=420,justify="left",**kwargs)
            w.pack(anchor="w",fill="x",pady=(0,8))
            return w
        label("V4 / BongoCat",font=("Segoe UI",15,"bold"))
        label(CAT_REQUIREMENTS)
        ttk.Separator(body).pack(fill="x",pady=(0,10))
        files=label("Local artwork has not been checked.")
        def check_files(choose=False):
            folder=None if choose else default_asset_directory()
            if folder is None or choose:
                picked=filedialog.askdirectory(parent=window,title="Folder containing CAT.BIN and S1.GIF")
                if not picked:return
                folder=Path(picked)
            files.config(text=asset_summary(inspect_assets(folder)))
        actions=ttk.Frame(body)
        actions.pack(fill="x",pady=(0,10))
        ttk.Button(actions,text="Check local artwork",command=check_files).pack(side="left")
        ttk.Button(actions,text="Choose folder...",command=lambda:check_files(True)).pack(side="left",padx=(8,0))
        status=label(NO_RECORD)
        def inspect():
            chosen=filedialog.askopenfilename(parent=window,title="Select the private V4 program result",
                filetypes=(("4D58 program result","*-4D58-program-result.private.json"),("4D57 program result","*-4D57-program-result.private.json"),("JSON file","*.json")))
            if not chosen:return
            try: status.config(text=inspect_program_result(chosen))
            except (ValueError, OSError, OverflowError, RecursionError):
                status.config(text="Not a matching complete V4 program result. No device was opened.")
        ttk.Button(body,text="Inspect program record (offline)",command=inspect).pack(anchor="w")
        label("Screen free space: not measured. The separate 4D58 candidate adds a read-only FAT query; actual capacity and cluster size remain unknown until that image is accepted on the keyboard.")
        label(LIVE_BLOCKED)
        ttk.Button(body,text="Close",command=window.destroy).pack(anchor="e")
        return window

    def _owner_demo(self):
        # Offline-only presentation: never routes to the live controller.
        if self.controller.busy:return
        from .monitor_transport_v4_mock import demo
        result=demo("fn",3)
        rows=[row["title"] for row in result["rows"]]
        messagebox.showinfo("V4 owner demo – OFFLINE ONLY", "Synthetic sequence (no hardware accessed):\n\n"+"\n→ ".join(rows)+"\n\nSimulated Fn exits monitor without automatic takeover.",parent=self.root)

    def _stop(self):
        self.controller.stop();self._refresh()

    def _live(self):
        from .v3_runtime import InstallAssertion,ASSERTION
        window=tk.Toplevel(self.root);window.title("Explicit V3 verification");window.configure(bg=BG)
        window.transient(self.root);window.grab_set()
        body=tk.Frame(window,bg=BG);body.pack(padx=18,pady=16)
        self._label(body,"Only independently verified V3 IPS / main 0.89",size=13,weight="bold").grid(row=0,column=0,columnspan=2,sticky="w")
        self._label(body,"No firmware probe can prove installation. Do not use this on stock or V4.",fg=MUTED,wraplength=500,justify="left").grid(row=1,column=0,columnspan=2,sticky="w",pady=(4,12))
        fields={}
        for i,(key,text) in enumerate((("path","Exact wired HID path"),("serial","Serial"),("image","Installed V3 SHA-256"),("main","Original main SHA-256"),("ref","Independent verification reference")),2):
            self._label(body,text).grid(row=i,column=0,sticky="w",padx=(0,8),pady=4)
            var=tk.StringVar(window);fields[key]=var
            ttk.Entry(body,textvariable=var,width=57).grid(row=i,column=1,sticky="ew")
        self._label(body,"Expected V3 hash is documented in the project; enter your own verified value.",fg=MUTED,wraplength=500).grid(row=7,columnspan=2,sticky="w",pady=4)
        method=tk.StringVar(window,value="full-image-readback")
        ttk.Combobox(body,textvariable=method,state="readonly",values=("full-image-readback","verified-program-and-full-byte-verify"),width=35).grid(row=8,column=1,sticky="w")
        self._label(body,"Evidence method").grid(row=8,column=0,sticky="w")
        duration=tk.StringVar(window,value="120")
        self._label(body,"Duration (15–1800s)").grid(row=9,column=0,sticky="w",pady=4)
        ttk.Entry(body,textvariable=duration,width=8).grid(row=9,column=1,sticky="w")
        legacy=tk.BooleanVar(window,value=False)
        ttk.Checkbutton(body,text="Independently confirmed legacy 0.89 checksum exception",variable=legacy).grid(row=10,columnspan=2,sticky="w")
        confirmed=tk.BooleanVar(window,value=False)
        ttk.Checkbutton(body,text="I independently verified the installed V3 IPS and original main 0.89",variable=confirmed).grid(row=11,columnspan=2,sticky="w",pady=4)
        def load_evidence():
            path=filedialog.askopenfilename(parent=window,title="Open local V3 verification JSON",filetypes=(("JSON file","*.json"),("All files","*")))
            if not path:return
            try:
                data=load_verification_file(path,duration=int(duration.get()))
                for key,source in (("path","path"),("serial","serial"),("image","installed_sha256"),("main","main_sha256"),("ref","verification_ref")):
                    fields[key].set(data[source])
                method.set(data["method"]);legacy.set(data["allow_legacy_089_checksum"]);confirmed.set(False)
            except Exception as e:messagebox.showerror("Invalid verification file",str(e),parent=window)
        ttk.Button(body,text="Load local verification…",command=load_evidence).grid(row=12,columnspan=2,sticky="w",pady=(8,0))
        def start():
            try:
                if not confirmed.get():raise ValueError("Explicit installation verification is required")
                a=InstallAssertion(fields["path"].get().encode("ascii"),fields["serial"].get(),
                      fields["image"].get(),fields["main"].get(),method.get(),fields["ref"].get(),ASSERTION,int(duration.get()),legacy.get())
                if not a.meets_gate():raise ValueError("Exact verification fields do not meet the V3 gate")
                if not messagebox.askyesno("Start one monitor session","Send the exact V3 RAM monitor session to this verified wired device? No firmware changes or automatic re-entry.",parent=window):return
                self.controller.start_live(a,confirmed=True);window.destroy();self._refresh()
            except Exception as e:messagebox.showerror("Verification required",str(e),parent=window)
        ttk.Button(body,text="Cancel",command=window.destroy).grid(row=13,column=0,sticky="w",pady=(14,0))
        ttk.Button(body,text="Start verified V3",style="Primary.TButton",command=start).grid(row=13,column=1,sticky="e",pady=(14,0))

    def _settings(self):
        c=self.controller
        w=tk.Toplevel(self.root);w.title("Monitor settings");w.configure(bg=BG);w.transient(self.root)
        panel=tk.Frame(w,bg=BG);panel.pack(padx=18,pady=16)
        self._label(panel,"Settings",size=14,weight="bold").pack(anchor="w")
        interval=tk.StringVar(w,value=str(c.settings.preview_interval))
        self._label(panel,"PC preview interval (1–60s). Monitor: 5s.").pack(anchor="w",pady=(8,3))
        ttk.Entry(panel,textvariable=interval,width=10).pack(anchor="w")
        values={g:tk.BooleanVar(w,value=g in c.settings.metrics) for g in ALL_GROUPS}
        for g,v in values.items():ttk.Checkbutton(panel,text=g,variable=v).pack(anchor="w")
        hwinfo=tk.BooleanVar(w,value=c.settings.hwinfo_gadget)
        ttk.Checkbutton(panel,text="Use HWiNFO when available",variable=hwinfo).pack(anchor="w",pady=(8,0))
        tray=tk.BooleanVar(w,value=c.settings.close_to_tray)
        ttk.Checkbutton(panel,text="Close to tray (optional)",variable=tray).pack(anchor="w")
        layout=tk.StringVar(w,value=c.settings.candidate_layout)
        self._label(panel,"Offline V4 preview (C ring / D bar independent builds)").pack(anchor="w",pady=(8,2))
        ttk.Combobox(panel,textvariable=layout,state="readonly",values=("C","D"),width=8).pack(anchor="w")
        self._label(panel,"Metric selection blanks values; firmware layout stays fixed. Memory/network may not appear in minimal V4 preview.",fg=MUTED,wraplength=430).pack(anchor="w",pady=(5,8))
        startup=ttk.Button(panel,text="Windows login startup…",command=lambda:self._startup(w))
        startup.pack(anchor="w",pady=(5,8))
        if sys.platform!="win32":startup.configure(state="disabled")
        def save():
            try:
                if c.busy:raise RuntimeError("Stop current operation before applying settings.")
                s=Settings(int(interval.get()),tuple(g for g in ALL_GROUPS if values[g].get()),hwinfo.get(),tray.get(),layout.get())
                save_settings(s,self.config);c.apply_settings(s);self._rendered_key=None;self._refresh();w.destroy()
            except Exception as e:messagebox.showerror("Settings",str(e),parent=w)
        ttk.Button(panel,text="Save settings",style="Primary.TButton",command=save).pack(anchor="e",pady=(10,0))

    def _startup(self,parent):
        from .gui_startup import WindowsStartup
        try:
            backend=WindowsStartup();status=backend.status()
            if status=="other":raise RuntimeError("An unrecognized startup entry exists; it will not be changed.")
            enable=status!="enabled"
            if messagebox.askyesno("Windows startup",
                   ("Enable idle launch at Windows login? No monitoring or device access starts automatically." if enable else "Remove this program's idle login entry?"),parent=parent):
                result=backend.set_enabled(enable,confirmed=True)
                messagebox.showinfo("Windows startup",f"Status: {result}",parent=parent)
        except Exception as e:messagebox.showerror("Windows startup",str(e),parent=parent)

    def _hide(self):
        if sys.platform!="win32" or importlib.util.find_spec("pystray") is None:
            messagebox.showinfo("Tray","Optional tray support is unavailable. Window remains visible.",parent=self.root);return
        if self.tray_ready:self.root.withdraw();return
        if self.tray is not None:return
        try:
            import pystray
            from PIL import Image,ImageDraw
            image=Image.new("RGBA",(64,64),(0,0,0,0));draw=ImageDraw.Draw(image)
            draw.rounded_rectangle((5,5,59,59),radius=14,fill=BLUE)
            draw.ellipse((16,15,48,39),fill="white")
            for x in (24,32,40):draw.line((x,42,x-3,49),fill="white",width=3)
            self.tray=pystray.Icon("rainy75v2",image,"Rainy75 V2 Monitor",
                pystray.Menu(pystray.MenuItem("Show",lambda icon,item:self.tray_events.put("show"),default=True),
                             pystray.MenuItem("Quit",lambda icon,item:self.tray_events.put("quit"))))
            self.want_hide=True
            self.tray_deadline=time.monotonic()+4
            def setup(icon):
                icon.visible=True;self.tray_events.put("ready")
            self.tray.run_detached(setup=setup)
        except Exception:
            self.tray=None;self.want_hide=False;self.tray_deadline=None
            messagebox.showerror("Tray","Could not initialize tray. Window remains visible.",parent=self.root)

    def _on_close(self):
        if self.controller.settings.close_to_tray and sys.platform=="win32" and importlib.util.find_spec("pystray") is not None:
            self._hide()
        else:self._quit()

    def _quit(self):
        self.root.deiconify()
        self.quit_requested=True;self.want_hide=False
        self.controller.request_close();self._refresh()

def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--idle",action="store_true",help="Default: launch idle without device access")
    p.add_argument("--demo",action="store_true",help="Explicitly show synthetic demo values")
    p.add_argument("--config",type=Path,help="Optional separate GUI preference file (use for isolated UI tests)")
    a=p.parse_args(argv)
    root=tk.Tk();app=App(root,config=a.config)
    if a.demo:app._demo()
    root.mainloop()
    return 0

if __name__=="__main__":raise SystemExit(main())
