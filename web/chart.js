const NS = "http://www.w3.org/2000/svg";

function el(name, attrs, parent) {
  const node = document.createElementNS(NS, name);
  Object.entries(attrs).forEach(([k, v]) => node.setAttribute(k, v));
  if (parent) parent.appendChild(node);
  return node;
}

function fmt(n) {
  if (n == null || Number.isNaN(n)) return "—";
  if (Math.abs(n) >= 1000) return n.toLocaleString("en-GB");
  return String(n);
}

function fmtValue(row, i) {
  const n = row.values[i];
  if (n == null || Number.isNaN(n)) return "—";
  const text = fmt(n);
  if ((row.unit || "").startsWith("percent")) return `${text}%`;
  if (row.unit === "gbp_million") return `£${text}m`;
  if (row.unit === "gbp" || row.unit === "gbp_week" || row.unit === "gbp_month") return `£${text}`;
  return text;
}

function series(data, id) {
  return data.series.find((s) => s.id === id);
}

function mixRgb(a, b, t) {
  return a.map((c, i) => Math.round(c + (b[i] - c) * t));
}

function zColor(z) {
  if (z == null) return "#efeae0";
  const paper = [239, 234, 224];
  const high = [122, 74, 31];
  const low = [30, 58, 95];
  const t = Math.max(-2, Math.min(2, z)) / 2;
  const rgb = t >= 0 ? mixRgb(paper, high, t) : mixRgb(paper, low, -t);
  return `rgb(${rgb[0]}, ${rgb[1]}, ${rgb[2]})`;
}

function chapterOf(q, domain) {
  if (!domain || domain === "overview") {
    return { answer: "", scope: "", layers: [], glossary: [], claims: [] };
  }
  return (q.chapters && q.chapters[domain]) || q;
}

function domainFromHash(q) {
  const hash = (location.hash || "").replace("#", "");
  if (!hash || hash === "brief" || hash === "answer") return "overview";
  const money = ["public-money-spend", "asylum-housing", "asylum-claims", "returns-detention", "returns-fno", "public-money-benefits", "nhs-spend", "public-money"];
  const crime = ["crime-overall", "sexual-abuse", "child-sexual-abuse"];
  const work = ["work-jobs", "work-wages", "work-visas", "work-routes", "work-hum", "work-status", "work-journey", "work-illegal"];
  const benefits = ["benefits-caseload", "benefits-work", "benefits-spend", "benefits-nrpf", "benefits"];
  const schools = ["schools-language", "schools-places", "schools-exams", "schools-gap", "schools"];
  const cohesion = ["cohesion-belonging", "cohesion-backgrounds", "cohesion-trust", "cohesion-gap", "cohesion"];
  const housing = ["housing-ta", "housing-lets", "housing-wait", "housing-rent", "housing-hpi", "housing-overcrowd", "housing-birth", "housing-gap", "housing"];
  const grants = ["grants-lottery", "grants-places", "grants-gap", "grants"];
  if (money.includes(hash)) return "money";
  if (crime.includes(hash)) return "crime";
  if (work.includes(hash)) return "work";
  if (benefits.includes(hash)) return "benefits";
  if (schools.includes(hash)) return "schools";
  if (cohesion.includes(hash)) return "cohesion";
  if (housing.includes(hash)) return "housing";
  if (grants.includes(hash)) return "grants";
  return q.open_domain && q.open_domain !== "overview" ? q.open_domain : "overview";
}

function drawQuestion(data, domain) {
  const q = data.question;
  if (!q) return;
  const asked = document.getElementById("asked");
  const canTake = document.getElementById("can-take");
  const headline = document.getElementById("headline");
  const rule = document.getElementById("rule");
  if (asked && q.asked) asked.textContent = q.asked;
  if (canTake) canTake.textContent = q.can_take || "";
  if (headline) headline.textContent = q.headline || "";
  if (rule) rule.textContent = q.rule || "";
  const overview = domain === "overview";
  const chapter = chapterOf(q, domain);
  const answer = document.getElementById("answer");
  const scope = document.getElementById("scope");
  const host = document.getElementById("verdict");
  const evidence = document.getElementById("evidence");
  const explore = document.getElementById("explore-label");
  if (evidence) evidence.classList.toggle("is-hidden", overview);
  if (explore) explore.classList.toggle("is-hidden", !overview);
  if (answer) answer.textContent = chapter.answer || "";
  if (scope) scope.textContent = chapter.scope || "";
  drawDomains(q, domain);
  drawGlossary(chapter);
  drawLayers(chapter);
  document.getElementById("chapter-crime")?.classList.toggle("is-hidden", domain !== "crime");
  document.getElementById("chapter-money")?.classList.toggle("is-hidden", domain !== "money");
  document.getElementById("chapter-work")?.classList.toggle("is-hidden", domain !== "work");
  document.getElementById("chapter-benefits")?.classList.toggle("is-hidden", domain !== "benefits");
  document.getElementById("chapter-schools")?.classList.toggle("is-hidden", domain !== "schools");
  document.getElementById("chapter-cohesion")?.classList.toggle("is-hidden", domain !== "cohesion");
  document.getElementById("chapter-housing")?.classList.toggle("is-hidden", domain !== "housing");
  document.getElementById("chapter-grants")?.classList.toggle("is-hidden", domain !== "grants");
  document.getElementById("brief")?.classList.toggle("is-hidden", !overview);
  document.getElementById("asked-fold")?.classList.toggle("is-hidden", !overview);
  if (!host) return;
  host.innerHTML = "";
  host.className = "verdict";
  if (overview || !(chapter.claims || []).length) return;
  const intro = document.createElement("h2");
  intro.textContent = "What people say, and what the files show";
  host.appendChild(intro);
  const table = document.createElement("table");
  table.className = "match";
  table.innerHTML = `<tr><th>What people say</th><th>What the files show</th><th>Does this hold?</th></tr>`;
  let lastGroup = null;
  (chapter.claims || []).forEach((claim) => {
    if (claim.group && claim.group !== lastGroup) {
      lastGroup = claim.group;
      const head = document.createElement("tr");
      head.className = "group";
      head.innerHTML = `<th colspan="3">${claim.group}</th>`;
      table.appendChild(head);
    }
    const tr = document.createElement("tr");
    const tone = claim.tone || "info";
    const nest = claim.nest || 0;
    if (nest) tr.classList.add(`nest-${nest}`);
    tr.innerHTML = `<td>${claim.claim}</td>
      <td>${claim.finding}</td>
      <td class="degree degree-${tone}">${claim.degree}</td>`;
    table.appendChild(tr);
  });
  host.appendChild(table);
}

