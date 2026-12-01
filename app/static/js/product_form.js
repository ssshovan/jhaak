/*
  Add / Edit product page helpers (plain JavaScript, no framework):
   1. Search tags as chips: type a tag, press Enter or comma.
   2. Preview of images chosen for upload.
   3. Click an existing image to mark it for removal.
  The form still works without JavaScript (tags as a comma list).
*/
(function () {
  "use strict";

  /* ---------- 1. tag chips ---------- */
  const box = document.querySelector("[data-tag-input]");
  const source = document.querySelector(".jh-tag-source");   // the real <input name="tags">
  if (box && source) {
    const chips = box.querySelector(".jh-tag-chips");
    const entry = box.querySelector(".jh-tag-entry");
    const MAX_TAGS = 10;

    const clean = (text) =>
      text.trim().toLowerCase().replace(/\s+/g, "-").replace(/[^a-z0-9-]/g, "").replace(/^-+|-+$/g, "");
    let tags = source.value.split(",").map(clean).filter(Boolean);

    function render() {
      chips.innerHTML = "";
      tags.forEach((tag, index) => {
        const chip = document.createElement("span");
        chip.className = "jh-chip jh-chip-tag";
        chip.textContent = tag;
        const remove = document.createElement("button");
        remove.type = "button";
        remove.setAttribute("aria-label", "Remove " + tag);
        remove.innerHTML = '<i class="bi bi-x"></i>';
        remove.addEventListener("click", () => { tags.splice(index, 1); render(); });
        chip.appendChild(remove);
        chips.appendChild(chip);
      });
      source.value = tags.join(", ");
      entry.placeholder = tags.length >= MAX_TAGS ? "Tag limit reached" : "Type a tag and press Enter";
    }

    function addFromEntry() {
      entry.value.split(",").map(clean).filter(Boolean).forEach((tag) => {
        if (!tags.includes(tag) && tags.length < MAX_TAGS) tags.push(tag);
      });
      entry.value = "";
      render();
    }

    entry.addEventListener("keydown", (e) => {
      if (e.key === "Enter" || e.key === ",") { e.preventDefault(); addFromEntry(); }
      if (e.key === "Backspace" && entry.value === "" && tags.length) { tags.pop(); render(); }
    });
    entry.addEventListener("blur", addFromEntry);
    box.addEventListener("click", () => entry.focus());

    source.classList.add("d-none");   // JS is on: hide the plain text field, show chips
    box.classList.remove("d-none");
    render();
  } else if (box) {
    box.classList.add("d-none");
  }

  /* ---------- 2. preview new images ---------- */
  const fileInput = document.querySelector('input[type="file"][name="images"]');
  const previews = document.getElementById("new-image-previews");
  if (fileInput && previews) {
    fileInput.addEventListener("change", () => {
      previews.innerHTML = "";
      const max = Number(fileInput.dataset.max || 5);
      const kept = document.querySelectorAll('input[name="remove_images"]:not(:checked)').length;
      Array.from(fileInput.files).forEach((file, i) => {
        const tile = document.createElement("div");
        tile.className = "jh-image-tile is-new" + (kept + i >= max ? " is-over" : "");
        const img = document.createElement("img");
        img.src = URL.createObjectURL(file);
        img.alt = file.name;
        tile.appendChild(img);
        const badge = document.createElement("span");
        badge.className = "jh-image-cover";
        badge.textContent = kept + i >= max ? "Too many" : "New";
        tile.appendChild(badge);
        previews.appendChild(tile);
      });
    });
  }

  /* ---------- 3. mark existing images for removal ---------- */
  document.querySelectorAll('.jh-image-tile input[name="remove_images"]').forEach((checkbox) => {
    checkbox.addEventListener("change", () => {
      checkbox.closest(".jh-image-tile").classList.toggle("is-removed", checkbox.checked);
    });
  });
})();
