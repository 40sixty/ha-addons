BASE_URL = 'https://my.goabode.com'
CAMERA_TYPE = 'device_type.mini_cam'
IOTA_CAMERA_TYPE = 'device_type.ipcam'
ERR_CAMERA_OFFLINE = 2604

DEFAULT_CONFIG_PATH = '/data/options.json'
DEFAULT_SUPERVISOR_URL = 'http://supervisor'
DEFAULT_LOCALE = 'en-US'

DEFAULT_PORTS = {
    'api': 3000,
    'go2rtc': 1984,
    'rtsp': 8554,
    'webrtc': 8555
}

SESSION_PATH = '/data/abode_session.json'  # /data survives restarts and updates

REQUEST_TIMEOUT = 10
TOKEN_REFRESH_INTERVAL = 3000  # tokens last an hour, renew after 50 minutes
KEEP_ALIVE_INTERVAL = 300      # how often to check whether a renewal is due
LOGIN_INTERVAL = 900           # never log in more often than this, even if logins fail
FORCED_LOGIN_INTERVAL = 21600  # same, when the session renews fine but requests are still refused