function drawDomains(q, domain) {
  const host = document.getElementById("domains");
  if (!host) return;
  host.innerHTML = "";
  (q.domains || []).forEach((item) => {
    if (item.status === "open") {
      const a = document.createElement("a");
      a.href = item.href || (item.id === "money" ? "#public-money-spend" : "#crime-overall");
      a.className = item.id === domain ? "on" : "";
      a.textContent = item.label;
      host.appendChild(a);
    } else {
      const span = document.createElement("span");
      span.className = "soon";
      span.textContent = item.label;
      span.title = "Not this chapter";
      host.appendChild(span);
    }
  });
}

function drawBrief(q) {
  const host = document.getElementById("brief");
  const brief = q && q.brief;
  if (!host || !brief) return;
  host.innerHTML = "";
  if (brief.title) {
    const h2 = document.createElement("h2");
    h2.textContent = brief.title;
    host.appendChild(h2);
  }
  const beats = brief.items || brief.beats || [];
  if (beats.length) {
    const list = document.createElement("ol");
    beats.forEach((item) => {
      const a = document.createElement("a");
      a.href = item.href || `#${item.id}`;
      const call = document.createElement("strong");
      call.className = "call degree-" + (item.tone || "info");
      call.textContent = item.call || item.label;
      const body = document.createElement("span");
      const name = document.createElement("span");
      name.className = "name";
      name.textContent = item.label || item.name || "";
      const line = document.createElement("span");
      line.className = "line";
      line.textContent = item.text || item.line || "";
      if (item.call) body.appendChild(name);
      body.appendChild(line);
      a.appendChild(call);
      a.appendChild(body);
      const li = document.createElement("li");
      li.appendChild(a);
      list.appendChild(li);
    });
    host.appendChild(list);
  }
  if (brief.missing) {
    const missing = document.createElement("p");
    missing.className = "missing";
    missing.textContent = brief.missing;
    host.appendChild(missing);
  }
}

function foldMethodCharts() {
  document.querySelectorAll(".chapter > section").forEach((section) => {
    const heads = [...section.querySelectorAll(":scope > h3")];
    const start = heads.find((h) => h.textContent.trim() === "The years, as a grid");
    if (!start) return;
    const end = heads.find((h) => h.textContent.trim() === "What the long runs are doing");
    const nodes = [];
    let node = start;
    while (node && node !== end) {
      const next = node.nextElementSibling;
      nodes.push(node);
      node = next;
    }
    if (!nodes.length) return;
    const details = document.createElement("details");
    details.className = "method";
    const summary = document.createElement("summary");
    summary.textContent = "Year-by-year colour grid and matching scores";
    details.appendChild(summary);
    start.parentNode.insertBefore(details, start);
    nodes.forEach((n) => details.appendChild(n));
  });
}

function drawGlossary(q) {
  const host = document.getElementById("glossary");
  if (!host) return;
  host.innerHTML = "";
  (q.glossary || []).forEach((item) => {
    const dt = document.createElement("dt");
    dt.textContent = item.term;
    const dd = document.createElement("dd");
    dd.textContent = item.text;
    host.appendChild(dt);
    host.appendChild(dd);
  });
}

function drawLayers(q) {
  const host = document.getElementById("layers");
  if (!host) return;
  host.innerHTML = "";
  (q.layers || []).forEach((layer) => {
    const a = document.createElement("a");
    a.href = layer.href;
    a.textContent = layer.label;
    host.appendChild(a);
  });
}

function drawHeatmap(data, hostId, rowIds, readoutId) {
  const host = document.getElementById(hostId);
  const readout = document.getElementById(readoutId);
  if (!host) return;
  const years = data.alignment.overlap_years;
  const rows = (rowIds || []).map((id) => series(data, id)).filter(Boolean);
  const table = document.createElement("table");
  table.className = "heat";
  const head = document.createElement("tr");
  head.innerHTML = `<th class="row"></th>` + years.map((y) => `<th>${y.slice(2)}</th>`).join("");
  table.appendChild(head);
  rows.forEach((row) => {
    const tr = document.createElement("tr");
    const name = document.createElement("td");
    name.className = "row";
    name.textContent = row.short;
    tr.appendChild(name);
    years.forEach((year, i) => {
      const td = document.createElement("td");
      td.className = "cell";
      const z = row.z_score[i];
      td.style.background = zColor(z);
      td.addEventListener("mouseenter", () => {
        if (!readout) return;
        readout.textContent =
          `${year} · ${row.short}: ${fmtValue(row, i)}  ·  z = ${z == null ? "—" : z}`;
      });
      tr.appendChild(td);
    });
    table.appendChild(tr);
  });
  host.innerHTML = "";
  host.appendChild(table);
}

function drawBars(container, years, values) {
  container.innerHTML = "";
  const nums = values.filter((v) => v != null);
  if (!nums.length) return;
  const w = container.clientWidth || 480;
  const h = 72;
  const pad = { l: 4, r: 4, t: 6, b: 14 };
  const svg = el("svg", { viewBox: `0 0 ${w} ${h}`, width: "100%", height: String(h) }, container);
  const lim = Math.max(...nums.map(Math.abs), 1);
  const x = (i) => pad.l + (i / years.length) * (w - pad.l - pad.r);
  const bw = (w - pad.l - pad.r) / years.length - 1;
  const zero = pad.t + (h - pad.t - pad.b) / 2;
  const y = (v) => zero - (v / lim) * (h - pad.t - pad.b) / 2;
  el("line", { x1: pad.l, x2: w - pad.r, y1: zero, y2: zero, stroke: "#d4cfc4" }, svg);
  values.forEach((v, i) => {
    if (v == null) return;
    const y1 = y(v);
    el("rect", {
      x: x(i),
      y: Math.min(zero, y1),
      width: Math.max(bw, 1),
      height: Math.max(Math.abs(y1 - zero), 1),
      fill: v >= 0 ? "#7a4a1f" : "#1e3a5f",
    }, svg);
  });
  years.forEach((year, i) => {
    if (i % 3) return;
    el("text", {
      x: x(i) + bw / 2,
      y: h - 2,
      fill: "#5c574e",
      "font-size": "9",
      "text-anchor": "middle",
      "font-family": "Helvetica Neue, sans-serif",
    }, svg).textContent = year.slice(2);
  });
}

function drawChanges(data, hostId, rowIds) {
  const years = data.alignment.overlap_years;
  const host = document.getElementById(hostId);
  if (!host) return;
  host.innerHTML = "";
  (rowIds || []).map((id) => series(data, id)).filter(Boolean).forEach((row) => {
    const wrap = document.createElement("div");
    wrap.className = "mini";
    const title = document.createElement("h3");
    title.textContent = row.short;
    const chart = document.createElement("div");
    chart.className = "chart";
    wrap.appendChild(title);
    wrap.appendChild(chart);
    host.appendChild(wrap);
    drawBars(chart, years, row.pct_change);
  });
}

