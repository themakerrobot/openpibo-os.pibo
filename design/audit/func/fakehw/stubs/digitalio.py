class DigitalInOut:
  def __init__(self, pin): self.pin = pin; self.value = 0
  def switch_to_output(self, value=0): self.value = value
