import unittest
import zipfile
from datetime import UTC, datetime
from io import BytesIO

from app.constants.content_types import PURPOSE_ANSWER, PURPOSE_QUESTION
from app.constants.question_types import (
    NO_RISK,
    SECRET,
    SECRET_NO_QUESTION,
    SECRET_PUBLIC_PRICE,
    SIMPLE,
    STAKE,
    STAKE_ALL,
)
from app.exporter.siq_exporter import export_package_to_siq
from app.importer.siq_importer import SiqImportError, parse_siq
from app.model import (
    Answer,
    Package,
    QuestionContentItem,
    Round,
    SecretSettings,
    Theme,
    create_question,
    question_content_items,
    question_secret_settings,
    question_xml_type,
)
from app.validation import validate_question


def _content(
    purpose: str,
    value: str,
    content_type: str = "text",
    item_id: int = 1,
) -> QuestionContentItem:
    return QuestionContentItem(
        id=item_id,
        purpose=purpose,
        type=content_type,
        value=value,
        order_index=0,
    )


def _question(
    question_type: str,
    *,
    with_answer_content: bool = False,
    secret_theme: str | None = None,
    secret_price: tuple[int, int, int] | None = None,
    selection_mode: str | None = None,
    skip_question_content: bool = False,
    skip_answers: bool = False,
):
    content_items = []
    if not skip_question_content:
        content_items.append(_content(PURPOSE_QUESTION, f"{question_type} question"))
    if with_answer_content:
        content_items.append(
            _content(PURPOSE_ANSWER, f"{question_type} answer", item_id=2)
        )

    answers = []
    if not skip_answers:
        answers = [Answer(id=1, text="Answer")]

    secret = None
    if secret_price or secret_theme or selection_mode:
        secret_min, secret_max, secret_step = secret_price or (None, None, None)
        secret = SecretSettings(
            theme=secret_theme,
            price_min=secret_min,
            price_max=secret_max,
            price_step=secret_step,
            selection_mode=selection_mode,
        )

    return create_question(
        question_type,
        question_id=1,
        price=100,
        order_index=0,
        content_items=content_items,
        answers=answers,
        secret=secret,
    )


def _package(question) -> Package:
    theme = Theme(id=1, name="Theme", order_index=0, questions=[question])
    rnd = Round(id=1, name="Round", type="standard", order_index=0, themes=[theme])
    return Package(
        id=1,
        name="Test Pack",
        publisher="Author",
        language="ru",
        difficulty="5",
        created_at=datetime.now(UTC),
        rounds=[rnd],
    )


def _assert_questions_equal(test_case, original, imported):
    validate_question(imported)
    test_case.assertEqual(question_xml_type(imported), question_xml_type(original))
    test_case.assertEqual(imported.price, original.price)
    test_case.assertEqual(imported.order_index, original.order_index)

    original_items = question_content_items(original)
    imported_items = question_content_items(imported)
    test_case.assertEqual(len(imported_items), len(original_items))
    for orig_item, imp_item in zip(original_items, imported_items):
        test_case.assertEqual(imp_item.purpose, orig_item.purpose)
        test_case.assertEqual(imp_item.type, orig_item.type)
        test_case.assertEqual(imp_item.value, orig_item.value)
        test_case.assertEqual(imp_item.order_index, orig_item.order_index)
        test_case.assertEqual(imp_item.is_ref, orig_item.is_ref)
        test_case.assertEqual(imp_item.placement, orig_item.placement)
        test_case.assertEqual(imp_item.duration, orig_item.duration)
        test_case.assertEqual(imp_item.wait_for_finish, orig_item.wait_for_finish)

    test_case.assertEqual(
        [answer.text for answer in imported.answers],
        [answer.text for answer in original.answers],
    )

    original_secret = question_secret_settings(original)
    imported_secret = question_secret_settings(imported)
    if original_secret is None:
        test_case.assertIsNone(imported_secret)
    else:
        test_case.assertIsNotNone(imported_secret)
        test_case.assertEqual(imported_secret.theme, original_secret.theme)
        test_case.assertEqual(imported_secret.price_min, original_secret.price_min)
        test_case.assertEqual(imported_secret.price_max, original_secret.price_max)
        test_case.assertEqual(imported_secret.price_step, original_secret.price_step)
        test_case.assertEqual(
            imported_secret.selection_mode, original_secret.selection_mode
        )