function drawMatrix(data, hostId, chartId, chapter) {
  const host = document.getElementById(hostId);
  if (!host) return;
  const pairs = (data.association.pairs || []).filter((p) => (p.chapter || "crime") === chapter);
  const table = document.createElement("table");
  table.className = "match";
  table.innerHTML = `<tr><th>Pair</th><th class="num">Changes match</th><th class="num">Rank match</th><th class="num">Same way</th></tr>`;
  pairs.forEach((pair) => {
    const tr = document.createElement("tr");
    tr.innerHTML = `<td>${pair.title}</td>
      <td class="num">${pair.yoy_r ?? "—"}</td>
      <td class="num">${pair.spearman_yoy ?? "—"}</td>
      <td class="num">${pair.same_direction == null ? "—" : Math.round(pair.same_direction * 100) + "%"}</td>`;
    table.appendChild(tr);
  });
  host.innerHTML = "";
  host.appendChild(table);
  drawMatchBars(data, chartId, chapter);
}

function pairLabel(pair) {
  return ({
    crime_vs_migration: "Crime × net migration",
    violence_vs_migration: "Violence × net migration",
    theft_vs_migration: "Theft × net migration",
    sexual_vs_migration: "Sexual offences × net migration",
    csew_vs_migration: "Adult sexual assault × net migration",
    csa_vs_migration: "CSA × net migration",
    csa_vs_sex_prison: "CSA × sex-offence prisoners",
    migration_vs_fno: "Migration × non-British prisoners",
    prison_vs_sex_prison: "All prisoners × sex-offence prisoners",
    csa_vs_cin: "Police CSA × social-care CSA",
    csa_vs_cin_cse: "Police CSA × social-care CSE",
    csa_vs_cpp: "Police CSA × child protection",
    csa_vs_csew: "Police CSA × adult sexual assault",
    migration_vs_visas: "Migration × legal visas",
    migration_vs_detections: "Migration × detections",
    asylum_vs_migration: "Support × net migration",
    asylum_vs_detections: "Support × detections",
    uk_jobs_vs_migration: "UK payroll jobs × net migration",
    nonuk_jobs_vs_migration: "Non-UK payroll jobs × net migration",
    wages_vs_migration: "Real pay × net migration",
    work_visas_vs_migration: "Work visas × net migration",
    study_vs_migration: "Study visas × net migration",
    family_vs_migration: "Family visas × net migration",
    uc_cta_vs_migration: "UC CTA × net migration",
    uc_other_vs_migration: "UC other status × net migration",
    dwp_bill_vs_migration: "Benefit spend × net migration",
    uc_spend_vs_migration: "UC spend × net migration",
    eal_share_vs_migration: "EAL × net migration",
    excess_vs_migration: "School excess × net migration",
    belonging_vs_migration: "Belonging × net migration",
    get_along_vs_migration: "Backgrounds × net migration",
    trust_vs_migration: "Trust × net migration",
    ta_vs_migration: "Temporary accommodation × net migration",
    duty_vs_migration: "Homelessness duties × net migration",
    lets_other_vs_migration: "Rest-of-world new lets × net migration",
    lets_other_share_vs_migration: "Rest-of-world share of new lets × net migration",
    wait_vs_migration: "Waiting lists × net migration",
    rent_vs_migration: "Private rents × net migration",
    tnl_refugee_vs_migration: "Refugee-named grants × net migration",
    tnl_total_vs_migration: "Community Fund × net migration",
    returns_vs_detections: "Returns × detected illegal entry",
    returns_vs_migration: "Returns × net migration",
    detention_vs_detections: "Detention stock × detections",
  })[pair.id] || pair.title;
}

function drawMatchBars(data, chartId, chapter) {
  const container = document.getElementById(chartId || "matrix-chart");
  if (!container) return;
  container.innerHTML = "";
  const pairs = (data.association.pairs || []).filter(
    (p) => p.yoy_r != null && (p.chapter || "crime") === (chapter || "crime")
  );
  if (!pairs.length) return;
  const w = container.clientWidth || 640;
  const rowH = 32;
  const pad = { l: 272, r: 40, t: 8, b: 18 };
  const h = pad.t + pad.b + pairs.length * rowH;
  container.style.height = `${h}px`;
  const svg = el("svg", { viewBox: `0 0 ${w} ${h}`, width: "100%", height: String(h) }, container);
  const zero = pad.l + (w - pad.l - pad.r) / 2;
  const x = (r) => zero + r * ((w - pad.l - pad.r) / 2);
  el("line", { x1: zero, x2: zero, y1: pad.t, y2: h - pad.b, stroke: "#d4cfc4" }, svg);
  el("text", {
    x: x(-1), y: h - 4, fill: "#5c574e", "font-size": "10",
    "font-family": "Helvetica Neue, sans-serif",
  }, svg).textContent = "−1 opposite";
  el("text", {
    x: x(1), y: h - 4, fill: "#5c574e", "font-size": "10",
    "text-anchor": "end", "font-family": "Helvetica Neue, sans-serif",
  }, svg).textContent = "+1 together";
  pairs.forEach((pair, i) => {
    const mid = pad.t + i * rowH + rowH / 2;
    el("text", {
      x: pad.l - 8, y: mid + 4, fill: "#161616", "font-size": "11",
      "text-anchor": "end", "font-family": "Helvetica Neue, sans-serif",
    }, svg).textContent = pairLabel(pair);
    const r = pair.yoy_r;
    el("rect", {
      x: Math.min(zero, x(r)),
      y: mid - 7,
      width: Math.max(Math.abs(x(r) - zero), 1),
      height: 14,
      fill: r >= 0 ? "#7a4a1f" : "#1e3a5f",
    }, svg);
    el("text", {
      x: r >= 0 ? x(r) + 4 : x(r) - 4,
      y: mid + 4,
      fill: "#5c574e",
      "font-size": "11",
      "text-anchor": r >= 0 ? "start" : "end",
      "font-family": "Helvetica Neue, sans-serif",
    }, svg).textContent = String(r);
  });
}

function polylineSegments(values, x, y) {
  const segs = [];
  let cur = [];
  values.forEach((v, i) => {
    if (v == null) {
      if (cur.length) segs.push(cur);
      cur = [];
    } else {
      cur.push(`${x(i)},${y(v)}`);
    }
  });
  if (cur.length) segs.push(cur);
  return segs;
}

function niceMax(v) {
  if (v <= 0) return 1;
  const exp = 10 ** Math.floor(Math.log10(v));
  return Math.ceil(v / exp) * exp;
}

