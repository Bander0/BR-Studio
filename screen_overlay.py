"""Screen translation controls; the OCR and model run off the Tk thread."""
from queue import Empty, Queue
import threading
import tkinter as tk
from tkinter import ttk

from PIL import ImageGrab, ImageTk

import screen_ocr


class ScreenTranslation:
    def __init__(self, app, api, stop, glossary, *, saved_only=False):
        self.app = app
        self.api = api
        self.stop = stop
        self.glossary = glossary
        self.saved_only = saved_only
        self.saved = screen_ocr.lookup_entries(e for doc in app.docs for e in doc.entries)
        self.cache = {}
        self.done = Queue()
        self.previous = None
        self.spinner = None
        self.busy = False
        self.worker = None

    def select_region(self):
        self.app.withdraw()
        selector = tk.Toplevel(self.app)
        self.selector = selector
        selector.attributes("-fullscreen", True)
        selector.attributes("-topmost", True)
        selector.attributes("-alpha", 0.31)
        selector.configure(cursor="crosshair")
        selector.bind("<Escape>", lambda _: self.close())
        selector.protocol("WM_DELETE_WINDOW", self.close)
        canvas = tk.Canvas(selector, background="#121827", highlightthickness=0)
        canvas.pack(fill="both", expand=True)
        canvas.create_text(28, 30, anchor="w", fill="white", font=("Segoe UI", 20),
                           text=self.app.t("Drag over the game text • Esc cancels"))

        def begin(event):
            self.start=(event.x_root,event.y_root)
            self.visual=canvas.create_rectangle(event.x,event.y,event.x,event.y,outline="#bba5ff",width=3)

        def drag(event):
            if not hasattr(self,'start'):
                return
            canvas.coords(self.visual,self.start[0]-canvas.winfo_rootx(),self.start[1]-canvas.winfo_rooty(),event.x,event.y)

        def finish(event):
            if not hasattr(self,'start'):
                return
            left,right=sorted((self.start[0],event.x_root))
            top,bottom=sorted((self.start[1],event.y_root))
            if right-left<80 or bottom-top<25:
                canvas.delete(self.visual)
                del self.start
                return
            self.region=(left,top,right,bottom)
            selector.destroy()
            self.selector=None
            self.make_card()

        canvas.bind("<ButtonPress-1>",begin)
        canvas.bind("<B1-Motion>",drag)
        canvas.bind("<ButtonRelease-1>",finish)
        selector.focus_force()

    def make_card(self):
        win=tk.Toplevel(self.app)
        self.window=win
        win.title(self.app.t("Show saved Arabic") if self.saved_only else self.app.t("Screen translation"))
        win.attributes("-topmost",True)
        win.resizable(False,False)
        win.protocol("WM_DELETE_WINDOW",self.close)
        self.width=min(1050,max(380,self.region[2]-self.region[0]))
        self.picture=tk.Label(win,bg="#141821",borderwidth=0)
        self.picture.pack(fill="both",expand=True)
        bar=ttk.Frame(win,padding=6)
        bar.pack(fill="x")
        self.state=tk.StringVar(value=self.app.t("Looking for English text…"))
        ttk.Label(bar,textvariable=self.state,wraplength=self.width-120).pack(side="left")
        ttk.Button(bar,text=self.app.t("Stop"),command=self.close).pack(side="right")
        self.position_card(0)
        self.spinner=win.after(350,self.capture)

    def position_card(self,height):
        left,top,_,bottom=self.region
        screen_h=self.window.winfo_screenheight()
        screen_w=self.window.winfo_screenwidth()
        outer=max(82,height+72)
        y=bottom+12 if bottom+12+outer<=screen_h else max(0,top-outer-12)
        # A tall selection can leave no room near it. Refuse overlapping
        # capture so the overlay does not continuously OCR its own contents.
        if y<bottom and y+outer>top:
            self.window.geometry(f"{self.width}x{outer}+0+0")
            self.state.set(self.app.t("Select a smaller screen area so the overlay fits outside it."))
            self.stop.set()
            return
        x=max(0,min(left,screen_w-self.width-16))
        self.window.geometry(f"{self.width}x{outer}+{x}+{y}")

    def capture(self):
        if self.stop.is_set():
            return
        if not self.busy:
            self.busy=True
            self.worker=threading.Thread(target=self.capture_job,daemon=True)
            self.worker.start()
        self.spinner=self.window.after(130,self.poll)

    def capture_job(self):
        try:
            image=ImageGrab.grab(bbox=self.region)
            if not screen_ocr.region_changed(self.previous,image):
                self.done.put(("same",""))
                return
            self.previous=image
            if max(image.convert("L").getextrema())<6:
                self.done.put(("dark",""))
                return
            source=screen_ocr.read_english(image)
            if self.stop.is_set():
                return
            key=screen_ocr.phrase_key(source)
            if not key:
                self.done.put(("empty",""))
                return
            target=self.saved.get(key) or self.cache.get(key)
            if not target and self.saved_only:
                self.done.put(("unmatched",""))
                return
            if not target:
                self.done.put(("working",""))
                target=self.api.request([{"id":"screen","source":source,"context":""}],self.glossary).get("screen")
                if not target:
                    raise RuntimeError("The local model returned no translation.")
                if len(self.cache)>=300:
                    self.cache.pop(next(iter(self.cache)))
                self.cache[key]=target
            self.done.put(("text",target))
        except Exception as error:
            self.done.put(("error",str(error)))

    def poll(self):
        try:
            kind,text=self.done.get_nowait()
        except Empty:
            self.spinner=self.window.after(130,self.poll)
            return
        if kind=="working":
            self.state.set(self.app.t("Translating on this PC…"))
            self.spinner=self.window.after(130,self.poll)
            return
        self.busy=False
        if kind=="text":
            card=screen_ocr.screen_card(text,self.width)
            self.bmp=ImageTk.PhotoImage(card,master=self.window)
            self.picture.configure(image=self.bmp)
            self.state.set(self.app.t("Showing a saved translation" if self.saved_only else "Offline • English → Arabic"))
            self.position_card(card.height)
        elif kind in {"empty","dark","error","unmatched"}:
            message={
                "empty":"No English text found in this area.",
                "dark":"Capture is dark. Try windowed or borderless mode.",
                "error":text,
                "unmatched":"No saved match. Select one original English line.",
            }[kind]
            self.state.set(self.app.t(message))
            if kind in {"empty","dark","unmatched"}:
                self.picture.configure(image="")
                self.bmp=None
                self.position_card(0)
        if not self.stop.is_set():
            self.spinner=self.window.after(1200,self.capture)

    def close(self):
        self.stop.set()
        if self.spinner is not None and hasattr(self,'window'):
            self.window.after_cancel(self.spinner)
        if getattr(self,'selector',None) and self.selector.winfo_exists():
            self.selector.destroy()
        if getattr(self,'window',None) and self.window.winfo_exists():
            self.window.destroy()
        self.app.deiconify()
        self.app.lift()
        self.release_when_idle()

    def release_when_idle(self):
        if self.worker is not None and self.worker.is_alive():
            self.app.after(100,self.release_when_idle)
            return
        self.app.screen_translation=None
