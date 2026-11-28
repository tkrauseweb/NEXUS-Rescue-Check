import os
import queue
import sys
import threading
from pathlib import Path
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

APP = 'NEXUS Rescue Check 2.0'
DEFAULT_SOURCE = ''
DEFAULT_OUTPUT = str(Path.home() / 'NEXUS_Check_Reports')

class App:
    def __init__(self, root):
        self.root = root
        root.title(APP)
        root.geometry('830x570')
        root.minsize(720, 510)
        style = ttk.Style(root)
        style.theme_use('winnative' if 'winnative' in style.theme_names() else 'classic')
        self.q = queue.Queue()
        self.busy = False
        self.stop = threading.Event()
        self.report = None
        self.source = tk.StringVar(value=DEFAULT_SOURCE)
        self.output = tk.StringVar(value=DEFAULT_OUTPUT)
        self.status = tk.StringVar(value='Bereit. Wählen Sie einen Ordner und starten Sie die Prüfung.')
        self.current = tk.StringVar(value='')
        self.progress_text = tk.StringVar(value='0 / 0 Dateien  (0,0 %)')
        self.values = {k: tk.StringVar(value='–') for k in ('done','good','bad','other','dup')}
        menu = tk.Menu(root)
        fm = tk.Menu(menu, tearoff=False)
        fm.add_command(label='Vorhandenen Bericht öffnen …', command=self.load_report)
        fm.add_command(label='Berichtsordner öffnen', command=self.open_report)
        fm.add_separator(); fm.add_command(label='Beenden', command=self.close)
        menu.add_cascade(label='Datei', menu=fm)
        hm = tk.Menu(menu, tearoff=False); hm.add_command(label='Über NEXUS Rescue Check', command=self.about)
        menu.add_cascade(label='Hilfe', menu=hm); root.config(menu=menu)
        main = ttk.Frame(root, padding=12); main.pack(fill='both', expand=True)
        ttk.Label(main, text='NEXUS Rescue Check', font=('Segoe UI', 19, 'bold')).pack(anchor='w')
        ttk.Label(main, text='Dateiprüfung und Duplikaterkennung • Nur Lesezugriff auf die Quelle').pack(anchor='w', pady=(0,12))
        paths = ttk.LabelFrame(main, text='Prüfauftrag', padding=9); paths.pack(fill='x')
        paths.columnconfigure(1, weight=1)
        self.path_controls=[]
        for i, (label, var) in enumerate([('Quellordner:', self.source), ('Berichte nach:', self.output)]):
            ttk.Label(paths, text=label).grid(row=i,column=0,sticky='w',padx=(0,8),pady=4)
            e=ttk.Entry(paths,textvariable=var); e.grid(row=i,column=1,sticky='ew',pady=4)
            b=ttk.Button(paths,text='Durchsuchen …',command=lambda v=var:self.choose(v)); b.grid(row=i,column=2,padx=(8,0),pady=4)
            self.path_controls.extend((e,b))
        controls=ttk.Frame(main); controls.pack(fill='x',pady=10)
        self.start_button=ttk.Button(controls,text='Prüfung starten',command=self.start); self.start_button.pack(side='left')
        self.cancel_button=ttk.Button(controls,text='Abbrechen',command=self.cancel,state='disabled'); self.cancel_button.pack(side='left',padx=6)
        self.open_button=ttk.Button(controls,text='Berichtsordner öffnen',command=self.open_report); self.open_button.pack(side='right')
        self.bar=ttk.Progressbar(main,mode='determinate',maximum=100); self.bar.pack(fill='x')
        ttk.Label(main,textvariable=self.progress_text).pack(anchor='w',pady=(4,0))
        ttk.Label(main,textvariable=self.current,wraplength=760).pack(anchor='w',pady=(2,6))
        stats=ttk.LabelFrame(main,text='Ergebnisse',padding=8); stats.pack(fill='x',pady=(0,8))
        for i,(k,label) in enumerate([('done','Geprüfte Dateien'),('good','Bilder lesbar'),('bad','Bildfehler'),('other','Weitere Status'),('dup','Zusätzliche Kopien')]):
            stats.columnconfigure(i,weight=1)
            ttk.Label(stats,text=label).grid(row=0,column=i,padx=3)
            ttk.Label(stats,textvariable=self.values[k],font=('Segoe UI',15,'bold')).grid(row=1,column=i,pady=(4,0))
        panel=ttk.LabelFrame(main,text='Prüfbericht',padding=5); panel.pack(fill='both',expand=True)
        self.text=tk.Text(panel,wrap='word',height=6,font=('Segoe UI',10),state='disabled')
        sb=ttk.Scrollbar(panel,orient='vertical',command=self.text.yview); self.text.configure(yscrollcommand=sb.set)
        sb.pack(side='right',fill='y'); self.text.pack(side='left',fill='both',expand=True)
        ttk.Label(main,textvariable=self.status,wraplength=760).pack(anchor='w',pady=(6,0))
        self.set_text('Die Quelldateien werden nicht geändert, verschoben oder gelöscht.\nBilder werden dekodiert; andere Formate werden nur auf Lesbarkeit und identische Inhalte geprüft.\nEin lesbares Bild ist nicht zwingend visuell fehlerfrei.')
        root.protocol('WM_DELETE_WINDOW',self.close)
        root.after(100,self.poll)
    def set_text(self, text):
        self.text.configure(state='normal'); self.text.delete('1.0','end'); self.text.insert('1.0',text); self.text.configure(state='disabled')
    def choose(self,var):
        val=filedialog.askdirectory(initialdir=var.get() if Path(var.get()).is_dir() else str(Path.home()))
        if val: var.set(val)
    def set_busy(self, busy):
        self.busy=busy
        for w in self.path_controls+[self.start_button]: w.configure(state='disabled' if busy else 'normal')
        self.cancel_button.configure(state='normal' if busy else 'disabled')
    def start(self):
        if self.busy: return
        source=self.source.get().strip(); output=self.output.get().strip()
        if not source or not output or not Path(source).is_dir():
            messagebox.showerror(APP,'Bitte einen vorhandenen Quellordner und einen Berichtsordner angeben.'); return
        if Path(source).resolve()==Path(output).resolve() or Path(source).resolve() in Path(output).resolve().parents:
            messagebox.showerror(APP,'Der Berichtsordner muss außerhalb der Quelle liegen.'); return
        self.report=None; self.stop.clear(); self.set_busy(True)
        for v in self.values.values(): v.set('–')
        self.bar.configure(mode='indeterminate'); self.bar.start(12)
        self.progress_text.set('Dateien werden erfasst …'); self.current.set(''); self.status.set('Prüfung läuft …'); self.set_text('Die Prüfung läuft. Ein Bericht wird automatisch erstellt.')
        def worker():
            try:
                from engine import scan
                scan(source,output,self.q.put,self.stop)
            except BaseException as e:
                self.q.put({'phase':'error','message':str(e) or type(e).__name__})
        threading.Thread(target=worker,daemon=True).start()
    def cancel(self):
        if self.busy:
            self.stop.set(); self.cancel_button.configure(state='disabled'); self.status.set('Abbruch angefordert. Aktuelle Arbeit wird beendet, Teilbericht gespeichert.')
    def update_counts(self,data):
        done=data.get('done',0); total=data.get('total',0); c=data.get('counts',{})
        self.bar.stop(); self.bar.configure(mode='determinate',value=100*done/max(1,total))
        self.progress_text.set(f'{done:,} / {total:,} Dateien  ({100*done/max(1,total):.1f} %)'.replace(',',' '))
        for k,v in [('done',done),('good',c.get('BILD_LESBAR',0)),('bad',c.get('BILD_FEHLER',0)),('other',done-c.get('BILD_LESBAR',0)-c.get('BILD_FEHLER',0))]: self.values[k].set(str(v))
        if 'duplicates' in data: self.values['dup'].set(str(data['duplicates']))
    def poll(self):
        try:
            while True:
                d=self.q.get_nowait(); phase=d['phase']
                if 'report' in d: self.report=Path(d['report'])
                if phase=='inventory': self.status.set('Dateiliste wird erstellt …')
                elif phase=='scan':
                    self.update_counts(d); self.current.set(d.get('current',''))
                    if not self.stop.is_set(): self.status.set('Dateien werden geprüft …')
                elif phase=='finalize': self.update_counts(d); self.status.set('Berichte werden erstellt …')
                elif phase=='done':
                    self.update_counts(d); self.set_busy(False); self.current.set(''); self.set_text(d['summary']); self.status.set('Teilbericht gespeichert.' if self.stop.is_set() else 'Prüfung abgeschlossen. Berichte gespeichert.')
                elif phase=='error':
                    self.bar.stop(); self.bar.configure(mode='determinate'); self.set_busy(False); self.status.set('Prüfung fehlgeschlagen.'); messagebox.showerror(APP,d['message'])
        except queue.Empty: pass
        self.root.after(100,self.poll)
    def open_report(self):
        p=self.report or Path(self.output.get())
        if not p.is_dir(): messagebox.showinfo(APP,'Noch kein Berichtsordner vorhanden.'); return
        if os.name=='nt': os.startfile(str(p))
        else:
            import subprocess
            subprocess.Popen(['xdg-open',str(p)])
    def load_report(self):
        if self.busy: return
        p=filedialog.askopenfilename(initialdir=self.output.get() if Path(self.output.get()).is_dir() else str(Path.home()),filetypes=[('Zusammenfassung','*.txt')])
        if not p: return
        try:
            content=Path(p).read_text(encoding='utf-8-sig'); self.report=Path(p).parent; self.set_text(content); self.status.set('Vorhandener Bericht geöffnet.'); self.bar.configure(value=0); self.progress_text.set('Gespeicherter Bericht (keine neue Prüfung)'); self.current.set('')
            for k, label in [('done','Dateien geprueft'),('good','Bild lesbar'),('bad','Bildfehler'),('dup','Zusaetzliche Kopien (ohne je ein Exemplar)')]:
                self.values[k].set(next((line.split(':',1)[1].strip() for line in content.splitlines() if line.startswith(label+':')),'–'))
            try: self.values['other'].set(str(int(self.values['done'].get())-int(self.values['good'].get())-int(self.values['bad'].get())))
            except ValueError: self.values['other'].set('–')
        except Exception as e: messagebox.showerror(APP,str(e))
    def close(self):
        if self.busy:
            if messagebox.askyesno(APP,'Prüfung abbrechen und Teilbericht speichern? Das Fenster bleibt bis zum Abschluss geöffnet.'): self.cancel()
        else: self.root.destroy()
    def about(self):
        messagebox.showinfo(APP,'NEXUS Rescue Check 2.0\nLokale Qualitätskontrolle für gerettete Dateien.\nKeine automatische Löschung. Kein Zugriff auf das Original nötig.\nPython / Tkinter / Pillow')

if __name__=='__main__':
    root=tk.Tk(); App(root); root.mainloop()
