import shutil
import unittest

from app.constants.content_types import DEFAULT_PLACEMENT
from app.fs import package_dir, resolve_package_file, save_media_file
from app.store import PackageStore


class StoreSaveQuestionTests(unittest.TestCase):
    def setUp(self) -> None:
        self.store = PackageStore()
        package = self.store.create_package("Test", None, "ru", None)
        self.package_id = package.id
        rnd = self.store.add_round(self.package_id, "Round", "default")
        theme = self.store.add_theme(self.package_id, rnd.id, "Theme")
        self.theme_id = theme.id
        question = self.store.add_question(
            self.package_id, self.theme_id, price=100, question_type="simple"
        )
        self.question_id = question.id
        self.media_path = save_media_file(
            self.package_id, "image", "test.jpg", b"image-bytes"
        )
        self.store.add_content_item(
            self.package_id,
            self.question_id,
            purpose="question",
            content_type="image",
            value=self.media_path,
            is_ref=True,
            placement=DEFAULT_PLACEMENT,
            duration=None,
            wait_for_finish=True,
        )

    def tearDown(self) -> None:
        shutil.rmtree(package_dir(self.package_id), ignore_errors=True)

    def test_save_question_preserves_existing_media(self) -> None:
        self.store.save_question(
            self.package_id,
            self.theme_id,
            question_id=self.question_id,
            order_index=0,
            price=200,
            question_type="simple",
            question_text="Updated text",
            answer_texts=["Answer"],
        )
        media_file = resolve_package_file(self.package_id, self.media_path)
        self.assertIsNotNone(media_file)
        self.assertTrue(media_file.is_file())

    def test_add_media_content_item(self) -> None:
        item = self.store.add_media_content_item(
            self.package_id,
            self.question_id,
            purpose="question",
            content_type="audio",
            filename="clip.mp3",
            data=b"audio-bytes",
        )
        self.assertEqual(item.type, "audio")
        self.assertTrue(item.is_ref)
        self.assertTrue(resolve_package_file(self.package_id, item.value).is_file())

    def test_save_new_question_with_pending_media(self) -> None:
        self.store.save_question(
            self.package_id,
            self.theme_id,
            question_id=None,
            order_index=1,
            price=300,
            question_type="simple",
            question_text="",
            answer_texts=["Answer"],
            pending_media=[("audio", "clip.mp3", b"audio-bytes")],
        )
        theme = self.store._find_theme(
            self.store.get_package(self.package_id), self.theme_id
        )
        new_question = next(q for q in theme.questions if q.price == 300)
        audio_items = [i for i in new_question.content_items if i.type == "audio"]
        self.assertEqual(len(audio_items), 1)
        self.assertTrue(resolve_package_file(self.package_id, audio_items[0].value).is_file())


if __name__ == "__main__":
    unittest.main()
