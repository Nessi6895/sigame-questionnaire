import io
import xml.etree.ElementTree as ET
import zipfile
from datetime import UTC, datetime
from urllib.parse import unquote

from app.constants.content_types import (
    CONTENT_AUDIO,
    CONTENT_HTML,
    CONTENT_IMAGE,
    CONTENT_TEXT,
    CONTENT_VIDEO,
    DEFAULT_PLACEMENT,
    MEDIA_CONTENT_TYPES,
    PLACEMENT_BACKGROUND,
    PLACEMENT_REPLIC,
    PURPOSE_ANSWER,
    PURPOSE_QUESTION,
)
from app.constants.question_types import (
    NO_RISK,
    QUESTION_TYPES,
    SECRET,
    SECRET_PUBLIC_PRICE,
    SIMPLE,
    STAKE,
)
from app.constants.round_types import DEFAULT_ROUND_TYPE, ROUND_TYPES
from app.fs import normalize_media_path
from app.model import (
    Answer,
    Package,
    Question,
    QuestionContentItem,
    Round,
    SecretSettings,
    Theme,
    create_question,
)


class SiqImportError(Exception):
    pass


def _find(parent: ET.Element, tag: str) -> ET.Element | None:
    return parent.find(f"{{*}}{tag}")


def _findall(parent: ET.Element, tag: str) -> list[ET.Element]:
    return parent.findall(f"{{*}}{tag}")


def _find_param(params: ET.Element, name: str, param_type: str | None = None) -> ET.Element | None:
    for param in _findall(params, "param"):
        if param.attrib.get("name") != name:
            continue
        if param_type is not None and param.attrib.get("type") != param_type:
            continue
        return param
    return None


def _text_or_none(element: ET.Element | None) -> str | None:
    if element is None:
        return None
    text = (element.text or "").strip()
    return text or None


def _parse_authors(info: ET.Element) -> str | None:
    authors_el = _find(info, "authors")
    if authors_el is None:
        return None

    author_names = [
        (author_el.text or "").strip()
        for author_el in _findall(authors_el, "author")
    ]
    author_names = [name for name in author_names if name]
    if author_names:
        return ", ".join(author_names)

    return _text_or_none(authors_el)


def _parse_info(
    root: ET.Element, fallback_name: str | None = None
) -> tuple[str, str | None, str, str | None]:
    name = (root.attrib.get("name") or "").strip()
    publisher = (root.attrib.get("publisher") or "").strip() or None
    language = (root.attrib.get("language") or "").strip() or None
    difficulty = (root.attrib.get("difficulty") or "").strip() or None

    info = _find(root, "info")
    if info is not None:
        if not name:
            name = _text_or_none(_find(info, "name")) or ""
        if publisher is None:
            publisher = _parse_authors(info)
        if language is None:
            language = _text_or_none(_find(info, "language"))
        if difficulty is None:
            difficulty = _text_or_none(_find(info, "difficulty"))

    if not name and fallback_name:
        name = fallback_name.strip()

    if not name:
        raise SiqImportError("Package name is required")

    return name, publisher, language or "ru", difficulty


def _parse_content_item(element: ET.Element, order_index: int) -> QuestionContentItem:
    content_type = element.attrib.get("type")
    if not content_type:
        raise SiqImportError("Content item type is required")

    value = element.text or ""
    placement = element.attrib.get("placement", DEFAULT_PLACEMENT)
    wait_for_finish = element.attrib.get("waitForFinish", "true").lower() != "false"
    duration_attr = element.attrib.get("duration")
    duration = int(duration_attr) if duration_attr else None

    return QuestionContentItem(
        id=0,
        purpose="",
        type=content_type,
        value=value,
        order_index=order_index,
        is_ref=content_type in MEDIA_CONTENT_TYPES,
        placement=placement,
        duration=duration,
        wait_for_finish=wait_for_finish,
    )


def _parse_content_param(
    param_el: ET.Element, purpose: str
) -> list[QuestionContentItem]:
    items = []
    for idx, item_el in enumerate(_findall(param_el, "item")):
        item = _parse_content_item(item_el, idx)
        item.purpose = purpose
        items.append(item)
    return items


