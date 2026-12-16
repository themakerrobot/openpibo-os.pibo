class Core:
  def read_model(self, xml): return xml
  def compile_model(self, m, dev): raise RuntimeError('fake openvino: not used (vision_face is mirrored)')
