function hostOf(url) {
  try { return new URL(url).hostname.replace(/^www\./, ""); } catch (e) { return ""; }
}

function renderResources() {
  const root = document.getElementById("resources");
  RESOURCES.forEach((section) => {
    const h = document.createElement("h2");
    h.textContent = section.title;
    root.appendChild(h);

    const ul = document.createElement("ul");
    ul.className = "links";
    section.links.forEach((l) => {
      const li = document.createElement("li");
      const a = document.createElement("a");
      a.className = "card";
      a.href = l.url;
      a.target = "_blank";
      a.rel = "noopener noreferrer";
      a.setAttribute("aria-label", l.title + " (отваря се в нов раздел)");

      const text = document.createElement("span");
      text.className = "text";
      const t = document.createElement("span");
      t.className = "title";
      t.textContent = l.title;
      text.appendChild(t);
      if (l.note) {
        const n = document.createElement("span");
        n.className = "note";
        n.textContent = l.note;
        text.appendChild(n);
      }
      const host = document.createElement("span");
      host.className = "host";
      host.textContent = hostOf(l.url);
      text.appendChild(host);

      const arrow = document.createElement("span");
      arrow.className = "arrow";
      arrow.setAttribute("aria-hidden", "true");
      arrow.textContent = "\u2197";

      a.appendChild(text);
      a.appendChild(arrow);
      li.appendChild(a);
      ul.appendChild(li);
    });
    root.appendChild(ul);
  });
}

renderResources();