def _parse_secret_settings(params_el: ET.Element) -> SecretSettings | None:
    theme_el = _find_param(params_el, "theme")
    theme = None
    if theme_el is not None:
        theme = (theme_el.text or "").strip() or None

    price_el = _find_param(params_el, "price", "numberSet")
    price_min = price_max = price_step = None
    if price_el is not None:
        minimum_el = _find(price_el, "minimum")
        maximum_el = _find(price_el, "maximum")
        step_el = _find(price_el, "step")
        if minimum_el is not None and minimum_el.text:
            price_min = int(minimum_el.text)
        if maximum_el is not None and maximum_el.text:
            price_max = int(maximum_el.text)
        if step_el is not None and step_el.text:
            price_step = int(step_el.text)

    mode_el = _find_param(params_el, "selectionMode")
    selection_mode = None
    if mode_el is not None:
        selection_mode = (mode_el.text or "").strip() or None

    if not any([theme, price_min, price_max, price_step, selection_mode]):
        return None

    return SecretSettings(
        theme=theme,
        price_min=price_min,
        price_max=price_max,
        price_step=price_step,
        selection_mode=selection_mode,
    )


_LEGACY_QUESTION_TYPES = {
    "auction": STAKE,
    "sponsored": NO_RISK,
    "cat": SECRET,
    "bagcat": SECRET,
}

_ATOM_CONTENT_TYPES = {
    "image": CONTENT_IMAGE,
    "voice": CONTENT_AUDIO,
    "audio": CONTENT_AUDIO,
    "video": CONTENT_VIDEO,
    "say": CONTENT_TEXT,
    "oral": CONTENT_TEXT,
    "text": CONTENT_TEXT,
    "html": CONTENT_HTML,
}

_ATOM_PLACEMENTS = {
    "say": PLACEMENT_REPLIC,
    "oral": PLACEMENT_REPLIC,
    "voice": PLACEMENT_BACKGROUND,
    "audio": PLACEMENT_BACKGROUND,
}


def _build_media_index(media_files: dict[str, bytes]) -> dict[str, str]:
    index: dict[str, str] = {}
    for path in media_files:
        basename = unquote(path.split("/")[-1]).lower()
        index[basename] = path
    return index


def _guess_media_path(filename: str) -> str:
    lower_name = filename.lower()
    if lower_name.endswith((".mp3", ".wav", ".ogg", ".m4a", ".flac")):
        return f"Audio/{filename}"
    if lower_name.endswith((".mp4", ".avi", ".mkv", ".webm")):
        return f"Video/{filename}"
    if lower_name.endswith((".html", ".htm")):
        return f"Html/{filename}"
    return f"Images/{filename}"


def _resolve_atom_value(
    raw_value: str, media_index: dict[str, str]
) -> tuple[str, bool]:
    value = raw_value.strip()
    if not value.startswith("@"):
        return value, False

    ref_name = unquote(value[1:]).strip()
    path = media_index.get(ref_name.lower())
    if path is None:
        path = _guess_media_path(ref_name)
    return normalize_media_path(path), True


def _parse_atom(
    atom_el: ET.Element,
    purpose: str,
    order_index: int,
    media_index: dict[str, str],
) -> QuestionContentItem | None:
    atom_type = atom_el.attrib.get("type") or "text"
    if atom_type == "marker":
        return None

    content_type = _ATOM_CONTENT_TYPES.get(atom_type)
    if content_type is None:
        raise SiqImportError(f"Unsupported scenario atom type: {atom_type}")

    raw_value = atom_el.text or ""
    value, is_ref = _resolve_atom_value(raw_value, media_index)
    if not value.strip():
        return None

    time_attr = atom_el.attrib.get("time")
    duration = int(time_attr) if time_attr else None
    placement = _ATOM_PLACEMENTS.get(atom_type, DEFAULT_PLACEMENT)

    return QuestionContentItem(
        id=0,
        purpose=purpose,
        type=content_type,
        value=value,
        order_index=order_index,
        is_ref=is_ref or content_type in MEDIA_CONTENT_TYPES,
        placement=placement,
        duration=duration,
        wait_for_finish=duration is not None,
    )


def _parse_scenario(
    scenario_el: ET.Element, media_index: dict[str, str]
) -> list[QuestionContentItem]:
    items: list[QuestionContentItem] = []
    purpose = PURPOSE_QUESTION
    purpose_counts = {PURPOSE_QUESTION: 0, PURPOSE_ANSWER: 0}

    for atom_el in _findall(scenario_el, "atom"):
        if atom_el.attrib.get("type") == "marker":
            purpose = PURPOSE_ANSWER
            continue

        item = _parse_atom(
            atom_el,
            purpose,
            purpose_counts[purpose],
            media_index,
        )
        if item is None:
            continue

        items.append(item)
        purpose_counts[purpose] += 1

    return items


def _parse_question_type(q_el: ET.Element) -> str:
    question_type = q_el.attrib.get("type")
    if question_type is None or not question_type.strip():
        type_el = _find(q_el, "type")
        if type_el is not None:
            question_type = type_el.attrib.get("name") or ""
        else:
            question_type = ""

    question_type = question_type.strip()
    if not question_type:
        return SIMPLE

    question_type = _LEGACY_QUESTION_TYPES.get(question_type, question_type)
    if question_type not in QUESTION_TYPES:
        raise SiqImportError(f"Unsupported question type: {question_type}")

    return question_type


