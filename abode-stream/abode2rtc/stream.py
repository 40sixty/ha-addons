#! /usr/bin/env python3

import sys

from abode import AbodeApiClient, AbodeError
from kvs import parse_kvs_response
from logger import log, log_to_container


# go2rtc runs this script for each stream. It reads the URL from stdout and, on failure, reports only
# "exit status 1", so the actual reason has to be sent to the add-on log separately.
log_to_container()

abode_conf = sys.argv[1]
cam_id = sys.argv[2]

try:
    kvs_data = AbodeApiClient(abode_conf).get_kvs_stream(cam_id)
    kvs = parse_kvs_response(kvs_data, cam_id)
except AbodeError as exc:
    log.error(f"Cannot start stream: {exc}")
    sys.exit(1)
except Exception:
    log.exception(f"Cannot start stream for camera {cam_id}")
    sys.exit(1)

print(f"webrtc:{kvs.endpoint_url}"
      "#format=kinesis"
      f"#client_id={kvs.client_id}"
      f"#ice_servers={kvs.ice_servers}")
