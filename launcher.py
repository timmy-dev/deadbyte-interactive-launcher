"""Deadbyte Interactive Launcher — Windows desktop client."""
import csv, ctypes, io, json, os, queue, re, shutil, subprocess, sys, tempfile, threading, time, traceback, webbrowser
from pathlib import Path
import tkinter as tk
from tkinter import ttk, messagebox
from PIL import Image, ImageTk, ImageOps
import engine

NAME="Deadbyte Interactive Launcher"
VERSION=engine.VERSION
BASE=Path(os.environ.get("LOCALAPPDATA",Path.home()/".local/share"))/"Deadbyte Interactive"
APP=BASE/"Launcher"; GAMES=BASE/"Games"; STATE=BASE/"LauncherData"; EXE=APP/"DeadbyteInteractiveLauncher.exe"
ASSETS=Path(getattr(sys,"_MEIPASS",Path(__file__).parent))
FROZEN=getattr(sys,"frozen",False)
WINDOWS=os.name=="nt"
CREATE_NO_WINDOW=getattr(subprocess,"CREATE_NO_WINDOW",0)

def run_ps(code, extra=None):
    if not WINDOWS: raise RuntimeError("Windows shortcuts require Windows")
    env=os.environ.copy(); env.update(extra or {})
    r=subprocess.run(["powershell.exe","-NoProfile","-NonInteractive","-Command",code],env=env,creationflags=CREATE_NO_WINDOW,capture_output=True,text=True,timeout=25)
    if r.returncode: raise RuntimeError(r.stderr.strip() or "Windows shell operation failed")

def link(title,target,working,desktop=True,args=""):
    # Values travel through environment variables, never interpolated into shell code.
    title=re.sub(r'[<>:"/\\|?*\x00-\x1F]','-',title).strip(" .")[:80]
    if not title: raise ValueError("Invalid shortcut title")
    run_ps("""
$ErrorActionPreference='Stop'
$w=New-Object -ComObject WScript.Shell
$programs=Join-Path ([Environment]::GetFolderPath('Programs')) 'Deadbyte Interactive'
New-Item -ItemType Directory -Path $programs -Force | Out-Null
$dirs=@($programs)
if($env:DB_DESKTOP -eq '1'){$dirs+=([Environment]::GetFolderPath('Desktop'))}
foreach($dir in $dirs){
  $s=$w.CreateShortcut((Join-Path $dir ($env:DB_TITLE+'.lnk')))
  $s.TargetPath=$env:DB_TARGET; $s.WorkingDirectory=$env:DB_WORK
  $s.Arguments=$env:DB_ARGS; $s.IconLocation=$env:DB_TARGET+',0'; $s.Save()
}
""",{"DB_TITLE":title,"DB_TARGET":str(target),"DB_WORK":str(working),"DB_DESKTOP":"1" if desktop else "0","DB_ARGS":args})

def remove_link(title):
    title=re.sub(r'[<>:"/\\|?*\x00-\x1F]','-',title).strip(" .")[:80]
    run_ps("""
$ErrorActionPreference='Stop'
$d=@(([Environment]::GetFolderPath('Desktop')), (Join-Path ([Environment]::GetFolderPath('Programs')) 'Deadbyte Interactive'))
foreach($x in $d){$p=Join-Path $x ($env:DB_TITLE+'.lnk'); if(Test-Path -LiteralPath $p){Remove-Item -LiteralPath $p -Force}}
""",{"DB_TITLE":title})

def process_running(name):
    if not WINDOWS: return False
    out=subprocess.check_output(["tasklist.exe","/FO","CSV","/NH"],creationflags=CREATE_NO_WINDOW,text=True,timeout=15,errors="replace")
    return any(row and row[0].casefold()==name.casefold() for row in csv.reader(io.StringIO(out)))

def wait_pid(pid):
    if not WINDOWS or not pid: return
    k=ctypes.windll.kernel32
    k.OpenProcess.restype=ctypes.c_void_p; k.OpenProcess.argtypes=[ctypes.c_ulong,ctypes.c_int,ctypes.c_ulong]
    k.WaitForSingleObject.argtypes=[ctypes.c_void_p,ctypes.c_ulong]; k.WaitForSingleObject.restype=ctypes.c_ulong
    k.CloseHandle.argtypes=[ctypes.c_void_p]
    h=k.OpenProcess(0x100000,False,pid)
    if h:
        try:
            if k.WaitForSingleObject(h,60000)!=0: raise RuntimeError("Launcher did not exit. Close it and try again.")
        finally: k.CloseHandle(h)

