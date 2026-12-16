"""가짜 llama-server(기능 전수 조사) — /health · /v1/chat/completions(흘려 보내기·한 번에·도구 호출·json_schema)

  python fake_llm.py <port> <log.jsonl> <mode 파일>

mode 파일 내용(요청마다 읽는다): normal | health500(서버 죽음 흉내 — /health 500) | comp500(대답만 500) | loading(/health 503)
대답은 마지막 학생 말의 낱말로 정한다(아래 tool_reply · emotion_reply). 받은 요청은 log 에 한 줄씩 남긴다(도구 목록이 있었는지 등).
"""
import json
import sys
import time
import http.server

PORT, LOG, MODE = int(sys.argv[1]), sys.argv[2], sys.argv[3]
STREAM_TEXT = '안녕하세요! 저는 이야기 친구예요. 반가워요.'
SLOW_TEXT = '천천히 아주 길게 말하는 중이에요. ' * 20


def mode():
  try:
    with open(MODE, encoding='utf-8') as f:
      return f.read().strip() or 'normal'
  except OSError:
    return 'normal'


def call(name, args, content=''):
  return {'role': 'assistant', 'content': content,
          'tool_calls': [{'type': 'function', 'function': {'name': name, 'arguments': json.dumps(args, ensure_ascii=False)}}]}


def tool_reply(t, tools):
  """더메이커 흉내. tools 가 없으면(대화만·맞장구) 늘 글자만"""
  low = t.lower()
  if not tools:
    return {'role': 'assistant', 'content': '도구 없이 대답해요.' if any('가' <= c <= '힣' for c in t) else 'Answering without tools.'}
  if '빨간' in t or 'red' in low or '예쁘다' in t:
    return call('light', {'color': '빨강'}, '빨간색으로 바꿀게요!' if '빨간' in t or '예쁘' in t else 'Okay, red!')
  if '보여' in t or 'see' in low:
    return call('look', {})
  if '흔들' in t or 'wave' in low:
    return call('move', {'action': '손흔들기'}, '손을 흔들게요!' if '흔들' in t else 'Waving!')
  if '춤' in t or 'dance' in low:
    return call('move', {'action': '춤'}, '춤출게요!')
  if '이야기' in t or 'story' in low or '앞으로' in t:
    return call('move', {'action': '앞으로'}, '앞으로 갈게요!')
  if '배웅' in t:                                           # 목록 밖 값 → fix_call 이 손흔들기로
    return call('move', {'action': '배웅'}, '')
  if '불' in t and '꺼' in t or 'turn off the light' in low:
    return {'role': 'assistant', 'content': '알겠어요.' if '불' in t else 'Okay.'}
  if '안녕' in t or 'hello' in low or 'hi' == low.strip():
    return {'role': 'assistant', 'content': '안녕하세요! 반가워요.' if '안녕' in t else 'Hi! Nice to meet you.'}
  return {'role': 'assistant', 'content': '그렇군요. 더 들려줘요.' if any('가' <= c <= '힣' for c in t) else 'I see. Tell me more.'}


def emotion_reply(t):
  e, tg = '보통', ''
  if '100점' in t or '100 on' in t:
    e, tg = '뿌듯함', '받아쓰기' if '받아쓰기' in t else 'spelling test'
  elif '싸워' in t or 'fight' in t:
    e = '슬픔'
  elif '심심' in t or 'bored' in t:
    e = '심심함'
  elif '도움모델' in t:                                     # 모델만 도움필요(규칙엔 안 걸림)
    e = '도움필요'
  return json.dumps({'감정': e, '대상': tg}, ensure_ascii=False)


class H(http.server.BaseHTTPRequestHandler):
  protocol_version = 'HTTP/1.1'

  def log_message(self, *a):
    pass

  def _json(self, code, obj):
    d = json.dumps(obj, ensure_ascii=False).encode()
    self.send_response(code)
    self.send_header('Content-Type', 'application/json')
    self.send_header('Content-Length', str(len(d)))
    self.end_headers()
    self.wfile.write(d)

  def do_GET(self):
    m = mode()
    if m == 'health500':
      return self._json(500, {'error': 'down'})
    if m == 'loading':
      return self._json(503, {'error': 'loading'})
    return self._json(200, {'status': 'ok'})

  def do_POST(self):
    body = json.loads(self.rfile.read(int(self.headers.get('Content-Length', 0))) or b'{}')
    msgs = body.get('messages') or []
    last = next((m.get('content') or '' for m in reversed(msgs) if m.get('role') == 'user'), '')
    rec = {'t': round(time.time(), 3), 'stream': bool(body.get('stream')), 'tools': bool(body.get('tools')),
           'schema': bool(body.get('response_format')), 'max_tokens': body.get('max_tokens'), 'temperature': body.get('temperature'),
           'last': last, 'n': len(msgs), 'system': (msgs[0].get('content') if msgs and msgs[0].get('role') == 'system' else None),
           'users': [m.get('content') for m in msgs if m.get('role') == 'user']}
    if mode() in ('comp500', 'health500'):
      rec['answer'] = 500
      self._log(rec)
      return self._json(500, {'error': {'message': 'fake failure'}})
    if body.get('response_format'):
      rec['answer'] = 'emotion'
      self._log(rec)
      return self._json(200, {'choices': [{'message': {'role': 'assistant', 'content': emotion_reply(last)}}]})
    if not body.get('stream'):
      msg = tool_reply(last, body.get('tools')) if body.get('max_tokens') != 1 else {'role': 'assistant', 'content': ''}
      rec['answer'] = msg
      self._log(rec)
      return self._json(200, {'choices': [{'message': msg}], 'timings': {'prompt_n': 10, 'predicted_n': 5}})
    text = SLOW_TEXT if '천천히' in last else STREAM_TEXT
    delay = 0.15 if '천천히' in last else 0.01
    self.send_response(200)
    self.send_header('Content-Type', 'text/event-stream')
    self.send_header('Connection', 'close')
    self.end_headers()
    sent = 0
    try:
      for ch in text:
        self.wfile.write(('data: ' + json.dumps({'choices': [{'delta': {'content': ch}}]}, ensure_ascii=False) + '\n\n').encode())
        self.wfile.flush()
        sent += 1
        time.sleep(delay)
      self.wfile.write(('data: ' + json.dumps({'choices': [{'delta': {}}], 'timings': {'prompt_n': 12, 'predicted_n': sent}}) + '\n\n').encode())
      self.wfile.write(b'data: [DONE]\n\n')
      self.wfile.flush()
      rec['answer'] = 'stream-done'
    except (BrokenPipeError, ConnectionResetError):
      rec['answer'] = 'stream-cut'
    rec['sent'] = sent
    rec['of'] = len(text)
    self._log(rec)
    self.close_connection = True

  def _log(self, rec):
    with open(LOG, 'a', encoding='utf-8') as f:
      f.write(json.dumps(rec, ensure_ascii=False) + '\n')


http.server.ThreadingHTTPServer(('127.0.0.1', PORT), H).serve_forever()
