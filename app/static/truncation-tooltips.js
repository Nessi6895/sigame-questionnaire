function applyTruncationTooltips(root = document) {
  root.querySelectorAll(".theme-name, .file-picker-name").forEach((el) => {
    const text = el.textContent.trim();
    if (text && el.scrollWidth > el.clientWidth) {
      el.title = text;
    } else {
      el.removeAttribute("title");
    }
  });
}

document.addEventListener("DOMContentLoaded", () => {
  applyTruncationTooltips();
  window.addEventListener("resize", () => applyTruncationTooltips());
});
