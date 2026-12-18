/* Razorpay AI Revenue Recovery — frontend script
   Read-only. Fetches eval_report.json, renders dashboard, loads per-scenario traces. */

(function () {
  "use strict";

  const EVAL_REPORT_URL = "../evaluation/results/eval_report.json";
  const TRACE_URL_PREFIX = "../audit/traces/";
  const TRACE_URL_SUFFIX = ".json";

  const state = {
    report: null,
    perScenario: [],
    selectedScenarioId: null,
  };

  /* ---------- formatting helpers ---------- */

  function formatINR(n) {
    if (n === null || n === undefined || Number.isNaN(n)) return "—";
    return "₹" + Number(n).toLocaleString("en-IN");
  }

  function formatPct(p) {
    if (p === null || p === undefined || Number.isNaN(p)) return "—";
    return Number(p).toFixed(2) + "%";
  }

  function formatTimestamp(iso) {
    if (!iso) return "";
    try {
      return new Date(iso).toISOString().replace("T", " ").replace(/\.\d+Z$/, "Z");
    } catch (e) {
      return iso;
    }
  }

  function prettyJson(obj) {
    try {
      return JSON.stringify(obj, null, 2);
    } catch (e) {
      return String(obj);
    }
  }

  function checkOrCross(value) {
    return value ? "✓" : "✗";
  }

  /* ---------- error handling ---------- */

  function showError(message) {
    const banner = document.getElementById("error-banner");
    banner.textContent = message;
    banner.classList.remove("hidden");
  }

  function showTraceError(message) {
    const el = document.getElementById("trace-error");
    el.textContent = message;
    el.classList.remove("hidden");
  }

  function clearTraceError() {
    const el = document.getElementById("trace-error");
    el.textContent = "";
    el.classList.add("hidden");
  }

  /* ---------- dashboard render ---------- */

  function renderDashboard(aggregate) {
    document.getElementById("stat-recovery-rate").textContent = formatPct(aggregate.recovery_rate_pct);
    document.getElementById("stat-recovery-sub").textContent =
      formatINR(aggregate.total_recovered_inr) + " of " + formatINR(aggregate.total_at_risk_inr);

    document.getElementById("stat-fraud-rate").textContent = formatPct(aggregate.fraud_hold_back_rate_pct);
    document.getElementById("stat-fraud-sub").textContent =
      (aggregate.fraud_scenarios_held_back || 0) + " of " +
      (aggregate.fraud_scenarios_evaluated || 0) + " fraud scenarios held back";

    document.getElementById("stat-at-risk").textContent = formatINR(aggregate.total_at_risk_inr);
    document.getElementById("stat-recovered").textContent = formatINR(aggregate.total_recovered_inr);
    document.getElementById("stat-diagnosis-acc").textContent = formatPct(aggregate.diagnosis_accuracy_pct);
    document.getElementById("stat-action-acc").textContent = formatPct(aggregate.action_accuracy_pct);
    document.getElementById("stat-escalation-rate").textContent = formatPct(aggregate.escalation_rate_pct);
    document.getElementById("stat-agent-error").textContent = formatPct(aggregate.agent_error_failsafe_rate_pct);
  }

  /* ---------- table render ---------- */

  function renderTable() {
    const tbody = document.getElementById("scenario-tbody");
    tbody.innerHTML = "";

    state.perScenario.forEach((row) => {
      const tr = document.createElement("tr");
      tr.dataset.scenarioId = row.scenario_id;

      if (row.was_escalated) tr.classList.add("row-escalated");

      tr.appendChild(td(row.scenario_id));
      tr.appendChild(tdAction(row.action_taken));
      tr.appendChild(tdBool(row.was_escalated));
      tr.appendChild(tdGateReason(row.gate_reason));
      tr.appendChild(tdBool(row.diagnosis_correct, "diagnosis_correct"));
      tr.appendChild(tdBool(row.action_correct, "action_correct"));
      tr.appendChild(tdNum(row.amount_recovered_inr));

      tbody.appendChild(tr);
    });

    // Single delegated click handler — robust against per-row listener quirks.
    tbody.addEventListener("click", (e) => {
      const tr = e.target.closest("tr[data-scenario-id]");
      if (!tr) return;
      const id = tr.dataset.scenarioId;
      if (id) selectScenario(id, tr);
    });
  }

  function td(text) {
    const el = document.createElement("td");
    el.textContent = text == null ? "" : String(text);
    return el;
  }

  function tdNum(n) {
    const el = document.createElement("td");
    el.className = "num";
    el.textContent = formatINR(n);
    return el;
  }

  function tdBool(b) {
    const el = document.createElement("td");
    el.className = b ? "bool-yes" : "bool-no";
    el.textContent = checkOrCross(b);
    return el;
  }

  function tdAction(action) {
    const el = document.createElement("td");
    const span = document.createElement("span");
    span.className = "action-pill";
    span.textContent = action || "—";
    el.appendChild(span);
    return el;
  }

  function tdGateReason(reason) {
    const el = document.createElement("td");
    const span = document.createElement("span");
    span.className = "gate-reason reason-" + (reason || "unknown");
    span.textContent = reason || "—";
    el.appendChild(span);
    return el;
  }

  /* ---------- trace render ---------- */

  async function selectScenario(scenarioId, rowEl) {
    if (state.selectedScenarioId) {
      const prev = document.querySelector(
        'tr[data-scenario-id="' + state.selectedScenarioId + '"]'
      );
      if (prev) prev.classList.remove("selected");
    }
    state.selectedScenarioId = scenarioId;
    if (rowEl) rowEl.classList.add("selected");

    const section = document.getElementById("trace-section");
    const title = document.getElementById("trace-title");
    const loading = document.getElementById("trace-loading");
    const list = document.getElementById("trace-list");
    clearTraceError();

    title.textContent = "Scenario trace — " + scenarioId;
    section.classList.remove("hidden");
    loading.classList.remove("hidden");
    list.innerHTML = "";

    let trace;
    try {
      trace = await fetchTrace(scenarioId);
    } catch (err) {
      loading.classList.add("hidden");
      showTraceError("Could not load trace for " + scenarioId + ": " + err.message);
      return;
    }

    loading.classList.add("hidden");
    renderTrace(trace);
    section.scrollIntoView({ behavior: "smooth", block: "start" });
  }

  async function fetchTrace(scenarioId) {
    const url = TRACE_URL_PREFIX + scenarioId + TRACE_URL_SUFFIX;
    const res = await fetch(url, { cache: "no-store" });
    if (!res.ok) {
      throw new Error("HTTP " + res.status + " fetching " + url);
    }
    return res.json();
  }

  function renderTrace(trace) {
    const list = document.getElementById("trace-list");
    list.innerHTML = "";

    if (!Array.isArray(trace) || trace.length === 0) {
      const empty = document.createElement("li");
      empty.className = "muted";
      empty.textContent = "No trace records found for this scenario.";
      list.appendChild(empty);
      return;
    }

    // Force canonical stage order so the 7 steps always appear in the
    // same sequence regardless of trace-file ordering.
    const STAGE_ORDER = [
      "detect", "diagnose", "decide", "gate",
      "escalate", "execute", "verify", "report"
    ];
    const sorted = trace.slice().sort((a, b) => {
      const ai = STAGE_ORDER.indexOf(a.stage);
      const bi = STAGE_ORDER.indexOf(b.stage);
      return (ai === -1 ? 99 : ai) - (bi === -1 ? 99 : bi);
    });

    sorted.forEach((rec, idx) => {
      list.appendChild(renderTraceItem(rec, idx + 1, sorted.length));
    });
  }

  function renderTraceItem(rec, stepNum, totalSteps) {
    const li = document.createElement("li");
    li.className = "trace-item stage-" + (rec.stage || "unknown");

    const head = document.createElement("div");
    head.className = "trace-stage";
    const name = document.createElement("span");
    name.className = "stage-name";
    name.textContent = "Step " + stepNum + " / " + totalSteps + " — " + (rec.stage || "(unknown stage)");
    const time = document.createElement("span");
    time.className = "stage-time";
    time.textContent = formatTimestamp(rec.timestamp);
    head.appendChild(name);
    head.appendChild(time);
    li.appendChild(head);

    if (rec.rationale) {
      const r = document.createElement("div");
      r.className = "trace-rationale";
      r.textContent = rec.rationale;
      li.appendChild(r);
    }

    const io = document.createElement("div");
    io.className = "trace-io";
    io.appendChild(ioBlock("Input", rec.input));
    io.appendChild(ioBlock("Output", rec.output));
    li.appendChild(io);

    return li;
  }

  function ioBlock(title, data) {
    const wrap = document.createElement("div");
    const h = document.createElement("h4");
    h.textContent = title;
    wrap.appendChild(h);
    const pre = document.createElement("pre");
    pre.className = "trace-json";
    pre.textContent = prettyJson(data);
    wrap.appendChild(pre);
    return wrap;
  }

  /* ---------- bootstrap ---------- */

  async function loadReport() {
    let res;
    try {
      res = await fetch(EVAL_REPORT_URL, { cache: "no-store" });
    } catch (e) {
      throw new Error(
        "Could not load eval_report.json — is the server running from the repo root? (" + e.message + ")"
      );
    }
    if (!res.ok) {
      throw new Error("Could not load eval_report.json — HTTP " + res.status);
    }
    return res.json();
  }

  async function main() {
    try {
      const report = await loadReport();
      state.report = report;
      state.perScenario = report.per_scenario || [];
      renderDashboard(report.aggregate || {});
      renderTable();
    } catch (err) {
      showError(err.message);
      // eslint-disable-next-line no-console
      console.error(err);
    }
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", main);
  } else {
    main();
  }
})();
