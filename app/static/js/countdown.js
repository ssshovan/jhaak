/*
  Live countdown for group deals (plain JavaScript).
  Any element like  <div data-countdown="2026-12-11T15:00:00Z">  shows the time left,
  updated every second. Boxes inside it with data-unit="days|hours|minutes|seconds"
  get the numbers; otherwise the element's text is set ("1d 6h 20m 5s").
  When the time runs out the element gets the class "is-ended".
*/
(function () {
  "use strict";
  const timers = document.querySelectorAll("[data-countdown]");
  if (!timers.length) return;

  const pad = (n) => String(n).padStart(2, "0");

  function tick() {
    const now = Date.now();
    timers.forEach((el) => {
      const ms = new Date(el.dataset.countdown).getTime() - now;
      if (ms <= 0) {
        el.classList.add("is-ended");
        const units = el.querySelectorAll("[data-unit]");
        if (units.length) units.forEach((u) => (u.textContent = "00"));
        else el.textContent = "Ended";
        const message = document.querySelector(el.dataset.endedTarget || "#deal-ended");
        if (message) message.classList.remove("d-none");
        return;
      }
      const s = Math.floor(ms / 1000);
      const parts = {
        days: Math.floor(s / 86400),
        hours: Math.floor((s % 86400) / 3600),
        minutes: Math.floor((s % 3600) / 60),
        seconds: s % 60,
      };
      const units = el.querySelectorAll("[data-unit]");
      if (units.length) {
        units.forEach((u) => (u.textContent = pad(parts[u.dataset.unit])));
      } else {
        el.textContent = (parts.days ? parts.days + "d " : "") + parts.hours + "h " +
                         pad(parts.minutes) + "m " + pad(parts.seconds) + "s";
      }
    });
  }

  tick();
  setInterval(tick, 1000);
})();
