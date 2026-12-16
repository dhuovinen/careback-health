// Small same-origin behaviours that replace inline handlers, so pages work under the Content Security Policy.
document.addEventListener("DOMContentLoaded", () => {
  // Plan-year selects submit their form on change.
  document.querySelectorAll("select[data-autosubmit]").forEach((el) => {
    el.addEventListener("change", () => el.form.submit());
  });
  // A file input marked data-autosubmit uploads as soon as a file is chosen (the phone's "Take a photo").
  document.querySelectorAll("input[type=file][data-autosubmit]").forEach((el) => {
    el.addEventListener("change", () => { if (el.files.length) el.form.submit(); });
  });
  // Forms with data-confirm ask before submitting (e.g. deleting a note).
  document.querySelectorAll("form[data-confirm]").forEach((form) => {
    form.addEventListener("submit", (event) => {
      if (!window.confirm(form.dataset.confirm)) event.preventDefault();
    });
  });
  // Menus (the account menu, the phone's More): one open at a time; a click elsewhere or Escape closes them.
  const menus = document.querySelectorAll("details.menu");
  menus.forEach((menu) => menu.addEventListener("toggle", () => {
    if (menu.open) menus.forEach((other) => { if (other !== menu) other.open = false; });
  }));
  document.addEventListener("click", (event) => {
    menus.forEach((menu) => { if (menu.open && !menu.contains(event.target)) menu.open = false; });
  });
  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape") menus.forEach((menu) => { menu.open = false; });
  });
  // UX-12: the visit page's fold. "Open all" opens every part; a link to an anchor inside a closed part opens it;
  // Escape closes the "No insurance claim" confirmation and puts focus back on its summary.
  const openAll = document.querySelector("[data-open-all]");
  if (openAll) {
    const parts = document.querySelectorAll(".fold-part");
    openAll.hidden = false;
    openAll.addEventListener("click", () => {
      const close = [...parts].every((d) => d.open);
      parts.forEach((d) => { d.open = !close; });
      openAll.textContent = close ? "Open all" : "Close all";
    });
  }
  const reveal = () => {
    if (!location.hash) return;
    let id;
    try { id = decodeURIComponent(location.hash.slice(1)); } catch (e) { return; }
    const target = document.getElementById(id);
    for (let d = target && target.closest("details"); d; d = d.parentElement && d.parentElement.closest("details")) d.open = true;
    if (target) target.scrollIntoView();
  };
  reveal();
  window.addEventListener("hashchange", reveal);
  document.querySelectorAll("details.no-claim").forEach((box) => {
    box.addEventListener("keydown", (event) => {
      if (event.key === "Escape" && box.open) { box.open = false; box.querySelector("summary").focus(); }
    });
  });
  // PLT-10: the feedback form sends the member's screen size with their words (the form lists it).
  document.querySelectorAll("input[data-viewport]").forEach((el) => {
    el.value = `${window.innerWidth}x${window.innerHeight}`;
  });
  // Progress bars take their width from data-pct.
  // UX-11: a dot's details, on hover, keyboard focus or a tap.
  const detail = document.getElementById("dot-detail");
  document.querySelectorAll(".charges-chart .dot").forEach((dot) => {
    const show = () => {
      const d = dot.dataset;
      detail.textContent = `${d.provider}, ${d.member}, ${d.date}. Billed ${d.billed}; your share ${d.share}. ${d.status}.`;
      detail.classList.remove("muted");
    };
    dot.addEventListener("mouseenter", show);
    dot.addEventListener("focus", show);
    dot.addEventListener("click", (event) => { event.preventDefault(); show(); });
  });
  document.querySelectorAll(".bar span[data-pct]").forEach((el) => {
    const pct = Math.max(0, Math.min(100, Number(el.dataset.pct) || 0));
    el.style.width = pct + "%";
  });
});
