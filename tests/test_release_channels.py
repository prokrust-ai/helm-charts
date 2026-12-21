import unittest

from scripts.release_channels import destination, plan


class ReleaseChannels(unittest.TestCase):
    def test_mixed_changes(self):
        for version, environment, path in (("0.46.0", "harbor", "charts"),
                                           ("0.47.0-rc.1", "harbor-prerelease", "prerelease/charts")):
            name = "prokrust-system"
            metadata = "dependencies:\n- name: web-api\n  version: 0.41.0\nname: " + name + "\nversion: " + version
            self.assertEqual(destination(name, metadata),
                             dict(chart=name, version=version, environment=environment, path=path))

    def test_reject_ambiguous_versions_and_cross_channel_dependencies(self):
        for version in ("", "1.2", "1.2.3-alpha.1", "1.2.3-rc.0", "1.2.3\nversion: 1.2.3-rc.1",
                        "1.2.3\n  version: 0.41.0-rc.2", "1.2.3\n  repository: oci://ar.prokrust.io/prerelease/charts"):
            with self.subTest(version=version), self.assertRaises(ValueError):
                destination("ballista", "name: ballista\nversion: " + version)
        with self.assertRaises(ValueError):
            destination("ballista", "name: wrong\nversion: 1.2.3")
        with self.assertRaises(ValueError):
            plan(["../wrong"])
        self.assertEqual(plan([]), [])
