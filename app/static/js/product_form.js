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

    // lets the AI writer (part 4) replace the tags: window.JhaakTags.set(["wireless", "battery"])
    window.JhaakTags = {
      get: () => tags.slice(),
      set: (list) => { tags = list.map(clean).filter(Boolean).slice(0, MAX_TAGS); render(); },
    };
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

  /* ---------- 4. "Write description & tags with AI" (Module 3, Figma SA-01..04) ---------- */
  const writer = document.getElementById("ai-writer");
  if (writer) {
    const form = writer.closest("form");
    const description = form.querySelector('[name="description"]');
    const generate = document.getElementById("ai-generate");
    const show = (id, visible) => document.getElementById(id).classList.toggle("d-none", !visible);
    let before = null;           // what the seller had before the draft, for "Discard draft"

    async function runAI() {
      // SA-02: generating
      show("ai-error", false); show("ai-ready", false); show("ai-start", true);
      generate.disabled = true;
      generate.innerHTML = '<span class="spinner-border spinner-border-sm me-1"></span> Generating…';
      document.getElementById("ai-hint").textContent = "Gemini is writing a draft from your specs (a few seconds).";
      description.classList.add("jh-loading");

      try {
        const response = await fetch(writer.dataset.url, {
          method: "POST",
          headers: { "Content-Type": "application/json",
                     "X-CSRFToken": form.querySelector('[name="csrf_token"]').value },
          body: JSON.stringify({
            name: form.querySelector('[name="name"]').value,
            category_id: form.querySelector('[name="category_id"]').value,
            specs: document.getElementById("ai-specs").value,
          }),
        });
        const data = await response.json();
        if (!data.ok) throw new Error(data.error);

        // SA-03: draft ready - fill the description and tags, keep the old ones for "Discard"
        if (before === null) before = { text: description.value, tags: window.JhaakTags ? window.JhaakTags.get() : [] };
        description.value = data.description;
        if (window.JhaakTags) window.JhaakTags.set(data.tags);
        show("ai-start", false); show("ai-ready", true); show("ai-draft-badge", true);
      } catch (error) {
        // SA-04: failed
        document.getElementById("ai-error-text").textContent = error.message || "Something went wrong";
        show("ai-error", true);
      } finally {
        generate.disabled = false;
        generate.innerHTML = '<i class="bi bi-stars me-1"></i> Generate with AI';
        description.classList.remove("jh-loading");
      }
    }

    generate.addEventListener("click", runAI);
    document.getElementById("ai-regenerate").addEventListener("click", runAI);
    document.getElementById("ai-retry").addEventListener("click", runAI);
    document.getElementById("ai-discard").addEventListener("click", () => {
      if (before) {
        description.value = before.text;
        if (window.JhaakTags) window.JhaakTags.set(before.tags);
        before = null;
      }
      show("ai-ready", false); show("ai-draft-badge", false); show("ai-start", true);
    });
    // once the seller edits the draft, it counts as reviewed
    description.addEventListener("input", () => show("ai-draft-badge", false));
  }
})();