class ImporterRoundTripTests(unittest.TestCase):
    def _round_trip(self, question_type: str, **kwargs):
        original = _question(question_type, **kwargs)
        validate_question(original)
        package = _package(original)
        siq_bytes = export_package_to_siq(package)
        imported, media_files = parse_siq(siq_bytes)

        self.assertEqual(imported.name, package.name)
        self.assertEqual(imported.publisher, package.publisher)
        self.assertEqual(imported.language, package.language)
        self.assertEqual(imported.difficulty, package.difficulty)
        self.assertEqual(media_files, {})
        self.assertEqual(len(imported.rounds), 1)
        self.assertEqual(imported.rounds[0].name, "Round")
        self.assertEqual(imported.rounds[0].type, "standard")
        self.assertEqual(len(imported.rounds[0].themes), 1)
        self.assertEqual(imported.rounds[0].themes[0].name, "Theme")
        self.assertEqual(len(imported.rounds[0].themes[0].questions), 1)
        _assert_questions_equal(self, original, imported.rounds[0].themes[0].questions[0])

    def test_simple(self):
        self._round_trip(SIMPLE)

    def test_stake(self):
        self._round_trip(STAKE)

    def test_stake_all(self):
        self._round_trip(STAKE_ALL)

    def test_no_risk(self):
        self._round_trip(NO_RISK)

    def test_secret(self):
        self._round_trip(
            SECRET,
            secret_theme="Hidden theme",
            secret_price=(100, 500, 100),
            selection_mode="any",
        )

    def test_secret_public_price(self):
        self._round_trip(
            SECRET_PUBLIC_PRICE,
            secret_theme="Public",
            secret_price=(200, 1000, 200),
            selection_mode="exceptCurrent",
        )

    def test_secret_no_question(self):
        self._round_trip(
            SECRET_NO_QUESTION,
            skip_question_content=True,
            skip_answers=True,
        )

    def test_answer_content(self):
        self._round_trip(SIMPLE, with_answer_content=True)

    def test_imports_media_files(self):
        original = _question(SIMPLE)
        package = _package(original)
        buffer = BytesIO(export_package_to_siq(package))
        with zipfile.ZipFile(buffer, "a") as archive:
            archive.writestr("Images/test.png", b"png-data")

        imported, media_files = parse_siq(buffer.getvalue())
        self.assertEqual(media_files, {"Images/test.png": b"png-data"})
        self.assertEqual(imported.name, package.name)

    def test_invalid_archive(self):
        with self.assertRaises(SiqImportError):
            parse_siq(b"not-a-zip")

    def test_missing_content_xml(self):
        buffer = BytesIO()
        with zipfile.ZipFile(buffer, "w") as archive:
            archive.writestr("readme.txt", "hello")
        with self.assertRaises(SiqImportError):
            parse_siq(buffer.getvalue())

    def test_native_sigame_package_attributes(self):
        content_xml = """<?xml version="1.0" encoding="utf-8"?>
<package name="Native Pack" version="5" publisher="Native Author" language="en" difficulty="3" xmlns="https://github.com/VladimirKhil/SI/blob/master/assets/siq_5.xsd">
  <rounds>
    <round name="Round" type="standard">
      <themes>
        <theme name="Theme">
          <questions>
            <question price="100" type="simple">
              <params>
                <param name="question" type="content">
                  <item type="text">Question</item>
                </param>
              </params>
              <right>
                <answer>Answer</answer>
              </right>
            </question>
          </questions>
        </theme>
      </themes>
    </round>
  </rounds>
</package>"""
        buffer = BytesIO()
        with zipfile.ZipFile(buffer, "w") as archive:
            archive.writestr("content.xml", content_xml)

        imported, media_files = parse_siq(buffer.getvalue())

        self.assertEqual(imported.name, "Native Pack")
        self.assertEqual(imported.publisher, "Native Author")
        self.assertEqual(imported.language, "en")
        self.assertEqual(imported.difficulty, "3")
        self.assertEqual(media_files, {})
        self.assertEqual(len(imported.rounds[0].themes[0].questions), 1)

    def test_question_without_type_defaults_to_simple(self):
        content_xml = """<?xml version="1.0" encoding="utf-8"?>
<package name="Pack" version="5">
  <rounds>
    <round name="Round" type="standard">
      <themes>
        <theme name="Theme">
          <questions>
            <question price="200">
              <params>
                <param name="question" type="content">
                  <item type="text">Question</item>
                </param>
              </params>
              <right>
                <answer>Answer</answer>
              </right>
            </question>
          </questions>
        </theme>
      </themes>
    </round>
  </rounds>
</package>"""
        buffer = BytesIO()
        with zipfile.ZipFile(buffer, "w") as archive:
            archive.writestr("content.xml", content_xml)

        imported, _ = parse_siq(buffer.getvalue())
        question = imported.rounds[0].themes[0].questions[0]

        self.assertEqual(question_xml_type(question), SIMPLE)
        self.assertEqual(question.price, 200)

    def test_legacy_scenario_with_marker(self):
        content_xml = """<?xml version="1.0" encoding="utf-8"?>
<package name="Pack" version="4">
  <rounds>
    <round name="Round">
      <themes>
        <theme name="Theme">
          <questions>
            <question price="100">
              <scenario>
                <atom type="image">@before.JPG</atom>
                <atom type="marker"></atom>
                <atom type="image">@after.JPG</atom>
              </scenario>
              <right><answer>Answer</answer></right>
            </question>
          </questions>
        </theme>
      </themes>
    </round>
  </rounds>
</package>"""
        buffer = BytesIO()
        with zipfile.ZipFile(buffer, "w") as archive:
            archive.writestr("content.xml", content_xml)
            archive.writestr("Images/before.JPG", b"before")
            archive.writestr("Images/after.JPG", b"after")

        imported, _ = parse_siq(buffer.getvalue())
        question = imported.rounds[0].themes[0].questions[0]
        question_items = question_content_items(question)
        answer_items = [
            item for item in question.content_items if item.purpose == PURPOSE_ANSWER
        ]

        self.assertEqual(len(question_items), 1)
        self.assertEqual(question_items[0].type, "image")
        self.assertEqual(question_items[0].value, "Images/before.JPG")
        self.assertTrue(question_items[0].is_ref)
        self.assertEqual(len(answer_items), 1)
        self.assertEqual(answer_items[0].value, "Images/after.JPG")

    def test_sample_pack_parses_question_content(self):
        from pathlib import Path

        sample_path = Path(__file__).resolve().parents[1] / "Khoroshy_Pak_Ne_Pizdi.siq"
        if not sample_path.is_file():
            self.skipTest("sample pack not available")

        imported, media_files = parse_siq(sample_path.read_bytes())
        questions_with_content = 0
        total_questions = 0

        for rnd in imported.rounds:
            for theme in rnd.themes:
                for question in theme.questions:
                    total_questions += 1
                    if question_content_items(question):
                        questions_with_content += 1

        self.assertEqual(total_questions, 256)
        self.assertEqual(questions_with_content, 256)
        self.assertGreater(len(media_files), 0)


if __name__ == "__main__":
    unittest.main()