function drawLine(container, years, values, color, opts) {
  container.innerHTML = "";
  const nums = values.filter((v) => v != null);
  if (!nums.length) return;
  const w = container.clientWidth || 640;
  const h = (opts && opts.height) || 220;
  const pad = { l: opts && opts.padL != null ? opts.padL : 58, r: 12, t: 12, b: 28 };
  const svg = el("svg", { viewBox: `0 0 ${w} ${h}`, width: "100%", height: String(h) }, container);
  const max = opts && opts.max != null ? opts.max : niceMax(Math.max(...nums));
  const min = opts && opts.min != null ? opts.min : Math.min(0, Math.min(...nums));
  const x = (i) => pad.l + (i / (years.length - 1)) * (w - pad.l - pad.r);
  const y = (v) => pad.t + (1 - (v - min) / (max - min || 1)) * (h - pad.t - pad.b);
  el("line", { x1: pad.l, x2: pad.l, y1: pad.t, y2: h - pad.b, stroke: "#d4cfc4" }, svg);
  el("line", { x1: pad.l, x2: w - pad.r, y1: h - pad.b, y2: h - pad.b, stroke: "#d4cfc4" }, svg);
  if (opts && opts.baseline != null) {
    el("line", {
      x1: pad.l, x2: w - pad.r, y1: y(opts.baseline), y2: y(opts.baseline),
      stroke: "#d4cfc4", "stroke-dasharray": "3 3",
    }, svg);
  }
  el("text", { x: 4, y: y(max) + 4, fill: "#5c574e", "font-size": "11", "font-family": "Helvetica Neue, sans-serif" }, svg).textContent = fmt(max);
  years.forEach((year, i) => {
    if (i % 2) return;
    el("text", { x: x(i), y: h - 8, fill: "#5c574e", "font-size": "11", "text-anchor": "middle", "font-family": "Helvetica Neue, sans-serif" }, svg).textContent = year;
  });
  polylineSegments(values, x, y).forEach((pts) => {
    if (pts.length === 1) {
      const [cx, cy] = pts[0].split(",");
      el("circle", { cx, cy, r: "2.5", fill: color }, svg);
    } else {
      el("polyline", { fill: "none", stroke: color, "stroke-width": "2", points: pts.join(" ") }, svg);
    }
  });
}

function fmtAmount(unit, n) {
  if (n == null || Number.isNaN(n)) return "—";
  if ((unit || "").startsWith("percent")) return `${fmt(n)}%`;
  if (unit === "gbp_million") return `£${fmt(n)}m`;
  if (unit === "gbp" || unit === "gbp_week" || unit === "gbp_month") return `£${fmt(n)}`;
  return fmt(n);
}

function signedPct(n) {
  if (n == null || Number.isNaN(n)) return "—";
  const rounded = Math.abs(n) >= 10 ? Math.round(n) : n;
  return `${n > 0 ? "+" : ""}${rounded}%`;
}

function drawPatterns(data, hostId, layer) {
  const host = document.getElementById(hostId);
  if (!host) return;
  host.innerHTML = "";
  const years = data.alignment.overlap_years;
  const patterns = (data.patterns || []).filter((p) => !layer || p.layer === layer);
  patterns.forEach((pattern) => {
    const wrap = document.createElement("div");
    wrap.className = "pattern";
    const title = document.createElement("h3");
    title.textContent = pattern.title;
    const why = document.createElement("p");
    why.className = "lead tight";
    why.textContent = pattern.why;
    const grid = document.createElement("div");
    grid.className = "pattern-grid";
    wrap.appendChild(title);
    wrap.appendChild(why);
    wrap.appendChild(grid);
    host.appendChild(wrap);
    const nums = pattern.rows.flatMap((row) => row.index.filter((v) => v != null));
    const max = niceMax(Math.max(...nums, 100));
    const min = Math.min(0, Math.min(...nums, 100));
    pattern.rows.forEach((row) => {
      const cell = document.createElement("div");
      cell.className = "mini";
      const name = document.createElement("h3");
      name.textContent = row.short;
      const start = fmtAmount(row.unit, row.start);
      const end = fmtAmount(row.unit, row.end);
      const delta = document.createElement("p");
      delta.className = "delta";
      delta.textContent = `${pattern.index_year} = 100 · ${start} → ${end} (${signedPct(row.change_pct)})`;
      const chart = document.createElement("div");
      chart.className = "chart";
      cell.appendChild(name);
      cell.appendChild(delta);
      cell.appendChild(chart);
      grid.appendChild(cell);
      const color = row.change_pct < 0 ? "#1e3a5f" : "#7a4a1f";
      drawLine(chart, years, row.index, color, { height: 96, padL: 36, min, max, baseline: 100 });
    });
  });
}

function drawPlaces(data, layerId) {
  const layer = (data.places || {})[layerId];
  const host = document.getElementById(`places-${layerId}`);
  const note = document.getElementById(`places-${layerId}-note`);
  const assocEl = document.getElementById(`places-${layerId}-assoc`);
  if (!host || !layer || !layer.areas) {
    if (host) host.innerHTML = "";
    return;
  }
  if (note) note.textContent = `${data.places.year} · ${layer.note}`;
  if (assocEl && layer.association) {
    const a = layer.association;
    const hi = a.highest_rate || {};
    const ab = a.highest_abroad || {};
    assocEl.textContent =
      `${a.plain ? a.plain + " " : ""}${a.n} forces (City of London omitted). ` +
      `The ten highest-rate forces and the ten highest born-abroad forces overlap in ${a.top10_overlap && a.top10_overlap.length ? a.top10_overlap.join(", ") : "no force"}. ` +
      `${hi.name} ${hi.rate_per_10k} per 10,000 and ${hi.pct_born_outside_uk_2021}% born abroad. ` +
      `${ab.name} ${ab.pct_born_outside_uk_2021}% born abroad and ${ab.rate_per_10k} per 10,000. ` +
      (a.note || "");
  }
  const table = document.createElement("table");
  table.className = "match";
  table.innerHTML = `<tr><th>Police force</th><th class="num">Recorded</th><th class="num">Population</th><th class="num">Per 10,000</th><th class="num">Born outside UK, 2021</th></tr>`;
  layer.areas.forEach((area) => {
    const tr = document.createElement("tr");
    tr.innerHTML = `<td>${area.pfa_name}</td>
      <td class="num">${fmt(area.offences)}</td>
      <td class="num">${fmt(area.population)}</td>
      <td class="num">${area.rate_per_10k}</td>
      <td class="num">${area.pct_born_outside_uk_2021 == null ? "—" : area.pct_born_outside_uk_2021 + "%"}</td>`;
    table.appendChild(tr);
  });
  host.innerHTML = "";
  host.appendChild(table);
  drawForceBars(layer, data.places.year, layerId);
}

