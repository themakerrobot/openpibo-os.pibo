class Serial:
  def __init__(self, *a, **k): self.is_open = True
  def write(self, b): return len(b)
  def readline(self): return b''
  def read(self, n=1): return b''
  def close(self): pass
  def flush(self): pass
