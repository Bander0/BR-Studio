"""Native desktop UI for Game Translator Studio. No external Python dependencies."""
from __future__ import annotations
import tkinter as tk
from tkinter import ttk,filedialog,messagebox
import threading,queue,os,sys,time,json,webbrowser,uuid
from pathlib import Path
import core
import smf_bridge
import local_mt
from i18n import tr, x11_visual

BG='#0a101c'
PANEL='#111b2b'
PANEL2='#1b2940'
BORDER='#30435e'
FG='#f1f1f1'
MUTED='#a9bbce'
ACCENT='#48d8c6'
GREEN='#7ed0ae'
AMBER='#efc784'
FONT='Segoe UI' if sys.platform=='win32' else 'DejaVu Sans'
HOME=Path(os.environ.get('LOCALAPPDATA',Path.home()/'.local/share'))/'GameTranslatorStudio'; HOME.mkdir(parents=True,exist_ok=True)
ASSETS=Path(__file__).resolve().parent

class DisplayVar(tk.StringVar):
    def __init__(self, owner, value=''):
        self.owner=owner; self.raw=value
        super().__init__(master=owner,value=owner.t(value))
    def set(self,value):
        self.raw=value; super().set(self.owner.t(value))
    def relocalize(self): self.set(self.raw)

class Studio(tk.Tk):
    def __init__(self):
        super().__init__(); self.title('BR Studio | Game Localization'); self.geometry('1320x820'); self.minsize(1120,740); self.configure(bg=BG)
        self.brand_icon=None
        icon=ASSETS/'branding'/'br.png'
        if icon.is_file():
            self.brand_icon=tk.PhotoImage(file=icon).subsample(5,5)
            self.iconphoto(True,self.brand_icon)
        self.language_path=HOME/'language.json'; self.language=self.load_language(); self.static_text=[]; self.combo_bindings=[]; self.root_path=None; self.docs=[]; self.files=[]; self.scan_signals=[]; self.selected=set(); self.active=None; self.project_path=None; self.events=queue.Queue(); self.cancel=threading.Event(); self.busy=False; self.dirty=False; self.buttons=[]; self.file_row={}; self.entry_index={}
        self.endpoint=tk.StringVar(value=local_mt.LOCAL_URL); self.model=tk.StringVar(value=local_mt.MODEL_ID); self.key=tk.StringVar(); self.mode=tk.StringVar(value='Maximum'); self.batch=tk.StringVar(value='30'); self.all_strings=tk.BooleanVar(); self.include_menus=tk.BooleanVar(value=True); self.scope_text=DisplayVar(self,); self.filter=tk.StringVar(value='All'); self.search=tk.StringVar(); self.file_search=tk.StringVar(); self.status=DisplayVar(self,value='Ready • Original game files are protected'); self.root_label=DisplayVar(self,value='No game folder selected'); self.engine_label=DisplayVar(self,value='No scan yet'); self.extraction_details=[]; self.extraction_counts=None; self.screen_translation=None; self.count_label=tk.StringVar(value='0 entries'); self.editor_title=DisplayVar(self,value='Select an entry to review'); self.warning=DisplayVar(self,value=''); self.stats={k:tk.StringVar(value='0') for k in ('Total','Drafts','Approved','Needs review')}; self.config_path=HOME/'settings.json'; self.style_setup(); self.build(); self.capture_labels(); self.load_settings(); self.apply_language(); self.protocol('WM_DELETE_WINDOW',self.on_close); self.poll_job=self.after(100,self.poll)
    def load_language(self):
        try:
            lang=json.loads(self.language_path.read_text('utf-8'))
            return lang if lang in ('ar','en') else 'en'
        except (OSError,ValueError): return 'en'
    def t(self,text):
        translated=tr(text,self.language)
        return x11_visual(translated) if self.tk.call('tk','windowingsystem')=='x11' else translated
    def localized_combo(self,parent,canonical,values,width):
        display=tk.StringVar(master=self)
        widget=ttk.Combobox(parent,textvariable=display,values=values,state='readonly',width=width)
        def sync(*_): display.set(self.t(canonical.get()))
        def selected(_):
            i=widget.current()
            if 0<=i<len(values): canonical.set(values[i])
        canonical.trace_add('write',sync); widget.bind('<<ComboboxSelected>>',selected); sync()
        self.combo_bindings.append((widget,values,sync)); return widget
    def capture_labels(self):
        def walk(parent):
            for w in parent.winfo_children():
                if isinstance(w,(ttk.Label,ttk.Button,ttk.Checkbutton,tk.Label)) and w not in (self.lang_button,self.file_count,self.navs['guided']):
                    text=w.cget('text')
                    if text and not str(w.cget('textvariable')): self.static_text.append((w,text))
                walk(w)
        walk(self)
    def apply_language(self):
        self.title(self.t('BR Studio | Game Localization'))
        self.trial_button.configure(text='مراجعة نتيجة العيّنة' if self.language=='ar' else 'Review sample result')
        self.inspect_button.configure(text='فحص لغة اللعبة' if self.language=='ar' else 'Inspect game language')
        self.lang_button.configure(text='English / EN' if self.language=='ar' else self.t('العربية / AR'))
        for w,ar,en in self.guided_labels:
            w.configure(text=ar if self.language=='ar' else en)
        for w,text in self.static_text:
            w.configure(text=self.t(text))
        self.navs['guided'].configure(text='تعريب اللعبة' if self.language=='ar' else 'Quick localization')
        for w,values,sync in self.combo_bindings:
            w.configure(values=[self.t(v) for v in values]); sync()
        for name in ('scope_text','status','root_label','engine_label','editor_title','warning'):
            getattr(self,name).relocalize()
        for tree in (self.file_tree,self.entry_tree):
            for col in tree['columns']: tree.heading(col,text=self.t(col.upper()))
        self.file_count.configure(text=self.t(f'{len(self.selected)} selected / {len(self.files)} files'))
        for e in self.entry_index.values(): self.update_row(e)
    def toggle_language(self):
        self.language='ar' if self.language=='en' else 'en'; self.apply_language()
        try: core.atomic_write(self.language_path,json.dumps(self.language).encode('utf-8'))
        except OSError as e: self.fail(e)
    def dialog(self,fn,title,message,translate_message=True,**kwargs):
        return fn(self.t(title),self.t(message) if translate_message else message,**kwargs)
    def file_dialog(self,fn,**kwargs):
        if 'title' in kwargs: kwargs['title']=self.t(kwargs['title'])
        if 'filetypes' in kwargs: kwargs['filetypes']=[(self.t(label),ext) for label,ext in kwargs['filetypes']]
        kwargs.setdefault('parent',self)
        return fn(**kwargs)
    def style_setup(self):
        s=ttk.Style(self); s.theme_use('clam'); s.configure('.',background=PANEL,foreground=FG,font=(FONT,10),bordercolor=BORDER,fieldbackground=PANEL2,lightcolor=PANEL,darkcolor=PANEL,troughcolor=BG,selectbackground='#245260',selectforeground=FG)
        s.configure('TFrame',background=BG); s.configure('Panel.TFrame',background=PANEL); s.configure('TLabel',background=BG,foreground=FG); s.configure('Panel.TLabel',background=PANEL,foreground=FG)
        s.configure('Muted.TLabel',foreground=MUTED,background=BG); s.configure('Title.TLabel',font=(FONT,25,'bold'),foreground=FG,background=BG); s.configure('Section.TLabel',font=(FONT,14,'bold'),background=BG); s.configure('Metric.TLabel',font=(FONT,22,'bold'),background=PANEL,foreground=FG)
        s.configure('TButton',padding=(13,8),background=PANEL2,foreground=FG,borderwidth=1); s.map('TButton',background=[('active','#284354'),('disabled',PANEL)],foreground=[('disabled','#999c9e')]); s.configure('Accent.TButton',background=ACCENT,foreground='#17191b'); s.map('Accent.TButton',background=[('active','#86ecdf'),('disabled','#484b4f')]); s.configure('Nav.TButton',padding=(15,11),background=PANEL,anchor='w',borderwidth=0)
        s.configure('TEntry',padding=8,insertcolor=FG); s.configure('TCombobox',padding=6,arrowsize=14,arrowcolor=FG); s.map('TCombobox',fieldbackground=[('readonly',PANEL2)],foreground=[('readonly',FG)]); s.configure('TCheckbutton',background=BG,foreground=FG); s.map('TCheckbutton',background=[('active',BG)],foreground=[('disabled',MUTED)])
        s.configure('Panel.TCheckbutton',background=PANEL,foreground=FG); s.map('Panel.TCheckbutton',background=[('active',PANEL)],foreground=[('disabled',MUTED)]); s.configure('Treeview',background=PANEL,fieldbackground=PANEL,foreground=FG,rowheight=32,borderwidth=0); s.configure('Treeview.Heading',background=PANEL2,foreground=MUTED,font=(FONT,9,'bold'),padding=8); s.map('Treeview',background=[('selected','#245260')]); s.configure('Horizontal.TProgressbar',background=ACCENT,troughcolor=PANEL2,borderwidth=0); s.configure('Vertical.TScrollbar',background=PANEL2,arrowcolor=MUTED)
        self.option_add('*TCombobox*Listbox.background',PANEL2); self.option_add('*TCombobox*Listbox.foreground',FG)
    def btn(self,parent,text,command,accent=False,track=True,**pack):
        b=ttk.Button(parent,text=text,command=command,style='Accent.TButton' if accent else 'TButton'); b.pack(**pack); 
        if track: self.buttons.append(b)
        return b
    def label(self,parent,text='',style='TLabel',**pack):
        w=ttk.Label(parent,text=text,style=style); w.pack(**pack); return w
    def build(self):
        header=ttk.Frame(self,padding=(24,18,24,14))
        header.pack(fill='x')
        left=ttk.Frame(header)
        left.pack(side='left')
        if self.brand_icon is not None:
            ttk.Label(left,image=self.brand_icon).pack(side='left',padx=(0,10))
        brand=ttk.Frame(left)
        brand.pack(side='left')
        ttk.Label(brand,text='BR STUDIO',style='Title.TLabel').pack(anchor='w')
        self.label(brand,'Game localization','Muted.TLabel',anchor='w')
        right=ttk.Frame(header); right.pack(side='right'); self.lang_button=ttk.Button(right,text='AR / EN',command=self.toggle_language); self.lang_button.pack(side='right',padx=(8,0)); self.btn(right,'Open project',self.open_project,side='left',padx=4); self.btn(right,'Save project',self.save_project,side='left',padx=4); self.btn(right,'Repair Arabic display',self.display_options,side='left',padx=4); self.btn(right,'New game',self.choose_guided_root,True,side='left',padx=4)
        tk.Frame(self,bg=ACCENT,height=3).pack(fill='x',padx=24,pady=(0,10))
        body=ttk.Frame(self); body.pack(fill='both',expand=True,padx=24,pady=(4,10)); nav=ttk.Frame(body,style='Panel.TFrame',padding=12,width=205); nav.pack(side='left',fill='y',padx=(0,14)); nav.pack_propagate(False); self.label(nav,'WORKSPACE','Panel.TLabel',anchor='w',pady=(6,14));
        self.pages={}; self.navs={}; self.content=ttk.Frame(body); self.content.pack(side='left',fill='both',expand=True)
        for name,txt in [('guided','Quick localization'),('project','Game files'),('review','Translation'),('delivery','Export / restore'),('settings','Advanced settings')]:
            b=ttk.Button(nav,text=txt,command=lambda n=name:self.show(n),style='Nav.TButton'); b.pack(fill='x',pady=3,side='bottom' if name=='settings' else 'top'); self.navs[name]=b; p=ttk.Frame(self.content); self.pages[name]=p
        self.build_project(self.pages['project']); self.build_review(self.pages['review']); self.build_settings(self.pages['settings']); self.build_delivery(self.pages['delivery']); self.build_guided(self.pages['guided']); self.show('guided');
        bottom=ttk.Frame(self,padding=(24,0,24,14)); bottom.pack(fill='x',side='bottom',before=body); self.progress=ttk.Progressbar(bottom,mode='determinate',length=180); self.progress.pack(side='right',padx=8); self.stop=ttk.Button(bottom,text='Stop',command=self.request_stop,state='disabled'); self.stop.pack(side='right'); ttk.Label(bottom,textvariable=self.status,style='Muted.TLabel',wraplength=730).pack(side='left')
    def show(self,name):
        for p in self.pages.values(): p.pack_forget()
        self.pages[name].pack(fill='both',expand=True); self.current_page=name
        for n,b in self.navs.items(): b.configure(style='Accent.TButton' if n==name else 'Nav.TButton')
    def heading(self,parent,title,subtitle):
        self.label(parent,title,'Section.TLabel',anchor='w'); self.label(parent,subtitle,'Muted.TLabel',anchor='w',pady=(4,12))
    def tree(self,parent,columns,widths):
        frame=ttk.Frame(parent); frame.pack(fill='both',expand=True); tree=ttk.Treeview(frame,columns=columns,show='headings',selectmode='extended'); sb=ttk.Scrollbar(frame,orient='vertical',command=tree.yview); tree.configure(yscrollcommand=sb.set); sb.pack(side='right',fill='y'); tree.pack(side='left',fill='both',expand=True)
        for col,w in zip(columns,widths): tree.heading(col,text=col.upper()); tree.column(col,width=w,minwidth=45,stretch=col in ('File','Source','Arabic'))
        tree.tag_configure('approved',foreground=GREEN); tree.tag_configure('error',foreground=AMBER); tree.tag_configure('alt',background='#162336'); return tree
    def build_guided(self,parent):
        panel=ttk.Frame(parent,padding=18)
        panel.pack(fill='both',expand=True)
        self.guided_labels=[]
        def label(ar,en,style='TLabel'):
            widget=ttk.Label(panel,style=style,wraplength=760)
            widget.pack(anchor='e',pady=4)
            self.guided_labels.append((widget,ar,en))
        def button(parent,ar,en,command,accent=False,**placement):
            widget=self.btn(parent,'',command,accent,**placement)
            self.guided_labels.append((widget,ar,en))
        label('تعريب اللعبة','Game localization','Section.TLabel')
        row=ttk.Frame(panel)
        row.pack(fill='x',pady=6)
        self.game_picker=ttk.Combobox(row,state='readonly',width=35)
        self.game_picker.pack(side='right',fill='x',expand=True)
        self.game_picker.bind('<<ComboboxSelected>>',self.choose_detected_game)
        button(row,'تحديث الألعاب','Refresh games',self.refresh_games,side='right',padx=4)
        button(row,'تصفح المجلد','Browse folder',self.choose_guided_root,side='right',padx=4)
        ttk.Label(panel,textvariable=self.root_label,style='Muted.TLabel',wraplength=750).pack(anchor='e')
        scan_row=ttk.Frame(panel)
        scan_row.pack(fill='x',pady=6)
        button(scan_row,'فحص اللعبة وتركيب عيّنة','Scan game and install sample',
               lambda:self.start_guided(True),True,side='right')
        button(scan_row,'فحص نظام الترجمة','Inspect localization',
               lambda:__import__('language_inspector').show_report(self),side='right',padx=6)
        review=ttk.Frame(panel)
        review.pack(fill='x',pady=4)
        controls=ttk.Frame(review)
        controls.pack(side='right',fill='y')
        self.guided_photo=ttk.Label(review)
        self.guided_photo.pack(side='left',fill='both',expand=True)
        button(controls,'التقاط نافذة اللعبة','Capture game window',self.capture_guided_test,anchor='e')
        button(controls,'فتح صورة اختبار','Open test screenshot',self.open_guided_image,anchor='e',pady=4)
        self.guided_checks={}
        for key,ar,en in (
            ('spacing','الحروف مفصولة','Disconnected letters'),
            ('direction','الكلمات أو الحروف معكوسة','Reversed words or letters'),
            ('boxes','مربعات أو رموز بدل الحروف','Boxes or symbols instead of letters'),
            ('stars','نجوم بدل النص','Stars instead of text'),
            ('empty','النص فارغ','Blank text'),
            ('original','اللغة الأصلية ما زالت ظاهرة','Original language still visible'),
            ('passed','العيّنة ظهرت سليمة داخل اللعبة','The sample displays correctly in the game'),
        ):
            state=tk.BooleanVar(master=self)
            self.guided_checks[key]=state
            widget=ttk.Checkbutton(controls,variable=state)
            widget.pack(anchor='e')
            self.guided_labels.append((widget,ar,en))
            self.buttons.append(widget)
        button(panel,'ترجمة وتثبيت كامل','Translate and install',lambda:self.start_guided(False),True,anchor='e',pady=8)
        self.guided_games=[]
        self.guided_trial=None
        self.guided_repair={}
        self.game_discovery_job=self.after(600,self.initial_game_discovery)

    def initial_game_discovery(self):
        self.game_discovery_job=None
        self.refresh_games()

    def refresh_games(self):
        from game_library import discover_games
        if self.busy:
            return
        self.work('Discovering installed games…',lambda:discover_games(self.cancel.is_set),self.show_detected_games)

    def show_detected_games(self,games):
        self.guided_games=games
        self.game_picker.configure(values=[f'{label} — {path}' for label,path in games])
        if self.language=='ar':
            self.status.set(f'الألعاب المكتشفة: {len(games)}' if games else
                            'لم تُكتشف ألعاب. اختر مجلد اللعبة يدويًا.')
        else:
            self.status.set(f'Installed games found: {len(games)}' if games else
                            'No games detected. Browse to the game folder.')

    def choose_detected_game(self,_event=None):
        index=self.game_picker.current()
        if self.busy or index<0 or not self.guard():
            return
        self.set_game_root(self.guided_games[index][1],page='guided')

    def choose_guided_root(self):
        if self.busy or not self.guard():
            return
        path=self.file_dialog(filedialog.askdirectory,title='Select game installation folder')
        if path:
            self.set_game_root(path,page='guided')

    def set_game_root(self,path,page='project'):
        self.root_path=Path(path)
        self.extracted_all=False
        self.extraction_details=[]
        self.extraction_counts=None
        self.docs=[]
        self.files=[]
        self.scan_signals=[]
        self.selected=set()
        self.active=None
        self.project_path=None
        self.dirty=False
        self.guided_trial=None
        self.guided_repair={}
        self.guided_photo.configure(image='')
        self.guided_photo.image=None
        for state in self.guided_checks.values():
            state.set(False)
        self.clear_editor()
        self.refresh_entries()
        self.root_label.set(str(path))
        self.show(page)
        if page=='project':
            self.rescan()

    def open_guided_image(self):
        name=self.file_dialog(filedialog.askopenfilename,title='Open test screenshot',
                              filetypes=[('Image','*.png *.jpg *.jpeg *.bmp')])
        if name:
            from PIL import Image
            try:
                with Image.open(name) as image:
                    self.display_guided_image(image.copy())
            except (OSError, ValueError) as error:
                self.fail(error)

    def display_guided_image(self,image):
        from PIL import ImageTk
        image.thumbnail((460,230))
        self.guided_photo.image=ImageTk.PhotoImage(image,master=self)
        self.guided_photo.configure(image=self.guided_photo.image)

    def capture_guided_test(self, *, launch=False, targets=None):
        from game_capture import capture
        if self.busy or not self.root_path:
            return
        ar = self.language == 'ar'
        root = self.root_path.resolve()
        if targets is not None:
            self.guided_targets = tuple(targets)
        targets = getattr(self, 'guided_targets', ()) if self.guided_trial == root else ()
        def done(result):
            if result is None:
                self.status.set('توقف التقاط نافذة اللعبة.' if ar else 'Game capture cancelled.')
                return
            image, matched = result
            self.display_guided_image(image)
            if matched:
                self.status.set('تم التقاط نافذة اللعبة وعُثر على نص من العيّنة. راجع شكل الحروف.' if ar else
                                'Captured the game window and found sample text. Review the letters.')
            else:
                self.status.set('تم التقاط نافذة اللعبة. تعذّر تأكيد ظهور العيّنة في هذا المشهد.' if ar else
                                'Captured the game window. Sample text could not be confirmed in this scene.')
        self.work('تشغيل اللعبة والتقاط العيّنة…' if ar else 'Launching and capturing the sample…',
                  lambda:capture(root,self.cancel.is_set,launch=launch,wait=65 if launch else 12,targets=targets),done)

    def start_guided(self,sample):
        from urllib.parse import urlparse
        from guided_workflow import run
        if self.busy:
            return
        if not self.root_path:
            return self.choose_guided_root()
        problems={name for name,state in self.guided_checks.items() if name!='passed' and state.get()}
        root=self.root_path.resolve()
        if not sample and (self.guided_trial!=root or problems or not self.guided_checks['passed'].get()):
            return self.fail('اختبر العيّنة داخل اللعبة وأكد سلامتها قبل التثبيت الكامل.' if self.language=='ar' else
                             'Check the installed sample in the game and confirm it displays correctly.')
        if sample and problems & {'empty','original'}:
            return self.fail('تحقق من لغة اللعبة النشطة وتقرير الفحص. قد يكون الملف النشط مختلفًا عن الملف الذي تم تعريبه.' if self.language=='ar' else
                             'Check the active in-game language and the inspection report. The game may be using a different localization file.')
        repair=self.guided_repair.copy()
        if sample and problems & {'spacing','direction'}:
            repair['visual_compat']=True
        if sample and problems & {'boxes','stars'}:
            repair['auto_font']=True
        try:
            api=self.api()
            batch=int(self.batch.get())
            if not 1<=batch<=(128 if getattr(api,'local',False) else 30):
                raise ValueError('Invalid translation batch size')
        except (ValueError,TypeError) as error:
            return self.fail(error)
        if not self.local_consent(api):
            return
        if not getattr(api,'local',False) and urlparse(api.url).hostname not in {'127.0.0.1','localhost','::1'}:
            if not self.dialog(messagebox.askyesno,'Remote AI','Game text and context will be sent to the selected API. This may incur costs. Continue?',parent=self):
                return
        prompt=('أغلق اللعبة قبل التثبيت. سيحفظ البرنامج نسخة احتياطية.' if self.language=='ar' else
                'Close the game before installing. Studio will save a backup.')
        if not self.dialog(messagebox.askyesno,'BR Studio',prompt,parent=self):
            return
        if sample:
            self.guided_trial=None
            self.guided_checks['passed'].set(False)
        def done(result):
            self.last_patch=result['patch']
            if result.get('external') and not result['files']:
                def installed(count):
                    done({**result,'files':count,'external':False})
                return self.install_hitman(result['patch'],on_installed=installed)
            if not result['files']:
                return self.fail('لم يثبت البرنامج أي ملفات ترجمة.' if self.language=='ar' else 'No translation files were installed.')
            if sample:
                self.guided_trial=root
                self.guided_repair=repair
                for state in self.guided_checks.values():
                    state.set(False)
                self.guided_photo.configure(image='')
                self.guided_photo.image=None
                return self.capture_guided_test(launch=True,targets=result.get('sample_targets', ()))
            else:
                notice=('تم التثبيت وحفظ النسخة الاحتياطية.' if self.language=='ar' else
                        'Translation installed and backup saved.')
            self.status.set(notice)
        self.work('Scanning localization and preparing translation…',
                  lambda:run(root,api,HOME/'memory.sqlite3',HOME,sample=sample,
                             cancel=self.cancel.is_set,stage=lambda message:self.events.put(('status',message)),
                             batch=batch,**repair),done)

    def build_project(self,p):
        self.heading(p,'Game files','Discover localization files; select only files that contain player-visible text.'); card=ttk.Frame(p,style='Panel.TFrame',padding=14); card.pack(fill='x',pady=(0,12)); ttk.Label(card,textvariable=self.root_label,style='Panel.TLabel',wraplength=830).pack(anchor='w'); ttk.Label(card,textvariable=self.engine_label,style='Panel.TLabel',foreground=ACCENT,wraplength=830).pack(anchor='w',pady=(6,0))
        actions=ttk.Frame(p)
        actions.pack(fill='x',pady=(0,8))
        self.btn(actions,'Auto extract',self.auto_extract,True,side='right')
        self.btn(actions,'Translate and install PAK images',self.quick_pak_images,side='right',padx=4)
        self.inspect_button=ttk.Button(actions,command=lambda: __import__('language_inspector').show_report(self)); self.inspect_button.pack(side='left',padx=4); self.buttons.append(self.inspect_button)
        self.btn(actions,'File options',self.toggle_file_options,side='left')
        self.btn(actions,'Extraction report',self.show_extraction_details,side='left',padx=4)
        advanced=ttk.Frame(p)
        self.file_options=advanced
        bar=ttk.Frame(advanced)
        bar.pack(fill='x',pady=(0,8))
        ttk.Entry(bar,textvariable=self.file_search,width=23).pack(side='left',padx=(0,8))
        self.btn(bar,'Rescan',self.rescan,side='left',padx=3)
        self.btn(bar,'Select visible',self.select_visible,side='left',padx=3)
        self.btn(bar,'Clear selection',self.clear_selection,side='left',padx=3)
        self.btn(bar,'Extract selected',self.extract,side='right')
        self.file_tree=self.tree(advanced,('Selected','File','Adapter'),(80,560,180))
        self.file_tree.bind('<Double-1>',self.toggle_file)
        self.file_tree.bind('<space>',self.toggle_file)
        self.file_search.trace_add('write',lambda *_: self.refresh_files())
        footer=ttk.Frame(advanced)
        footer.pack(fill='x',pady=(8,0))
        ttk.Checkbutton(footer,text='Advanced: all eligible JSON strings (riskier; review carefully)',variable=self.all_strings).pack(side='left')
        self.file_count=ttk.Label(footer,text='0 selected',style='Muted.TLabel')
        self.file_count.pack(side='right')

    def toggle_file_options(self):
        if self.file_options.winfo_manager(): self.file_options.pack_forget()
        else: self.file_options.pack(fill='both',expand=True)

    def show_extraction_details(self):
        if not self.extraction_counts and not self.scan_signals:
            return self.dialog(messagebox.showinfo,'Extraction report','No extraction run yet.',parent=self)
        report=[]
        if self.extraction_counts:
            discovered,selected,attempted,with_text=self.extraction_counts
            for label,value in (
                ('Candidate files',discovered),('Selected files',selected),('Attempted files',attempted),
                ('Files with text in this run',with_text),('Total strings in project',sum(len(d.entries) for d in self.docs))
            ):
                report.append(f'{self.t(label)}  {value}')
        if self.scan_signals:
            report.extend(['',self.t('Detected formats'),*self.scan_signals])
        if self.extraction_details:
            report.extend(['',self.t('Files skipped or partially read'),
                           *(f'{name}  |  {self.t(reason)}' for name,reason in self.extraction_details)])
        dialog=tk.Toplevel(self)
        dialog.title(self.t('Extraction report'))
        dialog.transient(self)
        dialog.geometry('840x520')
        panel=ttk.Frame(dialog,padding=12)
        panel.pack(fill='both',expand=True)
        text=tk.Text(panel,wrap='word',font=(FONT,11),bg=PANEL,fg=FG,padx=10,pady=10)
        scrollbar=ttk.Scrollbar(panel,command=text.yview)
        text.configure(yscrollcommand=scrollbar.set)
        scrollbar.pack(side='right',fill='y')
        text.pack(side='left',fill='both',expand=True)
        text.insert('1.0','\n'.join(report))
        text.configure(state='disabled')
        text.focus_set()

    def build_review(self,p):
        self.heading(p,'Translation desk','Translate in context, inspect warnings, and explicitly approve the final Arabic text.'); cards=ttk.Frame(p); cards.pack(fill='x',pady=(0,10));
        for name,var in self.stats.items():
            c=ttk.Frame(cards,style='Panel.TFrame',padding=(14,8)); c.pack(side='left',fill='x',expand=True,padx=(0,7)); self.label(c,name.upper(),'Panel.TLabel',anchor='w'); ttk.Label(c,textvariable=var,style='Metric.TLabel').pack(anchor='w')
        bar=ttk.Frame(p); bar.pack(fill='x',pady=(0,7)); ttk.Entry(bar,textvariable=self.search,width=20).pack(side='left',padx=(0,6)); self.localized_combo(bar,self.filter,['All','pending','draft','existing','approved','error','Warnings'],12).pack(side='left'); self.btn(bar,'Approve clean drafts',self.approve_clean,side='right',padx=3); self.btn(bar,'Translate pending',self.start_translation,True,side='right',padx=3)
        scope=ttk.Frame(p,style='Panel.TFrame',padding=(12,8)); scope.pack(fill='x',pady=(0,8)); self.scope_check=ttk.Checkbutton(scope,text='Include menus, interface & other game text',variable=self.include_menus,command=self.scope_changed,style='Panel.TCheckbutton'); self.scope_check.pack(anchor='w'); self.btn(scope,'Extraction report',self.show_extraction_details,anchor='e'); ttk.Label(scope,textvariable=self.scope_text,style='Panel.TLabel',foreground=MUTED).pack(anchor='w',pady=(3,0)); self.scope_text.set('Dialogue only • menus and unidentified text excluded from translation and export')
        pane=ttk.Panedwindow(p,orient='vertical'); pane.pack(fill='both',expand=True); tableframe=ttk.Frame(pane); pane.add(tableframe,weight=2); self.entry_tree=self.tree(tableframe,('Status','Category','Source','Arabic','File'),(86,115,280,280,155)); self.entry_tree.configure(height=5); self.entry_tree.bind('<<TreeviewSelect>>',self.pick_entry); self.search.trace_add('write',lambda *_: self.refresh_entries()); self.filter.trace_add('write',lambda *_: self.refresh_entries())
        ed=ttk.Frame(pane,padding=(0,8,0,0)); pane.add(ed,weight=2); ttk.Label(ed,textvariable=self.editor_title,style='Muted.TLabel',wraplength=900).pack(anchor='w'); cols=ttk.Frame(ed); cols.pack(fill='both',expand=True,pady=5)
        cols.columnconfigure(0,weight=1,uniform='editor'); cols.columnconfigure(1,weight=1,uniform='editor'); cols.rowconfigure(0,weight=1)
        for i,(k,label) in enumerate([('source_box','ORIGINAL'),('target_box','ARABIC / EDITABLE')]):
            f=ttk.Frame(cols); f.grid(row=0,column=i,sticky='nsew',padx=(0,5)); self.label(f,label,'Muted.TLabel',anchor='w'); t=tk.Text(f,height=3,width=1,bg=PANEL,fg=FG,insertbackground=FG,relief='flat',wrap='word',font=(FONT,12),padx=10,pady=8,undo=True); t.pack(fill='both',expand=True); setattr(self,k,t)
        self.source_box.configure(state='disabled'); self.target_box.tag_configure('rtl',justify='right'); self.target_box.bind('<KeyRelease>',lambda _:self.target_box.tag_add('rtl','1.0','end')); row=ttk.Frame(ed); row.pack(fill='x',side='bottom',before=cols); ttk.Label(row,textvariable=self.warning,foreground=AMBER,wraplength=550).pack(side='left'); self.btn(row,'Reset to pending',self.reset_entry,side='right',padx=3); self.btn(row,'Save draft',lambda:self.save_entry(False),side='right',padx=3); self.btn(row,'Approve',lambda:self.save_entry(True),True,side='right',padx=3)
    def build_settings(self,p):
        self.heading(p,'AI & glossary','Choose offline translation or an optional cloud provider.'); card=ttk.Frame(p,style='Panel.TFrame',padding=18); card.pack(fill='x');
        row=ttk.Frame(card,style='Panel.TFrame'); row.pack(fill='x',pady=(0,10)); self.label(row,'PROVIDER PRESETS','Panel.TLabel',side='left',padx=(0,12));
        for name,url in [('OPUS • Turbo',local_mt.OPUS_URL),('Local • Free',local_mt.LOCAL_URL),('OpenAI','https://api.openai.com/v1'),('Groq','https://api.groq.com/openai/v1'),('LM Studio','http://127.0.0.1:1234/v1'),('Ollama','http://127.0.0.1:11434/v1')]: self.btn(row,name,lambda n=name,u=url:self.select_provider(n,u),side='left',padx=3)
        self.label(card,'OPUS: use downloaded files. MADLAD: one-time 3 GB download. GPU cooling protection is automatic.','Panel.TLabel',anchor='w',pady=(0,6))
        self.provider_fields=[]
        for label,var,secret in [('Base URL',self.endpoint,False),('Model (auto or advanced)',self.model,False),('API key (session only)',self.key,True)]:
            f=ttk.Frame(card,style='Panel.TFrame'); f.pack(fill='x',pady=5); ttk.Label(f,text=label,style='Panel.TLabel',width=24).pack(side='left'); field=ttk.Entry(f,textvariable=var,show='•' if secret else ''); field.pack(side='left',fill='x',expand=True); self.provider_fields.append(field)
        def sync_provider_fields(*_):
            local=self.endpoint.get() in local_mt.LOCAL_MODELS
            for field in self.provider_fields: field.configure(state='readonly' if local else 'normal')
        self.endpoint.trace_add('write',sync_provider_fields); sync_provider_fields()
        f=ttk.Frame(card,style='Panel.TFrame'); f.pack(fill='x',pady=8); ttk.Label(f,text='Translation quality',style='Panel.TLabel',width=24).pack(side='left'); self.localized_combo(f,self.mode,['Fast','Professional','Maximum'],18).pack(side='left'); ttk.Label(f,text='Batch size',style='Panel.TLabel').pack(side='left',padx=(18,5)); ttk.Spinbox(f,from_=1,to=128,textvariable=self.batch,width=5).pack(side='left'); self.btn(f,'Test connection',self.test_api,side='right'); self.btn(f,'Speed test',self.speed_test,side='right',padx=4);
        self.label(p,'Local: Maximum improves search, not contextual review. Use exact glossary phrases. Cloud: AI review passes.','Muted.TLabel',anchor='w',pady=10); self.label(p,'Glossary & game context','Section.TLabel',anchor='w',pady=(10,3)); self.label(p,'Example: Joel = جويل | Fireflies = اليراعات | tone = gritty, mature, post-apocalyptic','Muted.TLabel',anchor='w'); self.glossary=tk.Text(p,height=6,bg=PANEL,fg=FG,insertbackground=FG,relief='flat',wrap='word',font=(FONT,11),padx=10,pady=8); self.glossary.pack(fill='both',expand=True,pady=8); self.btn(p,'Save settings',self.save_settings,True,anchor='e')
    def build_delivery(self,p):
        self.heading(p,'Export & restore','Only approved translations are exported. Original files stay unchanged until you choose Install.');
        for title,description,button,fn in [('Export translation','Create a separate folder containing translated files and a SHA-256 manifest.','Export patch',self.export_patch),('Install with backup','Automatically back up and verify every affected file before installation. Backups are kept outside the game.','Install patch',self.install_patch),('Restore original files','Restore the latest backup for this game, or select an older backup manually. Updated files are protected.','Restore latest backup',self.restore_latest),('Choose backup','Select an existing backup from a different location.','Choose backup',self.restore_patch)]:
            c=ttk.Frame(p,style='Panel.TFrame',padding=18); c.pack(fill='x',pady=(0,10)); l=ttk.Frame(c,style='Panel.TFrame'); l.pack(side='left',fill='x',expand=True); self.label(l,title,'Panel.TLabel',anchor='w'); ttk.Label(l,text=description,style='Panel.TLabel',foreground=MUTED,wraplength=590).pack(anchor='w',pady=(5,0)); self.btn(c,button,fn,accent=title=='Export translation',side='right',padx=(10,0))
        trials=ttk.Frame(p); trials.pack(fill='x',pady=(0,8))
        self.btn(trials,'Export Arabic test sample',lambda:self.export_patch(sample=True),side='right')
        self.trial_button=ttk.Button(trials,command=self.review_sample); self.trial_button.pack(side='right',padx=6); self.buttons.append(self.trial_button)
        self.label(p,'Engine compatibility','Section.TLabel',anchor='w',pady=(12,5)); ttk.Label(p,text='Native: RPG Maker, JSON, CSV/TSV, PO, SRT/VTT, Ren’Py translations, ZIP-based text archives.\nAOT3 Katana ARC: Arabic font and shaping for the tested PC build (English slot).\nExperimental: Unity bundles, TextAsset and English StringTable.\nExperimental: English Unreal LOCRES v1–3 and unencrypted PAK. IoStore, Godot PCK, Telltale, GameMaker: detection only.',style='Muted.TLabel',wraplength=850,justify='left').pack(anchor='w')
        self.label(p,'Additional formats: Unreal PAK, Bethesda STRINGS, GNU MO, ASS/SSA, XLIFF, RESX, LANG, PROPERTIES.','Muted.TLabel',anchor='w')
    def load_settings(self):
        try:
            d=json.loads(self.config_path.read_text('utf-8')); self.endpoint.set(d.get('endpoint',self.endpoint.get())); self.model.set(d.get('model') or local_mt.LOCAL_MODELS.get(self.endpoint.get(),'auto')); self.mode.set(d.get('mode','Maximum')); self.batch.set(str(d.get('batch',30 if self.endpoint.get() in local_mt.LOCAL_MODELS else 8))); self.glossary.insert('1.0',d.get('glossary',''))
        except (OSError,ValueError): pass
    def save_settings(self):
        try: core.atomic_write(self.config_path,json.dumps({'endpoint':self.endpoint.get(),'model':self.model.get(),'mode':self.mode.get(),'batch':self.batch.get(),'glossary':self.glossary.get('1.0','end-1c')},ensure_ascii=False,indent=2).encode()); self.status.set('Settings saved • API key is not stored')
        except Exception as e: self.fail(e)
    def fail(self,e): self.status.set('Operation failed'); self.dialog(messagebox.showerror,'BR Studio',str(e),parent=self)
    def guard(self): return not (self.dirty or (self.active and self.target_box.get('1.0','end-1c')!=self.active.target)) or self.dialog(messagebox.askyesno,'Unsaved work','Discard unsaved translation changes?',parent=self)
    def choose_root(self):
        if self.busy or not self.guard():
            return
        path=self.file_dialog(filedialog.askdirectory,title='Select game installation folder')
        if path:
            self.set_game_root(path)

    def display_options(self):
        if self.busy or self.screen_translation is not None: return
        window=tk.Toplevel(self)
        window.title(self.t('Repair Arabic display'))
        window.transient(self)
        window.resizable(False,False)
        layout=ttk.Frame(window,padding=20)
        layout.pack(fill='both',expand=True)
        self.label(layout,'Repair Arabic display','Section.TLabel',anchor='w')
        shaped=tk.BooleanVar(master=window,value=False)
        full=tk.BooleanVar(master=window,value=False)

        def add_option(title,description,action):
            self.label(layout,description,'Muted.TLabel',anchor='w',pady=(13,3))
            def run():
                window.withdraw()
                try: action()
                finally: window.destroy()
            self.btn(layout,title,run,track=False,anchor='w')

        add_option('Automatically repair embedded Unity fonts',
                   'Detect the game’s global TextMesh Pro fallback and add missing Arabic glyphs.',
                   lambda:self.export_patch(sample=not full.get(),auto_font=True))
        add_option('Read text in a game image',
                   'Select a PNG from the game folder to extract visible text.',
                   self.import_image_text)
        add_option('Export joined Arabic',
                   'For Arabic that is readable but disconnected or reversed.',
                   lambda:self.export_patch(sample=not full.get(),visual_compat=True))
        add_option('Repair a game font',
                   'For boxes or bars, select a static TrueType file already used by the game.',
                   lambda:self.repair_game_font(shaped.get(),sample=not full.get()))
        ttk.Checkbutton(layout,text=self.t('Also join letters and fix reading direction'),
                        variable=shaped).pack(anchor='w',pady=(8,0))
        ttk.Checkbutton(layout,text=self.t('Apply to all approved text'),
                        variable=full).pack(anchor='w',pady=(4,0))
        add_option('Show saved Arabic',
                   'For embedded fonts, match visible original English to approved text and draw it above the game.',
                   self.start_saved_display)
        add_option('Screen translation',
                   'Translate new on-screen text using the local model.',
                   self.start_screen_translation)

    def import_image_text(self):
        if not self.root_path: return self.fail('Select the original game folder first.')
        selected=self.file_dialog(filedialog.askopenfilename,title='Select a game PNG',
                                  initialdir=str(self.root_path),filetypes=[('PNG image','*.png')])
        if not selected: return
        try:
            rel=Path(selected).resolve().relative_to(self.root_path.resolve()).as_posix()
            core.safe_path(self.root_path,rel)
        except ValueError:
            return self.fail('Select a PNG inside the game folder.')
        self.work('Extracting localization strings…',
                  lambda:core.extract_files(self.root_path,[rel],cancel=self.cancel.is_set),
                  lambda result:self.extracted(result,1,1,self.all_strings.get()))

    def repair_game_font(self,visual_compat,*,sample=True):
        if not self.docs or not self.root_path:
            return self.fail('Open a saved project with approved translations first.')
        selected=self.file_dialog(filedialog.askopenfilename,title='Choose the TrueType font used by this game',
                                  initialdir=str(self.root_path),filetypes=[('TrueType font','*.ttf')])
        if not selected: return
        try:
            relative=Path(selected).resolve().relative_to(self.root_path.resolve()).as_posix()
            core.safe_path(self.root_path,relative)
        except ValueError:
            return self.fail('Select a static TrueType font inside the game folder.')
        self.export_patch(sample=sample,visual_compat=visual_compat,repair_font=relative)

    def start_saved_display(self):
        if self.busy or self.screen_translation is not None: return
        if sys.platform!='win32': return self.fail('Screen translation is available on Windows.')
        from screen_overlay import ScreenTranslation
        overlay=ScreenTranslation(self,None,threading.Event(),'',saved_only=True)
        if not overlay.saved:
            return self.fail('Open a saved project with approved translations first.')
        self.screen_translation=overlay
        overlay.select_region()

    def start_screen_translation(self):
        if self.busy or self.screen_translation is not None: return
        if sys.platform!='win32': return self.fail('Screen translation is available on Windows.')
        from screen_overlay import ScreenTranslation
        stop=threading.Event()
        models=HOME/'models'
        opus=models/local_mt.OPUS_ID
        model=local_mt.OPUS_ID if all((opus/name).is_file() for name in local_mt.OPUS_FILES) else local_mt.MODEL_ID
        api=local_mt.LocalAPI(models/model,cancel=stop.is_set,model=model)
        if not self.local_consent(api): return
        api.mode='Fast'
        glossary=self.glossary.get('1.0','end-1c')
        self.screen_translation=ScreenTranslation(self,api,stop,glossary)
        self.screen_translation.select_region()

    def request_stop(self):
        self.cancel.set(); self.stop.configure(state='disabled'); self.status.set('Stopping after current batch…')
    def work(self,label,fn,done,indeterminate=True):
        if self.busy or self.screen_translation is not None: return
        self.busy=True; self.cancel.clear(); self.status.set(label); self.done=done; self.work_started=time.monotonic(); self.last_stats=0
        for b in self.buttons: b.configure(state='disabled')
        self.scope_check.configure(state='disabled'); self.stop.configure(state='normal'); self.progress.configure(mode='indeterminate' if indeterminate else 'determinate',value=0)
        if indeterminate: self.progress.start(12)
        def runner():
            try: self.events.put(('done',fn()))
            except Exception as e: self.events.put(('error',str(e)))
        threading.Thread(target=runner,daemon=True).start()
    def poll(self):
        try:
            for _ in range(150):
                typ,val=self.events.get_nowait()
                if typ=='progress':
                    self.progress['value']+=1; self.update_row(val)
                    now=time.monotonic(); n=int(self.progress['value']); total=int(self.progress['maximum']); elapsed=max(.01,now-self.work_started)
                    if not self.cancel.is_set():
                        eta=max(0,round((total-n)*elapsed/max(n,1)/60)); self.status.set(f'Translating • {n}/{total} • {n/elapsed*60:.0f} texts/min • ~{eta} min remaining')
                    if now-self.last_stats>=2: self.update_stats(); self.last_stats=now
                elif typ=='status':
                    if not self.cancel.is_set(): self.status.set(val)
                else:
                    self.busy=False; self.progress.stop(); self.progress.configure(mode='determinate'); self.stop.configure(state='disabled'); self.scope_check.configure(state='normal')
                    for b in self.buttons: b.configure(state='normal')
                    if typ=='error': self.refresh_entries(); self.update_stats(); self.fail(val)
                    else:
                        try: self.done(val)
                        except Exception as e: self.fail(e)
        except queue.Empty: pass
        self.poll_job=self.after(100,self.poll)
    def rescan(self):
        if not self.root_path: return self.choose_root()
        root=self.root_path; self.work('Scanning game folder…',lambda:core.scan(root),self.scanned)
    def scanned(self,result):
        self.files,self.scan_signals=result
        self.selected=set(self.files)
        summary='  •  '.join(self.scan_signals)
        self.engine_label.set('Detected: '+summary if summary else 'Loose localization files / unknown engine')
        self.refresh_files()
        self.status.set(f'Scan complete • {len(self.files)} candidate files')
        if not self.files: self.status.set(self.empty_scan_message())
    def empty_scan_message(self):
        if core.AOT3_SIGNAL in self.scan_signals: return 'AOT3 uses packed ARC text. This version cannot extract it.'
        if self.scan_signals: return 'No supported text files found. Detected formats may need a game-specific extractor.'
        return 'No supported text files found in this folder.'
    def refresh_files(self):
        self.file_tree.delete(*self.file_tree.get_children()); self.file_row={}; q=self.file_search.get().casefold();
        for i,f in enumerate(self.files):
            if q not in f.casefold(): continue
            iid=str(i); self.file_row[iid]=f; self.file_tree.insert('','end',iid=iid,values=('✓' if f in self.selected else '—',f,'RPG Maker' if core.rpg_file(f) else Path(f).suffix.upper()[1:]),tags=('alt',) if i%2 else ())
        self.file_count.configure(text=self.t(f'{len(self.selected)} selected / {len(self.files)} files'))
    def toggle_file(self,event=None):
        if self.busy: return
        for iid in self.file_tree.selection():
            f=self.file_row.get(iid)
            if f:
                if f in self.selected: self.selected.remove(f)
                else: self.selected.add(f)
                self.file_tree.set(iid,'Selected','✓' if f in self.selected else '—')
        self.file_count.configure(text=self.t(f'{len(self.selected)} selected / {len(self.files)} files'))
    def select_visible(self): self.selected.update(self.file_row.values()); self.refresh_files()
    def clear_selection(self): self.selected.clear(); self.refresh_files()
    def auto_extract(self):
        if not self.files: return self.fail(self.empty_scan_message())
        self.selected=set(self.files); self.refresh_files(); self.extract()
    def quick_pak_images(self):
        if self.busy: return
        if not self.root_path: return self.fail('Select the original game folder first.')
        selected=self.file_dialog(filedialog.askopenfilename,title='Select an Unreal PAK',
                                  initialdir=str(self.root_path),filetypes=[('Unreal PAK','*.pak')])
        if not selected: return
        root=self.root_path.resolve()
        try:
            relative=Path(selected).resolve().relative_to(root).as_posix()
            core.safe_path(root,relative)
            models=HOME/'models'
            opus=models/local_mt.OPUS_ID
            model=local_mt.OPUS_ID if all((opus/name).is_file() for name in local_mt.OPUS_FILES) else local_mt.MODEL_ID
            api=local_mt.LocalAPI(models/model,cancel=self.cancel.is_set,model=model)
        except (OSError,ValueError) as error:
            return self.fail(error)
        if not self.local_consent(api): return
        if self.active and self.target_box.get('1.0','end-1c')!=self.active.target:
            self.save_entry(False)
        glossary=self.glossary.get('1.0','end-1c')
        existing=list(self.docs)
        from pak_image_workflow import translate_install
        self.work('Translating and installing PAK images…',
                  lambda:translate_install(root,relative,api,HOME,existing,glossary,self.cancel.is_set),
                  self.quick_pak_done)

    def quick_pak_done(self,result):
        doc,installed,backup=result
        # Preserve other entries if this PAK was previously extracted as text.
        old=next((item for item in self.docs if item.relative==doc.relative),None)
        if old and old.sha==doc.sha:
            saved={entry.id:entry for entry in doc.entries}
            old.entries=[saved.pop(entry.id,entry) for entry in old.entries]+list(saved.values())
            old.data.update(doc.data)
        else:
            self.docs=core.merge_extraction(self.docs,[doc])
        self.dirty=True
        self.refresh_entries()
        self.show('review')
        if installed:
            self.delivery_done(f'Installed {installed} files • backup saved',backup)
        elif not self.cancel.is_set():
            self.status.set('No PAK image translations passed the export checks.')

    def extract(self):
        if self.busy: return
        if not self.selected: return self.fail(self.empty_scan_message() if self.root_path and not self.files else 'Select at least one file first.')
        if self.active and self.target_box.get('1.0','end-1c')!=self.active.target:
            self.save_entry(False)
        root=self.root_path
        selected=set(self.selected)
        discovered=len(self.files)
        all_strings=self.all_strings.get() or getattr(self,'extracted_all',False)
        def run():
            return core.extract_files(root,selected,all_strings,self.cancel.is_set)
        self.work('Extracting localization strings…',run,
                  lambda result:self.extracted(result,discovered,len(selected),all_strings))

    def extracted(self,result,discovered,selected,all_strings):
        documents,self.extraction_details,attempted=result
        self.extraction_counts=(discovered,selected,attempted,len(documents))
        self.docs=core.merge_extraction(self.docs,documents)
        self.extracted_all=all_strings or getattr(self,'extracted_all',False)
        self.active=None
        self.clear_editor()
        self.dirty=self.dirty or bool(documents)
        self.refresh_entries()
        self.show('review' if self.docs else 'project')
        if documents:
            self.status.set(f'Extracted {sum(len(d.entries) for d in documents)} strings • {len(self.extraction_details)} file issues')
        else:
            self.status.set('No supported text extracted. See the extraction report.')
            if attempted and not self.cancel.is_set():
                self.show_extraction_details()
    def entries(self): return [e for d in self.docs for e in d.entries if core.in_scope(e,self.include_menus.get())]
    def scope_changed(self,mark_dirty=True):
        if self.active and self.target_box.get('1.0','end-1c')!=self.active.target: self.save_entry(False)
        self.active=None; self.clear_editor(); self.refresh_entries()
        if mark_dirty and self.docs: self.dirty=True
    def update_scope(self):
        total=sum(len(d.entries) for d in self.docs); count=len(self.entries())
        label='Full translation' if self.include_menus.get() else 'Dialogue only'
        if total and not count:
            self.scope_text.set('No dialogue identified. Enable other game text to translate the entries shown below.')
        else:
            self.scope_text.set(f'{label} • {count} included / {total-count} excluded • applies to translation and export')
    def update_stats(self):
        self.update_scope(); es=self.entries(); self.stats['Total'].set(str(sum(len(d.entries) for d in self.docs))); self.stats['Drafts'].set(str(sum(e.status in {'draft','existing'} for e in es))); self.stats['Approved'].set(str(sum(e.status=='approved' for e in es))); self.stats['Needs review'].set(str(sum(bool(e.status=='error' or (e.target and e.issues() and e.status!='approved')) for e in es)))
    def visible(self,e):
        filt=self.filter.get(); q=self.search.get().casefold(); return (filt=='All' or filt==e.status or (filt=='Warnings' and (e.error or (e.target and e.issues())))) and q in (' '.join((e.source,e.target,e.file))).casefold()
    def update_row(self,e):
        vals=(self.t(e.status.upper()),self.t(core.category(e)),e.source.replace('\n',' ↵ '),e.target.replace('\n',' ↵ '),e.file); tags=(e.status,) if e.status in {'approved','error'} else ()
        if self.entry_tree.exists(e.id):
            if self.visible(e): self.entry_tree.item(e.id,values=vals,tags=tags)
            else: self.entry_tree.delete(e.id)
        elif self.visible(e): self.entry_tree.insert('','end',iid=e.id,values=vals,tags=tags)
    def refresh_entries(self):
        selected=self.active.id if self.active else None; self.entry_tree.delete(*self.entry_tree.get_children()); es=self.entries() or [e for doc in self.docs for e in doc.entries]; self.entry_index={e.id:e for e in es};
        for e in es:
            if self.visible(e): self.update_row(e)
        self.update_stats()
        if selected and self.entry_tree.exists(selected): self.entry_tree.selection_set(selected)
    def clear_editor(self):
        self.editor_title.set('Select an entry to review'); self.warning.set(''); self.source_box.configure(state='normal'); self.source_box.delete('1.0','end'); self.source_box.configure(state='disabled'); self.target_box.delete('1.0','end')
    def pick_entry(self,event=None):
        if self.busy: return
        ids=self.entry_tree.selection()
        if not ids: return
        e=self.entry_index.get(ids[0]);
        if not e or e is self.active: return
        if self.active and self.target_box.get('1.0','end-1c')!=self.active.target:
            if self.dialog(messagebox.askyesno,'Unsaved edit','Save previous edit as draft?',parent=self): self.save_entry(False,refresh=False)
        self.active=e; self.editor_title.set(e.file+'  •  '+e.context+'  •  '+str(e.path)); self.source_box.configure(state='normal'); self.source_box.delete('1.0','end'); self.source_box.insert('1.0',e.source); self.source_box.configure(state='disabled'); self.target_box.delete('1.0','end'); self.target_box.insert('1.0',e.target,'rtl'); self.warning.set(e.error or ('; '.join(e.issues()) if e.target else 'Not translated'))
    def save_entry(self,approve,refresh=True):
        if not self.active or self.busy: return
        e=self.active; target=self.target_box.get('1.0','end-1c'); issues=core.quality(e.source,target,e.context); hard=any(x.startswith(('Empty','Placeholders')) for x in issues)
        if approve and hard: return self.fail('; '.join(issues))
        if approve and issues and not self.dialog(messagebox.askyesno,'Review warning','\n'.join(issues)+'\nApprove anyway?',parent=self): return
        e.target=target; e.error='; '.join(issues); e.status='approved' if approve else 'draft'; self.dirty=True; self.warning.set(e.error or 'Ready'); self.update_row(e); self.update_stats()
    def reset_entry(self):
        if self.active:
            self.active.target=''; self.active.status='pending'; self.active.error=''; self.target_box.delete('1.0','end'); self.warning.set('Not translated'); self.dirty=True; self.update_row(self.active); self.update_stats()
    def approve_clean(self):
        if not self.dialog(messagebox.askyesno,'Approve clean drafts','Approve all drafts with no automatic warnings? Automatic checks cannot guarantee translation accuracy.',parent=self): return
        n=0
        for e in self.entries():
            if e.status in {'draft','existing'} and not e.issues(): e.status='approved'; n+=1
        self.dirty=True; self.refresh_entries(); self.status.set(f'{n} clean drafts approved')
    def select_provider(self,name,url):
        if self.endpoint.get().rstrip('/')!=url: self.key.set('')
        self.endpoint.set(url); self.model.set('auto')
        if url in local_mt.LOCAL_MODELS:
            self.model.set(local_mt.LOCAL_MODELS[url]); self.batch.set('128' if url==local_mt.OPUS_URL else '96'); self.key.set(''); self.status.set('Local translator selected • no API key'); return
        if name=='Groq':
            self.batch.set('2')
            if not self.key.get(): self.key.set(os.environ.get('GROQ_API_KEY',''))
        if name=='OpenAI' and not self.key.get(): self.key.set(os.environ.get('OPENAI_API_KEY',''))
        self.status.set('Provider selected • ready for API key or local server')
    def api(self):
        from urllib.parse import urlparse
        if self.endpoint.get().strip() in local_mt.LOCAL_MODELS:
            model=local_mt.LOCAL_MODELS[self.endpoint.get().strip()]
            return local_mt.LocalAPI(HOME/'models'/model,lambda msg:self.events.put(('status',msg)),self.cancel.is_set,model=model)
        key=self.key.get().strip(); host=urlparse(self.endpoint.get()).hostname
        if host=='api.openai.com':
            key=key or os.environ.get('OPENAI_API_KEY','')
            if not key: raise ValueError('OpenAI requires an API key. Enter it in AI & glossary.')
        if host=='api.groq.com':
            key=key or os.environ.get('GROQ_API_KEY','')
            if not key: raise ValueError('Groq requires an API key.')
        return core.API(self.endpoint.get(),self.model.get(),key)
    def local_consent(self,api):
        if not getattr(api,'local',False): return True
        if getattr(api,'model',None)==local_mt.OPUS_ID:
            missing=[n for n in local_mt.OPUS_FILES if not (api.folder/n).is_file()]
            if missing: self.fail('OPUS model files missing: '+', '.join(missing)+' • '+str(api.folder)); return False
            return True
        if all((api.folder/n).is_file() and (api.folder/n).stat().st_size==size for n,(size,_) in local_mt.FILES.items()): return True
        return self.dialog(messagebox.askyesno,'Local translation','First use downloads about 3 GB of model files. Game text stays on this PC. Download now?',parent=self)
    def test_api(self):
        try: api=self.api()
        except Exception as e: return self.fail(e)
        if not self.local_consent(api): return
        if getattr(api,'local',False): api.mode=self.mode.get()
        self.work('Testing API with a short translation…',lambda:api.request([{'id':'test','source':'Save game','context':'Menu button'}]),lambda r:self.api_tested(r))
    def speed_test(self):
        try: api=self.api()
        except Exception as e: return self.fail(e)
        if not getattr(api,'local',False): return self.fail('Speed test is for offline models only.')
        if not self.local_consent(api): return
        api.mode=self.mode.get(); samples=list(dict.fromkeys(e.source for e in self.entries() if core.in_scope(e,self.include_menus.get()) and 8<=len(e.source)<=220 and not core.tokens(e.source)))[:64]
        if len(samples)<4: samples=['We have to get out of here.','Cover me while I reload!','I thought you were dead.','What the hell happened here?','We are running out of time.','Stay behind me.','I will never forgive you.','The mission is not over yet.']
        def run():
            engine=api.prepare(); started=time.monotonic(); items=[{'id':str(i),'source':x,'category':'Dialogue'} for i,x in enumerate(samples)]; api.allow_partial=True
            translated=api.request(items); elapsed=max(.001,time.monotonic()-started); good=[(x['source'],translated[x['id']]) for x in items if x['id'] in translated and not core.quality(x['source'],translated[x['id']])]
            return engine.device,len(good),len(samples),elapsed,good[:3]
        def done(r):
            device,n,total,elapsed,examples=r; msg=f'{device.upper()} | {n}/{total} | {elapsed:.1f} s | {n/elapsed*60:.0f} texts/min\n\n'+'\n\n'.join(a+'\n'+b for a,b in examples)
            self.status.set('Speed test finished'); self.dialog(messagebox.showinfo,'Speed test',msg,parent=self,translate_message=False)
        self.work('Testing local translation speed…',run,done)
    def api_tested(self,r):
        self.status.set('API responded'); self.dialog(messagebox.showinfo,'API response',r['test'],parent=self,translate_message=False)
    def start_translation(self):
        if not self.docs: return self.fail('Extract game files first.')
        if not self.entries():
            return self.fail('No dialogue identified. Enable other game text to translate the entries shown below.')
        if self.active and self.target_box.get('1.0','end-1c')!=self.active.target: self.save_entry(False)
        try: api=self.api(); batch=int(self.batch.get()); assert 1<=batch<=(128 if getattr(api,'local',False) else 30)
        except Exception as e: return self.fail(str(e) or 'Batch size must be 1–128 locally or 1–30 for cloud')
        from urllib.parse import urlparse
        if not self.local_consent(api): return
        if not getattr(api,'local',False) and urlparse(api.url).hostname not in {'127.0.0.1','localhost','::1'} and not self.dialog(messagebox.askyesno,'Remote AI','Game text and context will be sent to the selected API. This may incur costs. Continue?',parent=self): return
        glossary=self.glossary.get('1.0','end-1c'); mode=self.mode.get(); include_menus=self.include_menus.get(); count=sum(e.status in {'pending','error'} and core.in_scope(e,include_menus) for e in self.entries());
        if not count: return self.fail('No pending entries. Reset an entry to translate it again.')
        self.dirty=True; self.active=None; self.clear_editor(); self.progress.configure(maximum=count)
        path=Path(self.project_path) if self.project_path else None; root=self.root_path; docs=self.docs; all_strings=getattr(self,'extracted_all',False)
        def run():
            mem=core.Memory(HOME/'memory.sqlite3'); last_save=time.monotonic(); started=last_save
            def checkpoint():
                if path: core.save_project(path,root,docs,all_strings,include_menus)
            def report(e):
                nonlocal last_save
                self.events.put(('progress',e))
                if path and time.monotonic()-last_save>=30:
                    checkpoint(); last_save=time.monotonic()
            try: core.translate(docs,api,glossary,mode,batch,mem,self.cancel.is_set,report,include_menus=include_menus)
            finally:
                mem.close(); checkpoint()
                if getattr(api,'local',False):
                    try:
                        engine=local_mt._engines.get(str(api.folder.resolve())) if hasattr(api,'folder') else None
                        report_path=(path.parent/(path.name+'.diagnostics.json')) if path else HOME/'translation-diagnostics.json'
                        report_data=core.translation_report(docs,include_menus,time.monotonic()-started,mode,getattr(engine,'device',None))
                        core.atomic_write(report_path,json.dumps(report_data,ensure_ascii=False,indent=2).encode('utf-8'))
                    except OSError: pass  # report failure must not invalidate saved translation work
            return self.cancel.is_set()
        self.work('Translating…',run,self.translation_done,False)
    def translation_done(self,cancelled):
        if self.project_path: self.dirty=False
        self.refresh_entries(); self.status.set('Translation stopped • drafts retained' if cancelled else 'Translation finished • review drafts before export')
    def save_project(self):
        if not self.docs: return self.fail('No extracted project to save.')
        if self.active and self.target_box.get('1.0','end-1c')!=self.active.target: self.save_entry(False)
        path=self.project_path or self.file_dialog(filedialog.asksaveasfilename,title='Save project',defaultextension='.gts.json',filetypes=[('GTS project','*.gts.json')]);
        if path:
            try: core.save_project(path,self.root_path,self.docs,getattr(self,'extracted_all',False),self.include_menus.get()); self.project_path=Path(path); self.dirty=False; self.status.set('Project saved • '+str(path))
            except Exception as e: self.fail(e)
    def open_project(self):
        if not self.guard(): return
        path=self.file_dialog(filedialog.askopenfilename,filetypes=[('GTS project','*.gts.json'),('JSON','*.json')])
        if not path: return
        try:
            saved_root=Path(json.loads(Path(path).read_text('utf-8'))['root'])
        except (ValueError,OSError,KeyError,TypeError) as error:
            return self.fail(error)
        replacement=None
        if not saved_root.is_dir():
            replacement=self.file_dialog(filedialog.askdirectory,title='Choose the current game installation folder')
            if not replacement: return
        self.work('Opening project…',
            lambda:core.load_project(path,with_scope=True,backup_storage=HOME/'backups',root_override=replacement),
            lambda result:self.project_opened(path,result))
    def project_opened(self,path,r):
        self.extraction_details=[]
        self.root_path,self.docs,self.extracted_all,include_menus=r; self.extraction_counts=None; self.extraction_details=[]; self.scan_signals=[]; self.include_menus.set(include_menus); self.all_strings.set(self.extracted_all); self.project_path=Path(path); self.dirty=False; self.active=None; self.clear_editor(); self.root_label.set(str(self.root_path)); self.files=[d.relative for d in self.docs]; self.selected=set(self.files); self.engine_label.set('Saved project • rescan to find additional files'); self.refresh_files(); self.refresh_entries(); self.show('review'); self.status.set('Project opened')
    def review_sample(self,visual_compat=False,repair_font=None,auto_font=False):
        if not self.docs: return self.fail('No project to export.')
        def text(ar,en): return ar if self.language=='ar' else en
        window=tk.Toplevel(self)
        window.title(text('مراجعة عيّنة التعريب','Review in-game sample'))
        window.transient(self); window.grab_set()
        frame=ttk.Frame(window,padding=18); frame.pack(fill='both',expand=True)
        ttk.Label(frame,text=text('كيف ظهرت العيّنة داخل اللعبة؟','How did the sample appear in the game?'),style='Section.TLabel').pack(anchor='e')
        tested=getattr(self,'tested_sample',None)
        if tested and tested[0]==self.root_path and tested[1] is self.docs and not any((visual_compat,repair_font,auto_font)):
            visual_compat,repair_font,auto_font=tested[2]
        image_label=ttk.Label(frame)
        def screenshot():
            filename=filedialog.askopenfilename(parent=window,filetypes=[('PNG / GIF','*.png *.gif')])
            if not filename: return
            try:
                img=tk.PhotoImage(file=filename)
                step=max(1,(img.width()+479)//480,(img.height()+179)//180)
                image_label.image=img.subsample(step,step)
                image_label.configure(image=image_label.image); image_label.pack(before=checks)
            except tk.TclError as error: messagebox.showerror(window.title(),str(error),parent=window)
        ttk.Button(frame,text=text('عرض صورة الاختبار','View test screenshot'),command=screenshot).pack(anchor='e',pady=5)
        checks=ttk.Frame(frame); checks.pack(fill='x')
        problems={}
        for key,ar,en in [('spacing','الحروف منفصلة أو بينها فراغات','Disconnected or spaced letters'),('direction','الحروف أو ترتيب الكلمات معكوس','Reversed letters or word order'),('stars','النص يظهر نجومًا','Stars in place of text'),('boxes','النص يظهر مربعات','Missing-glyph boxes'),('empty','مساحة فارغة مكان النص','Blank text'),('original','بقي النص باللغة الأصلية','Original language still visible')]:
            problems[key]=tk.BooleanVar(master=window)
            ttk.Checkbutton(checks,text=text(ar,en),variable=problems[key]).pack(anchor='e')
        passed=tk.BooleanVar(master=window)
        ttk.Checkbutton(frame,text=text('اختبرت العيّنة داخل اللعبة وظهرت سليمة','I tested the sample in the game and it displays correctly'),variable=passed).pack(anchor='e',pady=8)
        def submit(final):
            selected={k for k,v in problems.items() if v.get()}
            if final and (selected or not passed.get()):
                messagebox.showinfo(window.title(),text('اختبر العيّنة بعد الإصلاح ثم أكد سلامتها.','Retest after repair and confirm the sample displays correctly.'),parent=window); return
            if not final and selected & {'empty','original'}:
                messagebox.showinfo(window.title(),text('افحص لغة اللعبة ومسار الملف النشط، وراجع وجود ترجمة معتمدة للنص. ثم صدّر عيّنة جديدة وثبّتها.','Check the active language and file, and verify the text has an approved translation. Export and install a fresh sample.'),parent=window)
            shaped=visual_compat or bool(selected & {'spacing','direction'})
            missing=bool(selected & {'stars','boxes'})
            if missing and any(d.kind in {'hitman','katana'} for d in self.docs):
                messagebox.showinfo(window.title(),text('هذا المسار يستخدم خطًا مضمّنًا. راجع خيارات عرض العربية الخاصة باللعبة ثم اختبرها مجددًا.','This adapter uses embedded fonts. Review its Arabic display options and retest.'),parent=window)
                window.destroy(); self.display_options(); return
            window.destroy()
            if missing and not repair_font and not any(d.kind=='unity' for d in self.docs):
                return self.repair_game_font(shaped,sample=True)
            self.export_patch(sample=not final,visual_compat=shaped,repair_font=repair_font,auto_font=auto_font or (missing and not repair_font),reviewed=final)
        buttons=ttk.Frame(frame); buttons.pack(fill='x')
        ttk.Button(buttons,text=text('تصدير عيّنة للاختبار','Export test sample'),command=lambda:submit(False)).pack(side='left',padx=4)
        ttk.Button(buttons,text=text('متابعة التصدير النهائي','Continue final export'),command=lambda:submit(True),style='Accent.TButton').pack(side='right')

    def export_patch(self,sample=False,*,visual_compat=False,repair_font=None,auto_font=False,reviewed=False):
        if not self.docs: return self.fail('No project to export.')
        aot3_project=all(d.kind=='katana' for d in self.docs)
        font_path=None
        if aot3_project:
            font_path=Path(os.environ.get('WINDIR',r'C:\Windows'))/'Fonts'/'arial.ttf'
            if not font_path.is_file():
                return self.fail('Arial is required to generate the AOT3 Arabic font.')
        if not sample and not reviewed:
            return self.review_sample(visual_compat,repair_font,auto_font)
        default=Path.home()/'Documents'
        try:
            saved=Path((HOME/'last-export.txt').read_text('utf-8'))
            if saved.is_dir(): default=saved
        except OSError:
            pass
        parent=self.file_dialog(filedialog.askdirectory,title='Choose parent folder for a NEW patch folder',initialdir=str(default))
        if not parent: return
        prefix='GTS-Sample-' if sample else 'GTS-Patch-'
        dest=Path(parent)/(prefix+time.strftime('%Y%m%d-%H%M%S')+'-'+uuid.uuid4().hex[:8])
        include_menus=self.include_menus.get()
        self.work('Exporting approved translations…',
            lambda:core.export(self.root_path,self.docs,dest,include_menus,backup_storage=HOME/'backups',sample=sample,font_path=font_path,visual_compat=visual_compat,repair_font=repair_font,auto_font=auto_font),
            lambda result:self.export_done(result,dest,(visual_compat,repair_font,auto_font) if sample else None))
    def export_done(self,result,dest,sample_settings=None):
        if sample_settings is not None:
            self.tested_sample=(self.root_path,self.docs,sample_settings)
        self.last_patch=dest
        try:
            core.atomic_write(HOME/'last-export.txt',str(dest.parent).encode('utf-8'))
        except OSError:
            pass
        if result.get('external'):
            note=self.t('To apply the HITMAN 3 ZIP, use Install patch in BR Studio.')
            self.status.set('HITMAN 3 localization mod exported')
            self.dialog(messagebox.showinfo,'HITMAN 3 localization mod exported',
                        note+'\n'+str(dest),parent=self,translate_message=False)
            return
        if result.get('sample'):
            self.status.set(self.t('Arabic test sample exported'))
            self.dialog(messagebox.showinfo,'Arabic test sample exported',
                'Install the sample, then check for missing letters, joined letters, and right-to-left order in the game.',parent=self)
        else:
            self.delivery_done(f'Exported {len(result["files"])} files',dest)
    def delivery_done(self,msg,path): self.status.set(msg); self.dialog(messagebox.showinfo,msg,str(path),parent=self,translate_message=False)
    def install_patch(self):
        if not self.root_path: return self.fail('Select the original game folder first.')
        patch=getattr(self,'last_patch',None)
        if patch is not None and (patch/'GTS-MANIFEST.json').is_file():
            if not self.dialog(messagebox.askyesno,'Use the last exported patch?',str(patch),parent=self,translate_message=False):
                patch=None
        if patch is None or not (patch/'GTS-MANIFEST.json').is_file():
            selected=self.file_dialog(filedialog.askdirectory,title='Select exported GTS patch folder',initialdir=str(self.root_path))
            if not selected: return
            patch=Path(selected)
            if not (patch/'GTS-MANIFEST.json').is_file():
                candidates=[p for p in patch.iterdir() if p.name.startswith(('GTS-Patch-','GTS-Sample-')) and (p/'GTS-MANIFEST.json').is_file()]
                if len(candidates)==1: patch=candidates[0]
                else: return self.fail('Choose the exported folder containing GTS-MANIFEST.json.')
        try:
            hint=json.loads((patch/'GTS-MANIFEST.json').read_bytes())
            if any(item.get('installer')=='Simple Mod Framework' for item in hint.get('external',[])):
                return self.install_hitman(patch)
            backup=core.new_backup_path(self.root_path,HOME/'backups')
            manifest=core.verify_manifest(patch)
        except Exception as e:
            return self.fail(e)
        title='Install Arabic test sample' if manifest.get('sample') else 'Install translation'
        prompt='Close the game first. Install into:\n'+str(self.root_path)+'\n'+str(patch)+'\nBackup: '+str(backup)+'\nProceed?'
        if self.dialog(messagebox.askyesno,title,prompt,parent=self):
            self.work('Verifying and installing patch…',
                lambda:core.apply_patch(self.root_path,patch,backup,backup_storage=HOME/'backups'),
                lambda n:self.delivery_done(f'Installed {n} files • backup saved',backup) if n else self.status.set(self.t('Patch already installed')))
    def install_hitman(self,patch,on_installed=None):
        root=self.root_path
        mod=core.safe_path(patch,core.hitman.MOD_NAME)
        if not mod.is_file(): return self.fail('The exported HITMAN translation ZIP is missing.')
        try:
            backup=core.new_backup_path(root,HOME/'backups')
        except (OSError,ValueError) as error:
            return self.fail(error)
        download=Path.home()/'Downloads'/'Release.zip'
        remembered=HOME/'smf-release.txt'
        if remembered.is_file():
            candidate=Path(remembered.read_text(encoding='utf-8'))
            if candidate.is_file(): download=candidate
        if not download.is_file():
            if self.dialog(messagebox.askyesno,'Simple Mod Framework',
                           'Download Simple Mod Framework 2.33.46 Release.zip, then select it here. Open the official release page?',parent=self):
                webbrowser.open(smf_bridge.RELEASE)
            selected=self.file_dialog(filedialog.askopenfilename,title='Select Simple Mod Framework Release.zip',
                                      filetypes=[('ZIP archive','*.zip')])
            if not selected: return
            download=Path(selected)
        try:
            smf_bridge.verify_framework(download)
        except (OSError,ValueError) as error:
            return self.fail(error)
        prompt='Close HITMAN 3 before applying the translation. Deploy now?'
        if not self.dialog(messagebox.askyesno,'Install HITMAN 3 Arabic',prompt,parent=self): return
        core.atomic_write(remembered,str(download).encode())
        self.work('Building HITMAN 3 translation with Simple Mod Framework…',
                  lambda:smf_bridge.install(root,mod,download,HOME/'smf',backup,self.cancel.is_set),
                  on_installed or (lambda installed:self.delivery_done(f'Installed {installed} files • backup saved',backup)))

    def restore_latest(self):
        if not self.root_path: return self.fail('Select the original game folder first.')
        try: backup=core.latest_backup(self.root_path,HOME/'backups')
        except Exception as e: return self.fail(e)
        if not backup: return self.fail('No automatic backup found for this game. Use Choose backup for an older copy.')
        self.restore_from(backup)
    def restore_from(self,backup):
        if self.dialog(messagebox.askyesno,'Restore original','Close the game first. Restore verified original files?',parent=self): self.work('Restoring originals…',lambda:core.restore(self.root_path,backup),lambda n:self.delivery_done(f'Restored {n} files',self.root_path))
    def restore_patch(self):
        if not self.root_path: return self.fail('Select the original game folder first.')
        backup=self.file_dialog(filedialog.askdirectory,title='Select GTS backup folder');
        if backup: self.restore_from(backup)
    def destroy(self):
        for timer in ('poll_job','capture_job','game_discovery_job'):
            job=getattr(self,timer,None)
            if job:
                self.after_cancel(job)
                setattr(self,timer,None)
        super().destroy()
    def on_close(self):
        if self.busy: self.cancel.set(); self.dialog(messagebox.showinfo,'Operation active','Stop requested. Wait for the current operation to finish before closing.',parent=self); return
        if self.guard(): self.destroy()

if __name__=='__main__':
    app=Studio(); app.mainloop()
