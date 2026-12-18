(() => {
  "use strict";
  const data = window.RECORDING, notes = window.NOTES;
  const $ = id => document.getElementById(id);
  const video = document.querySelector("video");
  const make = (tag, text) => {
    const element = document.createElement(tag);
    if (text != null) element.textContent = text;
    return element;
  };
  const pad = i => String(i).padStart(2, "0");
  const clamp = (value, min, max) => Math.max(min, Math.min(max, value));
  const paths = {
    menu: "M3 6h18M3 12h18M3 18h18",
    close: "M5 5l14 14M5 19L19 5",
    search: "M17 10a7 7 0 1 1-14 0 7 7 0 1 1 14 0m-2 5 6 6",
    copy: "M10 8h9q2 0 2 2v9q0 2-2 2h-9q-2 0-2-2v-9q0-2 2-2ZM4 15H3V3h12v1",
    help: "M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0M9 9a3 3 0 1 1 4 3c-1 .5-1 1-1 2M12 17h.01",
    external: "M14 3h7v7M21 3 10 14M10 5H4v15h15v-6",
    right: "m9 5 7 7-7 7", left: "m15 5-7 7 7 7",
    bones: "M9 5a3 3 0 1 0 6 0 3 3 0 0 0-6 0ZM12 8v6m-8-4h16M7 22l5-8 5 8",
    ghosts: "M22 12a7 7 0 1 1-14 0 7 7 0 1 1 14 0M9 5a8 8 0 0 0 0 14M4 6a9 9 0 0 0 0 12",
    others: "M12 8a4 4 0 1 1-8 0 4 4 0 1 1 8 0M1 21a7 7 0 0 1 14 0m1-17a4 4 0 0 1 0 8m1 3a6 6 0 0 1 5 6",
    expand: "M4 10V4h6m4 0h6v6m0 4v6h-6m-4 0H4v-6",
    film: "M2 4h20v16H2ZM6 4v16M18 4v16M2 9h4m-4 6h4m12-6h4m-4 6h4",
    play: "M6 4v16l14-8z", pause: "M6 5h4v14H6zM14 5h4v14h-4z",
    back: "M5 5v14m14-1L9 12l10-6z", forward: "M19 5v14M5 6l10 6-10 6z",
    loop: "m15 2 4 4-4 4M19 6H7a4 4 0 0 0-4 4v2m6 10-4-4 4-4m-4 4h12a4 4 0 0 0 4-4v-2",
    cue: "M12 3l9 9-9 9-9-9z",
    layers: "M2 7l10-5 10 5-10 5zM2 12l10 5 10-5M2 17l10 5 10-5",
    note: "M4 4h16q1 0 1 1v12q0 1-1 1H9l-6 4V5q0-1 1-1ZM7 9h10M7 13h6",
  };
  function icon(key) {
    const ns = "http://www.w3.org/2000/svg", svg = document.createElementNS(ns, "svg");
    const path = document.createElementNS(ns, "path");
    path.setAttribute("d", paths[key]);
    svg.append(path);
    const fill = ["play", "pause", "cue"].includes(key) ? "currentColor" : "none";
    for (const [attr, val] of Object.entries({
      viewBox: "0 0 24 24", width: 18, height: 18, "aria-hidden": true,
      fill, stroke: "currentColor", "stroke-width": 1.8, "stroke-linejoin": "round", "stroke-linecap": "round",
    })) svg.setAttribute(attr, val);
    return svg;
  }
  document.querySelectorAll("[data-icon]").forEach(el => el.prepend(icon(el.dataset.icon)));

  const library = Object.fromEntries(data.movements.map(move => [move.id, move]));
  const families = ["kicks", "moving", "ball", "keeper", "challenges", "moments", "reaching"]
    .map(id => data.families.find(family => family.id === id));
  const ids = families.flatMap(group => Object.keys(notes).filter(id => library[id].family === group.id));
  const kinds = {
    Direct: ["Direct match", "The film shows the same action. Foot, opponent and camera angle can differ."],
    Related: ["Partial match", "Only the named phase or position is visible. Check the film note before judging the rest of the action."],
    Unpaired: ["No match", "The simulation can be checked on its own. The panel describes the footage still needed."],
  };
  // A new recording can reuse older film. Track the simulation revision
  // separately from both the footage ID and the quality of the match.
  const changes = {
    New: "Added to the original animation review",
    Updated: "Previously reviewed animation with a changed recording",
  };
  const mobile = matchMedia("(max-width: 960px)");
  let filter = "All", results = ids, active, selected, note, ref, decoded, viewer;
  let ticket = 0, tick = 0, playing = false, origin = 0, animation, fullFrame = false;
  const hashId = () => Object.hasOwn(notes, location.hash.slice(1)) ? location.hash.slice(1) : "shot";
  const slug = () => selected.id + (selected.example > 1 ? "-" + selected.example : "");
  const review = () => "../../../../soccer-sim/docs/animations/index.html#" + slug();
  const github = "https://github.com/digster/soccer-sim/blob/" + data.revision + "/";

  function drawer(show) {
    $("library").classList.toggle("visible", show);
    $("shade").hidden = !show;
    $("menu").setAttribute("aria-expanded", show);
    document.querySelector("main").inert = show;
    document.querySelector("header").inert = show;
    if (show) $("search").focus();
    else if (mobile.matches) $("menu").focus();
  }
  $("menu").onclick = () => drawer(true);
  $("shade").onclick = $("close").onclick = () => drawer(false);
  mobile.onchange = () => drawer(false);

  function updatePosition(reveal) {
    const index = results.indexOf(active);
    $("position").textContent = (index < 0 ? "–" : pad(index + 1)) + " / " + pad(results.length);
    $("prev").disabled = $("next").disabled = results.length < 1 || (results.length === 1 && index === 0);
    $("list").querySelector("[aria-current]")?.removeAttribute("aria-current");
    const link = $("list").querySelector('a[href="#' + active + '"]');
    if (!link) return;
    link.setAttribute("aria-current", "page");
    if (reveal) {
      link.parentElement.open = true;
      const box = link.getBoundingClientRect(), outer = $("list").getBoundingClientRect();
      if (box.bottom > outer.bottom || box.top < outer.top) {
        $("list").scrollTop += box.top - outer.top - 60;
      }
    }
  }

  function renderList() {
    const query = $("search").value.trim().toLowerCase();
    results = ids.filter(id => {
      const n = notes[id], source = data.references[n.clip];
      const text = [id, library[id].name, n.title, source?.action, n.clip && "clip " + n.clip].join(" ");
      const matches = filter === "All" || n.kind === filter || n.status === filter;
      return matches && text.toLowerCase().includes(query);
    });
    $("total").textContent = results.length;
    for (const button of $("filters").children) button.setAttribute("aria-pressed", button.value === filter);
    $("list").replaceChildren();
    for (const group of families) {
      const moves = results.filter(id => library[id].family === group.id);
      if (!moves.length) continue;
      const details = make("details"), summary = make("summary", group.name);
      details.open = true;
      summary.append(make("span", moves.length));
      details.append(summary);
      for (const id of moves) {
        const a = make("a", library[id].name);
        a.href = "#" + id;
        a.className = notes[id].kind.toLowerCase();
        a.title = kinds[notes[id].kind][0] + " · " + notes[id].title;
        a.setAttribute("aria-label", library[id].name + ", " + kinds[notes[id].kind][0]);
        a.onclick = event => {
          if (event.metaKey || event.ctrlKey || event.shiftKey) return;
          if (mobile.matches) drawer(false);
          if (id === active) { jump(note.frame); window.scrollTo(0, 0); }
        };
        details.append(a);
      }
      $("list").append(details);
    }
    if (!results.length) {
      const clear = make("button", "Clear filters");
      clear.onclick = resetFilters;
      $("list").append(make("p", "No animations found."), clear);
    }
    $("list").scrollTop = 0;
    updatePosition(false);
  }
  function resetFilters() {
    $("search").value = "";
    filter = "All";
    renderList();
  }
  const available = Object.keys(kinds).filter(kind => ids.some(id => notes[id].kind === kind));
  for (const kind of ["All", ...available, ...Object.keys(changes)]) {
    const label = { Unpaired: "Gaps", Related: "Partial" }[kind] || kind;
    const button = make("button", label);
    if (changes[kind]) {
      const count = ids.filter(id => notes[id].status === kind).length;
      const badge = make("span", count);
      badge.setAttribute("aria-hidden", "true");
      button.append(badge);
      button.title = changes[kind];
      button.className = "revision";
    }
    button.value = kind;
    button.onclick = () => { filter = kind; renderList(); };
    $("filters").append(button);
    if (!kinds[kind]) continue;
    const term = make("dt", kinds[kind][0] + " · " + ids.filter(id => notes[id].kind === kind).length);
    term.className = kind.toLowerCase();
    $("legend").append(term, make("dd", kinds[kind][1]));
  }
  $("search").oninput = renderList;
  function browse(step) {
    if (!results.length) return;
    let i = results.indexOf(active);
    if (i < 0) i = step > 0 ? -1 : 0;
    location.hash = results[(i + step + results.length) % results.length];
  }
  $("prev").onclick = () => browse(-1);
  $("next").onclick = () => browse(1);

  // Use integer ticks in the simulation's clock. The film keeps its original
  // cadence, so a single aligned event never stretches the rest of the motion.
  const first = () => ref ? note.frame - 2 * note.sourceFrame : 0;
  const last = () => first() + 2 * (ref.frames - 1);
  const simFrame = () => clamp(tick, 0, decoded.len - 1);
  const filmFrame = () => clamp(Math.floor((tick - first()) / 2), 0, ref.frames - 1);
  const speed = () => Number($("speed").value);
  const progress = t => 100 * (t - Number($("scrub").min)) / ($("scrub").max - $("scrub").min) + "%";

  function crop() {
    if (!ref || !video.videoWidth || !decoded) return;
    const width = $("viewport").clientWidth, height = $("viewport").clientHeight;
    const iw = video.videoWidth, ih = video.videoHeight;
    const [cx, cy, size] = ref.track[filmFrame()];
    // Limit the scale by both axes. Keep room for a horizontal dive on a
    // narrow screen, even if it means showing a letterbox around the film.
    const fit = Math.min(width / iw, height / ih);
    const scale = fullFrame ? fit : Math.max(fit, Math.min(height * .72, width * .83) / size);
    const offset = (viewport, extent, center) => extent <= viewport || fullFrame ?
      (viewport - extent) / 2 : clamp(viewport / 2 - center * scale, viewport - extent, 0);
    const x = offset(width, iw * scale, cx), y = offset(height, ih * scale, cy);
    video.style.transform = "translate(" + x + "px," + y + "px) scale(" + scale + ")";
  }

  function syncFilm() {
    if (!ref || !decoded || video.readyState < 1 || video.error) return;
    const live = playing && tick >= first() && tick < last();
    // Seek into the requested frame on pause. During playback let the media
    // decoder run normally, correcting only a drift larger than two frames.
    const time = (filmFrame() + .25) / ref.fps;
    if (!live && !video.paused) video.pause();
    if (Math.abs(video.currentTime - time) > (live && !video.paused ? 2 : .05) / ref.fps) {
      video.currentTime = time;
    }
    if (live && video.paused) {
      video.playbackRate = speed();
      video.play().catch(error => {
        if (error.name !== "AbortError") $("missing").hidden = false;
      });
    }
    crop();
  }
  video.onloadedmetadata = syncFilm;
  video.onerror = () => { if (ref && video.hasAttribute("src")) $("missing").hidden = false; };
  new ResizeObserver(crop).observe($("viewport"));
  $("crop").onclick = () => {
    fullFrame = !fullFrame;
    $("crop").replaceChildren(icon("expand"), fullFrame ? "Follow player" : "Full frame");
    crop();
  };

  // Measure in the pitch coordinate system. Screen-space motion would
  // disappear under the follow camera and change when the user orbits.
  const jointNames = {
    pelvis: "Pelvis", head: "Head", "hand.l": "Left hand", "hand.r": "Right hand",
    "shin.l": "Left knee", "shin.r": "Right knee", "foot.l": "Left ankle",
    "foot.r": "Right ankle", "toes.l": "Left toe", "toes.r": "Right toe",
  };
  const jointRows = Object.entries(jointNames).map(([name, label]) => {
    const row = make("tr"), cells = [make("td"), make("td"), make("td")];
    row.append(make("th", label), ...cells);
    $("joints").append(row);
    return {index: data.skeleton.findIndex(j => j.name === name), cells};
  });
  let pin;
  function measurements(f) {
    const from = pin?.frame ?? Math.max(0, f - 1);
    const before = pin?.joints ?? viewer.joints(from), current = viewer.joints();
    $("from").textContent = "F" + from;
    $("to").textContent = "F" + f;
    $("pin").textContent = pin ? "Unpin F" + from : "Pin F" + f;
    $("pin").setAttribute("aria-pressed", !!pin);
    for (const {index, cells} of jointRows) {
      const a = before[index], b = current[index];
      const horizontal = Math.hypot(a[0] - b[0], a[2] - b[2]);
      [a[1], b[1], horizontal].forEach((meters, i) => {
        const cm = Math.round(meters * 100);
        cells[i].textContent = cm;
        cells[i].classList.toggle("below", cm < 0);
      });
    }
  }
  $("pin").onclick = () => {
    if (!decoded) return;
    jump(tick);
    pin = pin ? null : {frame: simFrame(), joints: viewer.joints()};
    measurements(simFrame());
  };

  function phase(lane, f) {
    return lane.phases[lane.p[f] - 1] || "";
  }
  function percent(lane, f) {
    const amount = 100 * lane.w[f] / 255;
    return amount > 0 && amount < 1 ? "<1" : Math.round(amount);
  }
  function updateLayers(f) {
    const lane = decoded.lanes.find(l => l.movement === active);
    const text = lane.w[f] ? [phase(lane, f) || selected.name, percent(lane, f) + "%"].join(" · ") : "Inactive";
    $("phase").textContent = text[0].toUpperCase() + text.slice(1);
    $("phase").title = selected.name + " · " + text;
    if (!$("technical").open) return;
    measurements(f);
    $("at").textContent = "· F" + f;
    const rows = [];
    for (const lane of decoded.lanes) {
      if (!lane.w[f]) continue;
      const row = make("div"), bar = make("progress");
      row.className = "layer";
      bar.max = 255;
      bar.value = lane.w[f];
      const label = library[lane.movement]?.name || lane.movement;
      bar.setAttribute("aria-label", label);
      row.append(label, make("span", phase(lane, f)), bar, make("strong", percent(lane, f) + "%"));
      rows.push(row);
    }
    $("layers").replaceChildren(...rows);
  }
  $("technical").ontoggle = () => { if (decoded) updateLayers(simFrame()); };

  function paint() {
    const f = simFrame(), scrub = $("scrub");
    viewer.show(f);
    $("simFrame").textContent = (tick !== f ? "Held · " : "") + "F" + f;
    if (ref) {
      const held = tick < first() || tick > last();
      $("filmFrame").textContent = (held ? "Held · " : "") + "F" + filmFrame();
      syncFilm();
    }
    updateLayers(f);
    scrub.value = tick;
    scrub.setAttribute("aria-valuetext", "Simulation frame " + f + (ref ? ", film frame " + filmFrame() : ""));
    $("ruler").style.setProperty("--progress", progress(tick));
    $("clock").textContent = ((tick - scrub.min) / data.fps).toFixed(2) + " / " +
      ((scrub.max - scrub.min) / data.fps).toFixed(2) + " s";
  }
  function setPlaying(value) {
    playing = value;
    $("play").replaceChildren(icon(playing ? "pause" : "play"));
    $("play").setAttribute("aria-label", playing ? "Pause" : "Play");
    cancelAnimationFrame(animation);
    if (!playing) { video.pause(); return; }
    origin = performance.now() - tick * 1000 / (speed() * data.fps);
    animation = requestAnimationFrame(advance);
  }
  function advance(now) {
    let next = Math.floor((now - origin) * speed() * data.fps / 1000);
    if (next > Number($("scrub").max)) {
      if ($("loop").getAttribute("aria-pressed") === "true") {
        next = Number($("scrub").min);
        origin = now - next * 1000 / (speed() * data.fps);
      } else {
        jump(Number($("scrub").max));
        return;
      }
    }
    if (next > tick || next === Number($("scrub").min)) { tick = next; paint(); }
    animation = requestAnimationFrame(advance);
  }
  function jump(value) {
    if (!decoded) return;
    setPlaying(false);
    tick = clamp(value, Number($("scrub").min), Number($("scrub").max));
    paint();
  }
  $("play").onclick = () => {
    if (!decoded) return;
    if (playing) return jump(tick);
    if (tick === Number($("scrub").max)) tick = Number($("scrub").min);
    setPlaying(true);
    paint();
  };
  $("loop").onclick = () => $("loop").setAttribute("aria-pressed", $("loop").getAttribute("aria-pressed") !== "true");
  $("back").onclick = () => jump(tick - 1);
  $("forward").onclick = () => jump(tick + 1);
  $("cue").onclick = () => jump(note.frame);
  $("scrub").oninput = () => jump(Number($("scrub").value));
  $("scrub").onpointerdown = () => jump(tick);
  $("speed").onchange = () => {
    video.playbackRate = speed();
    if (playing) setPlaying(true);
  };
  document.addEventListener("visibilitychange", () => { if (document.hidden && playing) jump(tick); });
  $("camera").onchange = () => viewer.angle($("camera").value);
  for (const key of ["bones", "ghosts", "others"]) {
    $(key).onclick = () => $(key).setAttribute("aria-pressed", viewer.toggle(key));
  }

  // Notes cite one of two frame spaces. Preserve the complete range in the
  // sentence and make the first frame of each range the seek destination.
  function citations(key) {
    const string = note[key], target = $(key), film = key === "film";
    target.replaceChildren();
    let end = 0;
    for (const match of string.matchAll(/\bF(\d+)(?:–\d+)?/g)) {
      const frame = Number(match[1]), button = make("button", match[0]);
      button.className = "jump";
      button.title = "Jump to " + (film ? "footage" : "simulation") + " frame " + frame;
      button.onclick = () => {
        jump(film ? first() + frame * 2 : frame);
        if ($("comparison").getBoundingClientRect().top < 0) window.scrollTo(0, 0);
      };
      target.append(string.slice(end, match.index), button);
      end = match.index + match[0].length;
    }
    target.append(string.slice(end));
    // A separate drill can show contact hidden in the match camera. Keep
    // frame citations and playback tied to the offline recording only.
    if (film && note.demo) {
      const demo = link(note.demo.label + " ↗", note.demo.url);
      demo.title = "Open a separate technique video in a new tab";
      target.append(demo);
    }
  }
  function link(label, url) {
    const a = make("a", label);
    a.href = url;
    a.target = "_blank";
    a.rel = "noopener";
    return a;
  }
  function details() {
    const {clip} = decoded;
    const fragment = "#" + slug();
    const local = location.protocol === "file:";
    const codeRef = selected.code[0];
    $("original").href = local ? review() : github + codeRef.file + "#L" + codeRef.line;
    $("original").replaceChildren(icon("external"), local ? "Original review" : "Animation code");
    $("original").title = "Soccer Sim · " + fragment;
    $("metadata").replaceChildren(
      make("p", "Soccer Sim " + fragment + " · Example " + selected.example + " · " + clip.caption),
      make("p", selected.trigger),
      make("p", "Review cue · " + note.cue + " · F" + note.frame + (ref ? " ↔ clip " + note.clip + " F" + note.sourceFrame : "")),
    );
    if (selected.keys.length) $("metadata").append(make("p", "Poses · " + selected.keys.join(", ")));
    const code = make("p", "Source at " + data.revision.slice(0, 7) + " · ");
    for (const item of selected.code) {
      code.append(link(item.file.split("/").pop() + " L" + item.line, github + item.file + "#L" + item.line));
    }
    $("metadata").append(code);
    if (selected.tunables.length) {
      $("metadata").append(make("p", selected.tunables.map(item => item.key + " = " + item.value + " " + item.unit).join(" · ")));
    }
    $("match").hidden = !clip.marks.length;
    $("events").replaceChildren();
    for (const mark of clip.marks) {
      const entry = make("p"), button = make("button", "F" + mark.frame);
      button.className = "jump";
      button.onclick = () => { jump(mark.frame); window.scrollTo(0, 0); };
      entry.append(button, " ", mark.text);
      $("events").append(entry);
    }
    $("credit").hidden = !ref;
    if (!ref) return;
    const source = make("p");
    source.append(link("Open clip " + note.clip + " ↗", "../" + ref.path),
      link(ref.source_title + " ↗", ref.source_url), link(ref.license + " ↗", ref.terms_url));
    const credit = [make("p", ref.action + " · Follow " + ref.target + "."), make("p", ref.credit)];
    if (ref.source_start_s) {
      credit.push(make("p", "Excerpt from approximately " + ref.source_start_s +
        " s. Trimmed, muted and encoded at 30 fps. Select Full frame to see the uncropped shot."));
    }
    $("credits").replaceChildren(...credit, source);
  }

  function showError(error) {
    console.error(error);
    $("error").hidden = false;
    $("error").textContent = "Could not load the recording. Open this page in a current browser with the feedback folder intact.";
  }
  async function select() {
    const request = ++ticket;
    setPlaying(false);
    decoded = null;
    const id = hashId(), move = library[id];
    const recording = await viewer.decode(move.clips[0]);
    if (request !== ticket) return; // A second navigation can finish decoding first.
    active = id;
    selected = move;
    pin = null;
    decoded = recording;
    note = notes[id];
    ref = data.references[note.clip];
    if (!results.includes(id)) resetFilters();
    updatePosition(true);
    window.scrollTo(0, 0);
    document.title = selected.name + " · Animation feedback";
    const group = families.find(g => g.id === selected.family);
    $("family").textContent = [group.name, "Example " + move.example, note.status].filter(Boolean).join("  /  ");
    $("name").textContent = move.name;
    $("kind").textContent = note.focus ? "Partial · " + note.focus : kinds[note.kind][0];
    $("kind").className = note.kind.toLowerCase();
    $("headline").textContent = note.title;
    $("observed").textContent = "Simulation · " + decoded.clip.figures[0].label;
    $("footage").hidden = $("evidence").hidden = !ref;
    $("gap").hidden = !!ref;
    $("missing").hidden = true;
    video.style.visibility = "hidden";
    if (ref) {
      $("source").textContent = "Real footage · " + note.clip;
      $("action").textContent = note.clip + " · " + ref.action;
      $("action").title = ref.action + " · " + ref.target;
      video.src = "../" + ref.path;
      video.onloadeddata = () => { video.style.visibility = ""; };
    } else {
      video.removeAttribute("src");
      video.load();
      $("request").textContent = note.film;
    }
    for (const key of ["sim", "film", "change"]) citations(key);
    $("cue").replaceChildren(icon("cue"), note.cue);
    $("scrub").min = Math.min(0, first());
    $("scrub").max = Math.max(decoded.len - 1, ref ? last() : 0);
    $("ruler").style.setProperty("--mark", progress(note.frame));
    $("camera").value = note.camera;
    $("others").hidden = !viewer.webgl || decoded.figs.length === 1;
    viewer.select(decoded, note.frame, note.camera);
    details();
    jump(note.frame);
  }

  $("guide").onclick = $("kind").onclick = () => {
    if (playing) jump(tick);
    $("help").showModal();
  };
  let timeout;
  $("copy").onclick = async () => {
    if (!decoded) return;
    const lines = [
      selected.name + " · Soccer Sim #" + slug() + " · Example " + selected.example,
      decoded.clip.caption + " · " + $("kind").textContent,
      "Cue · " + note.cue + " · Simulation F" + note.frame + (ref ? " ↔ clip " + note.clip + " F" + note.sourceFrame : ""),
      "Selected · F" + simFrame() + " · " + $("phase").textContent + (ref ? " · Footage F" + filmFrame() : ""),
      "", note.title, "Simulation · " + note.sim,
      (ref ? "Film " + note.clip + " · " + ref.action : "Reference needed") + " · " + note.film,
      "Suggested change · " + note.change,
      "", "Recording " + data.sources + " · " + data.revision.slice(0, 7),
      "soccer-clips/feedback/index.html#" + active,
      "soccer-sim/docs/animations/index.html#" + slug(),
    ];
    if (ref) lines.push(ref.credit + " · " + ref.license, ref.source_url);
    if (note.demo) lines.push("Additional video · " + note.demo.label, note.demo.url);
    const text = lines.join("\n");
    try {
      await navigator.clipboard.writeText(text);
      clearTimeout(timeout);
      $("toast").textContent = "Feedback copied";
      timeout = setTimeout(() => { $("toast").textContent = ""; }, 2200);
    } catch {
      $("manual").showModal();
      const area = $("manual").querySelector("textarea");
      area.value = text;
      area.select();
    }
  };
  document.addEventListener("keydown", event => {
    if (event.metaKey || event.ctrlKey || event.altKey || document.querySelector("dialog[open]")) return;
    if (event.key === "Escape") {
      if (mobile.matches && $("library").classList.contains("visible")) drawer(false);
      else resetFilters();
      return;
    }
    if (event.target === $("search")) {
      if (event.key === "Enter" && results.length) {
        // Closing the mobile drawer moves focus to the menu button. Cancel
        // native Enter activation so the same keystroke cannot reopen it.
        event.preventDefault();
        $("list").querySelector("a").click();
        $("search").blur();
      }
      return;
    }
    if (event.key === "/") {
      event.preventDefault();
      if (mobile.matches) drawer(true);
      $("search").select();
      return;
    }
    if (!decoded || event.target.tagName === "SELECT" || $("library").classList.contains("visible")) return;
    if (event.key === " " && event.target.tagName === "BUTTON" && event.target !== $("play")) return;
    if (event.key === " " && event.target.tagName !== "SUMMARY") $("play").click();
    else if (event.key === "ArrowLeft" || event.key === "ArrowRight") {
      jump(tick + (event.key === "ArrowRight" ? 1 : -1) * (event.shiftKey ? 10 : 1));
    } else if (event.key.toLowerCase() === "c") jump(note.frame);
    else return;
    event.preventDefault();
  });
  async function start() {
    renderList();
    viewer = await window.createPlayer($("canvas"), data);
    if (!viewer.webgl) {
      $("simLabel").textContent = "Skeleton";
      $("bones").hidden = $("ghosts").hidden = true;
    }
    window.addEventListener("hashchange", () => select().catch(showError));
    await select();
  }
  start().catch(showError);
})();
