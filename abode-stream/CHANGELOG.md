# Changelog

## 1.4.2

- Make each stream available under both its Home Assistant entity name and its Abode name, so dashboards
  keep working whichever one they use
- Match the iota camera to its Home Assistant entity

## 1.4.1

- Fix all streams failing with `unexpected end of JSON input`, by pinning `go2rtc` to 1.9.14

## 1.4.0

- Fix a sign-in email being sent when opening a stream: the Abode session is now renewed in the background,
  kept across restarts, and always uses the same device ID
- Limit how often the add-on logs in, so failures can't get the Abode account locked out
- Log the reason a stream failed, which go2rtc shows only as `exit status 1`
- Show go2rtc log messages immediately instead of one message late

## 1.3.1

- Fix streams failing after session tokens expire — now re-authenticates automatically on failure

## 1.3.0

- Fix repeated login on every stream request that caused Abode email notifications
- Fix session headers not being set correctly when loading saved credentials

## 1.2.9

- Improved debug logging from `go2rtc`

## 1.2.8

- Revert to standard build of `go2rtc` (hardware support isn't actually needed)

## 1.2.7

- Switch to `master-hardware` build of `go2rtc` for VAAPI support

## 1.2.6

- Turn AbodeApiClient into a context manager so we can clean up refresh thread

## 1.2.5

- Re-login before fetching KVS details instead of refreshing access token
- Added AppArmor configuration for `stream.py`

## 1.2.4

- Update tempfile after refreshing access token

## 1.2.3

- Refresh the access token every 50 minutes (TTL is one hour)

## 1.2.2

- Restore missing jsonpath library

## 1.2.1

- Remove unneeded libraries and added jinja2

## 1.2.0

- Major refactoring, grouped most functions into separate modules
- Wait to get KVS endpoints until stream is actually requested
- Request port assignments from HASS supervisor and pass into `go2rtc`

## 1.1.1

- Added debug option and more debug logging around HA connection
- Fixed crash if Home Assisant API is not available
- If API is available, go2rtc slug for each camera will be copied from HA entity name
- Obscure passwords and tokens in debug output

## 1.1.0

- Added an apparmor profile

## 1.0.0

- Initial release