function drawForceBars(layer, year, layerId) {
  const container = document.getElementById(`places-${layerId}-chart`);
  const readout = document.getElementById(`places-${layerId}-readout`);
  if (!container) return;
  container.innerHTML = "";
  const areas = (layer.areas || []).filter((a) => a.pfa_name !== "London, City of");
  if (!areas.length) return;
  const w = container.clientWidth || 640;
  const rowH = 18;
  const pad = { l: 128, r: 96, t: 22, b: 6 };
  const h = pad.t + pad.b + areas.length * rowH;
  container.style.height = `${h}px`;
  const svg = el("svg", { viewBox: `0 0 ${w} ${h}`, width: "100%", height: String(h) }, container);
  const max = Math.max(...areas.map((a) => a.rate_per_10k));
  const barRight = w - pad.r;
  const x = (v) => pad.l + (v / max) * (barRight - pad.l);
  const rateX = w - 52;
  const pctX = w - 4;
  el("text", {
    x: rateX, y: 12, fill: "#7a4a1f", "font-size": "9", "text-anchor": "end",
    "font-family": "Helvetica Neue, sans-serif",
  }, svg).textContent = "per 10k";
  el("text", {
    x: pctX, y: 12, fill: "#1e3a5f", "font-size": "9", "text-anchor": "end",
    "font-family": "Helvetica Neue, sans-serif",
  }, svg).textContent = "% abroad";
  areas.forEach((area, i) => {
    const y = pad.t + i * rowH;
    const barW = Math.max(x(area.rate_per_10k) - pad.l, 1);
    const pct = area.pct_born_outside_uk_2021;
    el("text", {
      x: pad.l - 6, y: y + 13, fill: "#161616", "font-size": "10",
      "text-anchor": "end", "font-family": "Helvetica Neue, sans-serif",
    }, svg).textContent = area.pfa_name;
    el("rect", {
      x: pad.l, y: y + 4, width: barW, height: 11, fill: "#7a4a1f",
    }, svg);
    el("text", {
      x: rateX, y: y + 13, fill: "#7a4a1f", "font-size": "10",
      "text-anchor": "end", "font-family": "Helvetica Neue, sans-serif",
    }, svg).textContent = String(area.rate_per_10k);
    el("text", {
      x: pctX, y: y + 13, fill: "#1e3a5f", "font-size": "10",
      "font-weight": "600", "text-anchor": "end", "font-family": "Helvetica Neue, sans-serif",
    }, svg).textContent = pct == null ? "—" : `${pct}%`;
    const hit = el("rect", {
      x: 0, y: y, width: w, height: rowH, fill: "transparent",
    }, svg);
    hit.style.cursor = "default";
    hit.addEventListener("mouseenter", () => {
      if (!readout) return;
      readout.textContent =
        `${year} · ${area.pfa_name}: ${fmt(area.offences)} recorded, ${fmt(area.population)} people (${area.rate_per_10k} per 10,000). ` +
        (pct == null ? "No Census birthplace figure." : `${pct}% of usual residents were born outside the UK on Census Day 2021.`);
    });
  });
}

function drawLocal(data, localKey, prefix) {
  prefix = prefix || localKey;
  const layer = ((data.places || {}).local || {})[localKey];
  const host = document.getElementById(`places-${prefix}`);
  const note = document.getElementById(`places-${prefix}-note`);
  const assocEl = document.getElementById(`places-${prefix}-assoc`);
  if (!host || !layer || !layer.areas) {
    if (host) host.innerHTML = "";
    return;
  }
  const year = layer.year || data.places.year;
  if (note) note.textContent = `${year} · ${layer.grain || ""} · ${layer.note || ""}`;
  if (assocEl && layer.association) {
    const a = layer.association;
    const hi = a.highest_rate || {};
    const ab = a.highest_abroad || {};
    const unit = layer.y_label || "";
    const qty = (v) => {
      if (v == null) return "—";
      if (unit.startsWith("£")) {
        const rest = unit.slice(1).trim();
        const n = fmt(v);
        return rest ? `£${n} ${rest}` : `£${n}`;
      }
      return String(v);
    };
    const hiY = hi.y != null ? hi.y : hi.rate_per_10k;
    const abY = ab.y != null ? ab.y : ab.rate_per_10k;
    assocEl.textContent =
      `${a.plain ? a.plain + " " : ""}${a.n} ${layer.grain || "places"} (tiny populations omitted). ` +
      `The ten highest and the ten highest born-abroad overlap in ${a.top10_overlap && a.top10_overlap.length ? a.top10_overlap.join(", ") : "no place"}. ` +
      `${hi.name} ${qty(hiY)} and ${hi.pct_born_outside_uk_2021}% born abroad. ` +
      `${ab.name} ${ab.pct_born_outside_uk_2021}% born abroad and ${qty(abY)}. ` +
      (a.note || "");
  }
  const cols = layer.columns || [
    { key: "name", label: "Place" },
    { key: "y", label: layer.y_label || "Value" },
    { key: "pct_born_outside_uk_2021", label: "Born outside UK, 2021" },
  ];
  const table = document.createElement("table");
  table.className = "match";
  table.innerHTML = `<tr>${cols.map((c) => `<th${c.key === "name" ? "" : " class=\"num\""}>${c.label}</th>`).join("")}</tr>`;
  layer.areas.forEach((area) => {
    const tr = document.createElement("tr");
    tr.innerHTML = cols.map((c) => {
      const raw = area[c.key];
      let text = raw == null ? "—" : raw;
      if (c.key === "pct_born_outside_uk_2021" && raw != null) text = `${raw}%`;
      else if (c.key === "y" && layer.y_label && layer.y_label.includes("%") && raw != null) text = String(raw);
      else if (c.key === "y" && layer.y_label && layer.y_label.startsWith("£") && raw != null) text = fmt(raw);
      else if (c.key === "n" || c.key === "population" || c.key === "pounds") text = fmt(raw);
      const cls = c.key === "name" ? "" : " class=\"num\"";
      return `<td${cls}>${text}</td>`;
    }).join("");
    table.appendChild(tr);
  });
  host.innerHTML = "";
  host.appendChild(table);
  drawScatter(layer, year, prefix);
}

