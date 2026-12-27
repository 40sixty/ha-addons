import fcntl
import json
import os
import re
import time
from contextlib import contextmanager
from urllib.parse import urljoin

import const
import requests
from logger import log
from utils import generate_uuid


class AbodeError(Exception):
    """A request to Abode failed. Logging in again would not help."""


class SessionExpired(AbodeError):
    """Abode no longer accepts the saved session, so a full login is needed."""


class LoginError(AbodeError):
    """Abode refused a login, or we are holding off to avoid being locked out."""


class CameraOffline(AbodeError):
    pass


class AbodeApiClient:
    """
    Client for the Abode web API.

    The session (cookies, tokens and device id) lives in a file shared between spawn.py and every
    stream.py process, and survives restarts. Abode emails the user about each login, so we renew the
    access token from the existing session whenever possible and only log in when that is refused.
    """

    def __init__(self, path: str, username: str = None, password: str = None,
                 locale: str = const.DEFAULT_LOCALE) -> None:
        self._path = path
        self._session = requests.Session()
        self._features = None
        self._devices = None
        self._cameras = None
        self._state = {}
        self._load()
        if username is not None:
            self._set_credentials(username, password, locale)

    # Saved state

    def _load(self) -> None:
        try:
            with open(self._path, 'r') as f:
                self._state = json.load(f)
        except FileNotFoundError:
            return
        except ValueError:
            log.warning("Saved Abode session is unreadable, starting a new one")
            return
        self._cameras = self._state.get('cameras')
        self._session.cookies.clear()
        for cookie in self._state.get('cookies', []):
            self._session.cookies.set(**cookie)

    def _save(self) -> None:
        self._state['cookies'] = [
            {'name': c.name, 'value': c.value, 'domain': c.domain, 'path': c.path,
             'secure': c.secure, 'expires': c.expires}
            for c in self._session.cookies]
        # Write then rename, so other processes never see a half-written file
        temp_path = f"{self._path}.{os.getpid()}.tmp"
        with open(os.open(temp_path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), 'w') as f:
            json.dump(self._state, f)
        os.replace(temp_path, self._path)

    @contextmanager
    def _locked(self):
        """Lets one process at a time renew the session, starting from the latest saved copy."""
        with open(f"{self._path}.lock", 'w') as f:
            fcntl.flock(f, fcntl.LOCK_EX)
            self._load()
            yield

    def _set_credentials(self, username: str, password: str, locale: str) -> None:
        if not username or not password:
            raise LoginError("Abode username and password must be set in the add-on configuration")
        with self._locked():
            wanted = {'username': username, 'password': password, 'locale': locale}
            if any(self._state.get(k) != v for k, v in wanted.items()):
                self._session.cookies.clear()
                self._state = {**wanted, 'device_uuid': self._state.get('device_uuid') or generate_uuid()}
                self._save()

    # Requests

    def _send(self, method: str, uri: str, data=None, auth: bool = True) -> requests.Response:
        headers = {}
        if auth:
            headers = {'Abode-Api-Token': self._state['api_key'],
                       'Authorization': f"Bearer {self._state['access_token']}"}
        try:
            response = self._session.request(method, urljoin(const.BASE_URL, uri), data=data,
                                             headers=headers, timeout=const.REQUEST_TIMEOUT)
        except requests.RequestException as exc:
            raise AbodeError(f"Could not reach Abode: {type(exc).__name__}") from exc
        if response.status_code == 429:
            raise AbodeError("Abode is rate limiting this account (HTTP 429)")
        if response.status_code >= 500:
            raise AbodeError(f"Abode server error (HTTP {response.status_code})")
        return response

    @staticmethod
    def _json(response: requests.Response):
        try:
            return response.json()
        except ValueError:
            return {}

    def _is_offline(self, response: requests.Response) -> bool:
        data = self._json(response)
        return isinstance(data, dict) and data.get('errorCode') == const.ERR_CAMERA_OFFLINE

    def _request(self, method: str, uri: str):
        """Sends a request, renewing the session first if needed and again if it is refused."""
        token = self.ensure_session()
        response = self._send(method, uri)
        if not response.ok and not self._is_offline(response):
            token = self.ensure_session(rejected=token)
            response = self._send(method, uri)
        if response.status_code in (401, 403) and not self._is_offline(response):
            self.ensure_session(rejected=token, login=True)
            response = self._send(method, uri)
        return response

    def _get(self, uri: str):
        response = self._request('GET', uri)
        if not response.ok:
            raise AbodeError(f"Abode returned HTTP {response.status_code} for {uri}")
        return self._json(response)

    # Session

    def ensure_session(self, rejected: str = None, login: bool = False) -> str:
        """
        Returns a usable access token.

        :param rejected: a token Abode just refused, which must be replaced even if it looks current
        :param login: renewing did not help, so log in (at most once per FORCED_LOGIN_INTERVAL)
        """
        with self._locked():
            token = self._state.get('access_token')
            age = time.time() - self._state.get('token_time', 0)
            fresh = 0 <= age < const.TOKEN_REFRESH_INTERVAL
            if token and fresh and token != rejected:
                return token
            if login:
                self._login(const.FORCED_LOGIN_INTERVAL)
            else:
                try:
                    if not token:
                        raise SessionExpired("No saved session")
                    self._refresh()
                except SessionExpired as exc:
                    log.info(f"Logging in to Abode ({exc})")
                    self._login(const.LOGIN_INTERVAL)
            return self._state['access_token']

    def _refresh(self) -> None:
        """Gets a new access token from the existing session. Does not trigger a sign-in email."""
        response = self._send('GET', '/api/auth2/claims', auth=False)
        token = self._json(response).get('access_token')
        if not token:
            raise SessionExpired(f"Session no longer valid, HTTP {response.status_code}")
        self._state.update(access_token=token, token_time=time.time())
        self._save()

    def _login(self, min_interval: int) -> None:
        wait = self._state.get('login_time', 0) + min_interval - time.time()
        if 0 < wait <= min_interval:
            raise LoginError(f"Not logging in to Abode again for another {int(wait / 60) + 1} minutes, "
                             "to avoid sign-in emails and lockouts")
        # Saved before trying, so that failed attempts count too
        self._state['login_time'] = time.time()
        self._save()
        response = self._send('POST', '/api/auth2/login', auth=False, data={
            'id': self._state['username'],
            'password': self._state['password'],
            'locale_code': self._state['locale'],
            'uuid': self._state['device_uuid']
        })
        data = self._json(response)
        if 'mfa_type' in data:
            raise LoginError("This Abode account uses two-factor authentication, which is not supported")
        if 'token' not in data:
            raise LoginError(f"Abode refused the login (HTTP {response.status_code}): "
                             f"{data.get('message', 'no reason given')}")
        self._state['api_key'] = data['token']
        try:
            self._refresh()
        except SessionExpired as exc:
            raise LoginError(f"Logged in, but Abode did not issue an access token ({exc})") from exc
        log.info("Logged in to Abode")

    def keep_alive(self) -> None:
        """Renews the session forever, so it is ready when a stream is opened. Run in a thread."""
        while True:
            time.sleep(const.KEEP_ALIVE_INTERVAL)
            try:
                self.ensure_session()
            except Exception as exc:
                log.warning(f"Could not renew the Abode session, will retry: {exc}")

    def _get_features(self) -> dict:
        if not self._features:
            self._features = self._get('/integrations/v1/features')
            if 'cameras' not in self._features:
                log.warning("No cameras found in Abode feature API response")
        return self._features

    def _get_devices(self) -> list:
        if not self._devices:
            self._devices = self._get('/api/v1/devices')
        return self._devices

    def _get_cameras(self) -> list:
        if not self._cameras:
            self._get_devices()
            log.debug("All devices found in Abode API:")
            for d in self._devices:
                log.debug(f"  name={d.get('name')!r}  type_tag={d.get('type_tag')!r}  "
                          f"origin={d.get('origin')!r}  id={d.get('id')!r}")
            self._cameras = [d for d in self._devices if
                             (d['type_tag'] == const.CAMERA_TYPE and d['origin'] == 'abode_cam') or
                             (d['type_tag'] == const.IOTA_CAMERA_TYPE and d['origin'] == 'abode')]
            if len(self._cameras) == 0:
                log.warning("No cameras found in your Abode setup")
        return self._cameras

    @property
    def features(self) -> dict:
        return self._get_features()

    @property
    def devices(self) -> list:
        return self._get_devices()

    @property
    def cameras(self) -> list:
        return self._get_cameras()

    def by_uuid(self, cam_uuid: str) -> dict:
        results = [d for d in self.cameras if d['uuid'] == cam_uuid]
        if len(results) == 0:
            raise KeyError(f"Camera with UUID {cam_uuid} not found")
        return results[0]

    def by_name(self, cam_name: str) -> dict:
        results = [d for d in self.cameras if d['name'] == cam_name]
        if len(results) == 0:
            raise KeyError(f"Camera with name '{cam_name}' not found")
        return results[0]

    def by_id(self, cam_id: str) -> dict:
        results = [d for d in self.cameras if d['id'] == cam_id]
        if len(results) == 0:
            raise KeyError(f"Camera with id {cam_id} not found")
        return results[0]

    def camera(self, id: str) -> dict:
        if id.startswith('XF:'):
            return self.by_id(id)
        elif re.fullmatch(r'[0-9a-f]{32}', id):
            return self.by_uuid(id)
        else:
            return self.by_name(id)

    def has_247_recording(self, id: str) -> bool:
        cam = self.camera(id)
        return cam['canStream247']

    def save_cameras(self) -> None:
        """Fetches and saves the camera list, so that stream.py does not have to for every stream."""
        self._cameras = self._devices = None
        cameras = self.cameras
        with self._locked():
            self._state['cameras'] = self._cameras = cameras
            self._save()

    def get_kvs_stream(self, id: str) -> dict:
        cam = self.camera(id)
        response = self._request('POST', f"/integrations/v1/camera/{cam['uuid']}/kvs/stream")
        data = self._json(response)
        if data.get('errorCode') == const.ERR_CAMERA_OFFLINE:
            raise CameraOffline(f"Camera '{cam['name']}' is offline")
        if not data.get('channelEndpoint'):
            raise AbodeError(f"Abode did not return a stream for '{cam['name']}' (HTTP {response.status_code}, "
                             f"error {data.get('errorCode')}: {data.get('message')})")
        return data
