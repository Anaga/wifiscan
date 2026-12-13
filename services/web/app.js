// WiFiScan page: polls the api and fills the tables.
// All URLs are relative: the page expects /api/... and /version on the
// same origin it was loaded from.
"use strict";

const REFRESH_MS = 5000;
const TIMEOUT_MS = 4000;

const el = {
  banner: document.getElementById("banner"),
  versionInfo: document.getElementById("version-info"),
  error: document.getElementById("error"),
  boardsBody: document.getElementById("boards-body"),
  networksBody: document.getElementById("networks-body"),
  networksNote: document.getElementById("networks-note"),
  filter: document.getElementById("board-filter"),
  updated: document.getElementById("updated"),
};

async function getJson(url) {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), TIMEOUT_MS);
  try {
    const response = await fetch(url, { signal: controller.signal, cache: "no-store" });
    let body = null;
    try {
      body = await response.json();
    } catch (_err) {
      body = null;
    }
    if (!response.ok) {
      const detail = body && (body.detail || body.reason);
      let text = "HTTP " + response.status;
      if (typeof detail === "string") {
        text = detail;
      } else if (response.status === 502 || response.status === 504) {
        text += ", api not reachable";
      }
      throw new Error(url + ": " + text);
    }
    return body;
  } catch (err) {
    if (err.name === "AbortError") {
      throw new Error(url + ": no answer within " + TIMEOUT_MS / 1000 + " s");
    }
    if (err instanceof TypeError) {
      throw new Error(url + ": api not reachable");
    }
    throw err;
  } finally {
    clearTimeout(timer);
  }
}

function cell(text, className) {
  const td = document.createElement("td");
  td.textContent = text === null || text === undefined ? "-" : String(text);
  if (className) {
    td.className = className;
  }
  return td;
}

function emptyRow(body, columns, text) {
  const tr = document.createElement("tr");
  const td = cell(text, "empty");
  td.colSpan = columns;
  tr.appendChild(td);
  body.replaceChildren(tr);
}

function ago(seconds) {
  if (seconds === null || seconds === undefined) {
    return "never";
  }
  if (seconds < 120) {
    return Math.round(seconds) + " s ago";
  }
  if (seconds < 7200) {
    return Math.round(seconds / 60) + " min ago";
  }
  return Math.round(seconds / 3600) + " h ago";
}

function clockTime(iso) {
  const date = new Date(iso);
  return isNaN(date.getTime()) ? "-" : date.toLocaleTimeString();
}

// Black or white text, whichever reads better on the banner color.
function textColorFor(element) {
  const match = getComputedStyle(element).backgroundColor.match(/\d+(\.\d+)?/g);
  if (!match || match.length < 3) {
    return "#ffffff";
  }
  const [r, g, b] = match.slice(0, 3).map(Number);
  const luminance = (0.299 * r + 0.587 * g + 0.114 * b) / 255;
  return luminance > 0.6 ? "#000000" : "#ffffff";
}

function showVersion(info) {
  el.banner.style.backgroundColor = "";
  el.banner.style.backgroundColor = info.color;
  el.banner.style.color = textColorFor(el.banner);
  el.versionInfo.textContent =
    "version " + info.version + " | git " + info.git_sha + " | color " + info.color;
}

function showBoards(data) {
  const boards = data.boards;
  if (boards.length === 0) {
    emptyRow(el.boardsBody, 7, "No boards yet.");
  } else {
    const rows = boards.map((b) => {
      const tr = document.createElement("tr");
      tr.append(
        cell(b.id, "mono"),
        cell(b.board),
        cell(b.fw),
        cell(b.status, "status status-" + b.status),
        cell(ago(b.seconds_since_last_message), "num"),
        cell(b.networks, "num"),
        cell(b.last_seq, "num"),
      );
      return tr;
    });
    el.boardsBody.replaceChildren(...rows);
  }
  updateFilter(boards.map((b) => b.id));
}

function updateFilter(ids) {
  const selected = el.filter.value;
  const known = new Set(ids);
  if (selected) {
    known.add(selected); // keep the choice even if the board is gone
  }
  const options = [new Option("all boards", "")];
  for (const id of [...known].sort()) {
    options.push(new Option(id, id));
  }
  el.filter.replaceChildren(...options);
  el.filter.value = selected;
}

function showNetworks(data) {
  const scope = data.board ? "seen by " + data.board : "seen by any board";
  el.networksNote.textContent =
    data.networks.length + " networks " + scope + " in the last " + data.ttl_s + " s";
  if (data.networks.length === 0) {
    emptyRow(el.networksBody, 8, "No networks seen recently.");
    return;
  }
  const rows = data.networks.map((n) => {
    const tr = document.createElement("tr");
    const perBoard = Object.entries(n.rssi_by_board)
      .map(([board, rssi]) => board + ": " + rssi)
      .join(", ");
    tr.append(
      cell(n.ssid, n.hidden ? "hidden-ssid" : ""),
      cell(n.bssid, "mono"),
      cell(n.channel, "num"),
      cell(n.enc),
      cell(n.best_rssi + " dBm", "num"),
      cell(n.boards, "num"),
      cell(perBoard, "mono"),
      cell(clockTime(n.last_seen)),
    );
    return tr;
  });
  el.networksBody.replaceChildren(...rows);
}

function showError(messages) {
  if (messages.length === 0) {
    el.error.hidden = true;
    el.error.textContent = "";
    return;
  }
  el.error.textContent =
    "Cannot load data, retrying every " + REFRESH_MS / 1000 + " s. " + messages.join(" | ");
  el.error.hidden = false;
}

async function refresh() {
  const board = el.filter.value;
  const networksUrl = "/api/networks" + (board ? "?board=" + encodeURIComponent(board) : "");
  const results = await Promise.allSettled([
    getJson("/version"),
    getJson("/api/boards"),
    getJson(networksUrl),
  ]);
  const errors = [];
  const handlers = [showVersion, showBoards, showNetworks];
  results.forEach((result, i) => {
    if (result.status === "fulfilled") {
      handlers[i](result.value);
    } else {
      errors.push(result.reason.message);
    }
  });
  showError([...new Set(errors)]);
  if (errors.length === 0) {
    el.updated.textContent = "Updated " + new Date().toLocaleTimeString();
  }
}

async function loop() {
  try {
    await refresh();
  } catch (err) {
    showError([String(err)]);
  }
  setTimeout(loop, REFRESH_MS);
}

el.filter.addEventListener("change", () => {
  refresh().catch((err) => showError([String(err)]));
});

loop();
