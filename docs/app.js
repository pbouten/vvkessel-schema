/* VV Kessel O9-1JM - publieke schema site
   Laadt data/schema.json en rendert het schema (alleen-lezen). */
"use strict";

const DAYS_NL = ["zondag", "maandag", "dinsdag", "woensdag", "donderdag", "vrijdag", "zaterdag"];
const DAYS_NL_SHORT = ["zo", "ma", "di", "wo", "do", "vr", "za"];
const MONTHS_NL_SHORT = ["jan", "feb", "mrt", "apr", "mei", "jun", "jul", "aug", "sep", "okt", "nov", "dec"];
const MONTHS_NL = ["januari", "februari", "maart", "april", "mei", "juni", "juli", "augustus", "september", "oktober", "november", "december"];

const app = document.getElementById("app");

function esc(s) {
  return String(s ?? "").replace(/[&<>"']/g, c => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"
  }[c]));
}

function parseDate(iso) {
  if (!iso || !/^\d{4}-\d{2}-\d{2}$/.test(iso)) return null;
  const [y, m, d] = iso.split("-").map(Number);
  return new Date(y, m - 1, d);
}

function formatDate(iso, label) {
  const d = parseDate(iso);
  if (!d) return label || iso;
  return `${DAYS_NL_SHORT[d.getDay()]} ${d.getDate()} ${MONTHS_NL_SHORT[d.getMonth()]} ${d.getFullYear()}`;
}

function isHome(match, teamName) {
  return match.home.toLowerCase().includes("kessel");
}

function teamLine(match) {
  const home = isHome(match) ? `<span class="us">${esc(match.home)}</span>` : esc(match.home);
  const away = !isHome(match) ? `<span class="us">${esc(match.away)}</span>` : esc(match.away);
  return `${home} <span style="color:var(--muted)">vs</span> ${away}`;
}

/* Groepeer de beschikbaarheidsstatussen per taak.
   Statussen uit het ODS: R=rijden, W=shirts wassen, x=reserve,
   GK=keeper, 👑=pupil van de week. Combinaties zoals "R + W" worden gesplitst. */
function groupAvailability(avail) {
  const groups = { rijden: [], wassen: [], reserve: [], pupil: [], keeper: [], overig: [] };
  for (const [name, raw] of Object.entries(avail || {})) {
    const status = String(raw).trim();
    const codes = status.toUpperCase().split(/[\s+]+/).filter(Boolean);
    let known = false;
    for (const code of codes) {
      if (code === "R") { groups.rijden.push(name); known = true; }
      else if (code === "W") { groups.wassen.push(name); known = true; }
      else if (code === "X") { groups.reserve.push(name); known = true; }
      else if (code === "GK") { groups.keeper.push(name); known = true; }
      else if (code.includes("👑")) { groups.pupil.push(name); known = true; }
    }
    if (!known) groups.overig.push(`${name} (${status})`);
  }
  return groups;
}

function renderDuties(avail) {
  const g = groupAvailability(avail);
  const chips = [
    ["rijden", "Rijden", g.rijden],
    ["wassen", "Shirts wassen", g.wassen],
    ["reserve", "Reserve", g.reserve],
    ["pupil", "Pupil van de week", g.pupil],
    ["keeper", "Keeper", g.keeper],
    ["overig", "Overig", g.overig],
  ].filter(([, , names]) => names.length);
  return chips.map(([cls, label, names]) =>
    `<span class="chip chip-${cls}">${label}: ${esc(names.join(", "))}</span>`).join("");
}

function renderNextMatch(seasons) {
  const now = new Date();
  now.setHours(0, 0, 0, 0);
  const upcoming = [];
  for (const s of seasons) {
    for (const m of s.matches) {
      const d = parseDate(m.date);
      if (d && d >= now) upcoming.push({ match: m, season: s, date: d });
    }
  }
  upcoming.sort((a, b) => a.date - b.date);
  if (!upcoming.length) return "";

  const { match, date } = upcoming[0];
  const home = isHome(match);
  return `
  <section>
    <article class="card next-match">
      <div class="card-body">
        <h2>Volgende wedstrijd</h2>
        <div class="fixture">
          <div class="teams">
            <span>${esc(match.home)}</span>
            <span class="vs">vs</span>
            <span>${esc(match.away)}</span>
          </div>
          <div class="date-info">
            <span class="day">${DAYS_NL[date.getDay()]}</span>
            <span class="date">${date.getDate()}</span>
            <span class="month">${MONTHS_NL_SHORT[date.getMonth()]}</span>
          </div>
          <div class="time-info">
            ${match.gatherTime ? `<span class="label">Verzamelen</span><span class="time" style="font-size:18px">${esc(match.gatherTime)}</span>` : ""}
            <span class="label">Aanvang</span>
            <span class="time">${esc(match.startTime)}</span>
          </div>
        </div>
        ${match.availability ? `<div class="duties">${renderDuties(match.availability)}</div>` : ""}
        <div class="where">
          <span><b>${home ? "Thuiswedstrijd" : "Uitwedstrijd"}</b></span>
          <span>•</span>
          <span>${home ? "Sportpark De Beugel, Kessel" : esc(match.home)}</span>
        </div>
      </div>
    </article>
  </section>`;
}

function renderSeasonTabs(seasons, activeIdx) {
  if (seasons.length < 2) return "";
  return `<div class="tabs" role="tablist">${seasons.map((s, i) =>
    `<button role="tab" data-season="${i}" aria-pressed="${i === activeIdx}">${esc(s.label)} · ${esc(s.team)}</button>`
  ).join("")}</div>`;
}

