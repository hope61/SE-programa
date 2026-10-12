// Anonymous page-view ping. Sends a random per-browser id (no cookies, no IP storage).
(function () {
  if (navigator.doNotTrack === "1") return;
  var id;
  try {
    id = localStorage.getItem("vid");
    if (!id) {
      id = Array.from(crypto.getRandomValues(new Uint8Array(12)), function (b) {
        return b.toString(16).padStart(2, "0");
      }).join("");
      localStorage.setItem("vid", id);
    }
  } catch (e) { return; }
  fetch("/api/hit", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ id: id, path: location.pathname }),
    keepalive: true,
  }).catch(function () {});
})();
