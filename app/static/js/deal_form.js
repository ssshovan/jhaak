/*
  Start a group deal: live preview of the price tiers (plain JavaScript).
  Only a preview: the real checks run on the server (deal_service.check_deal).
*/
(function () {
  "use strict";
  const form = document.getElementById("deal-form");
  if (!form) return;

  const products = window.JHAAK_PRODUCTS || {};
  const $ = (name) => form.querySelector(`[name="${name}"]`);
  const taka = (n) => "৳" + Math.round(n).toLocaleString("en-IN");

  function update() {
    const product = products[$("product_id").value];
    const tier1 = parseFloat($("tier1_price").value);
    const ready = product && tier1 > 0;
    document.getElementById("preview").classList.toggle("d-none", !ready);
    document.getElementById("preview-empty").classList.toggle("d-none", ready);
    if (!ready) return;

    document.getElementById("preview-name").textContent = product.name;
    document.getElementById("preview-normal").textContent = taka(product.price);

    // tier 1 + every tier that has both boxes filled
    const tiers = [{ buyers: 1, price: tier1 }];
    [2, 3].forEach((n) => {
      const buyers = parseInt($(`tier${n}_buyers`).value, 10);
      const price = parseFloat($(`tier${n}_price`).value);
      if (buyers > 0 && price > 0) tiers.push({ buyers, price });
    });

    const list = document.getElementById("preview-tiers");
    list.innerHTML = "";
    tiers.forEach((tier, i) => {
      const saving = product.price - tier.price;
      const li = document.createElement("li");
      li.innerHTML =
        `<span>${i === 0 ? "From the first buyer" : "From " + tier.buyers + " buyers"}</span>` +
        `<strong>${taka(tier.price)}</strong>` +
        (saving > 0 ? `<em>save ${taka(saving)}</em>` : "");
      list.appendChild(li);
    });

    const size = parseInt($("min_group_size").value, 10);
    document.getElementById("preview-rule").textContent = size > 1
      ? `Buyers pay ${taka(tier1)} to join. If ${size} buyers join before the deadline, ` +
        `everyone pays the best tier reached and gets the difference back. Otherwise everyone is refunded.`
      : "Enter the minimum group size.";
  }

  form.addEventListener("input", update);
  form.addEventListener("change", update);
  update();
})();
