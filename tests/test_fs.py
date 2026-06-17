import shutil
import unittest

from app.fs import package_dir, resolve_package_file, save_media_file


class ResolvePackageFileTests(unittest.TestCase):
    def setUp(self) -> None:
        self.package_id = 9001
        self.media_path = save_media_file(
            self.package_id, "image", "photo.jpg", b"image-bytes"
        )

    def tearDown(self) -> None:
        shutil.rmtree(package_dir(self.package_id), ignore_errors=True)

    def test_resolves_existing_file(self) -> None:
        path = resolve_package_file(self.package_id, self.media_path)
        self.assertIsNotNone(path)
        self.assertTrue(path.is_file())

    def test_rejects_path_traversal(self) -> None:
        self.assertIsNone(resolve_package_file(self.package_id, "../main.py"))
        self.assertIsNone(resolve_package_file(self.package_id, "Images/../../main.py"))


if __name__ == "__main__":
    unittest.main()
