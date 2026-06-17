from pathlib import Path

from urllib.parse import quote

from fastapi import APIRouter, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, RedirectResponse, Response
from fastapi.templating import Jinja2Templates
from typing import Annotated

from app.constants.content_types import (
    CONTENT_PLACEMENTS,
    CONTENT_PURPOSES,
    CONTENT_TEXT,
    CONTENT_TYPES,
    DEFAULT_PLACEMENT,
    MEDIA_CONTENT_TYPES,
)
from app.fs import resolve_package_file
from app.exporter.siq_exporter import export_package_to_siq
from app.model import (
    is_secret_form_question,
    is_secret_no_question,
    question_content_items,
    question_secret_settings,
    question_xml_type,
)
from app.constants.question_types import (
    DEFAULT_QUESTION_TYPE,
    QUESTION_TYPES,
    SECRET,
    SECRET_PUBLIC_PRICE,
    SELECTION_MODES,
)
from app.constants.round_types import DEFAULT_ROUND_TYPE, ROUND_TYPES
from app.store import store

SECRET_FORM_TYPES = {SECRET, SECRET_PUBLIC_PRICE}


def _questions_data(package) -> dict[str, dict]:
    data: dict[str, dict] = {}
    for rnd in package.rounds:
        for theme in rnd.themes:
            for question in theme.questions:
                secret = question_secret_settings(question)
                texts = [
                    item.value
                    for item in question_content_items(question)
                    if item.type == CONTENT_TEXT
                ]
                data[str(question.id)] = {
                    "id": question.id,
                    "theme_id": theme.id,
                    "order_index": question.order_index,
                    "price": question.price,
                    "question_type": question_xml_type(question),
                    "question_text": "\n".join(texts),
                    "answers": [answer.text for answer in question.answers],
                    "content_items": [
                        {
                            "id": item.id,
                            "purpose": item.purpose,
                            "type": item.type,
                            "value": item.value,
                            "is_ref": item.is_ref,
                            "order_index": item.order_index,
                        }
                        for item in question.content_items
                    ],
                    "secret_theme": secret.theme if secret and secret.theme else "",
                    "secret_price_min": secret.price_min if secret and secret.price_min is not None else "",
                    "secret_price_max": secret.price_max if secret and secret.price_max is not None else "",
                    "secret_price_step": secret.price_step if secret and secret.price_step is not None else "",
                    "secret_selection_mode": secret.selection_mode if secret and secret.selection_mode else "",
                }
    return data


def _round_grid_cols(round_obj) -> int:
    max_col = 0
    for theme in round_obj.themes:
        for question in theme.questions:
            max_col = max(max_col, question.order_index + 1)
    return max_col


def _question_at(theme, col: int):
    for question in theme.questions:
        if question.order_index == col:
            return question
    return None

router = APIRouter()
templates = Jinja2Templates(directory="app/templates")
templates.env.globals["round_types"] = ROUND_TYPES
templates.env.globals["question_types"] = QUESTION_TYPES
templates.env.globals["selection_modes"] = SELECTION_MODES
templates.env.globals["content_purposes"] = CONTENT_PURPOSES
templates.env.globals["content_types"] = CONTENT_TYPES
templates.env.globals["content_placements"] = CONTENT_PLACEMENTS
templates.env.globals["question_xml_type"] = question_xml_type
templates.env.globals["question_secret"] = question_secret_settings
templates.env.globals["is_secret_form_question"] = is_secret_form_question
templates.env.globals["is_secret_no_question"] = is_secret_no_question
templates.env.globals["round_grid_cols"] = _round_grid_cols
templates.env.globals["secret_form_types"] = sorted(SECRET_FORM_TYPES)
templates.env.globals["question_at"] = _question_at


@router.get("/packages/{package_id}/questions.json")
def package_questions_json(package_id: int) -> dict[str, dict]:
    return _questions_data(store.get_package(package_id))


def _redirect_edit(package_id: int, error: str | None = None) -> RedirectResponse:
    url = f"/packages/{package_id}/edit"
    if error:
        url = f"{url}?error={quote(error)}"
    return RedirectResponse(url=url, status_code=303)


def _optional_int(value: str) -> int | None:
    cleaned = value.strip()
    return int(cleaned) if cleaned else None


def _optional_str(value: str) -> str | None:
    cleaned = value.strip()
    return cleaned or None


