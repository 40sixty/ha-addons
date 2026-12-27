import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'abode2rtc'))
from names import stream_names  # noqa: E402

CAMS = [{'id': 'XF:1', 'name': 'Driveway Camera'}, {'id': 'XF:2', 'name': 'Backdoor Camera'}]


def entity(name, device_id):
    return {'entity_id': f'camera.{name}', 'attributes': {'device_id': device_id}}


class NamesTest(unittest.TestCase):
    def test_both_names(self):
        self.assertEqual(stream_names(CAMS, [entity('1370_camera', 'XF:1'), entity('other', 'XF:9')]),
                         {'1370_camera': 'XF:1', 'driveway_camera': 'XF:1', 'backdoor_camera': 'XF:2'})

    def test_abode_names_without_home_assistant(self):
        self.assertEqual(stream_names(CAMS, []), {'driveway_camera': 'XF:1', 'backdoor_camera': 'XF:2'})

    def test_entity_name_wins_on_clash(self):
        self.assertEqual(stream_names(CAMS, [entity('driveway_camera', 'XF:2')])['driveway_camera'], 'XF:2')


if __name__ == '__main__':
    unittest.main()
