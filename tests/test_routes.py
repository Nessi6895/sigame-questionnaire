import unittest

from app.routes.packages import _questions_data
from app.store import PackageStore


class QuestionsDataTests(unittest.TestCase):
    def setUp(self) -> None:
        self.store = PackageStore()
        package = self.store.create_package("API test", None, "ru", None)
        self.package_id = package.id
        rnd = self.store.add_round(self.package_id, "Round", "default")
        theme = self.store.add_theme(self.package_id, rnd.id, "Theme")
        self.store.save_question(
            self.package_id,
            theme.id,
            question_id=None,
            order_index=0,
            price=100,
            question_type="simple",
            question_text="Question",
            answer_texts=["Answer"],
        )
        self.package = self.store.get_package(self.package_id)

    def test_questions_data_returns_saved_question(self) -> None:
        data = _questions_data(self.package)
        self.assertEqual(len(data), 1)
        question = next(iter(data.values()))
        self.assertEqual(question["question_text"], "Question")
        self.assertEqual(question["answers"], ["Answer"])


if __name__ == "__main__":
    unittest.main()