def _secret_fields(
    question_type: str,
    secret_theme: str,
    secret_price_min: str,
    secret_price_max: str,
    secret_price_step: str,
    secret_selection_mode: str,
) -> tuple[str | None, int | None, int | None, int | None, str | None]:
    if question_type not in SECRET_FORM_TYPES:
        return None, None, None, None, None
    return (
        _optional_str(secret_theme),
        _optional_int(secret_price_min),
        _optional_int(secret_price_max),
        _optional_int(secret_price_step),
        _optional_str(secret_selection_mode),
    )


async def _resolve_content_value(
    content_type: str,
    value: str,
) -> tuple[str, bool]:
    if content_type == "text":
        return value.strip(), False
    return value.strip(), True


@router.get("/packages")
def list_packages(request: Request, error: str = ""):
    return templates.TemplateResponse(
        request, "packages/list.html", {"packages": store.list_packages(), "error": error}
    )


@router.post("/packages/import")
async def import_package(file: UploadFile = File(...)):
    fallback_name = Path(file.filename).stem if file.filename else None
    try:
        data = await file.read()
        package = store.import_package(data, fallback_name=fallback_name)
    except HTTPException as exc:
        if exc.status_code == 400:
            return RedirectResponse(
                url=f"/packages?error={quote(str(exc.detail))}",
                status_code=303,
            )
        raise
    return RedirectResponse(
        url=f"/packages/{package.id}/edit", status_code=303
    )


@router.get("/packages/new")
def new_package_form(request: Request):
    return templates.TemplateResponse(request, "packages/new.html", {})


@router.post("/packages/new")
def create_package(
    name: str = Form(...),
    publisher: str = Form(""),
    language: str = Form("ru"),
    difficulty: str = Form(""),
):
    package = store.create_package(
        name=name.strip(),
        publisher=publisher.strip() or None,
        language=language.strip() or "ru",
        difficulty=difficulty.strip() or None,
    )
    return RedirectResponse(
        url=f"/packages/{package.id}/edit", status_code=303
    )


@router.get("/packages/{package_id}/edit")
def edit_package(request: Request, package_id: int, error: str = ""):
    package = store.get_package(package_id)
    return templates.TemplateResponse(
        request,
        "packages/edit.html",
        {
            "package": package,
            "error": error,
        },
    )


@router.post("/packages/{package_id}/edit")
def update_package(
    package_id: int,
    name: str = Form(...),
    publisher: str = Form(""),
    language: str = Form("ru"),
    difficulty: str = Form(""),
):
    store.update_package(
        package_id,
        name=name.strip(),
        publisher=publisher.strip() or None,
        language=language.strip() or "ru",
        difficulty=difficulty.strip() or None,
    )
    return _redirect_edit(package_id)


@router.post("/packages/{package_id}/delete")
def delete_package(package_id: int):
    store.delete_package(package_id)
    return RedirectResponse(url="/packages", status_code=303)


@router.post("/packages/{package_id}/rounds")
def add_round(
    package_id: int,
    name: str = Form(...),
    round_type: str = Form(DEFAULT_ROUND_TYPE),
):
    store.add_round(package_id, name=name.strip(), round_type=round_type)
    return _redirect_edit(package_id)


@router.post("/packages/{package_id}/rounds/{round_id}/themes")
def add_theme(package_id: int, round_id: int, name: str = Form(...)):
    store.add_theme(package_id, round_id, name=name.strip())
    return _redirect_edit(package_id)


