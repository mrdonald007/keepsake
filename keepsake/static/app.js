/* Keepsake screen. Every title and channel name is inserted with textContent, never as HTML. */
(function () {
  "use strict";

  var TOKEN = location.hash.slice(1);
  var $ = function (id) { return document.getElementById(id); };
  var state = { tools: null, settings: {}, naming: {}, quality: {}, playlist: null, filter: "all", job: null, setup: null };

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

  function running() { return !!(state.job && state.job.state === "running"); }
  function settingUp() { return !!(state.setup && state.setup.state === "running"); }

  // Buttons that start work are off while something runs, or before yt-dlp is there
  function refreshButtons() {
    var ready = state.tools && state.tools.ytdlp.found;
    var idle = !running() && !settingUp();
    $("save-button").disabled = !ready || !idle;
    $("open-verify").disabled = !idle;
    $("d-update").disabled = !ready || !idle;
    $("d-check").disabled = !ready || !idle;
    Array.prototype.forEach.call(document.querySelectorAll(".card .update"), function (b) { b.disabled = !ready || !idle; });
  }

  // --- tools and setup ----------------------------------------------------
  function renderTools() {
    var t = state.tools;
    var missing = [];
    if (!t.ytdlp.found) missing.push("yt-dlp");
    if (!t.ffmpeg) missing.push("ffmpeg");
    if (!t.deno) missing.push("Deno");
    $("setup").hidden = missing.length === 0 && !settingUp();
    if (t.ytdlp.found && missing.length) {
      $("setup-title").textContent = "Finish setting up";
      $("setup-text").textContent = "Keepsake still needs " + missing.join(" and ") +
        " for the best quality and to keep downloading from YouTube. It downloads them once into its own folder.";
      $("setup-start").textContent = "Finish setup";
    }
    $("update-ytdlp").hidden = !t.ytdlp.found;
    var parts = [t.ytdlp.found ? "yt-dlp " + (t.ytdlp.version || "") : "yt-dlp missing"];
    parts.push(t.ffmpeg ? "ffmpeg ready" : "ffmpeg missing");
    parts.push(t.deno ? "Deno ready" : "Deno missing");
    $("tools-line").textContent = parts.join(" · ");
    refreshButtons();
  }

  function renderSetup() {
    var s = state.setup;
    $("setup").hidden = false;
    $("setup-start").hidden = s.state === "running";
    $("setup-progress").hidden = s.state !== "running";
    var list = $("setup-errors");
    list.textContent = "";
    s.failed.forEach(function (f) { list.appendChild(el("li", null, f)); });
    if (s.state === "running") {
      var step = s.done.length + 1;
      var name = s.current === "deno" ? "Deno" : s.current;
      $("setup-status").textContent = "Downloading " + (name || "") + " (" + step + " of " + s.tools.length + ")" +
        (s.mb ? ": " + s.mb + " MB" : "") + "...";
      $("setup-bar").style.width = ((s.done.length + (s.percent ? s.percent / 100 : 0)) / s.tools.length * 100) + "%";
    } else if (s.failed.length) {
      $("setup-start").textContent = "Try again";
    }
    refreshButtons();
  }

  function pollSetup() {
    if (!settingUp()) return;
    setTimeout(function () {
      api("GET", "/api/jobs/" + state.setup.id).then(function (j) {
        state.setup = j;
        renderSetup();
        if (j.state === "running") pollSetup();
        else load();
      }).catch(function () { setTimeout(pollSetup, 2000); });
    }, 500);
  }

  $("setup-start").addEventListener("click", function () {
    var b = $("setup-start");
    busy(b, true, "Starting...");
    api("POST", "/api/setup").then(function (j) {
      busy(b, false);
      state.setup = j;
      renderSetup();
      pollSetup();
    }).catch(function (err) {
      busy(b, false);
      $("setup-errors").textContent = "";
      $("setup-errors").appendChild(el("li", null, err.message));
    });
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

  // --- saving -------------------------------------------------------------
  function fillSelect(select, options, value) {
    select.textContent = "";
    Object.keys(options).forEach(function (key) {
      var o = el("option", null, options[key]);
      o.value = key;
      select.appendChild(o);
    });
    select.value = value;
  }

  function renderWhere() {
    var naming = state.naming[state.settings.naming] || state.naming.simple;
    $("where-text").textContent = "Saving to " + state.settings.download_dir + (naming ? ", " + naming.label.toLowerCase() : "") + ".";
  }

  $("save-form").addEventListener("submit", function (e) {
    e.preventDefault();
    var b = $("save-button");
    busy(b, true, "Starting...");
    showError("save-error", null);
    api("POST", "/api/save", { url: $("save-url").value, quality: $("save-quality").value }).then(function (job) {
      $("save-url").value = "";
      startJob(job);
    }).catch(function (err) { showError("save-error", err); }).then(function () { busy(b, false); refreshButtons(); });
  });

  $("save-quality").addEventListener("change", function () {
    api("POST", "/api/settings", { quality: $("save-quality").value }).then(function (s) { state.settings = s; });
  });

  // where to save
  $("open-settings").addEventListener("click", function () {
    $("verify-panel").hidden = true;
    showError("settings-error", null);
    $("set-folder").value = state.settings.download_dir || "";
    var names = {};
    Object.keys(state.naming).forEach(function (k) { names[k] = state.naming[k].label + "  (" + state.naming[k].example + ")"; });
    fillSelect($("set-naming"), names, state.settings.naming || "simple");
    $("settings-panel").hidden = false;
  });
  $("settings-cancel").addEventListener("click", function () { $("settings-panel").hidden = true; });
  $("settings-save").addEventListener("click", function () {
    api("POST", "/api/settings", { download_dir: $("set-folder").value.trim(), naming: $("set-naming").value }).then(function (s) {
      state.settings = s;
      renderWhere();
      $("settings-panel").hidden = true;
    }).catch(function (err) { showError("settings-error", err); });
  });

  // checking the archive
  $("open-verify").addEventListener("click", function () {
    $("settings-panel").hidden = true;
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
    }).catch(function (err) { showError("verify-error", err); }).then(function () { busy(b, false); refreshButtons(); });
  });

  // --- progress -----------------------------------------------------------
  function startJob(job) {
    state.job = job;
    renderJob();
    pollJob();
  }

  function renderVerify(j, finished) {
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
      (problems ? " To get them back, delete the damaged files, then download their playlist or link again (or restore them from a backup)." : "");
    j.damaged.slice(0, 50).forEach(function (f) { list.appendChild(el("li", null, "Damaged: " + f)); });
    j.missing.slice(0, 50).forEach(function (f) { list.appendChild(el("li", null, "Missing: " + f)); });
    if (problems > 100) list.appendChild(el("li", null, "...and more."));
  }

  function renderJob() {
    var j = state.job;
    var finished = j.state !== "running";
    $("job-panel").hidden = false;
    $("job-done-actions").hidden = !finished;
    $("job-playlist").hidden = !(finished && j.playlist);
    refreshButtons();
    if (j.kind === "verify") return renderVerify(j, finished);

    var what = j.quality === "audio" ? "audio" : "videos";
    var handled = j.done + (finished ? j.skipped : 0) + j.failed.length;
    var pct = j.total ? (handled + (j.percent ? j.percent / 100 : 0)) / j.total * 100 : 0;
    $("job-bar").style.width = Math.min(100, finished ? 100 : pct) + "%";
    if (!finished) {
      $("job-title").textContent = j.title ? "Saving \u201c" + j.title + "\u201d" : "Saving " + what;
      if (!j.total) {
        $("job-text").textContent = "Looking at the link. Big playlists and channels can take a minute.";
      } else {
        $("job-text").textContent = j.current
          ? "Saving " + (j.done + j.failed.length + 1) + " of " + j.total + ": " + j.current + (j.percent != null ? " (" + Math.round(j.percent) + "%)" : "")
          : "Saved " + j.done + " of " + j.total + ". Checking the next one...";
      }
    } else {
      $("job-title").textContent = j.state === "failed" ? "Saving stopped" : "Done";
      if (j.total === 0) {
        $("job-text").textContent = "Nothing to save: none of the videos in this playlist are online.";
      } else {
        var bits = [plural(j.done, j.quality === "audio" ? "file" : "video") + " saved"];
        if (j.skipped) bits.push(j.skipped + " already saved before");
        if (j.failed.length && j.state !== "failed") bits.push(j.failed.length + " couldn't be saved");
        $("job-text").textContent = j.state === "failed" ? "" : bits.join(", ") + ".";
      }
    }
    var list = $("job-failures");
    list.textContent = "";
    j.failed.slice(0, 20).forEach(function (f) { list.appendChild(el("li", null, f)); });
  }

  function pollJob() {
    if (!running()) return;
    setTimeout(function () {
      api("GET", "/api/jobs/" + state.job.id).then(function (j) {
        var newPlaylist = j.playlist && !state.job.playlist;
        state.job = j;
        renderJob();
        if (newPlaylist && !state.playlist) load();  // show its card right away
        if (j.state === "running") pollJob();
        else if (state.playlist) openPlaylist(state.playlist.id);
        else load();
      }).catch(function () { setTimeout(pollJob, 2000); });
    }, 700);
  }

  $("job-open").addEventListener("click", function () {
    api("POST", "/api/open-folder", { folder: state.job.folder }).catch(function (err) {
      $("job-text").textContent = err.message;
    });
  });
  $("job-playlist").addEventListener("click", function () { openPlaylist(state.job.playlist); });
  $("job-close").addEventListener("click", function () { $("job-panel").hidden = true; });

  // --- home: your playlists -----------------------------------------------
  function updatePlaylist(id, button) {
    if (button) busy(button, true, "Starting...");
    return api("POST", "/api/playlists/" + id + "/update").then(startJob).catch(function (err) {
      showError(state.playlist ? "d-error" : "save-error", err);
    }).then(function () { if (button) busy(button, false); refreshButtons(); });
  }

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
      stats.appendChild(pill("available", plural(c.available, "video") + " online"));
      if (c.gone) stats.appendChild(pill("gone", c.gone + " gone"));
      if (c.saved_titles) stats.appendChild(pill("saved", plural(c.saved_titles, "title") + " kept"));
      card.appendChild(stats);

      var foot = el("div", "foot");
      foot.appendChild(el("span", null, "Checked " + when(p.last_checked)));
      var update = el("button", "update", "Update");
      update.title = "Check for changes and save new videos";
      update.addEventListener("click", function () { updatePlaylist(p.id, update); });
      foot.appendChild(update);
      card.appendChild(foot);
      cards.appendChild(card);
    });
    refreshButtons();
  }

  // --- one playlist -------------------------------------------------------
  function openPlaylist(id) {
    api("GET", "/api/playlists/" + id).then(showPlaylist).catch(function (err) { showError("save-error", err); });
  }

  function showPlaylist(p) {
    var fresh = !state.playlist || state.playlist.id !== p.id;
    state.playlist = p;
    $("home").hidden = true;
    $("detail").hidden = false;
    showError("d-error", null);
    renderDetail();
    if (fresh) window.scrollTo(0, 0);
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
    meta.appendChild(document.createTextNode(c.available + " online, " + c.gone + " gone · checked " + when(p.last_checked) + " · "));
    meta.appendChild(link(p.url, "Open on YouTube"));
    refreshButtons();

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
      if (gone && v.title) sub.push("Title kept by Keepsake");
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

  $("d-update").addEventListener("click", function () { updatePlaylist(state.playlist.id, $("d-update")); });

  $("d-check").addEventListener("click", function () {
    var b = $("d-check");
    busy(b, true, "Checking...");
    showError("d-error", null);
    api("POST", "/api/playlists/" + state.playlist.id + "/check").then(showPlaylist)
      .catch(function (err) { showError("d-error", err); }).then(function () { busy(b, false); refreshButtons(); });
  });

  var REMOVE_LABEL = "Stop keeping track of this playlist";
  var removeArmed = false;
  $("d-remove").addEventListener("click", function () {
    var b = $("d-remove");
    if (!removeArmed) {
      removeArmed = true;
      b.textContent = "Click again to stop (the titles Keepsake kept for it are forgotten; your saved videos stay)";
      setTimeout(function () { removeArmed = false; b.textContent = REMOVE_LABEL; }, 5000);
      return;
    }
    removeArmed = false;
    b.textContent = REMOVE_LABEL;
    api("DELETE", "/api/playlists/" + state.playlist.id).then(showHome)
      .catch(function (err) { showError("d-error", err); });
  });

  // --- start --------------------------------------------------------------
  var started = false;
  function load() {
    return api("GET", "/api/state").then(function (s) {
      state.tools = s.tools;
      state.settings = s.settings;
      state.naming = s.naming || {};
      state.quality = s.quality || {};
      $("version").textContent = "v" + s.version;
      if (!started) {
        started = true;
        fillSelect($("save-quality"), state.quality, state.settings.quality || "best");
        // pick up work still running (e.g. after reloading the page)
        if (s.job && s.job.kind === "setup") { state.setup = s.job; renderSetup(); pollSetup(); }
        else if (s.job) startJob(s.job);
      }
      renderWhere();
      renderTools();
      renderHome(s.playlists);
    }).catch(function (err) {
      showError("save-error", new Error(TOKEN ? err.message :
        "Open Keepsake using the link shown in its window, so the page can talk to the app."));
    });
  }

  load();
})();
