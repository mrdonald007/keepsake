/* Keepsake screen. Every title and channel name is inserted with textContent, never as HTML. */
(function () {
  "use strict";

  var TOKEN = location.hash.slice(1);
  var $ = function (id) { return document.getElementById(id); };
  var state = { tools: null, settings: {}, naming: {}, playlist: null, filter: "all", job: null };

  var STATUS = {
    available: { label: "Available", cls: "available" },
    deleted: { label: "Deleted", cls: "deleted" },
    private: { label: "Private", cls: "private" },
    unavailable: { label: "Unavailable", cls: "unavailable" },
    removed: { label: "Removed", cls: "removed" }
  };

  // --- helpers ----------------------------------------------------------
  function api(method, path, body) {
    return fetch(path, {
      method: method,
      headers: { "X-Keepsake-Token": TOKEN, "Content-Type": "application/json" },
      body: body ? JSON.stringify(body) : undefined
    }).then(function (r) {
      return r.json().catch(function () { return {}; }).then(function (data) {
        if (!r.ok) throw new Error(data.error || ("Something went wrong (" + r.status + ")."));
        return data;
      });
    });
  }

  function el(tag, cls, text) {
    var e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text !== undefined && text !== null) e.textContent = text;
    return e;
  }

  function link(href, text, cls) {
    var a = el("a", cls, text);
    a.href = href;
    a.target = "_blank";
    a.rel = "noopener noreferrer";
    return a;
  }

  function pill(cls, text) { return el("span", "pill " + cls, text); }

  function when(iso) {
    if (!iso) return "never";
    var d = new Date(iso);
    return d.toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" }) + ", " +
      d.toLocaleTimeString(undefined, { hour: "2-digit", minute: "2-digit" });
  }

  function day(iso) {
    return iso ? new Date(iso).toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" }) : "";
  }

  function plural(n, word) { return n + " " + word + (n === 1 ? "" : "s"); }

  function showError(id, err) {
    var box = $(id);
    box.textContent = err ? (err.message || String(err)) : "";
    box.hidden = !err;
  }

  function busy(button, on, text) {
    if (on) { button.dataset.label = button.textContent; button.textContent = text; button.disabled = true; }
    else { button.textContent = button.dataset.label || button.textContent; button.disabled = false; }
  }

  // --- tools ------------------------------------------------------------
  function renderTools() {
    var t = state.tools;
    $("setup").hidden = t.ytdlp.found;
    $("add-button").disabled = !t.ytdlp.found;
    $("open-link").disabled = !t.ytdlp.found || running();
    $("open-verify").disabled = running();
    $("update-ytdlp").hidden = !t.ytdlp.found;
    var parts = [t.ytdlp.found ? "yt-dlp " + (t.ytdlp.version || "") : "yt-dlp missing"];
    parts.push(t.ffmpeg ? "ffmpeg found" : "ffmpeg not found");
    parts.push(t.deno ? "Deno found" : "Deno not found");
    $("tools-line").textContent = parts.join(" · ");
  }

  $("get-ytdlp").addEventListener("click", function () {
    var b = $("get-ytdlp");
    busy(b, true, "Downloading yt-dlp...");
    showError("setup-error", null);
    api("POST", "/api/tools/ytdlp/install").then(load).catch(function (err) {
      showError("setup-error", err);
    }).then(function () { busy(b, false); });
  });

  $("update-ytdlp").addEventListener("click", function () {
    var b = $("update-ytdlp");
    busy(b, true, "Updating yt-dlp...");
    api("POST", "/api/tools/ytdlp/update").then(function (r) {
      $("update-status").textContent = r.message;
      return load();
    }).catch(function (err) { $("update-status").textContent = err.message; })
      .then(function () { busy(b, false); });
  });

  // --- home -------------------------------------------------------------
  function renderHome(list) {
    var cards = $("cards");
    cards.textContent = "";
    $("empty").hidden = list.length > 0;
    list.forEach(function (p) {
      var c = p.counts;
      var card = el("div", "card");
      var h = el("h3");
      var a = el("a", null, p.title || p.id);
      a.href = "#";
      a.addEventListener("click", function (e) { e.preventDefault(); openPlaylist(p.id); });
      h.appendChild(a);
      card.appendChild(h);
      if (p.channel) card.appendChild(el("div", "muted", p.channel));

      var stats = el("div", "stats");
      stats.appendChild(pill("available", plural(c.available, "video") + " available"));
      if (c.gone) stats.appendChild(pill("gone", c.gone + " gone"));
      if (c.saved_titles) stats.appendChild(pill("saved", plural(c.saved_titles, "title") + " saved"));
      card.appendChild(stats);

      var foot = el("div", "foot");
      foot.appendChild(el("span", null, "Checked " + when(p.last_checked)));
      var check = el("button", null, "Check now");
      check.addEventListener("click", function () {
        busy(check, true, "Checking...");
        api("POST", "/api/playlists/" + p.id + "/check").then(load)
          .catch(function (err) { showError("add-error", err); busy(check, false); });
      });
      foot.appendChild(check);
      card.appendChild(foot);
      cards.appendChild(card);
    });
  }

  $("add-form").addEventListener("submit", function (e) {
    e.preventDefault();
    var b = $("add-button");
    busy(b, true, "Reading playlist...");
    $("add-status").textContent = "Reading the playlist. Big playlists can take a minute.";
    showError("add-error", null);
    api("POST", "/api/playlists", { url: $("add-url").value }).then(function (p) {
      $("add-url").value = "";
      $("add-status").textContent = "";
      return load().then(function () { showPlaylist(p); });
    }).catch(function (err) {
      $("add-status").textContent = "";
      showError("add-error", err);
    }).then(function () { busy(b, false); });
  });

  // --- one playlist -----------------------------------------------------
  function openPlaylist(id) {
    api("GET", "/api/playlists/" + id).then(showPlaylist).catch(function (err) { showError("add-error", err); });
  }

  function showPlaylist(p) {
    state.playlist = p;
    $("home").hidden = true;
    $("detail").hidden = false;
    $("save-panel").hidden = true;
    showError("d-error", null);
    renderDetail();
    window.scrollTo(0, 0);
  }

  function showHome() {
    state.playlist = null;
    $("detail").hidden = true;
    $("home").hidden = false;
    load();
  }

  function renderDetail() {
    var p = state.playlist;
    var c = p.counts;
    $("d-title").textContent = p.title || p.id;
    var meta = $("d-meta");
    meta.textContent = "";
    if (p.channel) meta.appendChild(document.createTextNode(p.channel + " · "));
    meta.appendChild(document.createTextNode(c.available + " available, " + c.gone + " gone · checked " + when(p.last_checked) + " · "));
    meta.appendChild(link(p.url, "Open on YouTube"));
    $("d-save").disabled = c.available === 0 || running();

    var rows = $("d-videos");
    rows.textContent = "";
    var shown = 0;
    p.videos.forEach(function (v) {
      var gone = v.status !== "available";
      if (state.filter === "gone" && !gone) return;
      if (state.filter === "available" && gone) return;
      shown++;
      var tr = el("tr");

      var tdStatus = el("td", "c-status");
      var s = STATUS[v.status] || STATUS.unavailable;
      tdStatus.appendChild(pill(s.cls, s.label));
      if (v.new) { tdStatus.appendChild(document.createTextNode(" ")); tdStatus.appendChild(pill("new", "New")); }
      tr.appendChild(tdStatus);

      var tdVideo = el("td");
      var wrap = el("div", "video");
      if (!gone) {
        var img = el("img", "thumb");
        img.loading = "lazy";
        img.alt = "";
        img.src = "https://i.ytimg.com/vi/" + encodeURIComponent(v.id) + "/mqdefault.jpg";
        wrap.appendChild(img);
      } else {
        wrap.appendChild(el("div", "thumb empty", "?"));
      }
      var text = el("div");
      if (v.title) {
        text.appendChild(gone ? el("div", "v-title", v.title) : link(v.url, v.title, "v-title"));
      } else {
        text.appendChild(el("div", "v-title unknown", "Unknown title (it was already gone when Keepsake first saw this playlist)"));
      }
      var sub = [];
      if (v.channel) sub.push(v.channel);
      if (gone && v.title) sub.push("Title saved by Keepsake");
      if (gone && v.changed) sub.push("Gone since " + day(v.changed));
      if (!gone && v.new) sub.push("Added " + day(v.first_seen));
      if (sub.length) text.appendChild(el("div", "v-sub", sub.join(" · ")));
      wrap.appendChild(text);
      tdVideo.appendChild(wrap);
      tr.appendChild(tdVideo);

      var tdActions = el("td", "c-actions");
      var links = el("div", "links");
      if (gone) {
        links.appendChild(link(v.links.filmot, "Filmot"));
        links.appendChild(link(v.links.wayback, "Wayback"));
        links.appendChild(link(v.links.wayback_video, "Archived video"));
      } else {
        links.appendChild(link(v.url, "Watch"));
      }
      tdActions.appendChild(links);
      tr.appendChild(tdActions);
      rows.appendChild(tr);
    });
    $("d-empty").hidden = shown > 0;
  }

  Array.prototype.forEach.call(document.querySelectorAll("#filters button"), function (b) {
    b.addEventListener("click", function () {
      state.filter = b.dataset.filter;
      Array.prototype.forEach.call(document.querySelectorAll("#filters button"), function (x) {
        x.classList.toggle("active", x === b);
      });
      renderDetail();
    });
  });

  $("back").addEventListener("click", function (e) { e.preventDefault(); showHome(); });
  $("home-link").addEventListener("click", function (e) { e.preventDefault(); showHome(); });

  $("d-check").addEventListener("click", function () {
    var b = $("d-check");
    busy(b, true, "Checking...");
    showError("d-error", null);
    api("POST", "/api/playlists/" + state.playlist.id + "/check").then(showPlaylist)
      .catch(function (err) { showError("d-error", err); }).then(function () { busy(b, false); });
  });

  var removeArmed = false;
  $("d-remove").addEventListener("click", function () {
    var b = $("d-remove");
    if (!removeArmed) {
      removeArmed = true;
      b.textContent = "Click again to remove it (your saved titles for it will be deleted)";
      setTimeout(function () { removeArmed = false; b.textContent = "Remove this playlist from Keepsake"; }, 5000);
      return;
    }
    removeArmed = false;
    b.textContent = "Remove this playlist from Keepsake";
    api("DELETE", "/api/playlists/" + state.playlist.id).then(showHome)
      .catch(function (err) { showError("d-error", err); });
  });

  // --- saving videos ----------------------------------------------------
  function fillNaming(select) {
    select.textContent = "";
    Object.keys(state.naming).forEach(function (key) {
      var o = el("option", null, state.naming[key].label + "  (" + state.naming[key].example + ")");
      o.value = key;
      select.appendChild(o);
    });
    select.value = state.settings.naming || "simple";
  }

  function prepareSavePanel(panel) {
    var t = state.tools;
    var hint = t.ffmpeg
      ? "ffmpeg found: videos are saved in the best quality."
      : "ffmpeg isn't installed, so videos are saved at the best quality that doesn't need it (often 720p). Install ffmpeg for full quality.";
    if (!t.deno) hint += " yt-dlp may also need Deno to download from YouTube. If saving fails, install it (see the README).";
    panel.querySelector(".quality").textContent = hint;
    fillNaming(panel.querySelector(".naming"));
    panel.querySelector("input[type=text]").value = state.settings.download_dir || "";
    panel.hidden = false;
  }

  function startJob(job) {
    state.job = job;
    renderJob();
    pollJob();
  }

  $("d-save").addEventListener("click", function () { prepareSavePanel($("save-panel")); });
  $("save-cancel").addEventListener("click", function () { $("save-panel").hidden = true; });

  $("save-start").addEventListener("click", function () {
    var folder = $("save-folder").value.trim();
    var b = $("save-start");
    busy(b, true, "Starting...");
    showError("d-error", null);
    var naming = $("save-naming").value;
    api("POST", "/api/settings", { download_dir: folder, naming: naming }).then(function (s) {
      state.settings = s;
      return api("POST", "/api/playlists/" + state.playlist.id + "/download", { folder: folder, naming: naming });
    }).then(function (job) {
      $("save-panel").hidden = true;
      startJob(job);
    }).catch(function (err) { showError("d-error", err); }).then(function () { busy(b, false); });
  });

  // --- saving any link ----------------------------------------------------
  $("open-link").addEventListener("click", function () {
    $("verify-panel").hidden = true;
    showError("link-error", null);
    prepareSavePanel($("link-panel"));
    $("link-url").focus();
  });
  $("link-cancel").addEventListener("click", function () { $("link-panel").hidden = true; });

  $("link-start").addEventListener("click", function () {
    var folder = $("link-folder").value.trim();
    var naming = $("link-naming").value;
    var b = $("link-start");
    busy(b, true, "Starting...");
    showError("link-error", null);
    api("POST", "/api/settings", { download_dir: folder, naming: naming }).then(function (s) {
      state.settings = s;
      return api("POST", "/api/save-link", { url: $("link-url").value, folder: folder, naming: naming });
    }).then(function (job) {
      $("link-panel").hidden = true;
      $("link-url").value = "";
      startJob(job);
    }).catch(function (err) { showError("link-error", err); }).then(function () { busy(b, false); });
  });

  // --- checking the archive ---------------------------------------------
  $("open-verify").addEventListener("click", function () {
    $("link-panel").hidden = true;
    showError("verify-error", null);
    $("verify-folder").value = state.settings.download_dir || "";
    $("verify-panel").hidden = false;
  });
  $("verify-cancel").addEventListener("click", function () { $("verify-panel").hidden = true; });

  $("verify-start").addEventListener("click", function () {
    var b = $("verify-start");
    busy(b, true, "Starting...");
    showError("verify-error", null);
    api("POST", "/api/verify", { folder: $("verify-folder").value.trim() }).then(function (job) {
      $("verify-panel").hidden = true;
      startJob(job);
    }).catch(function (err) { showError("verify-error", err); }).then(function () { busy(b, false); });
  });

  function running() { return !!(state.job && state.job.state === "running"); }

  function renderVerify(j) {
    var finished = j.state !== "running";
    $("job-bar").style.width = (finished ? 100 : (j.total ? j.checked / j.total * 100 : 0)) + "%";
    var list = $("job-failures");
    list.textContent = "";
    if (!finished) {
      $("job-title").textContent = "Checking your archive";
      $("job-text").textContent = "Checked " + j.checked + " of " + plural(j.total, "file") + (j.current ? ": " + j.current : "");
      return;
    }
    var problems = j.damaged.length + j.missing.length;
    $("job-title").textContent = j.state === "failed" ? "Check stopped" : problems ? "Found problems" : "All good";
    var bits = [plural(j.ok, "file") + " fine"];
    if (j.damaged.length) bits.push(j.damaged.length + " damaged");
    if (j.missing.length) bits.push(j.missing.length + " missing");
    $("job-text").textContent = bits.join(", ") + "." +
      (problems ? " To get them back, delete the damaged files, then save their playlist or link again (or restore them from a backup)." : "");
    j.damaged.slice(0, 50).forEach(function (f) { list.appendChild(el("li", null, "Damaged: " + f)); });
    j.missing.slice(0, 50).forEach(function (f) { list.appendChild(el("li", null, "Missing: " + f)); });
    if (problems > 100) list.appendChild(el("li", null, "...and more."));
  }

  function renderJob() {
    var j = state.job;
    $("job-panel").hidden = false;
    var finished = j.state !== "running";
    $("job-done-actions").hidden = !finished;
    $("open-verify").disabled = !finished;
    $("open-link").disabled = !finished || !state.tools.ytdlp.found;
    if (state.playlist) $("d-save").disabled = !finished || state.playlist.counts.available === 0;
    if (j.kind === "verify") return renderVerify(j);
    var handled = j.done + (finished ? j.skipped : 0) + j.failed.length;
    var pct = j.total ? (handled + (j.percent ? j.percent / 100 : 0)) / j.total * 100 : 0;
    $("job-bar").style.width = Math.min(100, finished ? 100 : pct) + "%";
    if (!finished) {
      $("job-title").textContent = "Saving videos";
      if (!j.total) {
        $("job-text").textContent = "Looking at the link. Channels with many videos can take a minute.";
      } else {
        $("job-text").textContent = j.current
          ? "Saving " + (j.done + j.failed.length + 1) + " of " + j.total + ": " + j.current + (j.percent != null ? " (" + Math.round(j.percent) + "%)" : "")
          : "Saved " + j.done + " of " + j.total + ". Checking the next video...";
      }
    } else {
      $("job-title").textContent = j.state === "failed" ? "Saving stopped" : "Done";
      var bits = [plural(j.done, "video") + " saved"];
      if (j.skipped) bits.push(j.skipped + " already saved before");
      if (j.failed.length) bits.push(j.failed.length + " couldn't be saved");
      $("job-text").textContent = bits.join(", ") + ".";
    }
    var list = $("job-failures");
    list.textContent = "";
    j.failed.slice(0, 20).forEach(function (f) { list.appendChild(el("li", null, f)); });
  }

  function pollJob() {
    if (!state.job || state.job.state !== "running") return;
    setTimeout(function () {
      api("GET", "/api/jobs/" + state.job.id).then(function (j) {
        state.job = j;
        renderJob();
        pollJob();
      }).catch(function () { setTimeout(pollJob, 2000); });
    }, 700);
  }

  $("job-open").addEventListener("click", function () {
    api("POST", "/api/open-folder", { folder: state.job.folder }).catch(function (err) {
      $("job-text").textContent = err.message;
    });
  });
  $("job-close").addEventListener("click", function () { $("job-panel").hidden = true; });

  // --- start --------------------------------------------------------------
  function load() {
    return api("GET", "/api/state").then(function (s) {
      state.tools = s.tools;
      state.settings = s.settings;
      state.naming = s.naming || {};
      $("version").textContent = "v" + s.version;
      renderTools();
      renderHome(s.playlists);
    }).catch(function (err) {
      showError("add-error", new Error(TOKEN ? err.message :
        "Open Keepsake using the link shown in its window, so the page can talk to the app."));
    });
  }

  load();
})();