@router.post("/packages/{package_id}/questions/save")
async def save_question(
    package_id: int,
    theme_id: int = Form(...),
    order_index: int = Form(...),
    question_id: str = Form(""),
    price: int = Form(...),
    question_type: str = Form(DEFAULT_QUESTION_TYPE),
    question_text: str = Form(""),
    answers: Annotated[list[str], Form()] = [],
    secret_theme: str = Form(""),
    secret_price_min: str = Form(""),
    secret_price_max: str = Form(""),
    secret_price_step: str = Form(""),
    secret_selection_mode: str = Form(""),
    question_images: Annotated[list[UploadFile], File()] = [],
    question_audios: Annotated[list[UploadFile], File()] = [],
):
    parsed_id = int(question_id) if question_id.strip() else None
    secret = _secret_fields(
        question_type,
        secret_theme,
        secret_price_min,
        secret_price_max,
        secret_price_step,
        secret_selection_mode,
    )
    pending_media: list[tuple[str, str, bytes]] = []
    for upload in question_images:
        if upload.filename:
            pending_media.append(("image", upload.filename, await upload.read()))
    for upload in question_audios:
        if upload.filename:
            pending_media.append(("audio", upload.filename, await upload.read()))
    try:
        store.save_question(
            package_id,
            theme_id,
            question_id=parsed_id,
            order_index=order_index,
            price=price,
            question_type=question_type,
            question_text=question_text,
            answer_texts=answers,
            secret_theme=secret[0],
            secret_price_min=secret[1],
            secret_price_max=secret[2],
            secret_price_step=secret[3],
            secret_selection_mode=secret[4],
            pending_media=pending_media or None,
        )
    except HTTPException as exc:
        if exc.status_code == 400:
            return _redirect_edit(package_id, str(exc.detail))
        raise
    return _redirect_edit(package_id)


@router.post("/packages/{package_id}/questions/{question_id}/content")
async def add_content_item(
    package_id: int,
    question_id: int,
    purpose: str = Form(...),
    content_type: str = Form(...),
    value: str = Form(""),
    placement: str = Form(DEFAULT_PLACEMENT),
    duration: str = Form(""),
    wait_for_finish: str = Form("true"),
    media_file: UploadFile | None = File(None),
):
    parsed_duration = _optional_int(duration)
    parsed_wait = wait_for_finish == "true"
    if media_file and media_file.filename and content_type in MEDIA_CONTENT_TYPES:
        data = await media_file.read()
        store.add_media_content_item(
            package_id,
            question_id,
            purpose=purpose,
            content_type=content_type,
            filename=media_file.filename,
            data=data,
            placement=placement,
            duration=parsed_duration,
            wait_for_finish=parsed_wait,
        )
        return _redirect_edit(package_id)

    resolved_value, resolved_is_ref = _resolve_content_value(
        content_type,
        value,
    )
    store.add_content_item(
        package_id,
        question_id,
        purpose=purpose,
        content_type=content_type,
        value=resolved_value,
        is_ref=resolved_is_ref,
        placement=placement,
        duration=parsed_duration,
        wait_for_finish=parsed_wait,
    )
    return _redirect_edit(package_id)


@router.post("/packages/{package_id}/rounds/{round_id}/delete")
def delete_round(package_id: int, round_id: int):
    store.delete_round(package_id, round_id)
    return _redirect_edit(package_id)


@router.post("/packages/{package_id}/themes/{theme_id}/delete")
def delete_theme(package_id: int, theme_id: int):
    store.delete_theme(package_id, theme_id)
    return _redirect_edit(package_id)


@router.post("/packages/{package_id}/questions/{question_id}/delete")
def delete_question(package_id: int, question_id: int):
    store.delete_question(package_id, question_id)
    return _redirect_edit(package_id)


@router.post(
    "/packages/{package_id}/questions/{question_id}/content/{item_id}/replace"
)
async def replace_content_item(
    package_id: int,
    question_id: int,
    item_id: int,
    media_file: UploadFile = File(...),
):
    if not media_file.filename:
        raise HTTPException(status_code=400, detail="File is required")
    data = await media_file.read()
    store.replace_content_item_media(
        package_id,
        question_id,
        item_id,
        media_file.filename,
        data,
    )
    return _redirect_edit(package_id)


@router.post(
    "/packages/{package_id}/questions/{question_id}/content/{item_id}/delete"
)
def delete_content_item(package_id: int, question_id: int, item_id: int):
    store.delete_content_item(package_id, question_id, item_id)
    return _redirect_edit(package_id)


@router.get("/packages/{package_id}/files/{file_path:path}")
def serve_package_file(package_id: int, file_path: str):
    store.get_package(package_id)
    target = resolve_package_file(package_id, file_path)
    if target is None:
        raise HTTPException(status_code=404, detail="File not found")
    return FileResponse(target)


@router.get("/packages/{package_id}/export")
def export_package(package_id: int):
    package = store.validate_for_export(package_id)
    siq_bytes = export_package_to_siq(package)
    filename = quote(f"{package.name}.siq")
    return Response(
        content=siq_bytes,
        media_type="application/octet-stream",
        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{filename}"},
    )
