function initEditQuestion({ packageId, secretFormTypes, questionsUrl }) {
  const SECRET_FORM_TYPES = new Set(secretFormTypes);
  const PACKAGE_ID = packageId;
  let questionsData = {};

  const modal = document.getElementById("question-modal");
  const form = document.getElementById("question-modal-form");
  const deleteForm = document.getElementById("question-delete-form");
  const answersBox = document.getElementById("modal-answers");
  const submitBtn = document.getElementById("modal-submit");
  const questionBody = document.getElementById("modal-question-body");
  const typeSelect = document.getElementById("modal-question-type");
  const secretFields = document.getElementById("modal-secret-fields");
  const secretNote = document.getElementById("modal-secret-note");
  const questionContentList = document.getElementById("modal-question-content-list");
  const questionTextLabel = document.getElementById("modal-question-text-label");
  const questionTextInput = document.getElementById("modal-question-text");
  const addTextBtn = document.getElementById("modal-add-text");
  const removeTextBtn = document.getElementById("modal-remove-text");
  const addImageBtn = document.getElementById("modal-add-image");
  const addAudioBtn = document.getElementById("modal-add-audio");
  const pendingMediaInputs = document.getElementById("modal-pending-media-inputs");
  const answerRevealSection = document.getElementById("modal-answer-reveal");
  const answerRevealList = document.getElementById("modal-answer-reveal-list");
  const imageLightbox = document.getElementById("image-lightbox");
  const imageLightboxImg = document.getElementById("image-lightbox-img");
  const imageLightboxClose = document.getElementById("image-lightbox-close");

  function openImageLightbox(src) {
    imageLightboxImg.src = src;
    imageLightbox.hidden = false;
    document.body.classList.add("lightbox-open");
  }

  function closeImageLightbox() {
    imageLightbox.hidden = true;
    imageLightboxImg.src = "";
    document.body.classList.remove("lightbox-open");
  }

  imageLightboxClose.addEventListener("click", closeImageLightbox);
  imageLightbox.addEventListener("click", (event) => {
    if (event.target === imageLightbox) closeImageLightbox();
  });

  function mediaUrl(path) {
    return `/packages/${PACKAGE_ID}/files/${path.split("/").map((part) => encodeURIComponent(part)).join("/")}`;
  }

  function sortedContentItems(items, purpose) {
    return (items || [])
      .filter((item) => item.purpose === purpose)
      .sort((left, right) => (left.order_index ?? 0) - (right.order_index ?? 0));
  }

  function mediaAccept(type) {
    if (type === "image") return "image/*";
    if (type === "audio") return "audio/*";
    if (type === "video") return "video/*";
    return "";
  }

  function createContentBlock(item) {
    if (item.type === "text") {
      const text = (item.value || "").trim();
      if (!text) return null;
      const block = document.createElement("p");
      block.className = "content-preview-text";
      block.textContent = text;
      return block;
    }

    if (item.type === "image") {
      const wrap = document.createElement("div");
      wrap.className = "content-preview-image-wrap";
      const img = document.createElement("img");
      img.className = "content-preview-image js-zoom-image";
      img.alt = "";
      img.src = mediaUrl(item.value);
      img.addEventListener("click", () => openImageLightbox(img.src));
      wrap.appendChild(img);
      return wrap;
    }

    if (item.type === "audio") {
      const audio = document.createElement("audio");
      audio.className = "content-preview-audio";
      audio.controls = true;
      audio.src = mediaUrl(item.value);
      return audio;
    }

    if (item.type === "video") {
      const video = document.createElement("video");
      video.className = "content-preview-video";
      video.controls = true;
      video.src = mediaUrl(item.value);
      return video;
    }

    const value = (item.value || "").trim();
    if (!value) return null;
    const block = document.createElement("p");
    block.className = "content-preview-text";
    block.textContent = value;
    return block;
  }

  function createEditableMediaBlock(item, questionId) {
    const wrap = document.createElement("div");
    wrap.className = "content-media-block";

    const preview = createContentBlock(item);
    if (preview) wrap.appendChild(preview);

    if (!questionId || !item.id) {
      return wrap;
    }

    const actions = document.createElement("div");
    actions.className = "content-media-actions";

    const replaceForm = document.createElement("form");
    replaceForm.method = "post";
    replaceForm.enctype = "multipart/form-data";
    replaceForm.action = `/packages/${PACKAGE_ID}/questions/${questionId}/content/${item.id}/replace`;
    replaceForm.className = "content-media-replace-form";

    const fileInput = document.createElement("input");
    fileInput.type = "file";
    fileInput.name = "media_file";
    fileInput.required = true;
    fileInput.accept = mediaAccept(item.type);

    const replaceBtn = document.createElement("button");
    replaceBtn.type = "submit";
    replaceBtn.className = "secondary";
    replaceBtn.textContent = "Заменить";

    replaceForm.appendChild(fileInput);
    replaceForm.appendChild(replaceBtn);

    const deleteFormEl = document.createElement("form");
    deleteFormEl.method = "post";
    deleteFormEl.action = `/packages/${PACKAGE_ID}/questions/${questionId}/content/${item.id}/delete`;
    deleteFormEl.onsubmit = () => confirm("Удалить файл?");

    const deleteBtn = document.createElement("button");
    deleteBtn.type = "submit";
    deleteBtn.className = "danger";
    deleteBtn.textContent = "Удалить";
    deleteFormEl.appendChild(deleteBtn);

    actions.appendChild(replaceForm);
    actions.appendChild(deleteFormEl);
    wrap.appendChild(actions);
    return wrap;
  }

  function isMediaItem(item) {
    return item.type === "image" || item.type === "audio" || item.type === "video";
  }

  function showQuestionTextField() {
    questionTextLabel.hidden = false;
    addTextBtn.hidden = true;
    removeTextBtn.hidden = false;
  }

  function hideQuestionTextField(clear = false) {
    if (clear) {
      questionTextInput.value = "";
    }
    questionTextLabel.hidden = true;
    addTextBtn.hidden = false;
    removeTextBtn.hidden = true;
  }

  function syncQuestionTextField(data) {
    const text = (data?.question_text || "").trim();
    questionTextInput.value = data?.question_text || "";
    if (text) {
      showQuestionTextField();
    } else {
      hideQuestionTextField();
    }
  }

  function resetPendingMedia() {
    pendingMediaInputs.replaceChildren();
    questionContentList.querySelectorAll(".pending-media-block").forEach((block) => block.remove());
  }

  function appendPendingMediaInput(type, file) {
    const input = document.createElement("input");
    input.type = "file";
    input.hidden = true;
    input.name = type === "image" ? "question_images" : "question_audios";
    const transfer = new DataTransfer();
    transfer.items.add(file);
    input.files = transfer.files;
    pendingMediaInputs.appendChild(input);
  }

  function addPendingMedia(type, file) {
    appendPendingMediaInput(type, file);
    const input = pendingMediaInputs.lastElementChild;

    const wrap = document.createElement("div");
    wrap.className = "content-media-block pending-media-block";

    if (type === "image") {
      const imageWrap = document.createElement("div");
      imageWrap.className = "content-preview-image-wrap";
      const img = document.createElement("img");
      img.className = "content-preview-image";
      img.alt = "";
      img.src = URL.createObjectURL(file);
      imageWrap.appendChild(img);
      wrap.appendChild(imageWrap);
    } else {
      const label = document.createElement("p");
      label.className = "content-preview-text muted";
      label.textContent = file.name;
      wrap.appendChild(label);
    }

    const actions = document.createElement("div");
    actions.className = "content-media-actions";
    const removeBtn = document.createElement("button");
    removeBtn.type = "button";
    removeBtn.className = "danger";
    removeBtn.textContent = "Убрать";
    removeBtn.addEventListener("click", () => {
      input.remove();
      wrap.remove();
      updateSubmitState();
    });
    actions.appendChild(removeBtn);
    wrap.appendChild(actions);
    questionContentList.appendChild(wrap);
    updateSubmitState();
  }

  function triggerAddMedia(type) {
    const picker = document.createElement("input");
    picker.type = "file";
    picker.accept = type === "image" ? "image/*" : "audio/*";
    picker.addEventListener("change", () => {
      const file = picker.files[0];
      if (file) {
        addPendingMedia(type, file);
      }
    });
    picker.click();
  }

  function hasQuestionContent() {
    if (questionTextInput.value.trim()) {
      return true;
    }
    if (pendingMediaInputs.children.length > 0) {
      return true;
    }
    return questionContentList.querySelector(".content-media-block:not(.pending-media-block)") !== null;
  }

  function renderQuestionContent(data, questionId = "") {
    questionContentList.querySelectorAll(".content-media-block:not(.pending-media-block)").forEach((block) => {
      block.remove();
    });

    const questionItems = sortedContentItems(data?.content_items, "question");
    for (const item of questionItems) {
      if (item.type === "text") {
        continue;
      }
      if (!isMediaItem(item)) {
        continue;
      }
      const block = createEditableMediaBlock(item, questionId);
      questionContentList.insertBefore(block, questionContentList.firstChild);
    }
  }

  function renderAnswerReveal(data, questionId = "") {
    answerRevealList.replaceChildren();
    const answerItems = sortedContentItems(data?.content_items, "answer");
    let hasReveal = false;

    for (const item of answerItems) {
      const block = isMediaItem(item)
        ? createEditableMediaBlock(item, questionId)
        : createContentBlock(item);
      if (!block) continue;
      answerRevealList.appendChild(block);
      hasReveal = true;
    }

    answerRevealSection.hidden = !hasReveal;
  }

  function renderQuestionView(data, questionId = "") {
    resetPendingMedia();
    renderQuestionContent(data, questionId);
    syncQuestionTextField(data);
    renderAnswerReveal(data, questionId);
  }

  function addAnswerField(value = "") {
    const row = document.createElement("div");
    row.className = "answer-row";
    const input = document.createElement("input");
    input.type = "text";
    input.name = "answers";
    input.value = value;
    input.placeholder = "Правильный ответ";
    input.addEventListener("input", updateSubmitState);
    const removeBtn = document.createElement("button");
    removeBtn.type = "button";
    removeBtn.className = "danger icon-btn";
    removeBtn.textContent = "×";
    removeBtn.title = "Убрать ответ";
    removeBtn.addEventListener("click", () => {
      if (answersBox.children.length <= 1) return;
      row.remove();
      updateSubmitState();
    });
    row.appendChild(input);
    row.appendChild(removeBtn);
    answersBox.appendChild(row);
  }

  function resetAnswers(values = [""]) {
    answersBox.replaceChildren();
    values.forEach((value) => addAnswerField(value));
  }

  function updateTypeFields() {
    const type = typeSelect.value;
    const isSecret = SECRET_FORM_TYPES.has(type);
    const isNoQuestion = type === "secretNoQuestion";
    secretFields.hidden = !isSecret;
    secretNote.hidden = !isNoQuestion;
    questionBody.hidden = isNoQuestion;
    if (isNoQuestion) {
      questionTextInput.value = "";
      hideQuestionTextField();
      resetAnswers([]);
    } else if (answersBox.children.length === 0) {
      resetAnswers([""]);
    }
    updateSubmitState();
  }

  function isFormComplete() {
    const price = Number(document.getElementById("modal-price").value);
    if (!Number.isFinite(price) || price < 1) return false;
    if (typeSelect.value === "secretNoQuestion") return true;
    const answers = [...answersBox.querySelectorAll('input[name="answers"]')]
      .map((input) => input.value.trim())
      .filter(Boolean);
    return hasQuestionContent() && answers.length > 0;
  }

  function updateSubmitState() {
    submitBtn.disabled = !isFormComplete();
  }

  function openModal() {
    modal.hidden = false;
    document.body.classList.add("modal-open");
  }

  function closeModal() {
    modal.hidden = true;
    document.body.classList.remove("modal-open");
  }

  function openNewQuestion(themeId, orderIndex, defaultPrice) {
    form.reset();
    document.getElementById("modal-theme-id").value = themeId;
    document.getElementById("modal-order-index").value = orderIndex;
    document.getElementById("modal-question-id").value = "";
    document.getElementById("modal-price").value = defaultPrice;
    document.getElementById("modal-title").textContent = "Новый вопрос";
    deleteForm.hidden = true;
    renderQuestionView(null);
    resetAnswers([""]);
    hideQuestionTextField();
    updateTypeFields();
    openModal();
  }

  function openEditQuestion(questionId) {
    const data = questionsData[String(questionId)];
    if (!data) return;
    document.getElementById("modal-theme-id").value = data.theme_id;
    document.getElementById("modal-order-index").value = data.order_index;
    document.getElementById("modal-question-id").value = data.id;
    document.getElementById("modal-price").value = data.price;
    typeSelect.value = data.question_type;
    document.getElementById("modal-secret-theme").value = data.secret_theme || "";
    document.getElementById("modal-secret-price-min").value = data.secret_price_min ?? "";
    document.getElementById("modal-secret-price-max").value = data.secret_price_max ?? "";
    document.getElementById("modal-secret-price-step").value = data.secret_price_step ?? "";
    document.getElementById("modal-secret-selection-mode").value = data.secret_selection_mode || "";
    questionTextInput.value = data.question_text || "";
    renderQuestionView(data, String(data.id));
    resetAnswers(data.answers.length ? data.answers : [""]);
    document.getElementById("modal-title").textContent = "Редактирование вопроса";
    deleteForm.action = `/packages/${PACKAGE_ID}/questions/${questionId}/delete`;
    deleteForm.hidden = false;
    updateTypeFields();
    openModal();
  }

  document.querySelectorAll(".js-add-question").forEach((button) => {
    button.addEventListener("click", () => {
      openNewQuestion(
        button.dataset.themeId,
        button.dataset.orderIndex,
        button.dataset.defaultPrice
      );
    });
  });

  document.querySelectorAll(".js-edit-question").forEach((button) => {
    button.addEventListener("click", () => openEditQuestion(button.dataset.questionId));
  });

  addTextBtn.addEventListener("click", () => {
    showQuestionTextField();
    questionTextInput.focus();
    updateSubmitState();
  });

  removeTextBtn.addEventListener("click", () => {
    hideQuestionTextField(true);
    updateSubmitState();
  });

  addImageBtn.addEventListener("click", () => triggerAddMedia("image"));
  addAudioBtn.addEventListener("click", () => triggerAddMedia("audio"));

  document.getElementById("modal-add-answer").addEventListener("click", () => {
    addAnswerField("");
    updateSubmitState();
  });

  document.getElementById("modal-cancel").addEventListener("click", closeModal);
  typeSelect.addEventListener("change", updateTypeFields);
  document.getElementById("modal-price").addEventListener("input", updateSubmitState);
  document.getElementById("modal-question-text").addEventListener("input", updateSubmitState);

  form.addEventListener("submit", (event) => {
    if (!isFormComplete()) {
      event.preventDefault();
    }
  });

  modal.addEventListener("click", (event) => {
    if (event.target === modal) closeModal();
  });

  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape") {
      if (!imageLightbox.hidden) {
        closeImageLightbox();
        return;
      }
      if (!modal.hidden) closeModal();
    }
  });

  fetch(questionsUrl)
    .then((response) => {
      if (!response.ok) {
        throw new Error("Failed to load questions");
      }
      return response.json();
    })
    .then((data) => {
      questionsData = data;
    })
    .catch(() => {
      questionsData = {};
    });
}