function drawScatter(layer, year, prefix) {
  const container = document.getElementById(`places-${prefix}-chart`);
  const readout = document.getElementById(`places-${prefix}-readout`);
  if (!container) return;
  container.innerHTML = "";
  const areas = (layer.areas || []).filter((a) => a.pct_born_outside_uk_2021 != null && a.y != null);
  if (!areas.length) return;
  const w = container.clientWidth || 640;
  const h = 420;
  container.style.height = `${h}px`;
  const pad = { l: 52, r: 16, t: 16, b: 44 };
  const xs = areas.map((a) => a.pct_born_outside_uk_2021);
  const ys = areas.map((a) => a.y);
  const xMin = 0;
  const xMax = Math.max(...xs) * 1.08 || 1;
  const yMin = Math.min(0, Math.min(...ys));
  const yMax = Math.max(...ys) * 1.08 || 1;
  const x = (v) => pad.l + ((v - xMin) / (xMax - xMin)) * (w - pad.l - pad.r);
  const y = (v) => pad.t + (1 - (v - yMin) / (yMax - yMin)) * (h - pad.t - pad.b);
  const svg = el("svg", { viewBox: `0 0 ${w} ${h}`, width: "100%", height: String(h) }, container);
  el("line", { x1: pad.l, y1: h - pad.b, x2: w - pad.r, y2: h - pad.b, stroke: "#cfc6b8" }, svg);
  el("line", { x1: pad.l, y1: pad.t, x2: pad.l, y2: h - pad.b, stroke: "#cfc6b8" }, svg);
  el("text", {
    x: pad.l + (w - pad.l - pad.r) / 2, y: h - 10, fill: "#5c574f", "font-size": "11",
    "text-anchor": "middle", "font-family": "Helvetica Neue, sans-serif",
  }, svg).textContent = layer.x_label || "% born outside the UK, 2021";
  const yLabel = el("text", {
    x: 14, y: pad.t + (h - pad.t - pad.b) / 2, fill: "#5c574f", "font-size": "11",
    "text-anchor": "middle", "font-family": "Helvetica Neue, sans-serif",
    transform: `rotate(-90 14 ${pad.t + (h - pad.t - pad.b) / 2})`,
  }, svg);
  yLabel.textContent = layer.y_label || "";
  const labelled = new Set();
  const byY = [...areas].sort((a, b) => b.y - a.y);
  const byX = [...areas].sort((a, b) => b.pct_born_outside_uk_2021 - a.pct_born_outside_uk_2021);
  [byY[0], byY[1], byX[0], byX[1]].forEach((a) => { if (a) labelled.add(a.name); });
  areas.forEach((area) => {
    const cx = x(area.pct_born_outside_uk_2021);
    const cy = y(area.y);
    el("circle", { cx, cy, r: 4, fill: "#7a4a1f", "fill-opacity": "0.7" }, svg);
    if (labelled.has(area.name)) {
      el("text", {
        x: cx + 6, y: cy - 6, fill: "#161616", "font-size": "10",
        "font-family": "Helvetica Neue, sans-serif",
      }, svg).textContent = area.name;
    }
    const hit = el("circle", { cx, cy, r: 8, fill: "transparent" }, svg);
    hit.style.cursor = "default";
    hit.addEventListener("mouseenter", () => {
      if (!readout) return;
      const pct = area.pct_born_outside_uk_2021;
      readout.textContent =
        `${year} · ${area.name}: ${layer.y_label} ${fmt(area.y)}` +
        (area.n != null ? `; count ${fmt(area.n)}` : "") +
        `. ${pct}% of usual residents were born outside the UK on Census Day 2021.`;
    });
  });
}

function drawAsylumPackage(data) {
  const host = document.getElementById("asylum-package");
  const note = document.getElementById("asylum-package-note");
  const snap = data.snapshots && data.snapshots.asylum_support;
  if (!host || !snap) return;
  if (note) note.textContent = snap.note || "";
  const total = snap.supported;
  const otherHoused = (snap.housed || 0) - (snap.dispersal || 0) - (snap.hotels || 0);
  const rows = [
    ["Dispersal housing", snap.dispersal],
    ["Contingency hotels", snap.hotels],
    ["Other Home Office housing", otherHoused > 0 ? otherHoused : null],
    ["Subsistence only (cash, no Home Office house)", snap.subsistence],
  ].filter(([, n]) => n != null);
  const table = document.createElement("table");
  table.className = "match";
  table.innerHTML = `<tr><th>How support was given, ${snap.period_label || ""}</th><th class="num">People</th><th class="num">Share</th></tr>`;
  rows.forEach(([label, n]) => {
    const tr = document.createElement("tr");
    const share = total ? `${Math.round((1000 * n) / total) / 10}%` : "—";
    tr.innerHTML = `<td>${label}</td>
      <td class="num">${fmt(n)}</td>
      <td class="num">${share}</td>`;
    table.appendChild(tr);
  });
  const rates = snap.rates || {};
  if (rates.self_catered_gbp_pw != null) {
    const cap = document.createElement("p");
    cap.className = "lead tight";
    cap.textContent =
      `Weekly cash (GOV.UK as at ${rates.as_at || "current"}): £${rates.self_catered_gbp_pw} a person if self-catered, ` +
      `£${rates.meals_provided_gbp_pw} if meals are provided. A policy rate, not a 31 March observation. ` +
      `Gas, electricity and water in provided housing sit inside the contract, not this table.`;
    host.innerHTML = "";
    host.appendChild(table);
    host.appendChild(cap);
    return;
  }
  host.innerHTML = "";
  host.appendChild(table);
}

function drawUcWork(data) {
  const host = document.getElementById("uc-work");
  const note = document.getElementById("uc-work-note");
  const snap = data.snapshots && data.snapshots.uc_employment;
  if (!host || !snap) return;
  if (note) note.textContent = snap.note || "";
  const groups = [
    ["CTA — UK, Ireland, right of abode", snap.cta],
    ["Other recorded status", snap.not_cta],
    ["Refugee", snap.refugee],
    ["EU Settlement Scheme", snap.euss],
  ].filter(([, row]) => row);
  const table = document.createElement("table");
  table.className = "match";
  table.innerHTML = `<tr><th>Group</th><th class="num">In work</th><th class="num">Not in work</th><th class="num">Share in work</th></tr>`;
  groups.forEach(([label, row]) => {
    const tr = document.createElement("tr");
    tr.innerHTML = `<td>${label}</td>
      <td class="num">${fmt(row.in_work)}</td>
      <td class="num">${fmt(row.out_of_work)}</td>
      <td class="num">${row.in_work_share == null ? "—" : row.in_work_share + "%"}</td>`;
    table.appendChild(tr);
  });
  host.innerHTML = "";
  host.appendChild(table);
}

function drawBirthMix(data) {
  const host = document.getElementById("overcrowd-birth");
  const note = document.getElementById("overcrowd-birth-note");
  const snap = data.snapshots && data.snapshots.overcrowd_birth;
  if (!host || !snap) return;
  if (note) note.textContent = snap.note || "";
  const table = document.createElement("table");
  table.className = "match";
  table.innerHTML = `<tr><th>Household members</th><th class="num">Overcrowded</th><th class="num">Households</th><th class="num">Share overcrowded</th></tr>`;
  (snap.groups || []).forEach((row) => {
    const tr = document.createElement("tr");
    tr.innerHTML = `<td>${row.label}</td>
      <td class="num">${fmt(row.overcrowded)}</td>
      <td class="num">${fmt(row.households)}</td>
      <td class="num">${row.share == null ? "—" : row.share + "%"}</td>`;
    table.appendChild(tr);
  });
  host.innerHTML = "";
  host.appendChild(table);
}

