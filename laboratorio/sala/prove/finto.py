"""Un finto llama-server per le prove: nessun modello. Uso: finto.py --port N [--lora F] [-m F] [--ritardo S] [--guasto MODO]"""
import argparse, json, os, sys, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
p = argparse.ArgumentParser(); p.add_argument('--port', type=int); p.add_argument('--host'); p.add_argument('-m', default=''); p.add_argument('--lora'); p.add_argument('--ritardo', type=float, default=0); p.add_argument('--guasto', default='')
p.add_argument('--risposte'); a, _ = p.parse_known_args(); R = json.load(open(a.risposte)) if a.risposte else {}
visti = []
class S(ThreadingHTTPServer):
    daemon_threads = True
class H(BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'
    def log_message(self, *x): pass
    def su(self, d, c=200):
        b = json.dumps(d).encode(); self.send_response(c); self.send_header('Content-Length', str(len(b))); self.end_headers()
        try: self.wfile.write(b)
        except OSError: self.close_connection = True
    def do_GET(self):
        if self.path == '/v1/models': return self.su({'data': [{'id': a.m or 'finto'}]})
        if self.path == '/lora-adapters': return self.su({'error': 'no'}, 404) if a.guasto == 'altro' else self.su([{'id': 0, 'path': a.lora, 'scale': 0.0}] if a.lora else [])
        if self.path == '/props': return self.su({'model_path': a.m}) if a.guasto != 'altro' else self.su({}, 404)
        if self.path == '/visti': return self.su(visti)
        self.su({}, 404)
    def do_POST(self):
        d = json.loads(self.rfile.read(int(self.headers['Content-Length']))); visti.append(d); time.sleep(a.ritardo)
        q = d['messages'][-1]['content']; lora = (d.get('lora') or [{'scale': 1}])[0]['scale'] if a.lora else 0
        if a.guasto and a.guasto in q: return self.su({'error': {'message': 'domanda troppo lunga'}}, 400)
        t = R.get(q, {}).get('migliorato' if lora else 'base', 'RISPOSTA: non so')
        self.su({'choices': [{'message': {'role': 'assistant', 'content': t}, 'finish_reason': 'stop'}], 'usage': {'completion_tokens': 5}})
S(('127.0.0.1', a.port), H).serve_forever()