def install_launcher(silent=False, wait=0):
    if not WINDOWS or not FROZEN: raise RuntimeError("Run the packaged Windows setup application.")
    if wait: wait_pid(wait)
    if not silent:
        if not messagebox.askyesno(NAME,"Install Deadbyte Interactive Launcher for this Windows user?\n\nA Desktop and Start Menu shortcut will be created. No administrator access is needed."):
            return
    APP.mkdir(parents=True,exist_ok=True);STATE.mkdir(parents=True,exist_ok=True);GAMES.mkdir(parents=True,exist_ok=True)
    source=Path(sys.executable).resolve()
    if source!=EXE.resolve():
        tmp=APP/"launcher.new.exe"; previous=APP/"launcher.old.exe"
        shutil.copy2(source,tmp)
        if engine.hash_file(source)!=engine.hash_file(tmp): raise RuntimeError("Installer copy verification failed")
        if previous.exists(): previous.unlink()
        if EXE.exists(): os.replace(EXE,previous)
        try: os.replace(tmp,EXE)
        except BaseException:
            if previous.exists(): os.replace(previous,EXE)
            raise
        if previous.exists(): previous.unlink()
    link(NAME,EXE,APP)
    import winreg
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER,r"Software\Microsoft\Windows\CurrentVersion\Uninstall\DeadbyteInteractiveLauncher") as key:
        for n,v in {"DisplayName":NAME,"DisplayVersion":VERSION,"Publisher":"Deadbyte Interactive","DisplayIcon":str(EXE),"InstallLocation":str(APP),"UninstallString":f'"{EXE}" --uninstall'}.items():
            winreg.SetValueEx(key,n,0,winreg.REG_SZ,v)
    subprocess.Popen([str(EXE),"--open"],cwd=APP)
    if not silent: messagebox.showinfo(NAME,"Installation complete. Find Deadbyte Interactive Launcher on your desktop.")

def uninstall_launcher():
    if not messagebox.askyesno(NAME,"Remove the launcher and its shortcuts?\n\nInstalled games and their shortcuts will remain."): return
    tmp=Path(tempfile.mkdtemp(prefix="deadbyte-uninstall-"))/"remove.exe"
    shutil.copy2(EXE,tmp)
    subprocess.Popen([str(tmp),"--uninstall-worker",str(os.getpid())])
def uninstall_worker(pid):
    wait_pid(pid)
    remove_link(NAME)
    import winreg
    try: winreg.DeleteKey(winreg.HKEY_CURRENT_USER,r"Software\Microsoft\Windows\CurrentVersion\Uninstall\DeadbyteInteractiveLauncher")
    except FileNotFoundError: pass
    if APP.exists(): shutil.rmtree(APP)
    messagebox.showinfo(NAME,"Launcher removed. Your games and saves were kept.")

BG="#101014"; PANEL="#19191f"; PANEL2="#222229"; LINE="#303039"
FG="#f6f5f6"; MUTED="#a7a6af"; RED="#e43b49"; RED_DARK="#a92c39"; GREEN="#72c7a6"
FONT="Segoe UI"