def _parse_question(
    q_el: ET.Element, order_index: int, media_index: dict[str, str]
) -> Question:
    question_type = _parse_question_type(q_el)

    price_attr = q_el.attrib.get("price")
    if price_attr is None:
        raise SiqImportError("Question price is required")
    try:
        price = int(price_attr)
    except ValueError as exc:
        raise SiqImportError(f"Invalid question price: {price_attr}") from exc

    content_items: list[QuestionContentItem] = []
    secret = None
    params_el = _find(q_el, "params")
    if params_el is not None:
        question_param = _find_param(params_el, "question", "content")
        if question_param is not None:
            content_items.extend(
                _parse_content_param(question_param, PURPOSE_QUESTION)
            )
        answer_param = _find_param(params_el, "answer", "content")
        if answer_param is not None:
            content_items.extend(
                _parse_content_param(answer_param, PURPOSE_ANSWER)
            )
        if question_type in (SECRET, SECRET_PUBLIC_PRICE):
            secret = _parse_secret_settings(params_el)
    else:
        scenario_el = _find(q_el, "scenario")
        if scenario_el is not None:
            content_items.extend(_parse_scenario(scenario_el, media_index))

    answers = []
    right_el = _find(q_el, "right")
    if right_el is not None:
        for ans_el in _findall(right_el, "answer"):
            text = (ans_el.text or "").strip()
            if text:
                answers.append(Answer(id=0, text=text))

    return create_question(
        question_type,
        question_id=0,
        price=price,
        order_index=order_index,
        content_items=content_items,
        answers=answers,
        secret=secret,
    )


def _find_content_xml_name(namelist: list[str]) -> str | None:
    candidates = [
        name for name in namelist
        if name.lower().endswith("content.xml") and not name.endswith("/")
    ]
    if not candidates:
        return None
    root_candidates = [name for name in candidates if "/" not in name]
    return root_candidates[0] if root_candidates else candidates[0]


def parse_siq(
    siq_bytes: bytes, fallback_name: str | None = None
) -> tuple[Package, dict[str, bytes]]:
    try:
        with zipfile.ZipFile(io.BytesIO(siq_bytes)) as archive:
            content_xml_name = _find_content_xml_name(archive.namelist())
            if content_xml_name is None:
                raise SiqImportError("content.xml not found in archive")

            try:
                root = ET.fromstring(archive.read(content_xml_name))
            except ET.ParseError as exc:
                raise SiqImportError(f"Invalid content.xml: {exc}") from exc

            media_files: dict[str, bytes] = {}
            for name in archive.namelist():
                if name == content_xml_name or name.endswith("/"):
                    continue
                media_files[name.replace("\\", "/")] = archive.read(name)
    except zipfile.BadZipFile as exc:
        raise SiqImportError("Invalid .siq archive") from exc

    name, publisher, language, difficulty = _parse_info(root, fallback_name)
    media_index = _build_media_index(media_files)
    rounds: list[Round] = []
    rounds_el = _find(root, "rounds")
    if rounds_el is not None:
        for rnd_idx, round_el in enumerate(_findall(rounds_el, "round")):
            round_name = round_el.attrib.get("name", f"Round {rnd_idx + 1}")
            round_type = round_el.attrib.get("type", DEFAULT_ROUND_TYPE)
            if round_type not in ROUND_TYPES:
                round_type = DEFAULT_ROUND_TYPE

            themes: list[Theme] = []
            themes_el = _find(round_el, "themes")
            if themes_el is not None:
                for theme_idx, theme_el in enumerate(_findall(themes_el, "theme")):
                    theme_name = theme_el.attrib.get("name", f"Theme {theme_idx + 1}")
                    questions: list[Question] = []
                    questions_el = _find(theme_el, "questions")
                    if questions_el is not None:
                        for q_idx, q_el in enumerate(_findall(questions_el, "question")):
                            questions.append(
                                _parse_question(q_el, q_idx, media_index)
                            )

                    themes.append(
                        Theme(
                            id=0,
                            name=theme_name,
                            order_index=theme_idx,
                            questions=questions,
                        )
                    )

            rounds.append(
                Round(
                    id=0,
                    name=round_name,
                    type=round_type,
                    order_index=rnd_idx,
                    themes=themes,
                )
            )

    package = Package(
        id=0,
        name=name,
        publisher=publisher,
        language=language,
        difficulty=difficulty,
        created_at=datetime.now(UTC),
        rounds=rounds,
    )
    return package, media_files
