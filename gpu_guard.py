"""Read-only NVIDIA thermal guard. Never changes clocks, power or voltage."""
import os, shutil, subprocess, time
from pathlib import Path

class SensorError(RuntimeError): pass

class ThermalGuard:
    def __init__(self, status=lambda _:None, cancel=lambda:False, high=80, low=74):
        self.status=status; self.cancel=cancel; self.high=high; self.low=low
        self.last=-1e9; self.temp=None; self.paused=False; self.free_mib=None; self.total_mib=None
        self.exe=shutil.which('nvidia-smi')
        if not self.exe and os.name=='nt':
            for p in (Path(os.environ.get('SystemRoot',r'C:\Windows'))/'System32/nvidia-smi.exe',Path(os.environ.get('ProgramFiles',r'C:\Program Files'))/'NVIDIA Corporation/NVSMI/nvidia-smi.exe'):
                if p.is_file(): self.exe=str(p); break
    def read(self):
        if not self.exe: raise SensorError('NVIDIA temperature monitor unavailable.')
        try:
            result=subprocess.run([self.exe,'--query-gpu=temperature.gpu,memory.free,memory.total','--format=csv,noheader,nounits'],capture_output=True,text=True,timeout=5,check=True,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
            rows=[tuple(int(v.strip()) for v in x.split(',')) for x in result.stdout.splitlines() if x.strip()]
            if not rows or any(len(row)!=3 or not 0<=row[0]<=120 or not 0<=row[1]<=row[2] for row in rows): raise ValueError('Invalid temperature or memory reading')
            temps=[row[0] for row in rows]; self.free_mib=min(row[1] for row in rows); self.total_mib=min(row[2] for row in rows)
            # Conservative on multi-GPU machines: check hottest visible NVIDIA GPU.
            self.temp=max(temps); self.last=time.monotonic(); return self.temp
        except (OSError,ValueError,subprocess.SubprocessError) as exc: raise SensorError('NVIDIA temperature reading failed; GPU processing stopped.') from exc
    def wait(self,cancel=None):
        cancel=cancel or self.cancel
        if cancel(): raise InterruptedError('Translation cancelled')
        temp=self.read() if self.temp is None or time.monotonic()-self.last>=1 or self.paused else self.temp
        if temp>=self.high: self.paused=True
        while self.paused:
            if temp<=self.low:
                self.paused=False; self.status(f'GPU cooled • {temp}°C'); break
            self.status(f'GPU cooling • {temp}°C • resumes at {self.low}°C')
            for _ in range(4):
                if cancel(): raise InterruptedError('Translation cancelled')
                time.sleep(.25)
            temp=self.read()
