"""Runs stream.py against a fake Abode server. Usage: python3 -m unittest discover abode-stream/tests"""
import json
import os
import subprocess
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

APP = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'abode2rtc')
sys.path.insert(0, APP)
import const  # noqa: E402
from abode import AbodeApiClient, LoginError  # noqa: E402

ENDPOINT = ('wss://x.kinesisvideo.us-east-1.amazonaws.com/?X-Amz-ChannelARN='
            'arn:aws:kinesisvideo:us-east-1:1:channel/chan/client')
RUN = "import sys,runpy,const; const.BASE_URL=sys.argv.pop(1); sys.argv.pop(0); runpy.run_path(sys.argv[0])"


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def reply(self, code, data, cookie=None):
        body = json.dumps(data).encode()
        self.send_response(code)
        if cookie:
            self.send_header('Set-Cookie', f'SESSION={cookie}; Path=/')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def handle_any(self):
        s = self.server
        body = self.rfile.read(int(self.headers.get('Content-Length') or 0)).decode()
        with s.lock:
            if self.path == '/api/auth2/login':
                s.logins.append(body.split('uuid=')[1])
                if s.refuse_login:
                    return self.reply(400, {'message': 'nope'})
                s.session = f's{len(s.logins)}'
                return self.reply(200, {'token': 'key'}, s.session)
            if self.path == '/api/auth2/claims':
                if f'SESSION={s.session}' not in (self.headers.get('Cookie') or ''):
                    return self.reply(401, {})
                s.refreshes += 1
                s.token = f't{s.refreshes}'
                return self.reply(200, {'access_token': s.token})
            if self.headers.get('Authorization') != f'Bearer {s.token}':
                return self.reply(401, {})
            if self.path == '/api/v1/devices':
                return self.reply(200, [{'id': 'XF:1', 'uuid': 'u1', 'name': 'Porch',
                                         'type_tag': const.CAMERA_TYPE, 'origin': 'abode_cam'}])
            return self.reply(*s.kvs)

    do_GET = do_POST = handle_any


class SessionTest(unittest.TestCase):
    def setUp(self):
        self.server = s = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        s.lock, s.logins, s.refreshes = threading.Lock(), [], 0
        s.session = s.token = None
        s.refuse_login = False
        s.kvs = (200, {'channelEndpoint': ENDPOINT, 'iceServers': []})
        threading.Thread(target=s.serve_forever, daemon=True).start()
        self.url = const.BASE_URL = f'http://127.0.0.1:{s.server_port}'
        self.dir = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.dir.name, 'session.json')

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.dir.cleanup()

    def start(self):
        AbodeApiClient(self.path, 'user', 'pass').save_cameras()

    def popen(self):
        return subprocess.Popen([sys.executable, '-c', RUN, self.url, os.path.join(APP, 'stream.py'), self.path, 'XF:1'],
                                cwd=APP, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)

    def stream(self):
        p = self.popen()
        out, err = p.communicate(timeout=30)
        return p.returncode, out, err

    def edit(self, **changes):
        with open(self.path) as f:
            state = json.load(f)
        state.update(changes)
        with open(self.path, 'w') as f:
            json.dump(state, f)

    def test_repeat_streams_and_restart_use_one_login(self):
        self.start()
        for _ in range(2):
            code, out, err = self.stream()
            self.assertEqual(code, 0, err)
            self.assertTrue(out.startswith('webrtc:wss://'))
        self.start()
        self.assertEqual(len(self.server.logins), 1)

    def test_expired_token_is_renewed_without_login(self):
        self.start()
        self.edit(token_time=0)
        self.assertEqual(self.stream()[0], 0)
        self.server.token = 'revoked early'
        self.assertEqual(self.stream()[0], 0)
        self.assertEqual(len(self.server.logins), 1)

    def test_dead_session_logs_in_once_with_same_device(self):
        self.start()
        self.server.session = self.server.token = 'gone'
        self.edit(login_time=0)
        for p in [self.popen() for _ in range(4)]:
            _, err = p.communicate(timeout=30)
            self.assertEqual(p.returncode, 0, err)
        self.assertEqual(len(self.server.logins), 2)
        self.assertEqual(len(set(self.server.logins)), 1)

    def test_camera_errors_never_log_in(self):
        self.start()
        for kvs, text in [((400, {'errorCode': 2604}), 'offline'), ((200, {'errorCode': 2604}), 'offline'),
                          ((400, {'errorCode': 1, 'message': 'bad'}), 'bad'), ((403, {}), 'Not logging in'),
                          ((503, {}), '503'), ((429, {}), '429')]:
            self.server.kvs = kvs
            code, out, err = self.stream()
            self.assertEqual((code, out), (1, ''))
            self.assertIn(text, err)
        self.assertEqual(len(self.server.logins), 1)

    def test_refused_login_is_not_repeated(self):
        self.server.refuse_login = True
        for _ in range(3):
            with self.assertRaises(LoginError):
                self.start()
        self.assertEqual(len(self.server.logins), 1)

    def test_changed_password_logs_in_again(self):
        self.start()
        AbodeApiClient(self.path, 'user', 'new').save_cameras()
        self.assertEqual(len(self.server.logins), 2)
        self.assertEqual(len(set(self.server.logins)), 1)


if __name__ == '__main__':
    unittest.main()