async function main() {
  const data = await fetch("data/aligned.json").then((r) => r.json());
  const years = data.alignment.overlap_years;
  const crimeRows = data.system.row_ids;
  const moneyRows = data.system.money_row_ids || [];
  const workRows = data.system.work_row_ids || [];
  const benefitsRows = data.system.benefits_row_ids || [];
  const schoolsRows = data.system.schools_row_ids || [];
  const cohesionRows = data.system.cohesion_row_ids || [];
  const housingRows = data.system.housing_row_ids || [];
  const grantsRows = data.system.grants_row_ids || [];

  function showDomain() {
    drawQuestion(data, domainFromHash(data.question || {}));
  }

  foldMethodCharts();
  drawBrief(data.question || {});
  showDomain();
  window.addEventListener("hashchange", showDomain);

  drawHeatmap(data, "heatmap", crimeRows, "readout");
  drawHeatmap(data, "heatmap-money", moneyRows, "readout-money");
  drawHeatmap(data, "heatmap-work", workRows, "readout-work");
  drawHeatmap(data, "heatmap-benefits", benefitsRows, "readout-benefits");
  drawHeatmap(data, "heatmap-schools", schoolsRows, "readout-schools");
  drawHeatmap(data, "heatmap-cohesion", cohesionRows, "readout-cohesion");
  drawHeatmap(data, "heatmap-housing", housingRows, "readout-housing");
  drawHeatmap(data, "heatmap-grants", grantsRows, "readout-grants");
  drawChanges(data, "changes", crimeRows);
  drawChanges(data, "changes-money", moneyRows);
  drawChanges(data, "changes-work", workRows);
  drawChanges(data, "changes-benefits", benefitsRows);
  drawChanges(data, "changes-schools", schoolsRows);
  drawChanges(data, "changes-cohesion", cohesionRows);
  drawChanges(data, "changes-housing", housingRows);
  drawChanges(data, "changes-grants", grantsRows);
  drawMatrix(data, "matrix", "matrix-chart", "crime");
  drawMatrix(data, "matrix-money", "matrix-chart-money", "money");
  drawMatrix(data, "matrix-work", "matrix-chart-work", "work");
  drawMatrix(data, "matrix-benefits", "matrix-chart-benefits", "benefits");
  drawMatrix(data, "matrix-schools", "matrix-chart-schools", "schools");
  drawMatrix(data, "matrix-cohesion", "matrix-chart-cohesion", "cohesion");
  drawMatrix(data, "matrix-housing", "matrix-chart-housing", "housing");
  drawMatrix(data, "matrix-grants", "matrix-chart-grants", "grants");
  drawPatterns(data, "patterns-overall", "overall");
  drawPatterns(data, "patterns-sexual", "sexual");
  drawPatterns(data, "patterns-csa", "csa");
  drawPatterns(data, "patterns-spend", "spend");
  drawPatterns(data, "patterns-housing", "housing");
  drawPatterns(data, "patterns-claims", "claims");
  drawPatterns(data, "patterns-returns", "returns");
  drawPatterns(data, "patterns-fno", "fno");
  drawPatterns(data, "patterns-detention", "detention");
  drawPatterns(data, "patterns-caseload", "caseload");
  drawPatterns(data, "patterns-bill", "bill");
  drawPatterns(data, "patterns-jobs", "jobs");
  drawPatterns(data, "patterns-wages", "wages");
  drawPatterns(data, "patterns-visas", "visas");
  drawPatterns(data, "patterns-routes", "routes");
  drawPatterns(data, "patterns-hum", "hum");
  drawPatterns(data, "patterns-status", "status");
  drawPatterns(data, "patterns-journey", "journey");
  drawPatterns(data, "patterns-language", "language");
  drawPatterns(data, "patterns-capacity", "capacity");
  drawPatterns(data, "patterns-exams", "exams");
  drawPatterns(data, "patterns-belonging", "belonging");
  drawPatterns(data, "patterns-backgrounds", "backgrounds");
  drawPatterns(data, "patterns-trust", "trust");
  drawPatterns(data, "patterns-ta", "ta");
  drawPatterns(data, "patterns-duty", "duty");
  drawPatterns(data, "patterns-lets", "lets");
  drawPatterns(data, "patterns-wait", "wait");
  drawPatterns(data, "patterns-rent", "rent");
  drawPatterns(data, "patterns-prices", "prices");
  drawPatterns(data, "patterns-lottery", "lottery");
  drawPlaces(data, "crime");
  drawPlaces(data, "csa");
  drawLocal(data, "eal");
  drawLocal(data, "capacity");
  drawLocal(data, "asylum");
  drawLocal(data, "crime", "ladcrime");
  drawLocal(data, "overcrowd");
  drawLocal(data, "ta");
  drawLocal(data, "wait");
  drawLocal(data, "rent");
  drawLocal(data, "hpi");
  drawLocal(data, "grants");
  drawUcWork(data);
  drawAsylumPackage(data);
  drawBirthMix(data);
  const ids = {
    crime: "prc_crime_excl_fraud",
    violence: "prc_violence",
    theft: "prc_theft",
    sexual: "prc_sexual_all",
    rape: "prc_rape_adult",
    "csew-rape": "csew_rape",
    csa: "prc_csa_contact",
    cin: "dfe_cin_sexual_abuse",
    cse: "dfe_cin_cse",
    cpp: "dfe_cpp_sexual",
    csew: "csew_sexual_assault",
    mig: "ltim_net",
    visas: "ho_visas_non_visit",
    detections: "ho_illegal_entry",
    prison: "oms_prison_total",
    sexoff: "oms_prison_sexual_sentenced",
    fno: "oms_prison_foreign",
    asra: "ho_asra_spend",
    enforcement: "ho_enforcement_spend",
    borderforce: "ho_border_force_spend",
    hodel: "ho_resource_del",
    asylum: "ho_asylum_supported",
    hotels: "ho_asylum_hotels",
    dispersal: "ho_asylum_dispersal",
    subsistence: "ho_asylum_subsistence",
    claims: "ho_asylum_claims",
    decisions: "ho_asylum_decisions",
    protection: "ho_asylum_protection",
    backlog: "ho_asylum_backlog",
    "uc-cta": "uc_cta",
    "uc-other": "uc_not_cta",
    "uc-euss": "uc_euss",
    "uc-refugee": "uc_refugee",
    "uc-share": "uc_cta_share",
    "dwp-total": "dwp_total_spend",
    "dwp-pension": "dwp_pension_spend",
    "dwp-uc": "dwp_uc_spend",
    "dwp-pip": "dwp_pip_spend",
    "paye-uk": "hmrc_paye_uk",
    "paye-eu": "hmrc_paye_eu",
    "paye-noneu": "hmrc_paye_noneu",
    "paye-share": "hmrc_paye_nonuk_share",
    "awe-real": "awe_real_regular",
    "median-uk": "hmrc_median_uk",
    "median-noneu": "hmrc_median_noneu",
    "work-visas": "ho_visas_work",
    "study-visas": "ho_visas_study",
    "family-visas": "ho_visas_family",
    "hum-out": "ho_hum_out_of_country",
    "ukraine-out": "ho_hum_ukraine_out",
    "bno-out": "ho_hum_bno_out",
    resettled: "ho_hum_resettled",
    reunion: "ho_hum_reunion",
    "hum-ext": "ho_hum_extensions",
    upe: "ho_hum_upe",
    settlement: "ho_settlement_grants",
    citizenship: "ho_citizenship_grants",
    "mj-settlement": "ho_mj_settlement",
    "mj-settlement-work": "ho_mj_settlement_work",
    "mj-settlement-family": "ho_mj_settlement_family",
    "mj-settlement-study": "ho_mj_settlement_study",
    "mj-settlement-asylum": "ho_mj_settlement_asylum",
    "mj-journeys": "ho_mj_journeys",
    "mj-expired-5y": "ho_mj_expired_share_5y",
    "mj-ilr-5y": "ho_mj_ilr_share_5y",
    "mj-valid-5y": "ho_mj_valid_share_5y",
    "eal-share": "dfe_eal_share",
    "eal-n": "dfe_eal_headcount",
    pupils: "dfe_pupils_total",
    excess: "dfe_capacity_excess",
    "excess-pct": "dfe_capacity_excess_pct",
    unfilled: "dfe_capacity_unfilled_pct",
    "att8-eal": "dfe_ks4_att8_eal",
    "att8-eng": "dfe_ks4_att8_english",
    belonging: "cls_belonging",
    "get-along": "cls_get_along",
    trust: "cls_trust",
    ta: "mhclg_ta_households",
    duty: "mhclg_homeless_duty",
    wait: "mhclg_waiting_households",
    rent: "ons_pipr_rent",
    hpi: "uk_hpi_england",
    "lets-total": "core_lets_total",
    "lets-uk": "core_lets_uk",
    "lets-other": "core_lets_other",
    "lets-share": "core_lets_other_share",
    "tnl-total": "tnl_grants_gbp",
    "tnl-refugee": "tnl_refugee_gbp",
    "tnl-share": "tnl_refugee_share",
    "returns-total": "ho_returns_total",
    "returns-enforced": "ho_returns_enforced",
    "returns-voluntary": "ho_returns_voluntary",
    "port-refusals": "ho_port_refusals",
    "detention-stock": "ho_detention_stock",
    "detention-entering": "ho_detention_entering",
    "returns-fno": "ho_returns_fno",
  };
  Object.entries(ids).forEach(([key, id]) => {
    const s = series(data, id);
    const cap = document.getElementById(`cap-${key}`);
    const chart = document.getElementById(`chart-${key}`);
    if (!s || !cap || !chart) return;
    cap.textContent = s.label;
    drawLine(chart, years, s.values, "#1e3a5f");
  });
  window.addEventListener("resize", () => {
    drawChanges(data, "changes", crimeRows);
    drawChanges(data, "changes-money", moneyRows);
    drawChanges(data, "changes-work", workRows);
    drawChanges(data, "changes-benefits", benefitsRows);
    drawChanges(data, "changes-schools", schoolsRows);
    drawChanges(data, "changes-cohesion", cohesionRows);
    drawChanges(data, "changes-housing", housingRows);
    drawChanges(data, "changes-grants", grantsRows);
    drawMatchBars(data, "matrix-chart", "crime");
    drawMatchBars(data, "matrix-chart-money", "money");
    drawMatchBars(data, "matrix-chart-work", "work");
    drawMatchBars(data, "matrix-chart-benefits", "benefits");
    drawMatchBars(data, "matrix-chart-schools", "schools");
    drawMatchBars(data, "matrix-chart-cohesion", "cohesion");
    drawMatchBars(data, "matrix-chart-housing", "housing");
    drawMatchBars(data, "matrix-chart-grants", "grants");
    drawPatterns(data, "patterns-overall", "overall");
    drawPatterns(data, "patterns-sexual", "sexual");
    drawPatterns(data, "patterns-csa", "csa");
    drawPatterns(data, "patterns-spend", "spend");
    drawPatterns(data, "patterns-housing", "housing");
    drawPatterns(data, "patterns-claims", "claims");
    drawPatterns(data, "patterns-returns", "returns");
    drawPatterns(data, "patterns-fno", "fno");
    drawPatterns(data, "patterns-detention", "detention");
    drawPatterns(data, "patterns-caseload", "caseload");
    drawPatterns(data, "patterns-bill", "bill");
    drawPatterns(data, "patterns-jobs", "jobs");
    drawPatterns(data, "patterns-wages", "wages");
    drawPatterns(data, "patterns-visas", "visas");
    drawPatterns(data, "patterns-routes", "routes");
    drawPatterns(data, "patterns-hum", "hum");
    drawPatterns(data, "patterns-status", "status");
    drawPatterns(data, "patterns-journey", "journey");
    drawPatterns(data, "patterns-language", "language");
    drawPatterns(data, "patterns-capacity", "capacity");
    drawPatterns(data, "patterns-exams", "exams");
    drawPatterns(data, "patterns-belonging", "belonging");
    drawPatterns(data, "patterns-backgrounds", "backgrounds");
    drawPatterns(data, "patterns-trust", "trust");
    drawPatterns(data, "patterns-ta", "ta");
    drawPatterns(data, "patterns-duty", "duty");
    drawPatterns(data, "patterns-lets", "lets");
    drawPatterns(data, "patterns-wait", "wait");
    drawPatterns(data, "patterns-rent", "rent");
    drawPatterns(data, "patterns-prices", "prices");
    drawPatterns(data, "patterns-lottery", "lottery");
    if (data.places) {
      if (data.places.crime) drawForceBars(data.places.crime, data.places.year, "crime");
      if (data.places.csa) drawForceBars(data.places.csa, data.places.year, "csa");
      if (data.places.local) {
        drawLocal(data, "eal");
        drawLocal(data, "capacity");
        drawLocal(data, "asylum");
        drawLocal(data, "crime", "ladcrime");
        drawLocal(data, "overcrowd");
        drawLocal(data, "ta");
        drawLocal(data, "wait");
        drawLocal(data, "rent");
        drawLocal(data, "hpi");
        drawLocal(data, "grants");
      }
    }
    Object.entries(ids).forEach(([key, id]) => {
      const s = series(data, id);
      const chart = document.getElementById(`chart-${key}`);
      if (!s || !chart) return;
      drawLine(chart, years, s.values, "#1e3a5f");
    });
  });
}

main();