class Launcher:
    def __init__(self,root):
        self.root=root;root.title(NAME);root.geometry("1240x790");root.minsize(940,680);root.configure(bg=BG)
        try: root.iconbitmap(str(ASSETS/"deadbyte.ico"))
        except Exception: pass
        STATE.mkdir(parents=True,exist_ok=True);GAMES.mkdir(parents=True,exist_ok=True)
        self.catalog=engine.catalog_validate(engine.load_json(ASSETS/"catalog.json"))
        try: self.catalog=engine.catalog_validate(engine.load_json(STATE/"catalog.json"))
        except Exception: pass
        self.settings={"auto_check":True}
        try: self.settings.update(engine.load_json(STATE/"settings.json"))
        except Exception: pass
        self.release={};self.errors={};self.app_release=None;self.online=False;self.checking=False
        self.busy=False;self.cancel=None;self.task_text="";self.task_progress=0;self.task_total=1;self.events=queue.Queue()
        self.page="Discover";self.selected=None;self.photos=[];self.buttons=[];self.last_checked="Not checked"
        self.game_processes={};self.status="Ready"; self.nav={}
        for g in self.catalog["games"]: 
            try: engine.recover(GAMES,g["id"])
            except OSError: pass
        self.build();self.render();root.after(80,self.drain);root.after(100,self.refresh);root.after(900000,self.periodic)
        root.protocol("WM_DELETE_WINDOW",self.close)
    def log(self,message):
        try:
            with open(STATE/"launcher.log","a",encoding="utf-8") as f:f.write(time.strftime("%Y-%m-%d %H:%M:%S ")+message+"\n")
        except Exception: pass
    def label(self,parent,text,size=11,color=FG,weight="normal",bg=None,**kw):
        return tk.Label(parent,text=text,font=(FONT,size,weight),fg=color,bg=bg or parent.cget("bg"),anchor="w",**kw)
    def btn(self,parent,text,action,primary=False,disabled=False,width=None):
        b=tk.Button(parent,text=text,command=action,font=(FONT,11,"bold"),padx=18,pady=10,relief="flat",bd=0,
                    fg="white",bg=RED if primary else PANEL2,activebackground=RED_DARK if primary else LINE,
                    activeforeground=FG,disabledforeground="#7b7984",cursor="hand2",highlightthickness=1,highlightbackground=RED if primary else LINE)
        if width:b.config(width=width)
        if disabled:b.config(state="disabled")
        return b
    def build(self):
        self.rail=tk.Frame(self.root,bg="#111116",width=216,highlightthickness=1,highlightbackground=LINE);self.rail.pack(side="left",fill="y");self.rail.pack_propagate(False)
        brand=tk.Frame(self.rail,bg="#111116");brand.pack(fill="x",padx=20,pady=(24,28))
        try:
            img=Image.open(ASSETS/"brand-small.png").convert("RGBA");img.thumbnail((50,50));self.logo=ImageTk.PhotoImage(img);tk.Label(brand,image=self.logo,bg="#111116").pack(side="left",padx=(0,8))
        except Exception: pass
        t=tk.Frame(brand,bg="#111116");t.pack(side="left",fill="x")
        self.label(t,"DEADBYTE",14,FG,"bold").pack(anchor="w")
        self.label(t,"INTERACTIVE",9,MUTED,"bold").pack(anchor="w")
        for p,icon in [("Discover","◆"),("Library","▣"),("Downloads","↓"),("Settings","⚙")]:
            b=tk.Button(self.rail,text=f"  {icon}    {p}",anchor="w",font=(FONT,12,"bold"),relief="flat",bd=0,pady=14,
                        fg=MUTED,bg="#111116",activebackground=PANEL2,activeforeground=FG,cursor="hand2",command=lambda x=p:self.show(x))
            b.pack(fill="x",padx=12,pady=3);self.nav[p]=b
        bot=tk.Frame(self.rail,bg="#111116");bot.pack(side="bottom",fill="x",padx=22,pady=22)
        self.label(bot,"DEADBYTE LAUNCHER",9,MUTED,"bold").pack(anchor="w")
        self.label(bot,"v"+VERSION+"  ·  Windows",10,MUTED).pack(anchor="w",pady=(4,12))
        self.btn(bot,"GitHub ↗",lambda:webbrowser.open("https://github.com/"+engine.HUB)).pack(fill="x")
        self.main=tk.Frame(self.root,bg=BG);self.main.pack(side="left",fill="both",expand=True)
        self.top=tk.Frame(self.main,bg=BG);self.top.pack(fill="x",padx=28,pady=(20,14))
        self.header=self.label(self.top,"Discover",24,FG,"bold");self.header.pack(side="left")
        self.refreshbtn=self.btn(self.top,"↻  Refresh",self.refresh);self.refreshbtn.pack(side="right")
        self.connection=self.label(self.top,"Checking…",10,MUTED);self.connection.pack(side="right",padx=15)
        self.banner=tk.Frame(self.main,bg="#292119")
        self.content=tk.Frame(self.main,bg=BG);self.content.pack(fill="both",expand=True,padx=28)
        self.footer=tk.Frame(self.main,bg="#16161a",height=42);self.footer.pack(side="bottom",fill="x",pady=(14,0));self.footer.pack_propagate(False)
        self.status_lbl=self.label(self.footer,"Ready",10,MUTED);self.status_lbl.pack(side="left",padx=15)
        self.footer_progress=ttk.Progressbar(self.footer,length=180,mode="determinate");self.footer_progress.pack(side="right",padx=15,pady=12)
        style=ttk.Style();style.theme_use("clam");style.configure("TProgressbar",troughcolor=LINE,background=RED,bordercolor=LINE,lightcolor=RED,darkcolor=RED,thickness=7)
    def show(self,page):
        self.page=page;self.render()
    def render(self):
        self.header.config(text=self.page)
        for p,b in self.nav.items():b.config(bg=PANEL2 if p==self.page else "#111116",fg=FG if p==self.page else MUTED)
        self.connection.config(text="●  Online" if self.online else "○  Offline / cached",fg=GREEN if self.online else MUTED)
        self.refreshbtn.config(state="disabled" if self.checking or self.busy else "normal")
        for w in self.banner.winfo_children():w.destroy()
        self.banner.pack_forget()
        if self.app_release and engine.version_gt(self.app_release["tag_name"],VERSION):
            self.banner.pack(fill="x",padx=28,pady=(0,12),before=self.content)
            self.label(self.banner,"Launcher "+self.app_release["tag_name"]+" is available",11,"#f8d5aa","bold").pack(side="left",padx=14,pady=10)
            self.btn(self.banner,"Update & restart",self.update_launcher,True,self.busy or not FROZEN).pack(side="right",padx=8,pady=5)
        for w in self.content.winfo_children():w.destroy()
        self.photos=[]
        if self.page=="Discover":self.discover()
        elif self.page=="Library":self.library()
        elif self.page=="Downloads":self.downloads()
        elif self.page=="Settings":self.settings_page()
        self.status_lbl.config(text=self.status)
        self.footer_progress.config(value=100*self.task_progress/max(self.task_total,1))
    def state(self,g):
        m=engine.installed(GAMES,g["id"]);r=self.release.get(g["id"])
        return m,r, bool(m and r and engine.version_gt(r["tag_name"],m["version"]))
    def primary(self,g,parent):
        m,r,up=self.state(g)
        if m:
            action=(lambda:self.install_game(g)) if up else (lambda:self.play(g))
            label="UPDATE" if up else "▶  PLAY"
            self.btn(parent,label,action,True,self.busy or self.checking or (up and not r)).pack(side="left",padx=(0,8))
            if up:self.btn(parent,"Play installed",lambda:self.play(g),False,self.busy or self.checking).pack(side="left",padx=(0,8))
        else:self.btn(parent,"↓  INSTALL",lambda:self.install_game(g),True,self.busy or self.checking or r is None).pack(side="left",padx=(0,8))
    def discover(self):
        gs=self.catalog["games"]
        if not gs:self.label(self.content,"No games are currently published",18).pack(pady=40);return
        g=next((x for x in gs if x["id"]==self.selected),gs[0]);self.selected=g["id"]
        hero=tk.Frame(self.content,bg=PANEL,height=330,highlightbackground=LINE,highlightthickness=1);hero.pack(fill="x");hero.pack_propagate(False)
        canvas=tk.Canvas(hero,bg="#13151b",highlightthickness=0);canvas.pack(fill="both",expand=True)
        def draw(e=None):
            w,h=max(1,canvas.winfo_width()),max(1,canvas.winfo_height());canvas.delete("all")
            for widget in canvas.winfo_children():widget.destroy()
            # Only local, bundled art is used. Future games get a clean text hero until art is bundled.
            if g["id"]=="blackout-protocol":
                try:
                    im=ImageOps.fit(Image.open(ASSETS/"blackout.jpg").convert("RGB"),(w,h),centering=(0.5,0.5));self.hero_photo=ImageTk.PhotoImage(im);canvas.create_image(0,0,anchor="nw",image=self.hero_photo)
                except Exception:pass
            canvas.create_rectangle(0,0,10,h,fill=RED,outline="")
            # Text sits over dark area of the original key art; solid panel gives robust contrast.
            canvas.create_rectangle(24,28,min(540,w-20),h-28,fill="#131318",outline="#303038",width=1)
            canvas.create_text(48,54,text=g.get("genre","DEADBYTE INTERACTIVE"),fill="#ee7881",font=(FONT,10,"bold"),anchor="nw")
            canvas.create_text(48,85,text=g["title"],fill=FG,font=(FONT,29,"bold"),anchor="nw",width=min(480,w-102))
            canvas.create_text(48,150,text=g.get("description",""),fill="#c8c6ce",font=(FONT,12),anchor="nw",width=min(450,w-100))
            m,r,up=self.state(g); tag=r["tag_name"] if r else ("v"+m["version"] if m else "Release unavailable")
            canvas.create_text(48,223,text=f"{g.get('status','Available')}  •  {tag}",fill=MUTED,font=(FONT,10),anchor="nw")
            controls=tk.Frame(canvas,bg="#131318");self.primary(g,controls);canvas.create_window(48,h-75,anchor="nw",window=controls)
        canvas.bind("<Configure>",draw);canvas.after_idle(draw)
        head=tk.Frame(self.content,bg=BG);head.pack(fill="x",pady=(20,9))
        self.label(head,"All games",18,FG,"bold").pack(side="left");self.label(head,f"{len(gs)} titles",10,MUTED).pack(side="right")
        listframe=tk.Frame(self.content,bg=BG);listframe.pack(fill="both",expand=True)
        self.scroll_cards(listframe,gs,False)
    def scroll_cards(self,parent,gs,library):
        c=tk.Canvas(parent,bg=BG,highlightthickness=0);s=ttk.Scrollbar(parent,orient="vertical",command=c.yview);c.configure(yscrollcommand=s.set)
        s.pack(side="right",fill="y");c.pack(side="left",fill="both",expand=True)
        f=tk.Frame(c,bg=BG);wid=c.create_window(0,0,anchor="nw",window=f)
        f.bind("<Configure>",lambda e:c.configure(scrollregion=c.bbox("all")));c.bind("<Configure>",lambda e:c.itemconfigure(wid,width=e.width))
        for g in gs:self.card(f,g,library)
    def card(self,parent,g,library):
        m,r,up=self.state(g)
        row=tk.Frame(parent,bg=PANEL,highlightbackground=LINE,highlightthickness=1);row.pack(fill="x",pady=(0,8))
        thumb=tk.Frame(row,width=100,height=78,bg="#29191e");thumb.pack(side="left",padx=12,pady=12);thumb.pack_propagate(False)
        if g["id"]=="blackout-protocol":
            try:
                img=ImageOps.fit(Image.open(ASSETS/"blackout.jpg"),(100,78));ph=ImageTk.PhotoImage(img);self.photos.append(ph);tk.Label(thumb,image=ph,bg=PANEL).pack()
            except Exception:pass
        info=tk.Frame(row,bg=PANEL);info.pack(side="left",fill="both",expand=True,padx=4,pady=14)
        self.label(info,g["title"],14,FG,"bold").pack(anchor="w")
        label=("Update available" if up else "Installed v"+m["version"]) if m else r["tag_name"]+"  •  Ready to install" if r else "Not installed  •  Release unavailable"
        self.label(info,label,10,GREEN if m and not up else MUTED).pack(anchor="w",pady=(6,0))
        controls=tk.Frame(row,bg=PANEL);controls.pack(side="right",padx=12)
        if library:
            self.primary(g,controls)
            p=tk.Menubutton(controls,text="•••",font=(FONT,13,"bold"),bg=PANEL2,fg=FG,activebackground=LINE,activeforeground=FG,padx=12,pady=12,relief="flat")
            menu=tk.Menu(p,tearoff=0,bg=PANEL2,fg=FG,activebackground=RED)
            for text,fn in [("Verify files",lambda:self.verify_game(g)),("Repair / reinstall",lambda:self.install_game(g)),("Create desktop shortcut",lambda:self.shortcut(g)),("Open install folder",lambda:self.open_folder(g)),("Uninstall",lambda:self.remove_game(g))]:
                menu.add_command(label=text,command=fn,state="disabled" if self.busy or (text=="Repair / reinstall" and not r) else "normal")
            p.config(menu=menu);p.pack(side="left")
        else:
            self.btn(controls,"View",lambda:(setattr(self,"selected",g["id"]),self.render())).pack()
    def library(self):
        gs=[g for g in self.catalog["games"] if engine.installed(GAMES,g["id"])]
        self.label(self.content,"Your installed games",14,MUTED).pack(anchor="w",pady=(0,14))
        if not gs:
            blank=tk.Frame(self.content,bg=PANEL,highlightbackground=LINE,highlightthickness=1);blank.pack(fill="x",pady=12)
            self.label(blank,"Your library is empty",22,FG,"bold").pack(padx=26,pady=(32,6),anchor="w")
            self.label(blank,"Install a game from Discover to get started.",12,MUTED).pack(padx=26,anchor="w")
            self.btn(blank,"Browse games",lambda:self.show("Discover"),True).pack(padx=26,pady=26,anchor="w")
        else:self.scroll_cards(self.content,gs,True)
    def downloads(self):
        box=tk.Frame(self.content,bg=PANEL,highlightbackground=LINE,highlightthickness=1);box.pack(fill="x",pady=8)
        self.label(box,"Current operation" if self.busy else "No active downloads",18,FG,"bold").pack(anchor="w",padx=22,pady=(24,10))
        self.dl_label=self.label(box,self.task_text or self.status,12,MUTED,wraplength=700,justify="left");self.dl_label.pack(anchor="w",padx=22)
        self.dl_bar=ttk.Progressbar(box,mode="determinate",length=600,value=100*self.task_progress/max(self.task_total,1));self.dl_bar.pack(fill="x",padx=22,pady=18)
        if self.busy and self.cancel:self.btn(box,"Cancel download",self.cancel.set).pack(anchor="w",padx=22,pady=(0,22))
    def settings_page(self):
        b=tk.Frame(self.content,bg=PANEL,highlightbackground=LINE,highlightthickness=1);b.pack(fill="x",pady=(6,12))
        self.label(b,"Updates",18,FG,"bold").pack(anchor="w",padx=20,pady=(18,8))
        self.auto=tk.BooleanVar(value=self.settings["auto_check"])
        def save():
            self.settings["auto_check"]=self.auto.get();engine.atomic_json(STATE/"settings.json",self.settings)
        tk.Checkbutton(b,text="Check for game and launcher updates every 15 minutes",variable=self.auto,command=save,bg=PANEL,fg=FG,selectcolor=PANEL2,activebackground=PANEL,activeforeground=FG,font=(FONT,11)).pack(anchor="w",padx=20,pady=5)
        self.label(b,"Last check: "+self.last_checked,10,MUTED).pack(anchor="w",padx=20,pady=(6,8))
        self.btn(b,"Check now",self.refresh,False,self.busy or self.checking).pack(anchor="w",padx=20,pady=(0,18))
        d=tk.Frame(self.content,bg=PANEL,highlightbackground=LINE,highlightthickness=1);d.pack(fill="x",pady=8)
        self.label(d,"Storage",18,FG,"bold").pack(anchor="w",padx=20,pady=(18,6))
        self.label(d,str(GAMES),10,MUTED,wraplength=650).pack(anchor="w",padx=20,pady=5)
        self.btn(d,"Open game folder",lambda:os.startfile(GAMES) if WINDOWS else None).pack(anchor="w",padx=20,pady=(6,18))
        self.label(self.content,"Release channel: stable  •  Publisher: Deadbyte Interactive",10,MUTED).pack(anchor="w",pady=14)
    def periodic(self):
        if self.settings["auto_check"] and not self.busy and not self.checking:self.refresh()
        self.root.after(900000,self.periodic)
    def refresh(self):
        if self.checking or self.busy:return
        self.checking=True;self.status="Checking GitHub releases…";self.render()
        def work():
            try:
                catalog,online=engine.fetch_catalog(STATE/"catalog.json",ASSETS/"catalog.json")
                # Preserve installed entries from cached catalog if a title is delisted.
                known={x["id"] for x in catalog["games"]}
                catalog["games"] += [x for x in self.catalog["games"] if x["id"] not in known and engine.installed(GAMES,x["id"])]
                releases={};errs={}
                for g in catalog["games"]:
                    try: releases[g["id"]]=engine.latest(g["repo"])
                    except Exception as ex: errs[g["id"]]=str(ex)
                try: ar=engine.latest(engine.HUB)
                except Exception:ar=None
                self.events.put(("refresh",catalog,online or bool(releases),releases,errs,ar))
            except Exception as ex:self.events.put(("refresh_error",str(ex)))
        threading.Thread(target=work,daemon=True).start()
    def start(self,text,fn,cancellable=True):
        if self.busy or self.checking:return
        self.busy=True;self.cancel=threading.Event() if cancellable else None;self.status=text;self.task_text=text;self.task_progress=0;self.task_total=1;self.render()
        def work():
            try:
                msg=fn();self.events.put(("done",msg))
            except Exception as ex:self.log(traceback.format_exc());self.events.put(("error",str(ex)))
        threading.Thread(target=work,daemon=True).start()
    def progress(self,text,done,total):self.events.put(("progress",text,done,total))
    def drain(self):
        try:
            while True:
                e=self.events.get_nowait(); kind=e[0]
                if kind=="refresh":
                    _,self.catalog,self.online,self.release,self.errors,self.app_release=e
                    self.checking=False;self.last_checked=time.strftime("%I:%M %p"); self.status="Catalog refreshed" if self.online else "Offline — installed games remain playable"
                    if self.errors:self.log("Release check: "+str(self.errors))
                    self.render()
                elif kind=="refresh_error":
                    self.checking=False;self.online=False;self.status="Offline — "+e[1];self.render()
                elif kind=="progress":
                    _,self.task_text,self.task_progress,self.task_total=e;self.status_lbl.config(text=self.task_text[:95]);self.footer_progress.config(value=100*self.task_progress/max(1,self.task_total))
                    if self.page=="Downloads":self.dl_label.config(text=self.task_text);self.dl_bar.config(value=100*self.task_progress/max(1,self.task_total))
                elif kind in ("done","error"):
                    self.busy=False;self.cancel=None;self.status=e[1];self.task_text=e[1];self.task_progress=0;self.task_total=1;self.render()
                    if kind=="error":messagebox.showerror(NAME,e[1])
                elif kind=="restart":
                    try:subprocess.Popen([str(e[1]),"--update",str(os.getpid())]);self.root.destroy();return
                    except Exception as ex:self.busy=False;messagebox.showerror(NAME,str(ex));self.render()
        except queue.Empty:pass
        self.root.after(80,self.drain)
    def busy_game(self,g):
        m=engine.installed(GAMES,g["id"])
        if not m:return False
        exe=engine.inside(engine.game_dir(GAMES,g["id"])/"current",m["entrypoint"])
        proc=self.game_processes.get(g["id"])
        return (proc is not None and proc.poll() is None) or process_running(exe.name)
    def install_game(self,g):
        r=self.release.get(g["id"])
        if not r:return messagebox.showwarning(NAME,"No release available. Refresh and try again.")
        def work():
            if self.busy_game(g):raise RuntimeError("Close the game before installing or updating it.")
            m,n=engine.install(GAMES,g,r,self.progress,self.cancel)
            target=engine.inside(engine.game_dir(GAMES,g["id"])/"current",m["entrypoint"])
            try:link(g["title"],target,target.parent)
            except Exception as ex:self.log("Shortcut: "+str(ex));return "Installed v"+m["version"]+" (shortcut creation failed)"
            return f'{g["title"]} v{m["version"]} ready  •  {n/1024**2:.1f} MB downloaded'
        self.start("Preparing "+g["title"],work)
    def play(self,g):
        if self.busy:return
        try:
            m=engine.installed(GAMES,g["id"])
            if not m:raise RuntimeError("Install the game first.")
            if self.busy_game(g):raise RuntimeError("This game already appears to be running.")
            exe=engine.inside(engine.game_dir(GAMES,g["id"])/"current",m["entrypoint"])
            self.game_processes[g["id"]]=subprocess.Popen([str(exe)],cwd=exe.parent)
            self.status="Launched "+g["title"];self.render()
        except Exception as ex:messagebox.showerror(NAME,str(ex))
    def shortcut(self,g):
        try:
            m=engine.installed(GAMES,g["id"]);exe=engine.inside(engine.game_dir(GAMES,g["id"])/"current",m["entrypoint"]);link(g["title"],exe,exe.parent);messagebox.showinfo(NAME,"Desktop and Start Menu shortcuts created.")
        except Exception as ex:messagebox.showerror(NAME,str(ex))
    def open_folder(self,g):
        if WINDOWS:os.startfile(engine.game_dir(GAMES,g["id"])/"current")
    def verify_game(self,g):
        def work():
            bad=engine.verify(GAMES,g["id"])
            if bad:raise RuntimeError("Verification failed: "+", ".join(bad[:8])+". Use Repair / reinstall.")
            return g["title"]+" — all tracked files verified"
        self.start("Verifying "+g["title"],work,False)
    def remove_game(self,g):
        if self.busy or not messagebox.askyesno(NAME,"Uninstall "+g["title"]+"?\n\nFiles in the managed installation folder will be removed. Game saves outside that folder will not be touched."):return
        def work():
            if self.busy_game(g):raise RuntimeError("Close the game before uninstalling.")
            shutil.rmtree(engine.game_dir(GAMES,g["id"]))
            try:remove_link(g["title"])
            except Exception as ex:self.log(str(ex))
            return g["title"]+" uninstalled"
        self.start("Uninstalling "+g["title"],work,False)
    def update_launcher(self):
        if not FROZEN or not self.app_release:return
        r=self.app_release
        def work():
            a=engine.get_asset(engine.HUB,r,engine.SETUP_ASSET)
            p=Path(tempfile.mkdtemp(prefix="deadbyte-update-"))/engine.SETUP_ASSET
            engine.download(a,p,lambda n,t:self.progress("Downloading launcher update",n,t),self.cancel)
            self.events.put(("restart",p));return "Restarting…"
        self.start("Preparing launcher update",work)
    def close(self):
        if self.busy:
            messagebox.showwarning(NAME,"An operation is still running. Wait for it to finish or cancel from Downloads.");return
        self.root.destroy()

