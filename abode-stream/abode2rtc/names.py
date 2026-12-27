def stream_names(cameras: list, hass_cameras: list) -> dict:
    """
    Maps go2rtc stream names to Abode camera ids.

    Each camera is available under its Home Assistant entity name and its Abode name. Entity names are
    missing when Home Assistant is still starting, so offering only one would make names change
    between restarts and break dashboards.
    """
    ids = {cam['id'] for cam in cameras}
    names = {}
    for state in hass_cameras:
        device_id = state['attributes']['device_id']
        if device_id in ids:
            names[state['entity_id'].replace('camera.', '')] = device_id
    for cam in cameras:
        # An entity name wins if another camera's Abode name is the same
        names.setdefault(cam['name'].lower().replace(' ', '_'), cam['id'])
    return names
