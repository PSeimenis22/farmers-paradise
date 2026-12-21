// Farmer's Paradise - main JavaScript (loaded on every page)

// the CSRF token from <meta>, sent with fetch() requests so Flask accepts them
const CSRF = document.querySelector('meta[name="csrf-token"]').content;

// small message at the top of the page 
function showMessage(text, type) {
  const box = document.getElementById("messages");
  const p = document.createElement("p");
  p.className = "toast toast-" + type;
  p.textContent = text;            
  box.innerHTML = "";
  box.appendChild(p);
  setTimeout(function () { p.remove(); }, 4000);
}

document.addEventListener("DOMContentLoaded", function () {

  //  1. Show / hide password 
  const eyeOpen = '<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" aria-hidden="true"><path d="M1 12s4-8 11-8 11 8 11 8-4 8-11 8-11-8-11-8z"/><circle cx="12" cy="12" r="3"/></svg>';
  document.querySelectorAll(".toggle-password").forEach(function (button) {
    const closedIcon = button.innerHTML;
    button.addEventListener("click", function () {
      const input = document.getElementById(button.getAttribute("aria-controls"));
      const show = input.type === "password";
      input.type = show ? "text" : "password";
      button.innerHTML = show ? eyeOpen : closedIcon;
      button.setAttribute("aria-label", show ? "Hide password" : "Show password");
    });
  });

  //  2. Sign up: extra fields only for producers 
  const producerFields = document.getElementById("producer-fields");
  if (producerFields) {
    const update = function () {
      const isProducer = document.getElementById("role-producer").checked;
      producerFields.hidden = !isProducer;
      document.getElementById("farm_name").required = isProducer;
      document.getElementById("location").required = isProducer;
    };
    document.querySelectorAll('input[name="role"]').forEach(function (r) {
      r.addEventListener("change", update);
    });
    update();
  }

  //  3. "Use my location" (fills latitude / longitude) 
  document.querySelectorAll(".use-location").forEach(function (button) {
    const status = button.parentElement.querySelector(".location-status");
    button.addEventListener("click", function () {
      if (!navigator.geolocation) {
        status.textContent = "Your browser can't share your location.";
        return;
      }
      status.textContent = "Finding your location…";
      navigator.geolocation.getCurrentPosition(function (pos) {
        document.getElementById("lat").value = pos.coords.latitude.toFixed(5);
        document.getElementById("lng").value = pos.coords.longitude.toFixed(5);
        status.textContent = "Location added ✓";
      }, function () {
        status.textContent = "Location not allowed. You can add it later in Account settings.";
      });
    });
  });

  //  4. Check forms before sending (the server checks again) 
  document.querySelectorAll("form[data-validate]").forEach(function (form) {
    form.addEventListener("submit", function (event) {
      let firstBad = null;
      form.querySelectorAll(".error-text").forEach(function (e) { e.remove(); });
      form.querySelectorAll("input, select, textarea").forEach(function (field) {
        field.classList.remove("input-error");
        field.removeAttribute("aria-invalid");
        if (field.type === "hidden" || field.closest("[hidden]") || field.checkValidity()) return;

        field.classList.add("input-error");
        field.setAttribute("aria-invalid", "true");
        const msg = document.createElement("p");
        msg.className = "error-text";
        msg.id = (field.id || field.name) + "-error";
        msg.textContent = errorMessage(field);
        field.setAttribute("aria-describedby", msg.id);
        (field.closest(".field") || field.closest("fieldset") || field.parentElement).appendChild(msg);
        if (!firstBad) firstBad = field;
      });
      if (firstBad) {
        event.preventDefault();
        firstBad.focus();
      }
    });
  });

  function errorMessage(field) {
    const label = document.querySelector('label[for="' + field.id + '"]');
    let name = label ? label.textContent.replace(/\(.*\)/, "").trim() : "This field";
    if (field.type === "radio") name = "A rating";
    if (field.validity.valueMissing) return name + " is required.";
    if (field.validity.typeMismatch) return "Please enter a valid " + name.toLowerCase() + ".";
    if (field.validity.tooShort) return name + " must be at least " + field.minLength + " characters.";
    if (field.validity.rangeUnderflow) return name + " must be at least " + field.min + ".";
    if (field.validity.rangeOverflow) return name + " can't be more than " + field.max + ".";
    return "Please check " + name.toLowerCase() + ".";
  }

  //  5. Ask before deleting / blocking 
  document.querySelectorAll("form[data-confirm]").forEach(function (form) {
    form.addEventListener("submit", function (event) {
      if (!confirm(form.dataset.confirm)) event.preventDefault();
    });
  });

  //  6. Add to cart without reloading the page 
  document.querySelectorAll("form.add-to-cart").forEach(function (form) {
    form.addEventListener("submit", function (event) {
      event.preventDefault();
      fetch(form.action, {
        method: "POST",
        body: new FormData(form),
        headers: { "X-Requested-With": "fetch", "X-CSRF-Token": CSRF }
      })
        .then(function (res) { return res.json(); })
        .then(function (data) {
          showMessage(data.message, data.ok ? "success" : "error");
          document.querySelectorAll("[data-cart-count]").forEach(function (badge) {
            badge.textContent = data.count;
            badge.hidden = data.count === 0;
          });
        })
        .catch(function () { form.submit(); });   // if something fails, send it the normal way
    });
  });

  //  7. Favourite heart 
  document.querySelectorAll("form.fav-form").forEach(function (form) {
    form.addEventListener("submit", function (event) {
      event.preventDefault();
      const button = form.querySelector("button");
      fetch(form.action, { method: "POST", headers: { "X-Requested-With": "fetch", "X-CSRF-Token": CSRF } })
        .then(function (res) { return res.json(); })
        .then(function (data) {
          button.classList.toggle("is-fav", data.favourite);
          button.setAttribute("aria-pressed", data.favourite);
          showMessage(data.favourite ? "Added to favourites." : "Removed from favourites.", "success");
          // on the Favourites page, remove the row
          if (!data.favourite && form.hasAttribute("data-remove-row")) {
            form.closest(".list-row").remove();
            const counter = document.querySelector("[data-fav-count]");
            if (counter) counter.textContent = document.querySelectorAll(".list-row").length;
          }
        })
        .catch(function () { form.submit(); });
    });
  });

  //  8. Tabs on the farm page (Products / Reviews / About) 
  const tabs = document.querySelectorAll('[role="tab"]');
  function openTab(tab) {
    tabs.forEach(function (t) {
      const selected = t === tab;
      t.setAttribute("aria-selected", selected);
      t.tabIndex = selected ? 0 : -1;
      document.getElementById(t.getAttribute("aria-controls")).hidden = !selected;
    });
  }
  tabs.forEach(function (tab, i) {
    tab.addEventListener("click", function () { openTab(tab); });
    tab.addEventListener("keydown", function (e) {     // arrow keys move between tabs
      let next = null;
      if (e.key === "ArrowRight") next = tabs[(i + 1) % tabs.length];
      if (e.key === "ArrowLeft") next = tabs[(i - 1 + tabs.length) % tabs.length];
      if (next) { openTab(next); next.focus(); }
    });
  });
  const selectedTab = document.querySelector('[role="tab"][aria-selected="true"]');
  if (selectedTab) openTab(selectedTab);

  //  9. Selects and quantity boxes send their form when changed 
  document.querySelectorAll(".auto-submit").forEach(function (field) {
    field.addEventListener("change", function () { field.form.submit(); });
  });

  //  10. Photo preview before upload 
  document.querySelectorAll(".photo-input").forEach(function (input) {
    input.addEventListener("change", function () {
      const file = input.files[0];
      if (!file) return;
      if (file.size > 3 * 1024 * 1024) {
        showMessage("The photo is too big (max 3 MB).", "error");
        input.value = "";
        return;
      }
      const preview = input.parentElement.querySelector(".photo-preview");
      preview.src = URL.createObjectURL(file);
      preview.hidden = false;
    });
  });

  //  11. "In stock" switch shows / hides the quantity 
  const inStock = document.getElementById("in_stock");
  if (inStock) {
    const stockField = document.getElementById("stock-field");
    const update = function () { stockField.hidden = !inStock.checked; };
    inStock.addEventListener("change", update);
    update();
  }
});