function renderMatchItem(m, now) {
  const d = parseDate(m.date);
  const past = d && d < now;
  return `<li class="${past ? "past" : ""}">
      <span class="date">${esc(formatDate(m.date, m.dateLabel))}</span>
      <span class="teams">${teamLine(m)}</span>
      <span class="time">${m.gatherTime ? `verzamelen ${esc(m.gatherTime)} · ` : ""}${esc(m.startTime)}</span>
      ${m.result ? `<span class="result">${esc(m.result)}</span>` : ""}
      ${m.availability ? `<div class="duties">${renderDuties(m.availability)}</div>` : ""}
    </li>`;
}

function renderMatches(season) {
  const now = new Date();
  now.setHours(0, 0, 0, 0);
  if (!season.matches.length) return `<p class="empty">Geen wedstrijden bekend.</p>`;
  const upcoming = [], past = [];
  for (const m of season.matches) {
    const d = parseDate(m.date);
    (d && d < now ? past : upcoming).push(m);
  }
  const card = list => `<div class="card fixture-list"><ol>${list.map(m => renderMatchItem(m, now)).join("")}</ol></div>`;
  let html = upcoming.length ? card(upcoming) : "";
  if (past.length) {
    html += `<details class="past-block"><summary>Afgelopen wedstrijden (${past.length})</summary>${card(past)}</details>`;
  }
  return html;
}

function renderSessionItem(s) {
  return `<li><span class="day">${esc(formatDate(s.date, s.dateLabel))}</span>
      <span class="info">${esc(s.day || "Training")}</span>
      ${s.absentCoaches ? `<span class="chip chip-reserve">Afwezig: ${esc(s.absentCoaches.join(", "))}</span>` : ""}</li>`;
}

function renderTrainings(trainings) {
  if (!trainings.length) return "";
  const now = new Date();
  now.setHours(0, 0, 0, 0);

  const blocks = trainings.map(t => {
    const upcoming = [], past = [];
    for (const s of t.sessions) {
      const d = parseDate(s.date);
      (d && d < now ? past : upcoming).push(s);
    }
    const card = list => `<div class="card training-list"><ol>${list.map(renderSessionItem).join("")}</ol></div>`;
    let html = "";
    const visible = upcoming.slice(0, 6);
    const rest = upcoming.slice(6);
    if (visible.length) {
      html += `<p style="margin:12px 0 4px;font-weight:600">Komende trainingen</p>${card(visible)}`;
    }
    if (rest.length) {
      html += `<details><summary>Overige komende trainingen (${rest.length})</summary>${card(rest)}</details>`;
    }
    if (past.length) {
      html += `<details><summary>Afgelopen trainingen (${past.length})</summary>${card(past)}</details>`;
    }
    return html;
  }).join("");

  return `<section><h2 class="sec-h">Trainingen</h2>${blocks}</section>`;
}

function renderTournaments(tournaments) {
  if (!tournaments.length) return "";
  const items = tournaments.map(t => `
    <li>
      <span class="day">${esc(t.day)} ${esc(t.dateLabel)}</span>
      <span class="info">${esc(t.club)}${t.notes ? ` <span style="color:var(--muted)">· ${esc(t.notes)}</span>` : ""}</span>
      <span class="place">${esc(t.place)}</span>
    </li>`).join("");
  return `<section>
    <h2 class="sec-h">Toernooien</h2>
    <div class="card tournament-list"><ol>${items}</ol></div>
  </section>`;
}

async function load() {
  try {
    const resp = await fetch("data/schema.json");
    if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
    const data = await resp.json();

    document.getElementById("generated-at").textContent =
      "Laatst bijgewerkt: " + new Date(data.generatedAt).toLocaleString("nl-NL");

    if (!data.seasons || !data.seasons.length) {
      app.innerHTML = "<p class=\"loading\">Er is nog geen wedstrijdschema beschikbaar.</p>";
      return;
    }

    let activeSeason = 0;
    // Kies standaard het seizoen met de eerstvolgende wedstrijd
    const now = new Date();
    now.setHours(0, 0, 0, 0);
    for (let i = 0; i < data.seasons.length; i++) {
      if (data.seasons[i].matches.some(m => {
        const d = parseDate(m.date);
        return d && d >= now;
      })) { activeSeason = i; break; }
      activeSeason = i;
    }

    function renderSeason() {
      const s = data.seasons[activeSeason];
      document.getElementById("season-view").innerHTML = renderMatches(s);
      document.querySelectorAll(".tabs button").forEach(b => {
        b.setAttribute("aria-pressed", String(Number(b.dataset.season) === activeSeason));
      });
    }

    app.innerHTML =
      renderNextMatch(data.seasons) +
      `<section>
        <h2 class="sec-h">Wedstrijdschema</h2>
        <p class="legend">Taken en beschikbaarheid per wedstrijd:
          <span class="chip chip-rijden">Rijden</span>
          <span class="chip chip-wassen">Shirts wassen</span>
          <span class="chip chip-reserve">Reserve</span>
          <span class="chip chip-pupil">Pupil van de week</span>
        </p>
        ${renderSeasonTabs(data.seasons, activeSeason)}
        <div id="season-view"></div>
      </section>` +
      renderTrainings(data.trainings) +
      renderTournaments(data.tournaments);

    renderSeason();
    document.querySelectorAll(".tabs button").forEach(b => {
      b.addEventListener("click", () => {
        activeSeason = Number(b.dataset.season);
        renderSeason();
      });
    });
  } catch (e) {
    app.innerHTML = `<p class="error">Het schema kon niet worden geladen. Probeer de pagina te verversen.</p>`;
    console.error(e);
  }
}

load();
