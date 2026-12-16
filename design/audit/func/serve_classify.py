"""AI 가르치기 서버(classifier/run_classify.py)를 가짜 카메라로 띄운다 — classifier_check.py 가 부른다.

  FAKECAM_CTL=<카메라 제어 폴더> PIBO_MODEL_ROOT=<모델 폴더> python serve_classify.py <repo> <hw_log> <port>

run_classify.py 를 __main__ 그대로 돌린다. 바꾸는 것은 openpibo.vision_camera(Camera) 하나 — fakehw.Camera 가
FAKECAM_CTL 에 적힌 그림을 돌려준다. 모델 폴더는 run_classify 가 읽는 PIBO_MODEL_ROOT 로(기기 /home/pi 는 안 건드린다)
"""
import os
import runpy
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import fakehw  # noqa: E402

repo, hw_log, port = sys.argv[1], sys.argv[2], sys.argv[3]
fakehw.install(hw_log, repo, camera=True, robot=False)
d = os.path.join(repo, 'classifier')
sys.path.insert(0, d)
sys.argv = [os.path.join(d, 'run_classify.py'), '--port', port]
runpy.run_path(os.path.join(d, 'run_classify.py'), run_name='__main__')
