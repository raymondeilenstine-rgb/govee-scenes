// Scene board page. It asks the board on this computer for the scenes, draws
// one tile per scene, and sends a tap back as "apply this scene". It chooses
// nothing itself.
(() => {
  "use strict";

  const GROUPS = [
    ["colours", "Colours"],
    ["effects", "Lamp effects"],
    ["moving", "Moving"],
  ];
  const PEARL = ["#F4EEFF", "#FFE9C9", "#D6F3FF"];   // an effect whose colours the board cannot know
  const RUN_KEY = "scene-board-run-minutes";

  const nowBox = document.getElementById("now");
  const nowText = document.getElementById("now-text");
  const stopButton = document.getElementById("stop");
  const offButton = document.getElementById("off");
  const main = document.getElementById("scenes");
  const budgetLine = document.getElementById("budget");

  let scenes = [];           // from /api/scenes
  let runChoices = [30, 60, 120];
  let runMinutes = 60;
  let state = null;          // from /api/state
  let reachable = true;
  let notice = null;         // {text, error, until}: a message that is not in state
  let sending = false;
  let timer = null;
  const tiles = new Map();   // scene name -> {button, note, scene}

  // ---- talking to the board ----------------------------------------------

  async function ask(path, body) {
    const control = new AbortController();
    const limit = setTimeout(() => control.abort(), body ? 60000 : 8000);
    try {
      const options = { signal: control.signal, cache: "no-store" };
      if (body) {
        options.method = "POST";
        options.headers = { "Content-Type": "application/json", "X-Scene-Board": "1" };
        options.body = JSON.stringify(body);
      }
      const reply = await fetch(path, options);
      const data = await reply.json();
      return { ok: reply.ok, data };
    } finally {
      clearTimeout(limit);
    }
  }

  function clock(seconds) {
    return new Date(seconds * 1000).toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });
  }

  function minutesLabel(minutes) {
    if (minutes < 60) return `${minutes} min`;
    const hours = minutes / 60;
    return hours === 1 ? "1 hour" : `${hours} hours`;
  }

  // ---- drawing -----------------------------------------------------------

  function lampElement(lamp, index, count) {
    const el = document.createElement("span");
    const tall = /floor|tall|bar/i.test(lamp.alias);
    el.className = `lamp ${tall ? "is-tall" : "is-short"} is-${lamp.kind}`;
    let colours = lamp.colors && lamp.colors.length ? lamp.colors : null;
    if (lamp.kind === "effect") colours = PEARL;
    if (colours) {
      const fill = colours.length > 1
        ? `linear-gradient(${tall ? "180deg" : "90deg"}, ${colours.join(", ")})`
        : colours[0];
      el.style.setProperty("--fill", fill);
      el.style.setProperty("--glow", colours[Math.floor(colours.length / 2)]);
    }
    const brightness = typeof lamp.brightness === "number" ? lamp.brightness : 60;
    el.style.setProperty("--b", String(Math.min(Math.max(brightness, 5), 100) / 100));
    el.style.setProperty("--x", `${((index + 0.5) / count) * 100}%`);
    return el;
  }

  function tileElement(scene) {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "tile";

    const room = document.createElement("span");
    room.className = "room";
    room.setAttribute("aria-hidden", "true");
    // Tall lamps stand at the back on the left; the rest follow in order.
    const ordered = [...scene.lamps].sort((a, b) =>
      Number(/floor|tall|bar/i.test(b.alias)) - Number(/floor|tall|bar/i.test(a.alias)));
    ordered.forEach((lamp, i) => room.append(lampElement(lamp, i, ordered.length)));

    const name = document.createElement("span");
    name.className = "name";
    name.textContent = scene.title;

    const note = document.createElement("span");
    note.className = "note";
    note.textContent = scene.description;

    button.append(room, name, note);
    button.addEventListener("click", () => apply(scene));
    tiles.set(scene.name, { button, note, scene });
    return button;
  }

  function runForElement() {
    const set = document.createElement("fieldset");
    set.className = "runfor";
    const legend = document.createElement("legend");
    legend.textContent = "Run for";
    set.append(legend);
    for (const minutes of runChoices) {
      const button = document.createElement("button");
      button.type = "button";
      button.textContent = minutesLabel(minutes);
      button.setAttribute("aria-pressed", String(minutes === runMinutes));
      button.addEventListener("click", () => {
        runMinutes = minutes;
        try { localStorage.setItem(RUN_KEY, String(minutes)); } catch (_) { /* fine without it */ }
        for (const other of set.querySelectorAll("button")) {
          other.setAttribute("aria-pressed", String(other === button));
        }
      });
      set.append(button);
    }
    return set;
  }

  function drawScenes() {
    main.replaceChildren();
    tiles.clear();
    for (const [key, label] of GROUPS) {
      const members = scenes.filter((scene) => scene.group === key);
      if (!members.length) continue;
      const section = document.createElement("section");
      section.className = "group";
      const head = document.createElement("div");
      head.className = "group-head";
      const heading = document.createElement("h2");
      heading.textContent = label;
      head.append(heading);
      if (key === "moving") head.append(runForElement());
      const grid = document.createElement("div");
      grid.className = "tiles";
      members.forEach((scene) => grid.append(tileElement(scene)));
      section.append(head, grid);
      main.append(section);
    }
    main.setAttribute("aria-busy", "false");
  }

  function drawState() {
    const running = state && state.running;
    const last = state && state.last;
    const spent = state && state.budget.remaining <= 0;

    let text = "Tap a scene to send it to the lamps.";
    let mood = "";
    if (!reachable) {
      text = "The board is not answering. Check that it is running on the desktop and that Tailscale is on.";
      mood = "is-error";
    } else if (notice && Date.now() < notice.until) {
      text = notice.text;
      mood = notice.error ? "is-error" : "is-live";
    } else if (running) {
      text = `${running.title} is running until ${clock(running.until)}.`;
      mood = "is-live";
    } else if (last) {
      text = last.ok ? `${last.text} at ${clock(last.at)}.` : `${last.text} (${clock(last.at)})`;
      mood = last.ok ? "is-live" : "is-error";
    }
    nowText.textContent = text;
    nowBox.className = `now ${mood}`.trim();
    stopButton.hidden = !running || !reachable;

    // The tile for what is running, or for the last scene that was sent.
    let current = null;
    let currentNote = "";
    if (running) {
      current = running.scene;
      currentNote = `Running until ${clock(running.until)}`;
    } else if (last && last.ok && last.action === "apply") {
      current = last.scene;
      currentNote = `Sent at ${clock(last.at)}`;
    }
    for (const [name, tile] of tiles) {
      const isCurrent = reachable && name === current;
      tile.button.classList.toggle("is-current", isCurrent);
      tile.note.textContent = isCurrent ? currentNote : tile.scene.description;
      tile.button.disabled = !reachable || Boolean(spent);
    }

    if (state) {
      const { remaining, limit } = state.budget;
      budgetLine.textContent = spent
        ? "Today's Govee requests are used up. Scenes work again as the 24-hour window moves on. Lights off still works."
        : `${remaining.toLocaleString()} of ${limit.toLocaleString()} Govee requests left today.`;
    }
  }

  // ---- keeping up with the board -----------------------------------------

  async function refresh() {
    try {
      const reply = await ask("/api/state");
      if (!reply.ok) throw new Error("state");
      state = reply.data;
      if (!reachable) {
        reachable = true;
        if (!scenes.length) await loadScenes();
      }
    } catch (_) {
      reachable = false;
    }
    drawState();
  }

  function schedule() {
    clearTimeout(timer);
    if (document.hidden) return;
    const soon = state && (state.busy || state.running);
    timer = setTimeout(async () => { await refresh(); schedule(); }, soon ? 2000 : 5000);
  }

  async function loadScenes() {
    const reply = await ask("/api/scenes");
    if (!reply.ok) throw new Error("scenes");
    scenes = reply.data.scenes;
    runChoices = reply.data.run_minutes;
    runMinutes = reply.data.default_minutes;
    try {
      const saved = Number(localStorage.getItem(RUN_KEY));
      if (runChoices.includes(saved)) runMinutes = saved;
    } catch (_) { /* fine without it */ }
    drawScenes();
  }

  // ---- doing things ------------------------------------------------------

  async function send(path, body, busyElement) {
    if (sending) return;
    sending = true;
    notice = null;
    busyElement.setAttribute("aria-busy", "true");
    try {
      const reply = await ask(path, body);
      reachable = true;
      if (reply.data.state) state = reply.data.state;
      if (!reply.ok) {
        notice = { text: reply.data.text || "That did not work.", error: true, until: Date.now() + 9000 };
      }
    } catch (_) {
      reachable = false;
    } finally {
      sending = false;
      busyElement.removeAttribute("aria-busy");
      drawState();
      schedule();
    }
  }

  function apply(scene) {
    const body = { scene: scene.name };
    if (scene.group === "moving") body.minutes = runMinutes;
    send("/api/apply", body, tiles.get(scene.name).button);
  }

  stopButton.addEventListener("click", () => send("/api/stop", {}, stopButton));
  offButton.addEventListener("click", () => send("/api/off", {}, offButton));
  document.addEventListener("visibilitychange", async () => {
    if (!document.hidden) await refresh();
    schedule();
  });

  (async () => {
    try {
      await loadScenes();
    } catch (_) {
      reachable = false;
    }
    await refresh();
    schedule();
  })();
})();