def main():
    args=sys.argv[1:]
    if "--version" in args:
        print(VERSION);return
    if "--smoke-test" in args:
        root=tk.Tk();root.withdraw()
        try:
            # Render every view without network or touching real player folders.
            with tempfile.TemporaryDirectory() as temp:
                global STATE,GAMES
                STATE=Path(temp)/"data";GAMES=Path(temp)/"games"
                app=Launcher(root);root.deiconify();root.update_idletasks()
                for page in ["Library","Downloads","Settings","Discover"]:
                    app.show(page);root.update_idletasks()
                root.destroy()
            return
        except Exception:
            traceback.print_exc();sys.exit(1)
    root=tk.Tk();root.withdraw()
    try:
        if args and args[0]=="--update":install_launcher(True,int(args[1]));return
        if args and args[0]=="--uninstall-worker":uninstall_worker(int(args[1]));return
        if args and args[0]=="--uninstall":uninstall_launcher();return
        if FROZEN and WINDOWS and Path(sys.executable).resolve()!=EXE.resolve() and "--open" not in args:
            install_launcher();return
        STATE.mkdir(parents=True,exist_ok=True)
        lock=open(STATE/"launcher.lock","a+b")
        if WINDOWS:
            import msvcrt
            try:lock.seek(0);lock.write(b"0");lock.flush();lock.seek(0);msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
            except OSError:messagebox.showinfo(NAME,"The launcher is already open.");return
        root.deiconify();Launcher(root);root.mainloop()
    except Exception as ex:
        messagebox.showerror(NAME,str(ex))
        try: (STATE/"startup-error.log").write_text(traceback.format_exc(),encoding="utf-8")
        except Exception:pass
    finally:
        try:root.destroy()
        except Exception:pass

if __name__=="__main__":main()
