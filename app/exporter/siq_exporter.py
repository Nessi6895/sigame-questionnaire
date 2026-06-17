import io
import xml.etree.ElementTree as ET
import zipfile

from app.constants.content_types import MEDIA_CONTENT_TYPES
from app.fs import resolve_package_file
from app.model import (
    Package,
    Question,
    QuestionContentItem,
    SecretPublicPriceQuestion,
    SecretQuestion,
    answer_content_items,
    question_content_items,
    question_secret_settings,
    question_xml_type,
)


def _build_info(package: Package) -> ET.Element:
    info = ET.Element("info")
    ET.SubElement(info, "name").text = package.name
    if package.publisher:
        ET.SubElement(info, "authors").text = package.publisher
    ET.SubElement(info, "language").text = package.language
    if package.difficulty:
        ET.SubElement(info, "difficulty").text = package.difficulty
    return info


def _build_content_item(item: QuestionContentItem) -> ET.Element:
    attrs: dict[str, str] = {"type": item.type}
    if item.placement != "screen":
        attrs["placement"] = item.placement
    if not item.wait_for_finish:
        attrs["waitForFinish"] = "false"
    if item.duration is not None:
        attrs["duration"] = str(item.duration)
    element = ET.Element("item", attrs)
    element.text = item.value
    return element


def _build_content_param(name: str, items: list[QuestionContentItem]) -> ET.Element:
    param = ET.Element("param", name=name, type="content")
    for item in items:
        param.append(_build_content_item(item))
    return param


def _append_secret_params(question: Question, params: ET.Element) -> bool:
    if not isinstance(question, (SecretQuestion, SecretPublicPriceQuestion)):
        return False

    secret = question_secret_settings(question)
    if secret is None:
        return False

    added = False
    if secret.theme:
        theme_param = ET.SubElement(params, "param", name="theme")
        theme_param.text = secret.theme
        added = True

    if (
        secret.price_min is not None
        and secret.price_max is not None
        and secret.price_step is not None
    ):
        price_param = ET.SubElement(params, "param", name="price", type="numberSet")
        ET.SubElement(price_param, "minimum").text = str(secret.price_min)
        ET.SubElement(price_param, "maximum").text = str(secret.price_max)
        ET.SubElement(price_param, "step").text = str(secret.price_step)
        added = True

    if secret.selection_mode:
        mode_param = ET.SubElement(params, "param", name="selectionMode")
        mode_param.text = secret.selection_mode
        added = True

    return added


def _build_params(question: Question) -> ET.Element | None:
    params = ET.Element("params")
    has_params = False

    question_items = question_content_items(question)
    if question_items:
        params.append(_build_content_param("question", question_items))
        has_params = True

    answer_items = answer_content_items(question)
    if answer_items:
        params.append(_build_content_param("answer", answer_items))
        has_params = True

    if _append_secret_params(question, params):
        has_params = True

    return params if has_params else None


def _build_answers_block(tag: str, answers: list) -> ET.Element | None:
    if not answers:
        return None
    block = ET.Element(tag)
    for answer in answers:
        ET.SubElement(block, "answer").text = answer.text
    return block


def _build_question(question: Question) -> ET.Element:
    q = ET.Element("question", price=str(question.price), type=question_xml_type(question))

    params = _build_params(question)
    if params is not None:
        q.append(params)

    right = _build_answers_block("right", question.answers)
    if right is not None:
        q.append(right)

    return q


def build_content_xml(package: Package) -> bytes:
    root = ET.Element("package")
    root.append(_build_info(package))

    rounds_el = ET.SubElement(root, "rounds")
    for rnd in package.rounds:
        round_el = ET.SubElement(rounds_el, "round", name=rnd.name, type=rnd.type)
        themes_el = ET.SubElement(round_el, "themes")
        for theme in rnd.themes:
            theme_el = ET.SubElement(themes_el, "theme", name=theme.name)
            questions_el = ET.SubElement(theme_el, "questions")
            for question in theme.questions:
                questions_el.append(_build_question(question))

    ET.indent(root, space="  ")
    return ET.tostring(root, encoding="utf-8", xml_declaration=True)


def _collect_media_refs(package: Package) -> set[str]:
    refs: set[str] = set()
    for rnd in package.rounds:
        for theme in rnd.themes:
            for question in theme.questions:
                for item in question.content_items:
                    if item.is_ref and item.type in MEDIA_CONTENT_TYPES and item.value:
                        refs.add(item.value)
    return refs


def export_package_to_siq(package: Package) -> bytes:
    content_xml = build_content_xml(package)
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("content.xml", content_xml)
        for ref in _collect_media_refs(package):
            path = resolve_package_file(package.id, ref)
            if path is not None:
                archive.write(path, ref)
    return buffer.getvalue()
