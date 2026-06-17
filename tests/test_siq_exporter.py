import unittest
import xml.etree.ElementTree as ET
import zipfile
from datetime import UTC, datetime
from io import BytesIO

from app.constants.content_types import PURPOSE_ANSWER, PURPOSE_QUESTION
from app.exporter.siq_exporter import build_content_xml, export_package_to_siq
from app.fs import package_dir, save_media_file
from app.model import (
    Answer,
    NoRiskQuestion,
    Package,
    QuestionContentItem,
    Round,
    SecretNoQuestionQuestion,
    SecretPublicPriceQuestion,
    SecretQuestion,
    SecretSettings,
    SimpleQuestion,
    StakeAllQuestion,
    StakeQuestion,
    Theme,
    create_question,
)
from app.constants.question_types import (
    NO_RISK,
    SECRET,
    SECRET_NO_QUESTION,
    SECRET_PUBLIC_PRICE,
    SIMPLE,
    STAKE,
    STAKE_ALL,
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
        name="Test",
        language="ru",
        created_at=datetime.now(UTC),
        rounds=[rnd],
    )


def _question_xml(question_type: str, **kwargs) -> ET.Element:
    question = _question(question_type, **kwargs)
    validate_question(question)
    xml = build_content_xml(_package(question))
    root = ET.fromstring(xml)
    return root.find(".//question")


class ExporterQuestionTypeTests(unittest.TestCase):
    def test_variants_are_distinct_types(self):
        self.assertIsInstance(_question(SIMPLE), SimpleQuestion)
        self.assertIsInstance(_question(STAKE), StakeQuestion)
        self.assertIsInstance(_question(STAKE_ALL), StakeAllQuestion)
        self.assertIsInstance(_question(NO_RISK), NoRiskQuestion)
        self.assertIsInstance(_question(SECRET), SecretQuestion)
        self.assertIsInstance(_question(SECRET_PUBLIC_PRICE), SecretPublicPriceQuestion)
        self.assertIsInstance(_question(SECRET_NO_QUESTION), SecretNoQuestionQuestion)

    def test_simple(self):
        q = _question_xml(SIMPLE)
        self.assertEqual(q.attrib["type"], "simple")
        self.assertIsNotNone(q.find('params/param[@name="question"]'))
        self.assertIsNotNone(q.find("right/answer"))

    def test_stake(self):
        q = _question_xml(STAKE)
        self.assertEqual(q.attrib["type"], "stake")

    def test_stake_all(self):
        q = _question_xml(STAKE_ALL)
        self.assertEqual(q.attrib["type"], "stakeAll")

    def test_no_risk(self):
        q = _question_xml(NO_RISK)
        self.assertEqual(q.attrib["type"], "noRisk")

    def test_secret(self):
        q = _question_xml(
            SECRET,
            secret_theme="Hidden theme",
            secret_price=(100, 500, 100),
            selection_mode="any",
        )
        self.assertEqual(q.attrib["type"], "secret")
        self.assertEqual(q.find('params/param[@name="theme"]').text, "Hidden theme")
        price = q.find('params/param[@name="price"]')
        self.assertEqual(price.attrib["type"], "numberSet")
        self.assertEqual(price.find("minimum").text, "100")
        self.assertEqual(price.find("maximum").text, "500")
        self.assertEqual(price.find("step").text, "100")
        self.assertEqual(q.find('params/param[@name="selectionMode"]').text, "any")

    def test_secret_public_price(self):
        q = _question_xml(
            SECRET_PUBLIC_PRICE,
            secret_theme="Public",
            secret_price=(200, 1000, 200),
            selection_mode="exceptCurrent",
        )
        self.assertEqual(q.attrib["type"], "secretPublicPrice")
        self.assertIsNotNone(q.find('params/param[@name="theme"]'))

    def test_secret_no_question(self):
        q = _question_xml(
            SECRET_NO_QUESTION,
            skip_question_content=True,
            skip_answers=True,
        )
        self.assertEqual(q.attrib["type"], "secretNoQuestion")
        self.assertIsNone(q.find('params/param[@name="question"]'))
        self.assertIsNone(q.find("right"))

    def test_answer_content(self):
        question = _question(SIMPLE, with_answer_content=True)
        validate_question(question)
        q = ET.fromstring(build_content_xml(_package(question))).find(".//question")
        self.assertIsNotNone(q.find('params/param[@name="answer"]'))

    def test_export_creates_siq_zip(self):
        package = _package(_question(SIMPLE))
        data = export_package_to_siq(package)
        with zipfile.ZipFile(BytesIO(data)) as archive:
            self.assertIn("content.xml", archive.namelist())
            self.assertIn("<question", archive.read("content.xml").decode())

    def test_export_includes_only_referenced_media(self):
        import shutil

        package = _package(
            create_question(
                SIMPLE,
                question_id=1,
                price=100,
                order_index=0,
                content_items=[
                    QuestionContentItem(
                        id=1,
                        purpose=PURPOSE_QUESTION,
                        type="image",
                        value="Images/used.jpg",
                        is_ref=True,
                        order_index=0,
                    )
                ],
                answers=[Answer(id=1, text="Answer")],
            )
        )
        save_media_file(package.id, "image", "used.jpg", b"used")
        save_media_file(package.id, "image", "orphan.jpg", b"orphan")
        try:
            siq_bytes = export_package_to_siq(package)
            with zipfile.ZipFile(BytesIO(siq_bytes)) as archive:
                names = archive.namelist()
                self.assertIn("Images/used.jpg", names)
                self.assertNotIn("Images/orphan.jpg", names)
        finally:
            shutil.rmtree(package_dir(package.id), ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
